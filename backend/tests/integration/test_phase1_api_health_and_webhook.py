"""Integration tests for FastAPI health and Telegram webhook endpoints."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.routes import telegram as telegram_route
from app.config.settings import Settings, TelegramMode
from app.main import create_app


def test_health_and_readiness_endpoints() -> None:
    settings = Settings(
        app_env="test",
        telegram_bot_token="",
        telegram_mode=TelegramMode.POLLING,
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["status"] == "ok"
        assert health_resp.json()["phase"] >= 1

        ready_resp = client.get("/ready")
        assert ready_resp.status_code == 200
        assert ready_resp.json()["telegram_configured"] is False


def test_webhook_rejects_invalid_secret_and_accepts_valid_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        app_env="test",
        telegram_bot_token="",
        telegram_mode=TelegramMode.WEBHOOK,
        telegram_webhook_secret="super-secret-token",
    )
    app = create_app(settings=settings)
    process_mock = AsyncMock()
    monkeypatch.setattr(telegram_route.Update, "de_json", lambda data, _bot: data)

    with TestClient(app) as client:
        # Inject mock telegram_app onto state to avoid outbound Telegram API calls
        app.state.telegram_app = SimpleNamespace(
            bot=None,
            process_update=process_mock,
        )

        bad_resp = client.post(
            "/api/v1/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )
        assert bad_resp.status_code == 401

        good_resp = client.post(
            "/api/v1/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "super-secret-token"},
        )
        assert good_resp.status_code == 200
        assert good_resp.json() == {"ok": True}
        process_mock.assert_awaited_once_with({"update_id": 1})
