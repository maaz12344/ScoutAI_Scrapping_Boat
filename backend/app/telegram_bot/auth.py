"""Telegram update authorization guard."""

from __future__ import annotations

from telegram import Update

from app.schemas.telegram import TelegramAuthContext
from app.services.auth_service import TelegramAuthService


def extract_command_label(update: Update) -> str:
    """Extract normalized command name or message marker for audit logging."""
    message = update.effective_message
    if message and message.text:
        first_token = message.text.strip().split()[0]
        if first_token.startswith("/"):
            return first_token.split("@")[0].lower()
        return "natural_language"
    return "unknown"


async def enforce_telegram_auth(
    update: Update,
    auth_service: TelegramAuthService,
) -> TelegramAuthContext:
    """Authorize the Telegram sender and reply politely if denied."""
    effective_user = update.effective_user
    if effective_user is None:
        return TelegramAuthContext(authorized=False, reason="Missing Telegram user context.")

    display_name = " ".join(
        part for part in (effective_user.first_name, effective_user.last_name) if part
    ).strip() or effective_user.username

    ctx = auth_service.authorize_telegram_user(
        telegram_user_id=effective_user.id,
        telegram_username=effective_user.username,
        display_name=display_name,
        command=extract_command_label(update),
    )

    if not ctx.authorized and update.effective_message is not None:
        await update.effective_message.reply_text(ctx.reason)

    return ctx
