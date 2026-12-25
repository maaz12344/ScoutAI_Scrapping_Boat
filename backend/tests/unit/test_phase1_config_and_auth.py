"""Unit tests for Phase 1 configuration, secret redaction, and Telegram auth."""

from __future__ import annotations

import pytest

from app.config.logging import redact_sensitive_fields
from app.config.settings import LLMProvider, Settings
from app.repositories.user_repository import InMemoryUserRepository
from app.schemas.user import UserPreferences, UserRole
from app.services.auth_service import TelegramAuthService


def test_settings_parses_comma_separated_user_ids() -> None:
    settings = Settings(
        telegram_allowed_user_ids="111, 222,333",
        telegram_admin_user_ids="111",
    )
    assert settings.telegram_allowed_user_ids == [111, 222, 333]
    assert settings.effective_allowed_user_ids == {111, 222, 333}


def test_settings_defaults_to_gemini_and_bypassed_gmail() -> None:
    settings = Settings(gemini_api_key="AIza-test-key")
    assert settings.llm_provider == LLMProvider.GEMINI
    assert settings.gemini_model_intent == "gemini-3.5-flash-lite"
    assert settings.gemini_model_analysis == "gemini-3.5-flash-lite"
    assert settings.gemini_model_embedding == "gemini-embedding-2"
    assert settings.is_llm_configured is True
    assert settings.gmail_enabled is False
    assert settings.is_gmail_configured is False


def test_redact_sensitive_fields_masks_secrets() -> None:
    event = {
        "event": "test",
        "telegram_bot_token": "secret-123",
        "nested": {"api_key": "sk-test", "safe": "ok"},
    }
    redacted = redact_sensitive_fields(None, "info", event)
    assert redacted["telegram_bot_token"] == "[REDACTED]"
    assert redacted["nested"]["api_key"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "ok"


def test_allowlisted_user_and_admin_registration(
    auth_service: TelegramAuthService,
    user_repo: InMemoryUserRepository,
) -> None:
    admin_ctx = auth_service.authorize_telegram_user(
        telegram_user_id=1001,
        telegram_username="admin_user",
        command="/start",
    )
    assert admin_ctx.authorized is True
    assert admin_ctx.user is not None
    assert admin_ctx.user.role == UserRole.ADMIN

    user_ctx = auth_service.authorize_telegram_user(
        telegram_user_id=1002,
        telegram_username="normal_user",
        command="/start",
    )
    assert user_ctx.authorized is True
    assert user_ctx.user is not None
    assert user_ctx.user.role == UserRole.USER

    audits = user_repo.list_audits_for_user(1001)
    assert len(audits) == 1
    assert audits[0].authorized is True


def test_unauthorized_user_is_blocked(
    auth_service: TelegramAuthService,
    user_repo: InMemoryUserRepository,
) -> None:
    ctx = auth_service.authorize_telegram_user(
        telegram_user_id=9999,
        telegram_username="intruder",
        command="/start",
    )
    assert ctx.authorized is False
    assert ctx.user is None
    audits = user_repo.list_audits_for_user(9999)
    assert len(audits) == 1
    assert audits[0].authorized is False


def test_cross_user_preference_update_is_forbidden(
    auth_service: TelegramAuthService,
    user_repo: InMemoryUserRepository,
) -> None:
    user_a = auth_service.authorize_telegram_user(1002, "user_a").user
    # Register a second non-admin user via open self-registration repo check
    open_settings = Settings(
        telegram_allowed_user_ids=[1002, 1003],
        telegram_admin_user_ids=[],
    )
    open_auth = TelegramAuthService(settings=open_settings, user_repo=user_repo)
    user_b = open_auth.authorize_telegram_user(1003, "user_b").user

    assert user_a is not None and user_b is not None
    with pytest.raises(PermissionError):
        auth_service.update_user_preferences(
            requesting_user=user_a,
            target_user_id=user_b.id,
            preferences=UserPreferences(timezone="Asia/Kolkata"),
        )
