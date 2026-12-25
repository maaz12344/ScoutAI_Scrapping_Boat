"""Local/Docker entry point for Telegram long-polling mode."""

from __future__ import annotations

from app.agents.graph import ScoutAIAgentOrchestrator
from app.agents.nodes import IntentAgent, PlanningAgent, SourceDiscoveryAgent
from app.config.logging import configure_logging, get_logger
from app.config.settings import get_settings
from app.database.session import create_sync_db_engine, create_sync_session_factory
from app.integrations.llm.base import build_llm_provider
from app.repositories.embedding_repository import (
    InMemoryEmbeddingRepository,
    SQLAlchemyEmbeddingRepository,
)
from app.repositories.job_repository import InMemoryJobRepository, SQLAlchemyJobRepository
from app.repositories.schedule_repository import (
    InMemoryScheduleRepository,
    SQLAlchemyScheduleRepository,
)
from app.repositories.source_repository import InMemorySourceRepository, SQLAlchemySourceRepository
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.repositories.user_repository import InMemoryUserRepository
from app.scrapers.url_validator import URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.job_service import CeleryTaskDispatcher, JobService
from app.services.rag_service import RagService
from app.telegram_bot.bot import build_telegram_application


def main() -> None:
    """Run the Telegram bot in long-polling mode."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    if not settings.is_telegram_configured:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is missing or set to placeholder. Update .env before starting polling."
        )

    try:
        engine = create_sync_db_engine(settings)
        session_factory = create_sync_session_factory(engine)
        session = session_factory()
        session.connection()
        user_repo = SQLAlchemyUserRepository(session, auto_commit=True)
        job_repo = SQLAlchemyJobRepository(session, auto_commit=True)
        source_repo = SQLAlchemySourceRepository(session)
        schedule_repo = SQLAlchemyScheduleRepository(session, auto_commit=True)
        embedding_repo = SQLAlchemyEmbeddingRepository(session, auto_commit=True)
        logger.info("telegram_bot_using_postgresql")
    except Exception as exc:
        logger.warning("telegram_bot_fallback_in_memory", reason=str(exc))
        user_repo = InMemoryUserRepository()
        job_repo = InMemoryJobRepository()
        source_repo = InMemorySourceRepository()
        schedule_repo = InMemoryScheduleRepository()
        embedding_repo = InMemoryEmbeddingRepository()

    url_validator = URLSecurityValidator()
    auth_service = TelegramAuthService(settings=settings, user_repo=user_repo)
    job_service = JobService(
        job_repo=job_repo,
        url_validator=url_validator,
        dispatcher=CeleryTaskDispatcher(settings=settings),
    )
    llm_provider = build_llm_provider(settings)
    rag_service = RagService(
        embedding_repo=embedding_repo,
        job_repo=job_repo,
        llm_provider=llm_provider,
        embedding_model=settings.gemini_model_embedding,
        qa_model=settings.gemini_model_analysis,
    )
    orchestrator = ScoutAIAgentOrchestrator(
        intent_agent=IntentAgent(llm_provider=llm_provider, model_name=settings.gemini_model_intent),
        planning_agent=PlanningAgent(url_validator=url_validator),
        source_discovery_agent=SourceDiscoveryAgent(source_repo=source_repo),
    )
    application = build_telegram_application(
        settings=settings,
        auth_service=auth_service,
        job_service=job_service,
        orchestrator=orchestrator,
        schedule_repo=schedule_repo,
        rag_service=rag_service,
    )

    logger.info("telegram_polling_starting", env=settings.app_env, llm_configured=settings.is_llm_configured)
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
