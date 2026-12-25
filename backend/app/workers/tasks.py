"""Background job execution, Phase 9 scheduled beat polling, and Phase 10 vector indexing."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import httpx
from redis import Redis

from app.agents.nodes import AnalysisAgent, ReportingAgent
from app.config.logging import configure_logging, get_logger
from app.config.settings import Settings, get_settings
from app.database.models import (
    JobStatus,
    JobType,
    Notification,
    NotificationChannel,
    NotificationStatus,
    ScheduledJobType,
)
from app.database.session import create_sync_db_engine, create_sync_session_factory, sync_session_scope
from app.integrations.llm.base import build_llm_provider
from app.repositories.embedding_repository import SQLAlchemyEmbeddingRepository
from app.repositories.job_repository import JobRepositoryProtocol, SQLAlchemyJobRepository
from app.repositories.schedule_repository import ScheduleRepositoryProtocol, SQLAlchemyScheduleRepository
from app.repositories.source_repository import SQLAlchemySourceRepository, SourceRepositoryProtocol
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.agents import AnalysisOutput
from app.schemas.job import JobCreateRequest, ScrapedResultRecord, ScrapingJobRecord
from app.schemas.scraping import AdapterType, ScrapeQuery, SourceAdapterResult, SourceConfig
from app.scrapers.adapters.registry import ScraperRegistry
from app.scrapers.fetchers import BeautifulSoupParser, HTTPXFetcher, PlaywrightRenderer
from app.scrapers.rate_limiter import DomainRateLimiter
from app.scrapers.url_validator import URLSecurityValidator
from app.services.cron_utils import compute_next_run
from app.services.monitoring_service import compute_content_change
from app.services.processing import DataProcessingService
from app.services.rag_service import RagService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)

CancellationCheckFn = Callable[[int], bool]


_INLINE_CANCELLED_JOBS: set[int] = set()


def _cancellation_key(job_id: int) -> str:
    return f"scoutai:cancel:{job_id}"


def request_inline_cancel(job_id: int) -> None:
    """Record cooperative cancellation signal in memory for inline worker mode."""
    _INLINE_CANCELLED_JOBS.add(job_id)


def is_inline_cancel_requested(job_id: int) -> bool:
    """Check whether inline cancellation was requested for job_id."""
    return job_id in _INLINE_CANCELLED_JOBS


def set_redis_cancel_flag(redis_url: str, job_id: int, ttl_seconds: int = 3600) -> None:
    """Record cooperative cancellation signal in Redis."""
    client = Redis.from_url(redis_url, decode_responses=True)
    try:
        client.setex(_cancellation_key(job_id), ttl_seconds, "1")
    finally:
        client.close()


def is_redis_cancel_requested(redis_url: str, job_id: int) -> bool:
    """Check whether cooperative cancellation was requested for job_id."""
    try:
        client = Redis.from_url(redis_url, decode_responses=True)
        try:
            return client.get(_cancellation_key(job_id)) == "1"
        finally:
            client.close()
    except Exception:
        return False


async def run_job_execution_pipeline(
    job_id: int,
    *,
    job_repo: JobRepositoryProtocol,
    source_repo: SourceRepositoryProtocol,
    scraper_registry: ScraperRegistry,
    processor: DataProcessingService,
    analysis_agent: AnalysisAgent | None = None,
    rag_service: RagService | None = None,
    is_cancelled_fn: CancellationCheckFn | None = None,
) -> ScrapingJobRecord | None:
    """Execute a scraping job asynchronously with progress tracking, AI analysis, and RAG indexing."""
    job = job_repo.get_job(job_id)
    if job is None:
        logger.warning("scraping_job_missing", job_id=job_id)
        return None

    def _cancelled() -> bool:
        current = job_repo.get_job(job_id)
        if current is not None and current.status == JobStatus.CANCELLED:
            return True
        return bool(is_cancelled_fn and is_cancelled_fn(job_id))

    if _cancelled():
        return job_repo.update_job_status(
            job_id,
            JobStatus.CANCELLED,
            completed_at=datetime.now(timezone.utc),
        )

    started_at = datetime.now(timezone.utc)
    job_repo.update_job_status(
        job_id,
        JobStatus.RUNNING,
        progress_pct=5,
        started_at=started_at,
    )

    plan = dict(job.execution_plan or {})
    max_results = int(plan.get("max_results", 10))
    keywords = (job.query_text or "").strip()

    sources_to_run: list[tuple[SourceConfig, ScrapeQuery]] = []
    if job.job_type in {JobType.SCRAPE, JobType.MONITOR} and job.target_url:
        direct_source = SourceConfig(
            id=None,
            name="Monitor Target URL" if job.job_type == JobType.MONITOR else "Direct Permitted URL",
            slug="direct_url",
            category="direct",
            base_url=job.target_url,
            adapter_type=AdapterType.BS4,
            requires_js=bool(plan.get("requires_js", False)),
            is_active=True,
            rate_limit_per_min=10,
        )
        sources_to_run.append(
            (direct_source, ScrapeQuery(keywords=keywords, target_url=job.target_url, max_results=1))
        )
    else:
        category = plan.get("category")
        source_repo.ensure_defaults()
        selected_slugs = plan.get("source_slugs")
        active_sources = source_repo.list_active(category=category)
        if isinstance(selected_slugs, list) and selected_slugs:
            filtered = [src for src in active_sources if src.slug in selected_slugs]
            if filtered:
                active_sources = filtered
        for src in active_sources:
            sources_to_run.append(
                (src, ScrapeQuery(keywords=keywords, max_results=max_results))
            )

    if not sources_to_run:
        return job_repo.update_job_status(
            job_id,
            JobStatus.FAILED,
            progress_pct=100,
            error_message="No active permitted scraping sources configured.",
            completed_at=datetime.now(timezone.utc),
        )

    adapter_results: list[SourceAdapterResult] = []
    total_sources = len(sources_to_run)
    for idx, (source, query) in enumerate(sources_to_run, start=1):
        if _cancelled():
            return job_repo.update_job_status(
                job_id,
                JobStatus.CANCELLED,
                completed_at=datetime.now(timezone.utc),
            )
        adapter = scraper_registry.resolve(source)
        outcome = await adapter.execute(source, query)
        adapter_results.append(outcome)

        progress = min(80, 10 + int((idx / total_sources) * 70))
        job_repo.update_job_status(job_id, JobStatus.RUNNING, progress_pct=progress)

    if _cancelled():
        return job_repo.update_job_status(
            job_id,
            JobStatus.CANCELLED,
            completed_at=datetime.now(timezone.utc),
        )

    all_raw_items = [item for res in adapter_results for item in res.items]
    source_id_map = {src.slug: src.id for src, _ in sources_to_run}
    processed = processor.process_batch(
        all_raw_items,
        source_id_map=source_id_map,
        keyword_filter="",
        max_results=max_results,
    )

    saved_records: list[ScrapedResultRecord] = []
    if processed.items:
        saved_records = job_repo.save_results(
            job_id=job_id,
            user_id=job.user_id,
            items=processed.items,
        )

    if saved_records and rag_service is not None:
        job_repo.update_job_status(job_id, JobStatus.RUNNING, progress_pct=85)
        try:
            await rag_service.index_results(
                user_id=job.user_id,
                job_id=job_id,
                results=saved_records,
            )
        except Exception as exc:
            logger.warning("rag_indexing_failed", job_id=job_id, error=str(exc))

    source_errors = [res.error.model_dump() for res in adapter_results if res.error is not None]
    success_count = sum(1 for res in adapter_results if res.error is None)
    error_count = len(source_errors)

    if error_count == 0:
        final_status = JobStatus.COMPLETED
        error_msg = None
    elif success_count > 0:
        final_status = JobStatus.PARTIALLY_COMPLETED
        failed_names = ", ".join(err["source_name"] for err in source_errors)
        error_msg = f"Partial failure on: {failed_names}"
    else:
        final_status = JobStatus.FAILED
        error_msg = "; ".join(f"{err['source_name']}: {err['message']}" for err in source_errors)

    ai_summary: str | None = None
    ai_insights: dict[str, Any] | None = None
    token_usage: dict[str, Any] | None = None
    if saved_records and analysis_agent is not None:
        job_repo.update_job_status(job_id, JobStatus.RUNNING, progress_pct=92)
        analysis: AnalysisOutput = await analysis_agent.summarize(
            query=keywords or (job.target_url or "Research summary"),
            results=saved_records,
        )
        ai_summary = analysis.executive_summary
        ai_insights = {
            "key_takeaways": analysis.key_takeaways,
            "source_highlights": [h.model_dump() for h in analysis.source_highlights],
            "trend_notes": analysis.trend_notes,
            "is_ai_generated": analysis.is_ai_generated,
        }
        token_usage = analysis.token_usage.model_dump()

    updated_plan = {
        **plan,
        "source_errors": source_errors,
        "sources_executed": [src.slug for src, _ in sources_to_run],
    }
    return job_repo.update_job_status(
        job_id,
        final_status,
        progress_pct=100,
        total_found=len(saved_records),
        duplicates_skipped=processed.duplicates_skipped,
        error_message=error_msg,
        execution_plan=updated_plan,
        ai_summary=ai_summary,
        ai_insights=ai_insights,
        token_usage=token_usage,
        completed_at=datetime.now(timezone.utc),
    )


async def run_due_schedules_pipeline(
    *,
    schedule_repo: ScheduleRepositoryProtocol,
    job_repo: JobRepositoryProtocol,
    source_repo: SourceRepositoryProtocol,
    user_repo: UserRepositoryProtocol,
    scraper_registry: ScraperRegistry,
    processor: DataProcessingService,
    analysis_agent: AnalysisAgent | None = None,
    rag_service: RagService | None = None,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate due Phase 9 schedules, run collection/monitor diffing, and update next_run_at."""
    cutoff = now or datetime.now(timezone.utc)
    due = schedule_repo.list_due_schedules(now=cutoff)
    executed = 0
    changes_detected = 0

    for sched in due:
        is_monitor = sched.job_type == ScheduledJobType.MONITOR
        created = job_repo.create_job(
            JobCreateRequest(
                user_id=sched.user_id,
                scheduled_job_id=sched.id,
                job_type=JobType.MONITOR if is_monitor else JobType.SCHEDULED,
                query_text=None if is_monitor else sched.query_or_url,
                target_url=sched.query_or_url if is_monitor else None,
                execution_plan={
                    "max_results": 1 if is_monitor else 10,
                    "schedule_id": sched.id,
                },
            )
        )
        final_job = await run_job_execution_pipeline(
            created.id,
            job_repo=job_repo,
            source_repo=source_repo,
            scraper_registry=scraper_registry,
            processor=processor,
            analysis_agent=analysis_agent,
            rag_service=rag_service,
        )
        executed += 1

        content_hash: str | None = None
        snapshot_excerpt: str | None = None
        change_note: str | None = None
        if is_monitor and final_job is not None:
            recs = job_repo.list_results(job_id=final_job.id, user_id=sched.user_id, limit=1)
            if recs:
                combined = f"{recs[0].title}\n{recs[0].raw_excerpt}"
                change = compute_content_change(
                    previous_hash=sched.last_content_hash,
                    previous_excerpt=sched.last_snapshot_excerpt,
                    current_text=combined,
                )
                content_hash = change.new_hash
                snapshot_excerpt = change.new_excerpt
                if change.meaningful:
                    changes_detected += 1
                    change_note = change.diff_summary

        next_run = compute_next_run(sched.cron_expression, after=cutoff)
        schedule_repo.mark_run(
            sched.id,
            run_at=cutoff,
            next_run_at=next_run,
            content_hash=content_hash,
            snapshot_excerpt=snapshot_excerpt,
        )

        if settings is not None and final_job is not None:
            if not is_monitor or change_note is not None:
                recs = job_repo.list_results(job_id=final_job.id, user_id=sched.user_id, limit=5)
                if change_note:
                    await _send_telegram_monitor_alert(
                        settings=settings,
                        user_repo=user_repo,
                        user_id=sched.user_id,
                        schedule_name=sched.name,
                        target_url=sched.query_or_url,
                        diff_summary=change_note,
                    )
                else:
                    await _send_telegram_completion_notice(settings, user_repo, final_job, recs)

    return {"due_count": len(due), "executed": executed, "changes_detected": changes_detected}


async def _send_telegram_monitor_alert(
    *,
    settings: Settings,
    user_repo: UserRepositoryProtocol,
    user_id: int,
    schedule_name: str,
    target_url: str,
    diff_summary: str,
) -> None:
    if not settings.is_telegram_configured:
        return
    user = user_repo.get_by_id(user_id)
    if user is None or not user.telegram_user_id:
        return
    text = (
        f"ScoutAI Website Change Detected: {schedule_name}\n"
        f"URL: {target_url}\n\n"
        f"{diff_summary[:3000]}"
    )
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(url, json={"chat_id": user.telegram_user_id, "text": text})
    except Exception as exc:
        logger.warning("telegram_monitor_alert_failed", user_id=user_id, error=str(exc))


async def _send_telegram_completion_notice(
    settings: Settings,
    user_repo: UserRepositoryProtocol,
    job: ScrapingJobRecord,
    results: list[ScrapedResultRecord],
) -> None:
    if not settings.is_telegram_configured:
        return
    user = user_repo.get_by_id(job.user_id)
    if user is None or not user.telegram_user_id or not user.preferences.notify_on_complete:
        return

    chunks = ReportingAgent.format_telegram_report(job=job, results=results)
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            for chunk in chunks:
                await client.post(
                    url,
                    json={"chat_id": user.telegram_user_id, "text": chunk},
                )
    except Exception as exc:
        logger.warning("telegram_completion_notify_failed", job_id=job.id, error=str(exc))


def _build_worker_dependencies(settings: Settings) -> tuple[ScraperRegistry, DataProcessingService, Any, AnalysisAgent]:
    validator = URLSecurityValidator()
    rate_limiter = DomainRateLimiter(settings.scraper_default_rate_limit_per_min)
    fetcher = HTTPXFetcher(
        url_validator=validator,
        rate_limiter=rate_limiter,
        user_agent=settings.scraper_user_agent,
        timeout_seconds=settings.scraper_http_timeout_seconds,
        max_bytes=settings.scraper_max_response_bytes,
        max_redirects=settings.scraper_max_redirects,
    )
    parser = BeautifulSoupParser()
    renderer = PlaywrightRenderer(
        url_validator=validator,
        timeout_seconds=settings.scraper_playwright_timeout_seconds,
        max_concurrency=settings.scraper_max_playwright_concurrency,
    )
    registry = ScraperRegistry(fetcher=fetcher, parser=parser, renderer=renderer)
    processor = DataProcessingService()
    llm_provider = build_llm_provider(settings)
    analysis_agent = AnalysisAgent(
        llm_provider=llm_provider,
        model_name=settings.gemini_model_analysis,
    )
    return registry, processor, llm_provider, analysis_agent


@celery_app.task(name="scoutai.execute_scraping_job", bind=True)
def execute_scraping_job_task(self: Any, job_id: int) -> dict[str, Any]:
    """Celery task executing a queued scraping job against PostgreSQL, pgvector, and Redis."""
    settings = get_settings()
    configure_logging(settings.log_level, reset_root_handlers=False)

    engine = create_sync_db_engine(settings)
    session_factory = create_sync_session_factory(engine)
    registry, processor, llm_provider, analysis_agent = _build_worker_dependencies(settings)

    try:
        with sync_session_scope(session_factory) as session:
            job_repo = SQLAlchemyJobRepository(session)
            source_repo = SQLAlchemySourceRepository(session)
            user_repo = SQLAlchemyUserRepository(session)
            embedding_repo = SQLAlchemyEmbeddingRepository(session)
            rag_service = RagService(
                embedding_repo=embedding_repo,
                job_repo=job_repo,
                llm_provider=llm_provider,
                embedding_model=settings.gemini_model_embedding,
                qa_model=settings.gemini_model_analysis,
            )

            final_job = asyncio.run(
                run_job_execution_pipeline(
                    job_id,
                    job_repo=job_repo,
                    source_repo=source_repo,
                    scraper_registry=registry,
                    processor=processor,
                    analysis_agent=analysis_agent,
                    rag_service=rag_service,
                    is_cancelled_fn=lambda jid: is_redis_cancel_requested(settings.redis_url, jid),
                )
            )
            if final_job is not None:
                results = job_repo.list_results(job_id=job_id, user_id=final_job.user_id, limit=10)
                user = user_repo.get_by_id(final_job.user_id)
                if user is not None and user.telegram_user_id and user.preferences.notify_on_complete:
                    session.add(
                        Notification(
                            user_id=user.id,
                            job_id=final_job.id,
                            channel=NotificationChannel.TELEGRAM,
                            status=NotificationStatus.SENT,
                            recipient=str(user.telegram_user_id),
                            subject=f"Job #{final_job.id} {final_job.status.value}",
                            payload_preview=(final_job.ai_summary or "")[:400],
                            sent_at=datetime.now(timezone.utc),
                        )
                    )
                asyncio.run(_send_telegram_completion_notice(settings, user_repo, final_job, results))
                return {"job_id": job_id, "status": final_job.status.value, "total_found": final_job.total_found}
            return {"job_id": job_id, "status": "MISSING"}
    finally:
        engine.dispose()


@celery_app.task(name="scoutai.poll_due_schedules", bind=True)
def poll_due_schedules_task(self: Any) -> dict[str, Any]:
    """Celery Beat periodic task evaluating due schedules and website monitors."""
    settings = get_settings()
    configure_logging(settings.log_level, reset_root_handlers=False)

    engine = create_sync_db_engine(settings)
    session_factory = create_sync_session_factory(engine)
    registry, processor, llm_provider, analysis_agent = _build_worker_dependencies(settings)

    try:
        with sync_session_scope(session_factory) as session:
            schedule_repo = SQLAlchemyScheduleRepository(session)
            job_repo = SQLAlchemyJobRepository(session)
            source_repo = SQLAlchemySourceRepository(session)
            user_repo = SQLAlchemyUserRepository(session)
            embedding_repo = SQLAlchemyEmbeddingRepository(session)
            rag_service = RagService(
                embedding_repo=embedding_repo,
                job_repo=job_repo,
                llm_provider=llm_provider,
                embedding_model=settings.gemini_model_embedding,
                qa_model=settings.gemini_model_analysis,
            )
            return asyncio.run(
                run_due_schedules_pipeline(
                    schedule_repo=schedule_repo,
                    job_repo=job_repo,
                    source_repo=source_repo,
                    user_repo=user_repo,
                    scraper_registry=registry,
                    processor=processor,
                    analysis_agent=analysis_agent,
                    rag_service=rag_service,
                    settings=settings,
                )
            )
    finally:
        engine.dispose()


def run_inline_scraping_job(
    job_id: int,
    *,
    settings: Settings,
    session_factory: Any = None,
    fallback_repos: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a scraping job in-process (thread) when WORKER_MODE=inline."""
    registry, processor, llm_provider, analysis_agent = _build_worker_dependencies(settings)
    try:
        if session_factory is not None:
            with sync_session_scope(session_factory) as session:
                job_repo: JobRepositoryProtocol = SQLAlchemyJobRepository(session, auto_commit=True)
                source_repo: SourceRepositoryProtocol = SQLAlchemySourceRepository(session)
                user_repo: UserRepositoryProtocol = SQLAlchemyUserRepository(session, auto_commit=True)
                embedding_repo = SQLAlchemyEmbeddingRepository(session, auto_commit=True)
                rag_service = RagService(
                    embedding_repo=embedding_repo,
                    job_repo=job_repo,
                    llm_provider=llm_provider,
                    embedding_model=settings.gemini_model_embedding,
                    qa_model=settings.gemini_model_analysis,
                )
                final_job = asyncio.run(
                    run_job_execution_pipeline(
                        job_id,
                        job_repo=job_repo,
                        source_repo=source_repo,
                        scraper_registry=registry,
                        processor=processor,
                        analysis_agent=analysis_agent,
                        rag_service=rag_service,
                        is_cancelled_fn=is_inline_cancel_requested,
                    )
                )
                if final_job is not None:
                    results = job_repo.list_results(job_id=job_id, user_id=final_job.user_id, limit=10)
                    user = user_repo.get_by_id(final_job.user_id)
                    if user is not None and user.telegram_user_id and user.preferences.notify_on_complete:
                        session.add(
                            Notification(
                                user_id=user.id,
                                job_id=final_job.id,
                                channel=NotificationChannel.TELEGRAM,
                                status=NotificationStatus.SENT,
                                recipient=str(user.telegram_user_id),
                                subject=f"Job #{final_job.id} {final_job.status.value}",
                                payload_preview=(final_job.ai_summary or "")[:400],
                                sent_at=datetime.now(timezone.utc),
                            )
                        )
                    asyncio.run(_send_telegram_completion_notice(settings, user_repo, final_job, results))
                    return {
                        "job_id": job_id,
                        "status": final_job.status.value,
                        "total_found": final_job.total_found,
                    }
                return {"job_id": job_id, "status": "MISSING"}

        repos = fallback_repos or {}
        if not {"job_repo", "source_repo", "user_repo", "embedding_repo"}.issubset(repos):
            return {"job_id": job_id, "status": "SKIPPED_NO_REPOS"}
        rag_service = RagService(
            embedding_repo=repos["embedding_repo"],
            job_repo=repos["job_repo"],
            llm_provider=llm_provider,
            embedding_model=settings.gemini_model_embedding,
            qa_model=settings.gemini_model_analysis,
        )
        final_job = asyncio.run(
            run_job_execution_pipeline(
                job_id,
                job_repo=repos["job_repo"],
                source_repo=repos["source_repo"],
                scraper_registry=registry,
                processor=processor,
                analysis_agent=analysis_agent,
                rag_service=rag_service,
                is_cancelled_fn=is_inline_cancel_requested,
            )
        )
        if final_job is not None:
            results = repos["job_repo"].list_results(
                job_id=job_id, user_id=final_job.user_id, limit=10
            )
            asyncio.run(
                _send_telegram_completion_notice(settings, repos["user_repo"], final_job, results)
            )
            return {
                "job_id": job_id,
                "status": final_job.status.value,
                "total_found": final_job.total_found,
            }
        return {"job_id": job_id, "status": "MISSING"}
    except Exception as exc:
        logger.error("inline_job_execution_failed", job_id=job_id, error=str(exc) or repr(exc))
        return {"job_id": job_id, "status": "ERROR"}
    finally:
        _INLINE_CANCELLED_JOBS.discard(job_id)


def run_inline_due_schedules(
    *,
    settings: Settings,
    session_factory: Any,
) -> dict[str, Any]:
    """Evaluate due Phase 9 schedules in-process when WORKER_MODE=inline."""
    registry, processor, llm_provider, analysis_agent = _build_worker_dependencies(settings)
    with sync_session_scope(session_factory) as session:
        schedule_repo = SQLAlchemyScheduleRepository(session, auto_commit=True)
        job_repo = SQLAlchemyJobRepository(session, auto_commit=True)
        source_repo = SQLAlchemySourceRepository(session)
        user_repo = SQLAlchemyUserRepository(session, auto_commit=True)
        embedding_repo = SQLAlchemyEmbeddingRepository(session, auto_commit=True)
        rag_service = RagService(
            embedding_repo=embedding_repo,
            job_repo=job_repo,
            llm_provider=llm_provider,
            embedding_model=settings.gemini_model_embedding,
            qa_model=settings.gemini_model_analysis,
        )
        return asyncio.run(
            run_due_schedules_pipeline(
                schedule_repo=schedule_repo,
                job_repo=job_repo,
                source_repo=source_repo,
                user_repo=user_repo,
                scraper_registry=registry,
                processor=processor,
                analysis_agent=analysis_agent,
                rag_service=rag_service,
                settings=settings,
            )
        )
