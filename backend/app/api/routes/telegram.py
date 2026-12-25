"""Telegram webhook endpoint."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from telegram import Update

from app.api.dependencies import get_app_settings
from app.config.logging import get_logger
from app.config.settings import Settings, TelegramMode

router = APIRouter(prefix="/telegram", tags=["telegram"])
logger = get_logger(__name__)


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Receive Telegram webhook updates and dispatch to python-telegram-bot."""
    if settings.telegram_mode != TelegramMode.WEBHOOK:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Webhook endpoint is disabled while TELEGRAM_MODE is not 'webhook'.",
        )

    expected_secret = settings.telegram_webhook_secret.strip()
    if not expected_secret or expected_secret.startswith("replace-with"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="TELEGRAM_WEBHOOK_SECRET is not configured.",
        )

    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        x_telegram_bot_api_secret_token, expected_secret
    ):
        logger.warning("telegram_webhook_secret_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram webhook secret token.",
        )

    telegram_app = getattr(request.app.state, "telegram_app", None)
    if telegram_app is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram application is not initialized.",
        )

    payload: dict[str, Any] = await request.json()
    update = Update.de_json(payload, telegram_app.bot)
    if update is not None:
        await telegram_app.process_update(update)

    return {"ok": True}
