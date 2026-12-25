"""Tenant-isolated Job and Result repository implementations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import JobStatus, ScrapedResult, ScrapingJob
from app.schemas.job import JobCreateRequest, ScrapedResultRecord, ScrapingJobRecord
from app.schemas.scraping import NormalizedResult


class JobRepositoryProtocol(Protocol):
    """Repository interface enforcing user_id ownership on job and result operations."""

    def create_job(self, payload: JobCreateRequest) -> ScrapingJobRecord:
        ...

    def get_job(self, job_id: int, *, user_id: int | None = None) -> ScrapingJobRecord | None:
        ...

    def list_jobs(
        self,
        *,
        user_id: int,
        limit: int = 10,
        offset: int = 0,
    ) -> list[ScrapingJobRecord]:
        ...

    def update_job_status(
        self,
        job_id: int,
        status: JobStatus,
        *,
        progress_pct: int | None = None,
        celery_task_id: str | None = None,
        total_found: int | None = None,
        duplicates_skipped: int | None = None,
        error_message: str | None = None,
        execution_plan: dict[str, Any] | None = None,
        ai_summary: str | None = None,
        ai_insights: dict[str, Any] | None = None,
        token_usage: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> ScrapingJobRecord | None:
        ...

    def save_results(
        self,
        *,
        job_id: int,
        user_id: int,
        items: list[NormalizedResult],
    ) -> list[ScrapedResultRecord]:
        ...

    def list_results(
        self,
        *,
        job_id: int,
        user_id: int,
        limit: int = 50,
    ) -> list[ScrapedResultRecord]:
        ...

    def list_user_results(
        self,
        *,
        user_id: int,
        limit: int = 100,
    ) -> list[ScrapedResultRecord]:
        ...

    def get_latest_completed_job(self, *, user_id: int) -> ScrapingJobRecord | None:
        ...


class InMemoryJobRepository:
    """Process-local tenant-isolated job & result repository for unit/API tests."""

    def __init__(self) -> None:
        self._jobs: dict[int, ScrapingJobRecord] = {}
        self._results_by_job: dict[int, list[ScrapedResultRecord]] = {}
        self._next_job_id = 1
        self._next_result_id = 1

    def create_job(self, payload: JobCreateRequest) -> ScrapingJobRecord:
        record = ScrapingJobRecord(
            id=self._next_job_id,
            user_id=payload.user_id,
            scheduled_job_id=payload.scheduled_job_id,
            job_type=payload.job_type,
            status=JobStatus.PENDING,
            query_text=payload.query_text,
            target_url=payload.target_url,
            execution_plan=dict(payload.execution_plan),
            created_at=datetime.now(timezone.utc),
        )
        self._jobs[record.id] = record
        self._results_by_job[record.id] = []
        self._next_job_id += 1
        return record

    def get_job(self, job_id: int, *, user_id: int | None = None) -> ScrapingJobRecord | None:
        job = self._jobs.get(job_id)
        if job is None:
            return None
        if user_id is not None and job.user_id != user_id:
            return None
        return job

    def list_jobs(
        self,
        *,
        user_id: int,
        limit: int = 10,
        offset: int = 0,
    ) -> list[ScrapingJobRecord]:
        owned = [job for job in self._jobs.values() if job.user_id == user_id]
        owned.sort(key=lambda j: (j.created_at, j.id), reverse=True)
        return owned[offset : offset + limit]

    def update_job_status(
        self,
        job_id: int,
        status: JobStatus,
        *,
        progress_pct: int | None = None,
        celery_task_id: str | None = None,
        total_found: int | None = None,
        duplicates_skipped: int | None = None,
        error_message: str | None = None,
        execution_plan: dict[str, Any] | None = None,
        ai_summary: str | None = None,
        ai_insights: dict[str, Any] | None = None,
        token_usage: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> ScrapingJobRecord | None:
        existing = self._jobs.get(job_id)
        if existing is None:
            return None
        updates: dict[str, Any] = {"status": status}
        if progress_pct is not None:
            updates["progress_pct"] = max(0, min(100, progress_pct))
        if celery_task_id is not None:
            updates["celery_task_id"] = celery_task_id
        if total_found is not None:
            updates["total_found"] = total_found
        if duplicates_skipped is not None:
            updates["duplicates_skipped"] = duplicates_skipped
        if error_message is not None:
            updates["error_message"] = error_message
        if execution_plan is not None:
            updates["execution_plan"] = execution_plan
        if ai_summary is not None:
            updates["ai_summary"] = ai_summary
        if ai_insights is not None:
            updates["ai_insights"] = ai_insights
        if token_usage is not None:
            updates["token_usage"] = token_usage
        if started_at is not None:
            updates["started_at"] = started_at
        if completed_at is not None:
            updates["completed_at"] = completed_at

        updated = existing.model_copy(update=updates)
        self._jobs[job_id] = updated
        return updated

    def save_results(
        self,
        *,
        job_id: int,
        user_id: int,
        items: list[NormalizedResult],
    ) -> list[ScrapedResultRecord]:
        job = self.get_job(job_id, user_id=user_id)
        if job is None:
            raise LookupError("Job not found for user.")

        existing_records = self._results_by_job.setdefault(job_id, [])
        seen_urls = {rec.canonical_url for rec in existing_records}
        seen_hashes = {rec.content_hash for rec in existing_records}
        saved: list[ScrapedResultRecord] = []

        for item in items:
            if item.canonical_url in seen_urls or item.content_hash in seen_hashes:
                continue
            seen_urls.add(item.canonical_url)
            seen_hashes.add(item.content_hash)

            record = ScrapedResultRecord(
                id=self._next_result_id,
                job_id=job_id,
                user_id=user_id,
                source_id=item.source_id,
                source_name=item.source_name,
                title=item.title,
                url=item.url,
                canonical_url=item.canonical_url,
                content_hash=item.content_hash,
                raw_excerpt=item.raw_excerpt,
                structured_data=dict(item.structured_data),
                published_at=item.published_at,
                collected_at=item.collected_at,
                is_duplicate=item.is_duplicate,
            )
            self._next_result_id += 1
            existing_records.append(record)
            saved.append(record)

        return saved

    def list_results(
        self,
        *,
        job_id: int,
        user_id: int,
        limit: int = 50,
    ) -> list[ScrapedResultRecord]:
        job = self.get_job(job_id, user_id=user_id)
        if job is None:
            return []
        return list(self._results_by_job.get(job_id, []))[:limit]

    def list_user_results(
        self,
        *,
        user_id: int,
        limit: int = 100,
    ) -> list[ScrapedResultRecord]:
        owned: list[ScrapedResultRecord] = []
        for job_id, records in self._results_by_job.items():
            job = self._jobs.get(job_id)
            if job is not None and job.user_id == user_id:
                owned.extend(records)
        owned.sort(key=lambda r: (r.collected_at, r.id), reverse=True)
        return owned[:limit]

    def get_latest_completed_job(self, *, user_id: int) -> ScrapingJobRecord | None:
        jobs = self.list_jobs(user_id=user_id, limit=50)
        for job in jobs:
            if job.status in {JobStatus.COMPLETED, JobStatus.PARTIALLY_COMPLETED}:
                return job
        return None


class SQLAlchemyJobRepository:
    """PostgreSQL job & result repository enforcing user_id isolation."""

    def __init__(self, session: Session, *, auto_commit: bool = False) -> None:
        self._session = session
        self._auto_commit = auto_commit

    def _persist(self) -> None:
        if self._auto_commit:
            self._session.commit()
        else:
            self._session.flush()

    def create_job(self, payload: JobCreateRequest) -> ScrapingJobRecord:
        row = ScrapingJob(
            user_id=payload.user_id,
            scheduled_job_id=payload.scheduled_job_id,
            job_type=payload.job_type,
            status=JobStatus.PENDING,
            query_text=payload.query_text,
            target_url=payload.target_url,
            execution_plan=dict(payload.execution_plan),
        )
        self._session.add(row)
        self._persist()
        return self._job_to_dto(row)

    def get_job(self, job_id: int, *, user_id: int | None = None) -> ScrapingJobRecord | None:
        stmt = select(ScrapingJob).where(ScrapingJob.id == job_id)
        if user_id is not None:
            stmt = stmt.where(ScrapingJob.user_id == user_id)
        row = self._session.scalar(stmt)
        return self._job_to_dto(row) if row is not None else None

    def list_jobs(
        self,
        *,
        user_id: int,
        limit: int = 10,
        offset: int = 0,
    ) -> list[ScrapingJobRecord]:
        stmt = (
            select(ScrapingJob)
            .where(ScrapingJob.user_id == user_id)
            .order_by(desc(ScrapingJob.created_at), desc(ScrapingJob.id))
            .offset(offset)
            .limit(limit)
        )
        return [self._job_to_dto(row) for row in self._session.scalars(stmt)]

    def update_job_status(
        self,
        job_id: int,
        status: JobStatus,
        *,
        progress_pct: int | None = None,
        celery_task_id: str | None = None,
        total_found: int | None = None,
        duplicates_skipped: int | None = None,
        error_message: str | None = None,
        execution_plan: dict[str, Any] | None = None,
        ai_summary: str | None = None,
        ai_insights: dict[str, Any] | None = None,
        token_usage: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> ScrapingJobRecord | None:
        row = self._session.scalar(select(ScrapingJob).where(ScrapingJob.id == job_id))
        if row is None:
            return None
        row.status = status
        if progress_pct is not None:
            row.progress_pct = max(0, min(100, progress_pct))
        if celery_task_id is not None:
            row.celery_task_id = celery_task_id
        if total_found is not None:
            row.total_found = total_found
        if duplicates_skipped is not None:
            row.duplicates_skipped = duplicates_skipped
        if error_message is not None:
            row.error_message = error_message
        if execution_plan is not None:
            row.execution_plan = execution_plan
        if ai_summary is not None:
            row.ai_summary = ai_summary
        if ai_insights is not None:
            row.ai_insights = ai_insights
        if token_usage is not None:
            row.token_usage = token_usage
        if started_at is not None:
            row.started_at = started_at
        if completed_at is not None:
            row.completed_at = completed_at
        self._persist()
        return self._job_to_dto(row)

    def save_results(
        self,
        *,
        job_id: int,
        user_id: int,
        items: list[NormalizedResult],
    ) -> list[ScrapedResultRecord]:
        job = self._session.scalar(
            select(ScrapingJob).where(ScrapingJob.id == job_id, ScrapingJob.user_id == user_id)
        )
        if job is None:
            raise LookupError("Job not found for user.")

        existing_rows = list(
            self._session.scalars(
                select(ScrapedResult).where(
                    ScrapedResult.job_id == job_id,
                    ScrapedResult.user_id == user_id,
                )
            )
        )
        seen_urls = {r.canonical_url for r in existing_rows}
        seen_hashes = {r.content_hash for r in existing_rows}
        saved: list[ScrapedResultRecord] = []

        for item in items:
            if item.canonical_url in seen_urls or item.content_hash in seen_hashes:
                continue
            seen_urls.add(item.canonical_url)
            seen_hashes.add(item.content_hash)

            row = ScrapedResult(
                job_id=job_id,
                user_id=user_id,
                source_id=item.source_id,
                title=item.title[:500],
                url=item.url,
                canonical_url=item.canonical_url,
                content_hash=item.content_hash,
                raw_excerpt=item.raw_excerpt,
                structured_data={**item.structured_data, "source_name": item.source_name},
                published_at=item.published_at,
                collected_at=item.collected_at,
                is_duplicate=item.is_duplicate,
            )
            self._session.add(row)
            self._persist()
            saved.append(self._result_to_dto(row))
        return saved

    def list_results(
        self,
        *,
        job_id: int,
        user_id: int,
        limit: int = 50,
    ) -> list[ScrapedResultRecord]:
        stmt = (
            select(ScrapedResult)
            .where(ScrapedResult.job_id == job_id, ScrapedResult.user_id == user_id)
            .order_by(ScrapedResult.id)
            .limit(limit)
        )
        return [self._result_to_dto(row) for row in self._session.scalars(stmt)]

    def list_user_results(
        self,
        *,
        user_id: int,
        limit: int = 100,
    ) -> list[ScrapedResultRecord]:
        stmt = (
            select(ScrapedResult)
            .where(ScrapedResult.user_id == user_id)
            .order_by(desc(ScrapedResult.collected_at), desc(ScrapedResult.id))
            .limit(limit)
        )
        return [self._result_to_dto(row) for row in self._session.scalars(stmt)]

    def get_latest_completed_job(self, *, user_id: int) -> ScrapingJobRecord | None:
        stmt = (
            select(ScrapingJob)
            .where(
                ScrapingJob.user_id == user_id,
                ScrapingJob.status.in_([JobStatus.COMPLETED, JobStatus.PARTIALLY_COMPLETED]),
            )
            .order_by(desc(ScrapingJob.completed_at), desc(ScrapingJob.id))
            .limit(1)
        )
        row = self._session.scalar(stmt)
        return self._job_to_dto(row) if row is not None else None

    @staticmethod
    def _job_to_dto(row: ScrapingJob) -> ScrapingJobRecord:
        return ScrapingJobRecord(
            id=row.id,
            user_id=row.user_id,
            scheduled_job_id=row.scheduled_job_id,
            job_type=row.job_type,
            status=row.status,
            celery_task_id=row.celery_task_id,
            query_text=row.query_text,
            target_url=row.target_url,
            execution_plan=dict(row.execution_plan or {}),
            progress_pct=row.progress_pct,
            total_found=row.total_found,
            duplicates_skipped=row.duplicates_skipped,
            ai_summary=row.ai_summary,
            ai_insights=row.ai_insights,
            token_usage=row.token_usage,
            error_message=row.error_message,
            started_at=row.started_at,
            completed_at=row.completed_at,
            created_at=row.created_at,
        )

    @staticmethod
    def _result_to_dto(row: ScrapedResult) -> ScrapedResultRecord:
        structured = dict(row.structured_data or {})
        return ScrapedResultRecord(
            id=row.id,
            job_id=row.job_id,
            user_id=row.user_id,
            source_id=row.source_id,
            source_name=str(structured.get("source_name", "")),
            title=row.title,
            url=row.url,
            canonical_url=row.canonical_url,
            content_hash=row.content_hash,
            raw_excerpt=row.raw_excerpt,
            structured_data=structured,
            ai_item_summary=row.ai_item_summary,
            published_at=row.published_at,
            collected_at=row.collected_at,
            is_duplicate=row.is_duplicate,
        )
