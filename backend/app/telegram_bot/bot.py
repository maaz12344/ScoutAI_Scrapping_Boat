"""Telegram Application builder supporting polling and webhook modes."""

from __future__ import annotations

from telegram.ext import Application, CommandHandler, MessageHandler, filters

from app.agents.graph import ScoutAIAgentOrchestrator
from app.config.settings import Settings
from app.repositories.schedule_repository import ScheduleRepositoryProtocol
from app.services.auth_service import TelegramAuthService
from app.services.job_service import JobService
from app.services.rag_service import RagService
from app.telegram_bot.handlers import TelegramCommandHandlers

_UPCOMING_COMMANDS = ("email",)


def build_telegram_application(
    settings: Settings,
    auth_service: TelegramAuthService,
    job_service: JobService | None = None,
    orchestrator: ScoutAIAgentOrchestrator | None = None,
    schedule_repo: ScheduleRepositoryProtocol | None = None,
    rag_service: RagService | None = None,
) -> Application:
    """Create and configure a python-telegram-bot Application with Phase 1-10 handlers."""
    if not settings.is_telegram_configured:
        raise ValueError("TELEGRAM_BOT_TOKEN must be configured before building Telegram Application.")

    application = Application.builder().token(settings.telegram_bot_token).build()
    handlers = TelegramCommandHandlers(
        auth_service=auth_service,
        job_service=job_service,
        settings=settings,
        orchestrator=orchestrator,
        schedule_repo=schedule_repo,
        rag_service=rag_service,
    )

    application.add_handler(CommandHandler("start", handlers.start))
    application.add_handler(CommandHandler("help", handlers.help))
    application.add_handler(CommandHandler("settings", handlers.settings))
    application.add_handler(CommandHandler("search", handlers.search))
    application.add_handler(CommandHandler("news", handlers.news))
    application.add_handler(CommandHandler("scrape", handlers.scrape))
    application.add_handler(CommandHandler("status", handlers.status))
    application.add_handler(CommandHandler("cancel", handlers.cancel))
    application.add_handler(CommandHandler("results", handlers.results))
    application.add_handler(CommandHandler("history", handlers.history))
    application.add_handler(CommandHandler("export", handlers.export))
    application.add_handler(CommandHandler("schedule", handlers.schedule))
    application.add_handler(CommandHandler("semantic", handlers.semantic))
    application.add_handler(CommandHandler("ask", handlers.ask))

    for command_name in _UPCOMING_COMMANDS:
        application.add_handler(CommandHandler(command_name, handlers.upcoming_command))

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.natural_language)
    )
    return application
