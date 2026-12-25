"""FastAPI application factory and lifespan lifecycle."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import cast

from fastapi import FastAPI
from sqlalchemy import inspect

from app import __version__
from app.agents.graph import ScoutAIAgentOrchestrator
from app.agents.nodes import IntentAgent, PlanningAgent, SourceDiscoveryAgent
from app.api.router import api_router
from app.config.logging import configure_logging, get_logger
from app.config.settings import Settings, TelegramMode, get_settings
from app.database.session import create_sync_db_engine, create_sync_session_factory
from app.integrations.llm.base import LLMProviderProtocol, build_llm_provider
from app.repositories.embedding_repository import (
    EmbeddingRepositoryProtocol,
    InMemoryEmbeddingRepository,
    SQLAlchemyEmbeddingRepository,
)
from app.repositories.job_repository import (
    InMemoryJobRepository,
    JobRepositoryProtocol,
    SQLAlchemyJobRepository,
)
from app.repositories.schedule_repository import (
    InMemoryScheduleRepository,
    ScheduleRepositoryProtocol,
    SQLAlchemyScheduleRepository,
)
from app.repositories.scoped_proxy import ScopedRepoProxy
from app.repositories.source_repository import (
    InMemorySourceRepository,
    SQLAlchemySourceRepository,
    SourceRepositoryProtocol,
)
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.repositories.user_repository import InMemoryUserRepository, UserRepositoryProtocol
from app.scrapers.url_validator import URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.job_service import (
    CeleryTaskDispatcher,
    InlineBackgroundTaskDispatcher,
    JobService,
    TaskDispatcherProtocol,
)
from app.services.local_auth_service import LocalAuthService
from app.services.rag_service import RagService
from app.telegram_bot.bot import build_telegram_application
from app.workers.tasks import run_inline_due_schedules

logger = get_logger(__name__)


async def _inline_scheduler_loop(settings: Settings, session_factory: object) -> None:
    """Periodic schedule evaluator when WORKER_MODE=inline (Render Free Tier)."""
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(
                run_inline_due_schedules,
                settings=settings,
                session_factory=session_factory,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("inline_scheduler_tick_failed", error=str(exc) or repr(exc))


def create_app(
    settings: Settings | None = None,
    *,
    user_repo: UserRepositoryProtocol | None = None,
    job_repo: JobRepositoryProtocol | None = None,
    source_repo: SourceRepositoryProtocol | None = None,
    schedule_repo: ScheduleRepositoryProtocol | None = None,
    embedding_repo: EmbeddingRepositoryProtocol | None = None,
    dispatcher: TaskDispatcherProtocol | None = None,
    llm_provider: LLMProviderProtocol | None = None,
    use_in_memory: bool = False,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    custom_repos_provided = any(
        repo is not None
        for repo in (user_repo, job_repo, source_repo, schedule_repo, embedding_repo)
    )
    db_engine = None
    db_session_factory = None
    if (
        not use_in_memory
        and not custom_repos_provided
        and resolved_settings.app_env.lower() != "test"
    ):
        try:
            candidate_engine = create_sync_db_engine(resolved_settings)
            with candidate_engine.connect() as conn:
                if inspect(conn).has_table("users"):
                    db_engine = candidate_engine
                    db_session_factory = create_sync_session_factory(candidate_engine)
                    logger.info("fastapi_using_postgresql")
                else:
                    candidate_engine.dispose()
                    logger.warning(
                        "fastapi_fallback_in_memory",
                        reason="users table missing; run alembic upgrade head",
                    )
        except Exception as exc:
            logger.warning("fastapi_fallback_in_memory", reason=str(exc) or repr(exc))

    resolved_user_repo = user_repo or InMemoryUserRepository()
    resolved_job_repo = job_repo or InMemoryJobRepository()
    resolved_source_repo = source_repo or InMemorySourceRepository()
    resolved_schedule_repo = schedule_repo or InMemoryScheduleRepository()
    resolved_embedding_repo = embedding_repo or InMemoryEmbeddingRepository()
    resolved_llm = llm_provider or build_llm_provider(resolved_settings)
    url_validator = URLSecurityValidator()

    if dispatcher is not None:
        resolved_dispatcher = dispatcher
    elif resolved_settings.worker_mode == "inline":
        resolved_dispatcher = InlineBackgroundTaskDispatcher(
            resolved_settings,
            session_factory=db_session_factory,
            fallback_repos={
                "user_repo": resolved_user_repo,
                "job_repo": resolved_job_repo,
                "source_repo": resolved_source_repo,
                "embedding_repo": resolved_embedding_repo,
            },
        )
    else:
        resolved_dispatcher = CeleryTaskDispatcher(resolved_settings)

    auth_service = TelegramAuthService(settings=resolved_settings, user_repo=resolved_user_repo)
    local_auth_service = LocalAuthService(settings=resolved_settings, user_repo=resolved_user_repo)
    job_service = JobService(
        job_repo=resolved_job_repo,
        url_validator=url_validator,
        dispatcher=resolved_dispatcher,
    )
    rag_service = RagService(
        embedding_repo=resolved_embedding_repo,
        job_repo=resolved_job_repo,
        llm_provider=resolved_llm,
        embedding_model=resolved_settings.gemini_model_embedding,
        qa_model=resolved_settings.gemini_model_analysis,
    )
    orchestrator = ScoutAIAgentOrchestrator(
        intent_agent=IntentAgent(
            llm_provider=resolved_llm,
            model_name=resolved_settings.gemini_model_intent,
        ),
        planning_agent=PlanningAgent(url_validator=url_validator),
        source_discovery_agent=SourceDiscoveryAgent(source_repo=resolved_source_repo),
    )

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
        telegram_app = None
        scheduler_task: asyncio.Task[None] | None = None

        if (
            resolved_settings.is_telegram_configured
            and resolved_settings.telegram_mode == TelegramMode.WEBHOOK
        ):
            if db_session_factory is not None:
                tg_user_repo = cast(
                    UserRepositoryProtocol,
                    ScopedRepoProxy(db_session_factory, SQLAlchemyUserRepository, auto_commit=True),
                )
                tg_job_repo = cast(
                    JobRepositoryProtocol,
                    ScopedRepoProxy(db_session_factory, SQLAlchemyJobRepository, auto_commit=True),
                )
                tg_source_repo = cast(
                    SourceRepositoryProtocol,
                    ScopedRepoProxy(db_session_factory, SQLAlchemySourceRepository),
                )
                tg_schedule_repo = cast(
                    ScheduleRepositoryProtocol,
                    ScopedRepoProxy(db_session_factory, SQLAlchemyScheduleRepository, auto_commit=True),
                )
                tg_embedding_repo = cast(
                    EmbeddingRepositoryProtocol,
                    ScopedRepoProxy(db_session_factory, SQLAlchemyEmbeddingRepository, auto_commit=True),
                )
            else:
                tg_user_repo = resolved_user_repo
                tg_job_repo = resolved_job_repo
                tg_source_repo = resolved_source_repo
                tg_schedule_repo = resolved_schedule_repo
                tg_embedding_repo = resolved_embedding_repo

            tg_auth_service = TelegramAuthService(settings=resolved_settings, user_repo=tg_user_repo)
            tg_job_service = JobService(
                job_repo=tg_job_repo,
                url_validator=url_validator,
                dispatcher=resolved_dispatcher,
            )
            tg_rag_service = RagService(
                embedding_repo=tg_embedding_repo,
                job_repo=tg_job_repo,
                llm_provider=resolved_llm,
                embedding_model=resolved_settings.gemini_model_embedding,
                qa_model=resolved_settings.gemini_model_analysis,
            )
            tg_orchestrator = ScoutAIAgentOrchestrator(
                intent_agent=IntentAgent(
                    llm_provider=resolved_llm,
                    model_name=resolved_settings.gemini_model_intent,
                ),
                planning_agent=PlanningAgent(url_validator=url_validator),
                source_discovery_agent=SourceDiscoveryAgent(source_repo=tg_source_repo),
            )
            telegram_app = build_telegram_application(
                settings=resolved_settings,
                auth_service=tg_auth_service,
                job_service=tg_job_service,
                orchestrator=tg_orchestrator,
                schedule_repo=tg_schedule_repo,
                rag_service=tg_rag_service,
            )
            await telegram_app.initialize()
            if resolved_settings.telegram_webhook_url:
                await telegram_app.bot.set_webhook(
                    url=resolved_settings.telegram_webhook_url,
                    secret_token=resolved_settings.telegram_webhook_secret or None,
                )
            logger.info(
                "telegram_app_initialized",
                mode=resolved_settings.telegram_mode.value,
                webhook_url=resolved_settings.telegram_webhook_url,
            )
        else:
            logger.info(
                "telegram_webhook_app_skipped",
                mode=resolved_settings.telegram_mode.value,
            )

        if resolved_settings.worker_mode == "inline" and db_session_factory is not None:
            scheduler_task = asyncio.create_task(
                _inline_scheduler_loop(resolved_settings, db_session_factory)
            )
            logger.info("inline_scheduler_started")

        fastapi_app.state.telegram_app = telegram_app
        try:
            yield
        finally:
            if scheduler_task is not None:
                scheduler_task.cancel()
                with suppress(asyncio.CancelledError):
                    await scheduler_task
            if telegram_app is not None:
                await telegram_app.shutdown()
            if db_engine is not None:
                db_engine.dispose()

    fastapi_app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        debug=resolved_settings.app_debug,
        lifespan=lifespan,
    )
    fastapi_app.state.settings = resolved_settings
    fastapi_app.state.db_engine = db_engine
    fastapi_app.state.db_session_factory = db_session_factory
    fastapi_app.state.url_validator = url_validator
    fastapi_app.state.dispatcher = resolved_dispatcher
    fastapi_app.state.llm_provider = resolved_llm
    fastapi_app.state.user_repo = resolved_user_repo
    fastapi_app.state.job_repo = resolved_job_repo
    fastapi_app.state.source_repo = resolved_source_repo
    fastapi_app.state.schedule_repo = resolved_schedule_repo
    fastapi_app.state.embedding_repo = resolved_embedding_repo
    fastapi_app.state.auth_service = auth_service
    fastapi_app.state.local_auth_service = local_auth_service
    fastapi_app.state.job_service = job_service
    fastapi_app.state.rag_service = rag_service
    fastapi_app.state.orchestrator = orchestrator
    fastapi_app.include_router(api_router)
    return fastapi_app


app = create_app()
