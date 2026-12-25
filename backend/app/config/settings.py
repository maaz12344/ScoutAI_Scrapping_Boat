"""Typed application settings loaded from environment variables."""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
import secrets
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class TelegramMode(str, Enum):
    """Supported Telegram update delivery modes."""

    POLLING = "polling"
    WEBHOOK = "webhook"


class LLMProvider(str, Enum):
    """Supported LLM providers behind the provider abstraction."""

    GEMINI = "gemini"
    MOCK = "mock"


class Settings(BaseSettings):
    """Centralized runtime settings validated via Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ScoutAI"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)

    # Telegram configuration (defaults to polling; webhook fields optional)
    telegram_bot_token: str = ""
    telegram_mode: TelegramMode = TelegramMode.POLLING
    telegram_webhook_url: str = ""
    telegram_webhook_secret: str = ""
    telegram_allowed_user_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    telegram_admin_user_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    telegram_allow_self_registration: bool = False

    # Web scraping & SSRF controls (Phase 2)
    scraper_http_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    scraper_playwright_timeout_seconds: float = Field(default=25.0, ge=5.0, le=90.0)
    scraper_max_response_bytes: int = Field(default=5 * 1024 * 1024, ge=65536)
    scraper_max_redirects: int = Field(default=3, ge=0, le=10)
    scraper_default_rate_limit_per_min: int = Field(default=20, ge=1, le=300)
    scraper_max_playwright_concurrency: int = Field(default=2, ge=1, le=10)
    scraper_user_agent: str = "ScoutAI-ResearchBot/0.2 (+https://github.com/maaz12344/ScoutAI_Scrapping_Boat)"

    # Database configuration (Phase 3)
    database_url: str = "postgresql+asyncpg://scoutai:scoutai@postgres:5432/scoutai"
    database_echo: bool = False

    # Redis & Celery configuration (Phase 4 & Render Free Tier inline mode)
    worker_mode: Literal["celery", "inline"] = "celery"
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"
    celery_task_soft_time_limit: int = Field(default=120, ge=30, le=600)
    celery_task_time_limit: int = Field(default=150, ge=45, le=900)
    render_external_url: str = ""

    # LLM / Gemini configuration (Phase 5 & Phase 10)
    llm_provider: LLMProvider = LLMProvider.GEMINI
    gemini_api_key: str = ""
    gemini_model_intent: str = "gemini-3.5-flash-lite"
    gemini_model_analysis: str = "gemini-3.5-flash-lite"
    gemini_model_embedding: str = "gemini-embedding-2"

    # Gmail OAuth integration (bypassed while GMAIL_ENABLED=false)
    gmail_enabled: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/gmail/callback"
    token_encryption_key: str = ""

    # Simple Local Login / Session JWT (without Google OAuth)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=60, ge=5, le=10080)

    @model_validator(mode="after")
    def _ensure_ephemeral_jwt_secret(self) -> Settings:
        key = self.jwt_secret_key.strip()
        if not key or key.startswith("replace-with"):
            self.jwt_secret_key = secrets.token_urlsafe(32)
        if (
            self.telegram_mode == TelegramMode.WEBHOOK
            and not self.telegram_webhook_url.strip()
            and self.render_external_url.strip()
        ):
            self.telegram_webhook_url = (
                f"{self.render_external_url.strip().rstrip('/')}/api/v1/telegram/webhook"
            )
        return self

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        raw = value.strip()
        if raw.startswith("postgres://"):
            return "postgresql+asyncpg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+asyncpg://" + raw[len("postgresql://") :]
        return raw

    @field_validator("telegram_allowed_user_ids", "telegram_admin_user_ids", mode="before")
    @classmethod
    def _parse_int_list(cls, value: object) -> list[int]:
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return [int(item) for item in value]
        if isinstance(value, str):
            parts = [part.strip() for part in value.split(",") if part.strip()]
            return [int(part) for part in parts]
        raise ValueError("Expected comma-separated integer IDs or list of integers")

    @property
    def sync_database_url(self) -> str:
        """Convert asyncpg or standard Postgres URL to psycopg sync URL for Alembic and Celery."""
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def is_telegram_configured(self) -> bool:
        """Return True when a non-placeholder Telegram bot token is present."""
        token = self.telegram_bot_token.strip()
        return bool(token and not token.startswith("replace-with"))

    @property
    def is_llm_configured(self) -> bool:
        """Return True when the active LLM provider has credentials configured."""
        if self.llm_provider == LLMProvider.MOCK:
            return True
        if self.llm_provider == LLMProvider.GEMINI:
            return bool(self.gemini_api_key.strip())
        return False

    @property
    def is_gmail_configured(self) -> bool:
        """Return True only when Gmail feature flag is enabled and OAuth creds exist."""
        return bool(
            self.gmail_enabled
            and self.google_client_id.strip()
            and self.google_client_secret.strip()
        )

    @property
    def effective_allowed_user_ids(self) -> set[int]:
        """Union of explicitly allowed user IDs and admin user IDs."""
        return set(self.telegram_allowed_user_ids) | set(self.telegram_admin_user_ids)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
