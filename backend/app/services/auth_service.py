"""Telegram user authentication, allowlist enforcement, and preference management."""

from __future__ import annotations

from app.config.logging import get_logger
from app.config.settings import Settings
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.telegram import TelegramAuthContext, TelegramCommandAudit
from app.schemas.user import UserCreate, UserPreferences, UserProfile, UserRole

logger = get_logger(__name__)


class TelegramAuthService:
    """Enforces Telegram user allowlist, activation checks, and user-scoped isolation."""

    def __init__(self, settings: Settings, user_repo: UserRepositoryProtocol) -> None:
        self._settings = settings
        self._user_repo = user_repo

    def authorize_telegram_user(
        self,
        telegram_user_id: int,
        telegram_username: str | None = None,
        display_name: str | None = None,
        command: str = "",
    ) -> TelegramAuthContext:
        """Verify whether an incoming Telegram user is permitted to interact with ScoutAI."""
        if telegram_user_id <= 0:
            self._audit(telegram_user_id, command, False, "invalid_telegram_user_id")
            return TelegramAuthContext(authorized=False, reason="Invalid Telegram user ID.")

        allowed_ids = self._settings.effective_allowed_user_ids
        admin_ids = set(self._settings.telegram_admin_user_ids)
        existing = self._user_repo.get_by_telegram_id(telegram_user_id)

        if existing is not None:
            if not existing.is_active:
                self._audit(telegram_user_id, command, False, "user_inactive")
                logger.warning("telegram_auth_denied", telegram_user_id=telegram_user_id, reason="inactive")
                return TelegramAuthContext(
                    authorized=False,
                    reason="Your account has been deactivated. Contact an administrator.",
                )
            if allowed_ids and telegram_user_id not in allowed_ids:
                self._audit(telegram_user_id, command, False, "not_in_allowlist")
                logger.warning("telegram_auth_denied", telegram_user_id=telegram_user_id, reason="allowlist")
                return TelegramAuthContext(
                    authorized=False,
                    reason="Access restricted. Your Telegram ID is not authorized.",
                )
            self._audit(telegram_user_id, command, True, "existing_user")
            return TelegramAuthContext(authorized=True, reason="authorized", user=existing)

        # User does not exist yet: check allowlist or self-registration policy.
        is_explicitly_allowed = telegram_user_id in allowed_ids
        can_self_register = self._settings.telegram_allow_self_registration and not allowed_ids

        if not (is_explicitly_allowed or can_self_register):
            self._audit(telegram_user_id, command, False, "unregistered_and_not_allowed")
            logger.warning(
                "telegram_auth_denied",
                telegram_user_id=telegram_user_id,
                reason="unregistered",
            )
            return TelegramAuthContext(
                authorized=False,
                reason="Access denied. Your Telegram account is not allowlisted for ScoutAI.",
            )

        role = UserRole.ADMIN if telegram_user_id in admin_ids else UserRole.USER
        created = self._user_repo.create(
            UserCreate(
                telegram_user_id=telegram_user_id,
                telegram_username=telegram_username,
                display_name=(display_name or telegram_username or f"User {telegram_user_id}")[:120],
                role=role,
                is_active=True,
            )
        )
        self._audit(telegram_user_id, command, True, f"registered:{role.value}")
        logger.info(
            "telegram_user_registered",
            user_id=created.id,
            telegram_user_id=telegram_user_id,
            role=role.value,
        )
        return TelegramAuthContext(authorized=True, reason="registered", user=created)

    def update_user_preferences(
        self,
        requesting_user: UserProfile,
        target_user_id: int,
        preferences: UserPreferences,
    ) -> UserProfile:
        """Update preferences while strictly preventing cross-user mutations."""
        if requesting_user.id != target_user_id and requesting_user.role != UserRole.ADMIN:
            raise PermissionError("Users cannot modify another user's settings.")
        updated = self._user_repo.update_preferences(target_user_id, preferences)
        if updated is None:
            raise LookupError("User not found.")
        return updated

    def _audit(self, telegram_user_id: int, command: str, authorized: bool, details: str) -> None:
        self._user_repo.record_audit(
            TelegramCommandAudit(
                telegram_user_id=telegram_user_id,
                command=command,
                authorized=authorized,
                details=details,
            )
        )
