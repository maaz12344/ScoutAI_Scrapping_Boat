"""Tenant-isolated repository for Phase 9 scheduled jobs and website monitors."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database.models import ScheduledJob
from app.schemas.schedule import ScheduleCreateRequest, ScheduleRecord
from app.services.cron_utils import compute_next_run


class ScheduleRepositoryProtocol(Protocol):
    """Repository interface enforcing user_id ownership on scheduled jobs."""

    def create_schedule(self, user_id: int, payload: ScheduleCreateRequest) -> ScheduleRecord:
        ...

    def get_schedule(self, schedule_id: int, *, user_id: int | None = None) -> ScheduleRecord | None:
        ...

    def list_schedules(self, *, user_id: int) -> list[ScheduleRecord]:
        ...

    def list_due_schedules(self, *, now: datetime | None = None) -> list[ScheduleRecord]:
        ...

    def toggle_schedule(self, schedule_id: int, *, user_id: int) -> ScheduleRecord | None:
        ...

    def delete_schedule(self, schedule_id: int, *, user_id: int) -> bool:
        ...

    def mark_run(
        self,
        schedule_id: int,
        *,
        run_at: datetime,
        next_run_at: datetime,
        content_hash: str | None = None,
        snapshot_excerpt: str | None = None,
    ) -> ScheduleRecord | None:
        ...


class InMemoryScheduleRepository:
    """In-memory schedule repository for unit and API tests."""

    def __init__(self) -> None:
        self._schedules: dict[int, ScheduleRecord] = {}
        self._next_id = 1

    def create_schedule(self, user_id: int, payload: ScheduleCreateRequest) -> ScheduleRecord:
        now = datetime.now(timezone.utc)
        next_run = compute_next_run(payload.cron_expression, after=now)
        rec = ScheduleRecord(
            id=self._next_id,
            user_id=user_id,
            name=payload.name.strip(),
            job_type=payload.job_type,
            query_or_url=payload.query_or_url.strip(),
            cron_expression=payload.cron_expression.strip(),
            timezone=payload.timezone,
            delivery_channels=list(payload.delivery_channels),
            is_active=True,
            next_run_at=next_run,
            created_at=now,
        )
        self._schedules[rec.id] = rec
        self._next_id += 1
        return rec

    def get_schedule(self, schedule_id: int, *, user_id: int | None = None) -> ScheduleRecord | None:
        rec = self._schedules.get(schedule_id)
        if rec is None:
            return None
        if user_id is not None and rec.user_id != user_id:
            return None
        return rec

    def list_schedules(self, *, user_id: int) -> list[ScheduleRecord]:
        items = [s for s in self._schedules.values() if s.user_id == user_id]
        items.sort(key=lambda s: s.id, reverse=True)
        return items

    def list_due_schedules(self, *, now: datetime | None = None) -> list[ScheduleRecord]:
        cutoff = now or datetime.now(timezone.utc)
        return [
            s
            for s in self._schedules.values()
            if s.is_active and s.next_run_at is not None and s.next_run_at <= cutoff
        ]

    def toggle_schedule(self, schedule_id: int, *, user_id: int) -> ScheduleRecord | None:
        rec = self.get_schedule(schedule_id, user_id=user_id)
        if rec is None:
            return None
        updated = rec.model_copy(update={"is_active": not rec.is_active})
        self._schedules[schedule_id] = updated
        return updated

    def delete_schedule(self, schedule_id: int, *, user_id: int) -> bool:
        rec = self.get_schedule(schedule_id, user_id=user_id)
        if rec is None:
            return False
        del self._schedules[schedule_id]
        return True

    def mark_run(
        self,
        schedule_id: int,
        *,
        run_at: datetime,
        next_run_at: datetime,
        content_hash: str | None = None,
        snapshot_excerpt: str | None = None,
    ) -> ScheduleRecord | None:
        rec = self._schedules.get(schedule_id)
        if rec is None:
            return None
        updates: dict[str, object] = {"last_run_at": run_at, "next_run_at": next_run_at}
        if content_hash is not None:
            updates["last_content_hash"] = content_hash
        if snapshot_excerpt is not None:
            updates["last_snapshot_excerpt"] = snapshot_excerpt
        updated = rec.model_copy(update=updates)
        self._schedules[schedule_id] = updated
        return updated


class SQLAlchemyScheduleRepository:
    """PostgreSQL schedule repository enforcing user_id isolation."""

    def __init__(self, session: Session, *, auto_commit: bool = False) -> None:
        self._session = session
        self._auto_commit = auto_commit

    def _persist(self) -> None:
        if self._auto_commit:
            self._session.commit()
        else:
            self._session.flush()

    def create_schedule(self, user_id: int, payload: ScheduleCreateRequest) -> ScheduleRecord:
        now = datetime.now(timezone.utc)
        next_run = compute_next_run(payload.cron_expression, after=now)
        row = ScheduledJob(
            user_id=user_id,
            name=payload.name.strip(),
            job_type=payload.job_type,
            query_or_url=payload.query_or_url.strip(),
            cron_expression=payload.cron_expression.strip(),
            timezone=payload.timezone,
            delivery_channels=list(payload.delivery_channels),
            is_active=True,
            next_run_at=next_run,
        )
        self._session.add(row)
        self._persist()
        return self._to_dto(row)

    def get_schedule(self, schedule_id: int, *, user_id: int | None = None) -> ScheduleRecord | None:
        stmt = select(ScheduledJob).where(ScheduledJob.id == schedule_id)
        if user_id is not None:
            stmt = stmt.where(ScheduledJob.user_id == user_id)
        row = self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    def list_schedules(self, *, user_id: int) -> list[ScheduleRecord]:
        stmt = (
            select(ScheduledJob)
            .where(ScheduledJob.user_id == user_id)
            .order_by(desc(ScheduledJob.id))
        )
        return [self._to_dto(r) for r in self._session.scalars(stmt)]

    def list_due_schedules(self, *, now: datetime | None = None) -> list[ScheduleRecord]:
        cutoff = now or datetime.now(timezone.utc)
        stmt = select(ScheduledJob).where(
            ScheduledJob.is_active.is_(True),
            ScheduledJob.next_run_at.is_not(None),
            ScheduledJob.next_run_at <= cutoff,
        )
        return [self._to_dto(r) for r in self._session.scalars(stmt)]

    def toggle_schedule(self, schedule_id: int, *, user_id: int) -> ScheduleRecord | None:
        row = self._session.scalar(
            select(ScheduledJob).where(ScheduledJob.id == schedule_id, ScheduledJob.user_id == user_id)
        )
        if row is None:
            return None
        row.is_active = not row.is_active
        self._persist()
        return self._to_dto(row)

    def delete_schedule(self, schedule_id: int, *, user_id: int) -> bool:
        row = self._session.scalar(
            select(ScheduledJob).where(ScheduledJob.id == schedule_id, ScheduledJob.user_id == user_id)
        )
        if row is None:
            return False
        self._session.delete(row)
        self._persist()
        return True

    def mark_run(
        self,
        schedule_id: int,
        *,
        run_at: datetime,
        next_run_at: datetime,
        content_hash: str | None = None,
        snapshot_excerpt: str | None = None,
    ) -> ScheduleRecord | None:
        row = self._session.scalar(select(ScheduledJob).where(ScheduledJob.id == schedule_id))
        if row is None:
            return None
        row.last_run_at = run_at
        row.next_run_at = next_run_at
        if content_hash is not None:
            row.last_content_hash = content_hash
        if snapshot_excerpt is not None:
            row.last_snapshot_excerpt = snapshot_excerpt
        self._persist()
        return self._to_dto(row)

    @staticmethod
    def _to_dto(row: ScheduledJob) -> ScheduleRecord:
        return ScheduleRecord(
            id=row.id,
            user_id=row.user_id,
            name=row.name,
            job_type=row.job_type,
            query_or_url=row.query_or_url,
            cron_expression=row.cron_expression,
            timezone=row.timezone,
            delivery_channels=list(row.delivery_channels or ["telegram"]),
            last_content_hash=row.last_content_hash,
            last_snapshot_excerpt=row.last_snapshot_excerpt,
            is_active=row.is_active,
            last_run_at=row.last_run_at,
            next_run_at=row.next_run_at,
            created_at=row.created_at,
        )
