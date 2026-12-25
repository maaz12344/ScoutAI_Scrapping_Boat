"""Telegram request context and audit schemas."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.schemas.user import UserProfile


class TelegramAuthContext(BaseModel):
    """Result of authorizing an incoming Telegram user."""

    authorized: bool
    reason: str
    user: UserProfile | None = None


class TelegramCommandAudit(BaseModel):
    """In-memory audit event recorded during Phase 1 command handling."""

    telegram_user_id: int
    command: str
    authorized: bool
    details: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
