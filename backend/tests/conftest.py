"""Shared Pytest fixtures for Phase 1 tests."""

from __future__ import annotations

import pytest

from app.config.settings import Settings, TelegramMode
from app.repositories.user_repository import InMemoryUserRepository
from app.services.auth_service import TelegramAuthService


@pytest.fixture
def phase1_settings() -> Settings:
    return Settings(
        app_env="test",
        telegram_bot_token="123456:TEST_TOKEN",
        telegram_mode=TelegramMode.POLLING,
        telegram_allowed_user_ids=[1001, 1002],
        telegram_admin_user_ids=[1001],
        telegram_allow_self_registration=False,
    )


@pytest.fixture
def user_repo() -> InMemoryUserRepository:
    return InMemoryUserRepository()


@pytest.fixture
def auth_service(
    phase1_settings: Settings,
    user_repo: InMemoryUserRepository,
) -> TelegramAuthService:
    return TelegramAuthService(settings=phase1_settings, user_repo=user_repo)
