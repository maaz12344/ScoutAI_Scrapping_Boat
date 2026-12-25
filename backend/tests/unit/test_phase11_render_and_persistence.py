"""Phase 11 unit tests for Render URL normalization, webhook derivation, and inline worker mode."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config.settings import Settings, TelegramMode
from app.main import create_app


def test_render_postgres_url_normalization() -> None:
    s1 = Settings(database_url="postgres://user:pass@dpg-123-a:5432/scoutai")
    assert s1.database_url == "postgresql+asyncpg://user:pass@dpg-123-a:5432/scoutai"
    assert s1.sync_database_url == "postgresql+psycopg://user:pass@dpg-123-a:5432/scoutai"

    s2 = Settings(database_url="postgresql://user:pass@dpg-123-a:5432/scoutai")
    assert s2.database_url == "postgresql+asyncpg://user:pass@dpg-123-a:5432/scoutai"
    assert s2.sync_database_url == "postgresql+psycopg://user:pass@dpg-123-a:5432/scoutai"


def test_render_external_url_derives_telegram_webhook_url() -> None:
    s = Settings(
        telegram_mode=TelegramMode.WEBHOOK,
        render_external_url="https://scoutai-backend.onrender.com/",
    )
    assert s.telegram_webhook_url == "https://scoutai-backend.onrender.com/api/v1/telegram/webhook"


def test_create_app_reports_phase_11_and_supports_inline_worker_mode() -> None:
    settings = Settings(app_env="production", telegram_bot_token="", worker_mode="inline")
    app = create_app(settings=settings, use_in_memory=True)
    assert app.state.db_session_factory is None
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["phase"] == 11
