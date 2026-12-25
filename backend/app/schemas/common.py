"""Common API response schemas."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness check payload."""

    status: str
    service: str
    version: str
    phase: int


class ReadinessResponse(BaseModel):
    """Readiness check payload."""

    status: str
    telegram_mode: str
    telegram_configured: bool
    environment: str
