"""FastAPI dependency injection providers."""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Request, status

from app.agents.graph import ScoutAIAgentOrchestrator
from app.config.settings import Settings
from app.repositories.job_repository import JobRepositoryProtocol
from app.repositories.schedule_repository import ScheduleRepositoryProtocol
from app.repositories.source_repository import SourceRepositoryProtocol
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.user import UserProfile, UserRole
from app.services.auth_service import TelegramAuthService
from app.services.job_service import JobService
from app.services.local_auth_service import LocalAuthError, LocalAuthService
from app.services.rag_service import RagService


def get_app_settings(request: Request) -> Settings:
    """Return runtime Settings stored on FastAPI app state."""
    return request.app.state.settings


def get_user_repo(request: Request) -> UserRepositoryProtocol:
    """Return shared UserRepositoryProtocol stored on FastAPI app state."""
    return request.app.state.user_repo


def get_job_repo(request: Request) -> JobRepositoryProtocol:
    """Return shared JobRepositoryProtocol stored on FastAPI app state."""
    return request.app.state.job_repo


def get_source_repo(request: Request) -> SourceRepositoryProtocol:
    """Return shared SourceRepositoryProtocol stored on FastAPI app state."""
    return request.app.state.source_repo


def get_auth_service(request: Request) -> TelegramAuthService:
    """Return shared TelegramAuthService stored on FastAPI app state."""
    return request.app.state.auth_service


def get_local_auth_service(request: Request) -> LocalAuthService:
    """Return shared LocalAuthService stored on FastAPI app state."""
    return request.app.state.local_auth_service


def get_job_service(request: Request) -> JobService:
    """Return JobService stored on FastAPI app state."""
    return request.app.state.job_service


def get_agent_orchestrator(request: Request) -> ScoutAIAgentOrchestrator:
    """Return ScoutAIAgentOrchestrator stored on FastAPI app state."""
    return request.app.state.orchestrator


def get_schedule_repo(request: Request) -> ScheduleRepositoryProtocol:
    """Return shared ScheduleRepositoryProtocol stored on FastAPI app state."""
    return request.app.state.schedule_repo


def get_rag_service(request: Request) -> RagService:
    """Return shared RagService stored on FastAPI app state."""
    return request.app.state.rag_service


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
