"""Simple email-and-password authentication service (without Google OAuth)."""

from __future__ import annotations

import re

from app.config.logging import get_logger
from app.config.settings import Settings
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.user import (
    AuthStatusResponse,
    TokenResponse,
    UserCreate,
    UserProfile,
    UserRole,
)
from app.services.security_tokens import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

logger = get_logger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LocalAuthError(Exception):
    """Domain error raised on invalid login, duplicate registration, or locked bootstrap."""


class LocalAuthService:
    """Manages local email/password signup, initial admin bootstrap, and Bearer JWT tokens."""

    def __init__(self, settings: Settings, user_repo: UserRepositoryProtocol) -> None:
        self._settings = settings
        self._user_repo = user_repo

    def get_auth_status(self) -> AuthStatusResponse:
        return AuthStatusResponse(
            has_local_admin=self._user_repo.has_local_admin(),
            google_oauth_enabled=self._settings.is_gmail_configured,
            local_login_enabled=True,
            telegram_mode=self._settings.telegram_mode.value,
        )

    def bootstrap_admin(
        self,
        *,
        email: str,
        password: str,
        display_name: str = "ScoutAI Admin",
    ) -> TokenResponse:
        """One-time setup endpoint to claim the initial local admin account."""
        if self._user_repo.has_local_admin():
            raise LocalAuthError("Initial admin account is already configured.")

        normalized_email = self._validate_email(email)
        if self._user_repo.get_by_email(normalized_email) is not None:
            raise LocalAuthError("An account with this email already exists.")

        pwd_hash = hash_password(password)
        user = self._user_repo.create(
            UserCreate(
                email=normalized_email,
                password_hash=pwd_hash,
                display_name=display_name.strip() or "ScoutAI Admin",
                role=UserRole.ADMIN,
                is_active=True,
            )
        )
        logger.info("local_admin_bootstrapped", user_id=user.id)
        return self._issue_token_response(user)

    def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str = "ScoutAI User",
    ) -> TokenResponse:
        """Register a standard local user account with email and password."""
        normalized_email = self._validate_email(email)
        if self._user_repo.get_by_email(normalized_email) is not None:
            raise LocalAuthError("An account with this email already exists.")

        pwd_hash = hash_password(password)
        user = self._user_repo.create(
            UserCreate(
                email=normalized_email,
                password_hash=pwd_hash,
                display_name=display_name.strip() or normalized_email.split("@")[0],
                role=UserRole.USER,
                is_active=True,
            )
        )
        logger.info("local_user_registered", user_id=user.id)
        return self._issue_token_response(user)

    def login(self, *, email: str, password: str) -> TokenResponse:
        """Verify email and password and issue a Bearer access token."""
        normalized_email = email.strip().lower()
        creds = self._user_repo.get_credentials_by_email(normalized_email)
        if creds is None:
            raise LocalAuthError("Invalid email or password.")

        user, pwd_hash = creds
        if not verify_password(password, pwd_hash):
            raise LocalAuthError("Invalid email or password.")
        if not user.is_active:
            raise LocalAuthError("Account is inactive. Contact an administrator.")

        logger.info("local_user_logged_in", user_id=user.id)
        return self._issue_token_response(user)

    def verify_bearer_token(self, token: str) -> UserProfile:
        """Validate a Bearer JWT token and return the active UserProfile."""
        try:
            claims = decode_access_token(token, secret_key=self._settings.jwt_secret_key)
        except TokenValidationError as exc:
            raise LocalAuthError(str(exc)) from exc

        sub = claims.get("sub")
        try:
            user_id = int(str(sub))
        except ValueError as exc:
            raise LocalAuthError("Invalid token subject.") from exc

        user = self._user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise LocalAuthError("User account not found or inactive.")
        return user

    def _issue_token_response(self, user: UserProfile) -> TokenResponse:
        token = create_access_token(
            user_id=user.id,
            email=user.email or "",
            role=user.role.value,
            secret_key=self._settings.jwt_secret_key,
            expire_minutes=self._settings.jwt_expire_minutes,
        )
        return TokenResponse(
            access_token=token,
            expires_in_seconds=self._settings.jwt_expire_minutes * 60,
            user=user,
        )

    @staticmethod
    def _validate_email(email: str) -> str:
        normalized = email.strip().lower()
        if not _EMAIL_RE.match(normalized):
            raise ValueError("Please enter a valid email address.")
        return normalized
