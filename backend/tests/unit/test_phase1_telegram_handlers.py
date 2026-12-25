"""Unit tests for Phase 1 Telegram command and natural-language handlers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.auth_service import TelegramAuthService
from app.telegram_bot.handlers import TelegramCommandHandlers


def _make_update(user_id: int, text: str, username: str = "tester") -> SimpleNamespace:
    reply_mock = AsyncMock()
    return SimpleNamespace(
        effective_user=SimpleNamespace(
            id=user_id,
            username=username,
            first_name="Test",
            last_name="User",
        ),
        effective_message=SimpleNamespace(
            text=text,
            reply_text=reply_mock,
        ),
    )


@pytest.mark.asyncio
async def test_start_and_help_for_authorized_user(auth_service: TelegramAuthService) -> None:
    handlers = TelegramCommandHandlers(auth_service=auth_service)
    ctx = SimpleNamespace(args=[])

    start_update = _make_update(1002, "/start")
    await handlers.start(start_update, ctx)
    start_reply = start_update.effective_message.reply_text.call_args.args[0]
    assert "Welcome to ScoutAI" in start_reply

    help_update = _make_update(1002, "/help")
    await handlers.help(help_update, ctx)
    help_reply = help_update.effective_message.reply_text.call_args.args[0]
    assert "/search" in help_reply
    assert "/settings" in help_reply


@pytest.mark.asyncio
async def test_unauthorized_user_gets_denied_reply(auth_service: TelegramAuthService) -> None:
    handlers = TelegramCommandHandlers(auth_service=auth_service)
    update = _make_update(7777, "/start", username="outsider")
    await handlers.start(update, SimpleNamespace(args=[]))
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "Access denied" in reply


@pytest.mark.asyncio
async def test_settings_update_timezone_and_export(auth_service: TelegramAuthService) -> None:
    handlers = TelegramCommandHandlers(auth_service=auth_service)

    tz_update = _make_update(1002, "/settings timezone Asia/Kolkata")
    await handlers.settings(tz_update, SimpleNamespace(args=["timezone", "Asia/Kolkata"]))
    tz_reply = tz_update.effective_message.reply_text.call_args.args[0]
    assert "Asia/Kolkata" in tz_reply

    bad_tz = _make_update(1002, "/settings timezone Invalid/Zone")
    await handlers.settings(bad_tz, SimpleNamespace(args=["timezone", "Invalid/Zone"]))
    assert "Invalid timezone" in bad_tz.effective_message.reply_text.call_args.args[0]


@pytest.mark.asyncio
async def test_upcoming_command_and_natural_language_ack(auth_service: TelegramAuthService) -> None:
    handlers = TelegramCommandHandlers(auth_service=auth_service)
    ctx = SimpleNamespace(args=[])

    search_update = _make_update(1002, "/search AI news")
    await handlers.upcoming_command(search_update, ctx)
    assert "Phase 2" in search_update.effective_message.reply_text.call_args.args[0]

    nl_update = _make_update(1002, "Find the latest 10 articles about AI")
    await handlers.natural_language(nl_update, ctx)
    assert "Phase 5" in nl_update.effective_message.reply_text.call_args.args[0]
