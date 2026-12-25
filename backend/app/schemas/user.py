"""User and local-login domain schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class UserRole(str, Enum):
    """Supported application roles."""

    ADMIN = "admin"
    USER = "user"


class UserPreferences(BaseModel):
    """User-configurable delivery and research defaults."""

    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    preferred_export_format: Literal["csv", "xlsx", "json"] = "csv"
    default_max_results: int = Field(default=10, ge=1, le=50)
    notify_on_complete: bool = True


class UserCreate(BaseModel):
    """Input DTO for registering a Telegram or email/password user."""

    telegram_user_id: int | None = Field(default=None, gt=0)
    telegram_username: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    password_hash: str | None = Field(default=None, max_length=255)
    display_name: str = Field(default="ScoutAI User", min_length=1, max_length=120)
    role: UserRole = UserRole.USER
    is_active: bool = True


class UserProfile(BaseModel):
    """Authorized user representation returned by repositories and services."""

    id: int
    telegram_user_id: int | None = None
    telegram_username: str | None = None
    email: str | None = None
    display_name: str
    role: UserRole
    is_active: bool
    has_password: bool = False
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RegisterRequest(BaseModel):
    """Simple email + password registration payload (without Google OAuth)."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="ScoutAI User", min_length=1, max_length=120)


class LoginRequest(BaseModel):
    """Email + password login payload."""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Bearer access token response for simple local login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: UserProfile


class AuthStatusResponse(BaseModel):
    """Non-sensitive status describing available authentication modes."""

    has_local_admin: bool
    google_oauth_enabled: bool = False
    local_login_enabled: bool = True
    telegram_mode: str
