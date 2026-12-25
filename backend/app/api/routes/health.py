"""Liveness and readiness probe endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app import __version__
from app.api.dependencies import get_app_settings
from app.config.settings import Settings
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    """Basic liveness check."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        phase=11,
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(settings: Settings = Depends(get_app_settings)) -> ReadinessResponse:
    """Readiness check reporting Telegram configuration state."""
    return ReadinessResponse(
        status="ready",
        telegram_mode=settings.telegram_mode.value,
        telegram_configured=settings.is_telegram_configured,
        environment=settings.app_env,
    )
