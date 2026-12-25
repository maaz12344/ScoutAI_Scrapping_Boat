"""Job orchestration service handling creation, SSRF pre-validation, queueing, and cancellation."""

from __future__ import annotations

from datetime import datetime, timezone
import threading
from typing import Any, Protocol

from sqlalchemy.orm import Session, sessionmaker

from app.config.logging import get_logger
from app.config.settings import Settings
from app.database.models import JobStatus, JobType
from app.repositories.job_repository import JobRepositoryProtocol
from app.schemas.job import JobCreateRequest, ScrapedResultRecord, ScrapingJobRecord
from app.schemas.user import UserProfile
from app.scrapers.url_validator import URLSecurityValidator
from app.workers.celery_app import celery_app
from app.workers.tasks import (
    request_inline_cancel,
    run_inline_scraping_job,
    set_redis_cancel_flag,
)

logger = get_logger(__name__)


class TaskDispatcherProtocol(Protocol):
    """Abstraction over Celery task enqueueing and revocation."""

    def enqueue_scraping_job(self, job_id: int) -> str:
        ...

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        ...


class CeleryTaskDispatcher:
    """Dispatches scraping jobs to Redis-backed Celery workers."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def enqueue_scraping_job(self, job_id: int) -> str:
        async_result = celery_app.send_task("scoutai.execute_scraping_job", args=[job_id])
        return str(async_result.id)

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        try:
            set_redis_cancel_flag(self._settings.redis_url, job_id)
        except Exception as exc:
            logger.warning("redis_cancel_flag_failed", job_id=job_id, error=str(exc))
        if celery_task_id:
            try:
                celery_app.control.revoke(celery_task_id, terminate=False)
            except Exception as exc:
                logger.warning("celery_revoke_failed", job_id=job_id, error=str(exc))


class InlineBackgroundTaskDispatcher:
    """Runs scraping jobs in background daemon threads (for Render Free Tier without workers)."""

    def __init__(
        self,
        settings: Settings,
        *,
        session_factory: sessionmaker[Session] | None = None,
        fallback_repos: dict[str, Any] | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._fallback_repos = fallback_repos

    def enqueue_scraping_job(self, job_id: int) -> str:
        thread = threading.Thread(
            target=run_inline_scraping_job,
            args=(job_id,),
            kwargs={
                "settings": self._settings,
                "session_factory": self._session_factory,
                "fallback_repos": self._fallback_repos,
            },
            daemon=True,
            name=f"scoutai-inline-job-{job_id}",
        )
        thread.start()
        return f"inline-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:  # noqa: ARG002
        request_inline_cancel(job_id)


class JobService:
    """Domain service managing user-scoped scraping jobs."""

    def __init__(
        self,
        job_repo: JobRepositoryProtocol,
        url_validator: URLSecurityValidator,
        dispatcher: TaskDispatcherProtocol,
    ) -> None:
        self._job_repo = job_repo
        self._validator = url_validator
        self._dispatcher = dispatcher

    def submit_search_job(
        self,
        user: UserProfile,
        *,
        keywords: str,
        category: str | None = None,
        max_results: int | None = None,
        source_slugs: list[str] | None = None,
        job_type: JobType = JobType.SEARCH,
    ) -> ScrapingJobRecord:
        """Create and enqueue a keyword search job across permitted sources."""
        cleaned_query = keywords.strip()
        if not cleaned_query:
            raise ValueError("Search keywords cannot be empty.")

        limit = max(1, min(50, max_results or user.preferences.default_max_results))
        plan: dict[str, object] = {
            "category": category,
            "max_results": limit,
        }
        if source_slugs:
            plan["source_slugs"] = source_slugs

        created = self._job_repo.create_job(
            JobCreateRequest(
                user_id=user.id,
                job_type=job_type,
                query_text=cleaned_query,
                execution_plan=plan,
            )
        )
        return self._enqueue(created)

    async def submit_natural_language_request(
        self,
        user: UserProfile,
        *,
        text: str,
        orchestrator: object,
    ) -> tuple[ScrapingJobRecord | None, str]:
        """Run bounded LangGraph intake and enqueue the planned scraping job."""
        from app.agents.graph import ScoutAIAgentOrchestrator

        assert isinstance(orchestrator, ScoutAIAgentOrchestrator)
        outcome = await orchestrator.run_intake(
            user_message=text,
            preferences=user.preferences,
        )
        if outcome.needs_clarification or outcome.plan is None:
            reply = outcome.direct_message or (
                "Could you clarify what topic, jobs, or URL you want ScoutAI to research?"
            )
            return None, reply

        plan = outcome.plan
        if plan.operation_type == "scrape" and plan.target_urls:
            job = self.submit_scrape_url_job(
                user,
                url=plan.target_urls[0],
                requires_js=plan.requires_js,
            )
            return job, (
                f"Understood! Queued URL Scrape Job #{job.id} ({job.status.value}) for:\n{job.target_url}\n"
                f"Check status with /status {job.id}."
            )

        if plan.operation_type == "direct_reply":
            return None, outcome.direct_message or "Use /help to view active ScoutAI commands."

        keywords = " ".join(plan.query_terms).strip() or outcome.intent.keywords.strip() or text.strip()
        job_type = JobType.NEWS if plan.operation_type == "news" else JobType.SEARCH
        selected_slugs = outcome.selected_sources.selected_slugs if outcome.selected_sources else None
        job = self.submit_search_job(
            user,
            keywords=keywords,
            category=plan.category,
            max_results=plan.max_results,
            source_slugs=selected_slugs,
            job_type=job_type,
        )
        sources_note = (
            f" across {len(selected_slugs)} source(s)" if selected_slugs else ""
        )
        return job, (
            f"Understood! Queued {job_type.value} Job #{job.id} ({job.status.value}) "
            f"for '{keywords}'{sources_note} (max {plan.max_results} results).\n"
            f"Check progress with /status {job.id} or cancel with /cancel {job.id}."
        )

    def submit_scrape_url_job(
        self,
        user: UserProfile,
        *,
        url: str,
        requires_js: bool = False,
    ) -> ScrapingJobRecord:
        """Validate URL against SSRF rules synchronously, then create and enqueue job."""
        validated_url = self._validator.validate(url)
        created = self._job_repo.create_job(
            JobCreateRequest(
                user_id=user.id,
                job_type=JobType.SCRAPE,
                target_url=validated_url,
                execution_plan={"requires_js": requires_js, "max_results": 1},
            )
        )
        return self._enqueue(created)

    def submit_scheduled_job(
        self,
        user: UserProfile,
        *,
        schedule_id: int,
        is_monitor: bool,
        query_or_url: str,
    ) -> ScrapingJobRecord:
        """Create and enqueue a job triggered from a recurring research or monitor schedule."""
        if is_monitor:
            validated_url = self._validator.validate(query_or_url)
            created = self._job_repo.create_job(
                JobCreateRequest(
                    user_id=user.id,
                    scheduled_job_id=schedule_id,
                    job_type=JobType.MONITOR,
                    target_url=validated_url,
                    execution_plan={"max_results": 1, "schedule_id": schedule_id},
                )
            )
        else:
            cleaned = query_or_url.strip()
            if not cleaned:
                raise ValueError("Scheduled search query cannot be empty.")
            created = self._job_repo.create_job(
                JobCreateRequest(
                    user_id=user.id,
                    scheduled_job_id=schedule_id,
                    job_type=JobType.SCHEDULED,
                    query_text=cleaned,
                    execution_plan={
                        "max_results": user.preferences.default_max_results,
                        "schedule_id": schedule_id,
                    },
                )
            )
        return self._enqueue(created)

    def get_job_for_user(self, user_id: int, job_id: int) -> ScrapingJobRecord:
        """Fetch job enforcing user_id ownership."""
        job = self._job_repo.get_job(job_id, user_id=user_id)
        if job is None:
            raise LookupError(f"Job #{job_id} was not found.")
        return job

    def list_user_history(
        self,
        user_id: int,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> list[ScrapingJobRecord]:
        return self._job_repo.list_jobs(user_id=user_id, limit=limit, offset=offset)

    def get_results_for_user(
        self,
        user_id: int,
        job_id: int | None = None,
        *,
        limit: int = 20,
    ) -> tuple[ScrapingJobRecord, list[ScrapedResultRecord]]:
        """Fetch results for a specific job or the user's latest completed job."""
        if job_id is not None:
            job = self.get_job_for_user(user_id, job_id)
        else:
            latest = self._job_repo.get_latest_completed_job(user_id=user_id)
            if latest is None:
                raise LookupError("No completed jobs found yet.")
            job = latest

        items = self._job_repo.list_results(job_id=job.id, user_id=user_id, limit=limit)
        return job, items

    def cancel_job_for_user(self, user_id: int, job_id: int) -> ScrapingJobRecord:
        """Cancel a queued or running job owned by user_id."""
        job = self.get_job_for_user(user_id, job_id)
        if job.status in {
            JobStatus.COMPLETED,
            JobStatus.PARTIALLY_COMPLETED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
        }:
            return job

        self._dispatcher.revoke_job(job.id, job.celery_task_id)
        updated = self._job_repo.update_job_status(
            job.id,
            JobStatus.CANCELLED,
            completed_at=datetime.now(timezone.utc),
            error_message="Cancelled by user.",
        )
        assert updated is not None
        return updated

    def _enqueue(self, job: ScrapingJobRecord) -> ScrapingJobRecord:
        try:
            task_id = self._dispatcher.enqueue_scraping_job(job.id)
            queued = self._job_repo.update_job_status(
                job.id,
                JobStatus.QUEUED,
                celery_task_id=task_id,
            )
            return queued or job
        except Exception as exc:
            logger.error("job_enqueue_failed", job_id=job.id, error=str(exc))
            failed = self._job_repo.update_job_status(
                job.id,
                JobStatus.FAILED,
                error_message=f"Failed to enqueue background task: {exc}",
                completed_at=datetime.now(timezone.utc),
            )
            return failed or job
