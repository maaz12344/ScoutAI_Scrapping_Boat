"""Simple email/password authentication REST endpoints (without Google OAuth)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_current_user, get_local_auth_service
from app.schemas.user import (
    AuthStatusResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfile,
)
from app.services.local_auth_service import LocalAuthError, LocalAuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(
    local_auth: LocalAuthService = Depends(get_local_auth_service),
) -> AuthStatusResponse:
    """Return available authentication capabilities and whether an admin exists."""
    return local_auth.get_auth_status()


@router.post("/bootstrap-admin", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap_admin(
    payload: RegisterRequest,
    local_auth: LocalAuthService = Depends(get_local_auth_service),
) -> TokenResponse:
    """One-time endpoint to create the initial local admin account (locks after first claim)."""
    try:
        return local_auth.bootstrap_admin(
            email=payload.email,
            password=payload.password,
            display_name=payload.display_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LocalAuthError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    local_auth: LocalAuthService = Depends(get_local_auth_service),
) -> TokenResponse:
    """Register a standard email/password user without Google OAuth."""
    try:
        return local_auth.register(
            email=payload.email,
            password=payload.password,
            display_name=payload.display_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LocalAuthError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
async def login_user(
    payload: LoginRequest,
    local_auth: LocalAuthService = Depends(get_local_auth_service),
) -> TokenResponse:
    """Sign in with email and password and receive a Bearer token."""
    try:
        return local_auth.login(email=payload.email, password=payload.password)
    except LocalAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Return the currently authenticated user profile."""
    return current_user
