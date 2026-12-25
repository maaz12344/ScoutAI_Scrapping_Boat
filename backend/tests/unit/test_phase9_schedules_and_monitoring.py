"""Unit & API integration tests for Phase 9 schedules, SSRF monitor validation, and beat polling."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.database.models import ScheduledJobType
from app.main import create_app
from app.repositories.job_repository import InMemoryJobRepository
from app.repositories.schedule_repository import InMemoryScheduleRepository
from app.repositories.source_repository import InMemorySourceRepository
from app.repositories.user_repository import InMemoryUserRepository
from app.schemas.scraping import AdapterType, RawScrapedItem, ScrapeQuery, SourceAdapterResult, SourceConfig
from app.services.processing import DataProcessingService
from app.workers.tasks import run_due_schedules_pipeline


class _FakeDispatcher:
    def enqueue_scraping_job(self, job_id: int) -> str:
        return f"task-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        return None


class _FakeAdapter:
    def __init__(self, body_text: str) -> None:
        self.body_text = body_text

    async def execute(self, source: SourceConfig, query: ScrapeQuery) -> SourceAdapterResult:
        return SourceAdapterResult(
            source_slug=source.slug,
            source_name=source.name,
            items=[
                RawScrapedItem(
                    source_slug=source.slug,
                    source_name=source.name,
                    title="Monitored Page",
                    url=query.target_url or "https://example.com/status",
                    raw_excerpt=self.body_text,
                )
            ],
        )


class _FakeRegistry:
    def __init__(self, body_text: str) -> None:
        self.body_text = body_text

    def resolve(self, _source: SourceConfig) -> _FakeAdapter:
        return _FakeAdapter(self.body_text)


def test_phase9_schedule_crud_isolation_ssrf_and_monitor_diffing(phase1_settings: Settings) -> None:
    user_repo = InMemoryUserRepository()
    job_repo = InMemoryJobRepository()
    source_repo = InMemorySourceRepository()
    schedule_repo = InMemoryScheduleRepository()

    app = create_app(
        phase1_settings,
        user_repo=user_repo,
        job_repo=job_repo,
        source_repo=source_repo,
        schedule_repo=schedule_repo,
        dispatcher=_FakeDispatcher(),
    )
    client = TestClient(app)

    admin_tok = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={"email": "admin9@scoutai.local", "password": "AdminPassword!2026"},
    ).json()["access_token"]
    user2_tok = client.post(
        "/api/v1/auth/register",
        json={"email": "user9@scoutai.local", "password": "UserPassword!2026"},
    ).json()["access_token"]

    # Reject invalid cron & private SSRF monitor URL
    bad_cron = client.post(
        "/api/v1/schedules",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "name": "Bad Cron",
            "job_type": "research",
            "query_or_url": "ai news",
            "cron_expression": "not-a-cron",
        },
    )
    assert bad_cron.status_code == 400

    bad_url = client.post(
        "/api/v1/schedules",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "name": "Internal Probe",
            "job_type": "monitor",
            "query_or_url": "http://127.0.0.1:8080/internal",
            "cron_expression": "@hourly",
        },
    )
    assert bad_url.status_code == 400

    # Create valid monitor schedule
    created = client.post(
        "/api/v1/schedules",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "name": "Example Status Monitor",
            "job_type": "monitor",
            "query_or_url": "https://example.com/status",
            "cron_expression": "@hourly",
        },
    )
    assert created.status_code == 201
    sched_id = created.json()["id"]

    # Tenant isolation: user2 cannot toggle, run, or delete admin's schedule
    assert (
        client.patch(
            f"/api/v1/schedules/{sched_id}/toggle",
            headers={"Authorization": f"Bearer {user2_tok}"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/schedules/{sched_id}",
            headers={"Authorization": f"Bearer {user2_tok}"},
        ).status_code
        == 404
    )

    # Trigger beat due run -> baseline captured, then updated text triggers meaningful change
    rec = schedule_repo.get_schedule(sched_id)
    assert rec is not None
    schedule_repo._schedules[sched_id] = rec.model_copy(  # noqa: SLF001
        update={"next_run_at": datetime.now(timezone.utc) - timedelta(minutes=2)}
    )

    first_run = asyncio.run(
        run_due_schedules_pipeline(
            schedule_repo=schedule_repo,
            job_repo=job_repo,
            source_repo=source_repo,
            user_repo=user_repo,
            scraper_registry=_FakeRegistry("Service operational version 1.0"),  # type: ignore[arg-type]
            processor=DataProcessingService(),
        )
    )
    assert first_run["executed"] == 1
    assert first_run["changes_detected"] == 0

    rec_after_baseline = schedule_repo.get_schedule(sched_id)
    assert rec_after_baseline is not None and rec_after_baseline.last_content_hash is not None
    schedule_repo._schedules[sched_id] = rec_after_baseline.model_copy(  # noqa: SLF001
        update={"next_run_at": datetime.now(timezone.utc) - timedelta(minutes=1)}
    )

    second_run = asyncio.run(
        run_due_schedules_pipeline(
            schedule_repo=schedule_repo,
            job_repo=job_repo,
            source_repo=source_repo,
            user_repo=user_repo,
            scraper_registry=_FakeRegistry("Major incident reported on database cluster alpha"),  # type: ignore[arg-type]
            processor=DataProcessingService(),
        )
    )
    assert second_run["executed"] == 1
    assert second_run["changes_detected"] == 1

    # Toggle & Delete by owner
    toggled = client.patch(
        f"/api/v1/schedules/{sched_id}/toggle",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["is_active"] is False

    deleted = client.delete(
        f"/api/v1/schedules/{sched_id}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert deleted.status_code == 204
