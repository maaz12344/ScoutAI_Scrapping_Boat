"""Unit and RBAC tests for Phase 8 Admin Dashboard REST endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.database.models import JobStatus, JobType
from app.main import create_app
from app.repositories.job_repository import InMemoryJobRepository
from app.repositories.user_repository import InMemoryUserRepository
from app.schemas.job import JobCreateRequest, ScrapedResultInput


class _FakeDispatcher:
    def enqueue_scraping_job(self, job_id: int) -> str:
        return f"task-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        return None


def test_phase8_admin_rbac_sources_overview_and_settings(phase1_settings: Settings) -> None:
    user_repo = InMemoryUserRepository()
    job_repo = InMemoryJobRepository()
    app = create_app(
        phase1_settings,
        user_repo=user_repo,
        job_repo=job_repo,
        dispatcher=_FakeDispatcher(),
    )
    client = TestClient(app)

    admin_token = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={"email": "admin@scoutai.local", "password": "AdminPassword!2026"},
    ).json()["access_token"]
    user_token = client.post(
        "/api/v1/auth/register",
        json={"email": "user@scoutai.local", "password": "UserPassword!2026"},
    ).json()["access_token"]

    admin_id = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {admin_token}"}
    ).json()["id"]

    job = job_repo.create_job(
        JobCreateRequest(user_id=admin_id, job_type=JobType.SEARCH, query_text="ai")
    )
    job_repo.save_results(
        job_id=job.id,
        user_id=admin_id,
        items=[
            ScrapedResultInput(
                source_name="Hacker News",
                title="AI Agent Reliability",
                url="https://example.com/ai-reliability",
                canonical_url="https://example.com/ai-reliability",
                content_hash="hash-p8-1",
                raw_excerpt="Structured extraction.",
            )
        ],
    )
    job_repo.update_job_status(
        job.id,
        JobStatus.COMPLETED,
        progress_pct=100,
        total_found=1,
        token_usage={"total_tokens": 250},
        completed_at=datetime.now(timezone.utc),
    )

    overview = client.get(
        "/api/v1/dashboard/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert overview.status_code == 200
    assert overview.json()["total_jobs"] == 1
    assert overview.json()["total_results"] == 1
    assert overview.json()["total_tokens"] == 250

    results_resp = client.get(
        "/api/v1/results?q=Reliability",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert results_resp.status_code == 200
    assert len(results_resp.json()) == 1

    # Standard user cannot access admin endpoints or mutate sources
    assert (
        client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {user_token}"}).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/sources/hackernews/toggle",
            headers={"Authorization": f"Bearer {user_token}"},
        ).status_code
        == 403
    )

    # Admin SSRF protection on source creation
    bad_source = client.post(
        "/api/v1/sources",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "name": "Local Metadata",
            "slug": "local_meta",
            "category": "news",
            "base_url": "http://127.0.0.1:8000/secret",
        },
    )
    assert bad_source.status_code == 400

    # Admin can toggle source and list users/audits
    toggled = client.patch(
        "/api/v1/sources/hackernews/toggle",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["is_active"] is False

    users_resp = client.get(
        "/api/v1/admin/users", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert users_resp.status_code == 200
    assert len(users_resp.json()) == 2

    # Admin cannot self-deactivate
    self_deact = client.patch(
        f"/api/v1/admin/users/{admin_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert self_deact.status_code == 400

    # User preferences update works
    prefs_resp = client.put(
        "/api/v1/settings/preferences",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "timezone": "Asia/Kolkata",
            "preferred_export_format": "xlsx",
            "default_max_results": 20,
            "notify_on_complete": True,
        },
    )
    assert prefs_resp.status_code == 200
    assert prefs_resp.json()["preferences"]["preferred_export_format"] == "xlsx"
