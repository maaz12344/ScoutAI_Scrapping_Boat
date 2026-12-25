"""FastAPI dependency injection providers with per-request PostgreSQL session scoping."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.agents.graph import ScoutAIAgentOrchestrator
from app.agents.nodes import IntentAgent, PlanningAgent, SourceDiscoveryAgent
from app.config.settings import Settings
from app.integrations.llm.base import LLMProviderProtocol
from app.repositories.embedding_repository import (
    EmbeddingRepositoryProtocol,
    SQLAlchemyEmbeddingRepository,
)
from app.repositories.job_repository import JobRepositoryProtocol, SQLAlchemyJobRepository
from app.repositories.schedule_repository import (
    ScheduleRepositoryProtocol,
    SQLAlchemyScheduleRepository,
)
from app.repositories.source_repository import SQLAlchemySourceRepository, SourceRepositoryProtocol
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.user import UserProfile
from app.scrapers.url_validator import URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.job_service import JobService, TaskDispatcherProtocol
from app.services.local_auth_service import LocalAuthError, LocalAuthService
from app.services.rag_service import RagService


def get_app_settings(request: Request) -> Settings:
    """Return runtime Settings stored on FastAPI app state."""
    return request.app.state.settings


def get_db_session(request: Request) -> Iterator[Session | None]:
    """Yield a per-request SQLAlchemy Session when PostgreSQL is active, else None."""
    factory = getattr(request.app.state, "db_session_factory", None)
    if factory is None:
        yield None
        return

    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_user_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),
) -> UserRepositoryProtocol:
    """Return per-request PostgreSQL user repository or fallback in-memory repository."""
    if session is not None:
        return SQLAlchemyUserRepository(session, auto_commit=True)
    return request.app.state.user_repo


def get_job_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),
) -> JobRepositoryProtocol:
    """Return per-request PostgreSQL job repository or fallback in-memory repository."""
    if session is not None:
        return SQLAlchemyJobRepository(session, auto_commit=True)
    return request.app.state.job_repo


def get_source_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),
) -> SourceRepositoryProtocol:
    """Return per-request PostgreSQL source repository or fallback in-memory repository."""
    if session is not None:
        return SQLAlchemySourceRepository(session)
    return request.app.state.source_repo


def get_schedule_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),
) -> ScheduleRepositoryProtocol:
    """Return per-request PostgreSQL schedule repository or fallback in-memory repository."""
    if session is not None:
        return SQLAlchemyScheduleRepository(session, auto_commit=True)
    return request.app.state.schedule_repo


def get_embedding_repo(
    request: Request,
    session: Session | None = Depends(get_db_session),
) -> EmbeddingRepositoryProtocol:
    """Return per-request PostgreSQL embedding repository or fallback in-memory repository."""
    if session is not None:
        return SQLAlchemyEmbeddingRepository(session, auto_commit=True)
    return request.app.state.embedding_repo


def get_auth_service(
    request: Request,
    user_repo: UserRepositoryProtocol = Depends(get_user_repo),
) -> TelegramAuthService:
    """Return TelegramAuthService bound to the active request repository."""
    if getattr(request.app.state, "db_session_factory", None) is None:
        return request.app.state.auth_service
    return TelegramAuthService(settings=request.app.state.settings, user_repo=user_repo)


def get_local_auth_service(
    request: Request,
    user_repo: UserRepositoryProtocol = Depends(get_user_repo),
) -> LocalAuthService:
    """Return LocalAuthService bound to the active request repository."""
    if getattr(request.app.state, "db_session_factory", None) is None:
        return request.app.state.local_auth_service
    return LocalAuthService(settings=request.app.state.settings, user_repo=user_repo)


def get_job_service(
    request: Request,
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),
) -> JobService:
    """Return JobService bound to the active request repository."""
    if getattr(request.app.state, "db_session_factory", None) is None:
        return request.app.state.job_service
    url_validator: URLSecurityValidator = request.app.state.url_validator
    dispatcher: TaskDispatcherProtocol = request.app.state.dispatcher
    return JobService(job_repo=job_repo, url_validator=url_validator, dispatcher=dispatcher)


def get_agent_orchestrator(
    request: Request,
    source_repo: SourceRepositoryProtocol = Depends(get_source_repo),
) -> ScoutAIAgentOrchestrator:
    """Return ScoutAIAgentOrchestrator bound to the active source repository."""
    if getattr(request.app.state, "db_session_factory", None) is None:
        return request.app.state.orchestrator
    settings: Settings = request.app.state.settings
    llm_provider: LLMProviderProtocol = request.app.state.llm_provider
    url_validator: URLSecurityValidator = request.app.state.url_validator
    return ScoutAIAgentOrchestrator(
        intent_agent=IntentAgent(
            llm_provider=llm_provider,
            model_name=settings.gemini_model_intent,
        ),
        planning_agent=PlanningAgent(url_validator=url_validator),
        source_discovery_agent=SourceDiscoveryAgent(source_repo=source_repo),
    )


def get_rag_service(
    request: Request,
    embedding_repo: EmbeddingRepositoryProtocol = Depends(get_embedding_repo),
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),
) -> RagService:
    """Return RagService bound to the active request repositories."""
    if getattr(request.app.state, "db_session_factory", None) is None:
        return request.app.state.rag_service
    settings: Settings = request.app.state.settings
    llm_provider: LLMProviderProtocol = request.app.state.llm_provider
    return RagService(
        embedding_repo=embedding_repo,
        job_repo=job_repo,
        llm_provider=llm_provider,
        embedding_model=settings.gemini_model_embedding,
        qa_model=settings.gemini_model_analysis,
    )


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_telegram_user_id: int | None = Header(default=None, alias="X-Telegram-User-Id"),
    local_auth: LocalAuthService = Depends(get_local_auth_service),
    auth_service: TelegramAuthService = Depends(get_auth_service),
) -> UserProfile:
    """Resolve authenticated user via Bearer JWT (local login) or X-Telegram-User-Id header."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        try:
            return local_auth.verify_bearer_token(token)
        except LocalAuthError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    if x_telegram_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer token or X-Telegram-User-Id header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    ctx = auth_service.authorize_telegram_user(
        telegram_user_id=x_telegram_user_id,
        command="api_request",
    )
    if not ctx.authorized or ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ctx.reason,
        )
    return ctx.user


# Preserve existing dependency alias used in job routes.
get_current_telegram_user = get_current_user
