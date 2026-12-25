"""Schemas for Phase 9 recurring research and website change monitor schedules."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.database.models import ScheduledJobType


class ScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    job_type: ScheduledJobType = ScheduledJobType.RESEARCH
    query_or_url: str = Field(min_length=2, max_length=2048)
    cron_expression: str = Field(default="0 9 * * *", min_length=5, max_length=64)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    delivery_channels: list[str] = Field(default_factory=lambda: ["telegram"])


class ScheduleRecord(BaseModel):
    id: int
    user_id: int
    name: str
    job_type: ScheduledJobType
    query_or_url: str
    cron_expression: str
    timezone: str = "UTC"
    delivery_channels: list[str] = Field(default_factory=lambda: ["telegram"])
    last_content_hash: str | None = None
    last_snapshot_excerpt: str | None = None
    is_active: bool = True
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
