"""Job and result Pydantic DTOs shared across repositories, services, workers, and API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.enums import JobStatus, JobType
from app.schemas.scraping import NormalizedResult


class JobCreateRequest(BaseModel):
    """Internal DTO for creating a new scraping job."""

    user_id: int
    scheduled_job_id: int | None = None
    job_type: JobType
    query_text: str | None = None
    target_url: str | None = None
    execution_plan: dict[str, Any] = Field(default_factory=dict)


class ScrapingJobRecord(BaseModel):
    """Domain representation of a scraping_jobs row."""

    id: int
    user_id: int
    scheduled_job_id: int | None = None
    job_type: JobType
    status: JobStatus = JobStatus.PENDING
    celery_task_id: str | None = None
    query_text: str | None = None
    target_url: str | None = None
    execution_plan: dict[str, Any] = Field(default_factory=dict)
    progress_pct: int = 0
    total_found: int = 0
    duplicates_skipped: int = 0
    ai_summary: str | None = None
    ai_insights: dict[str, Any] | None = None
    token_usage: dict[str, Any] | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ScrapedResultRecord(BaseModel):
    """Domain representation of a persisted scraped_results row."""

    id: int
    job_id: int
    user_id: int
    source_id: int | None = None
    source_name: str = ""
    title: str
    url: str
    canonical_url: str
    content_hash: str
    raw_excerpt: str = ""
    structured_data: dict[str, Any] = Field(default_factory=dict)
    ai_item_summary: str | None = None
    published_at: datetime | None = None
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_duplicate: bool = False


class ScrapedResultInput(NormalizedResult):
    """Normalized result input payload where source_slug defaults to 'custom'."""

    source_slug: str = "custom"
    raw_excerpt: str = ""
