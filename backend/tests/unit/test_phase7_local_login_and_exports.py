"""Unit and API tests for simple email-password login (without Google) and Phase 7 exports."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from app.config.settings import Settings
from app.database.models import JobStatus, JobType
from app.main import create_app
from app.repositories.job_repository import InMemoryJobRepository
from app.repositories.user_repository import InMemoryUserRepository
from app.schemas.job import JobCreateRequest, ScrapedResultInput
from app.scrapers.url_validator import URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.export_service import ExportService
from app.services.job_service import JobService
from app.telegram_bot.handlers import TelegramCommandHandlers


class _FakeDispatcher:
    def enqueue_scraping_job(self, job_id: int) -> str:
        return f"task-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        return None


def _seed_completed_job(job_repo: InMemoryJobRepository, user_id: int) -> int:
    job = job_repo.create_job(
        JobCreateRequest(
            user_id=user_id,
            job_type=JobType.SEARCH,
            query_text="artificial intelligence",
        )
    )
    job_repo.save_results(
        job_id=job.id,
        user_id=user_id,
        items=[
            ScrapedResultInput(
                source_name="Hacker News",
                title="ScoutAI Release Notes",
                url="https://example.com/scoutai",
                canonical_url="https://example.com/scoutai",
                content_hash="hash-scoutai-1",
                raw_excerpt="Structured extraction summary.",
                structured_data={"points": 99},
            )
        ],
    )
    job_repo.update_job_status(
        job.id,
        JobStatus.COMPLETED,
        progress_pct=100,
        total_found=1,
        ai_summary="AI summary of collected intelligence.",
        ai_insights={"is_ai_generated": True, "key_takeaways": ["Modular pipeline verified."]},
        completed_at=datetime.now(timezone.utc),
    )
    return job.id


def test_simple_local_login_bootstrap_register_and_export_isolation(
    phase1_settings: Settings,
) -> None:
    user_repo = InMemoryUserRepository()
    job_repo = InMemoryJobRepository()
    app = create_app(
        phase1_settings,
        user_repo=user_repo,
        job_repo=job_repo,
        dispatcher=_FakeDispatcher(),
    )
    client = TestClient(app)

    status_resp = client.get("/api/v1/auth/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["has_local_admin"] is False
    assert status_resp.json()["google_oauth_enabled"] is False

    # Claim initial admin account without Google
    boot_resp = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "email": "admin@scoutai.local",
            "password": "AdminPassword!2026",
            "display_name": "Primary Admin",
        },
    )
    assert boot_resp.status_code == 201
    admin_token = boot_resp.json()["access_token"]
    assert boot_resp.json()["user"]["role"] == "admin"

    # Bootstrap locks itself after first claim
    second_boot = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={"email": "attacker@scoutai.local", "password": "Password123!"},
    )
    assert second_boot.status_code == 409

    # Register a second standard user and login
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={"email": "user2@scoutai.local", "password": "UserPassword!2026", "display_name": "User 2"},
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["user"]["role"] == "user"

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "user2@scoutai.local", "password": "UserPassword!2026"},
    )
    assert login_resp.status_code == 200
    user2_token = login_resp.json()["access_token"]

    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert me_resp.status_code == 200
    admin_id = me_resp.json()["id"]

    job_id = _seed_completed_job(job_repo, user_id=admin_id)

    # Admin downloads CSV, XLSX, JSON
    csv_dl = client.get(
        f"/api/v1/jobs/{job_id}/export?format=csv",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert csv_dl.status_code == 200
    assert "ScoutAI Release Notes" in csv_dl.text

    xlsx_dl = client.get(
        f"/api/v1/jobs/{job_id}/export?format=xlsx",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert xlsx_dl.status_code == 200
    wb = load_workbook(BytesIO(xlsx_dl.content))
    assert "Results" in wb.sheetnames
    assert "Summary" in wb.sheetnames
    assert wb["Results"]["B2"].value == "ScoutAI Release Notes"

    json_dl = client.get(
        f"/api/v1/jobs/{job_id}/export?format=json",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert json_dl.status_code == 200
    assert json_dl.json()["ai_analysis"]["executive_summary"] == "AI summary of collected intelligence."

    # Tenant isolation: User 2 cannot export Admin's job
    forbidden_dl = client.get(
        f"/api/v1/jobs/{job_id}/export?format=csv",
        headers={"Authorization": f"Bearer {user2_token}"},
    )
    assert forbidden_dl.status_code == 404


@pytest.mark.asyncio
async def test_telegram_export_command_sends_document(
    auth_service: TelegramAuthService,
    phase1_settings: Settings,
) -> None:
    job_repo = InMemoryJobRepository()
    validator = URLSecurityValidator(dns_resolver=lambda _h, _p: ["93.184.216.34"])
    job_service = JobService(job_repo=job_repo, url_validator=validator, dispatcher=_FakeDispatcher())

    ctx = auth_service.authorize_telegram_user(telegram_user_id=1002, command="/start")
    assert ctx.user is not None
    job_id = _seed_completed_job(job_repo, user_id=ctx.user.id)

    handlers = TelegramCommandHandlers(
        auth_service=auth_service,
        job_service=job_service,
        settings=phase1_settings,
        export_service=ExportService(),
    )

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=1002, username="tester", first_name="Test", last_name="User"),
        effective_message=SimpleNamespace(
            text=f"/export xlsx {job_id}",
            reply_text=AsyncMock(),
            reply_document=AsyncMock(),
        ),
    )
    await handlers.export(update, SimpleNamespace(args=["xlsx", str(job_id)]))
    assert update.effective_message.reply_document.called
    kwargs = update.effective_message.reply_document.call_args.kwargs
    assert kwargs["filename"] == f"scoutai_job_{job_id}.xlsx"
