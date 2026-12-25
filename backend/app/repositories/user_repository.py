"""User repository abstraction and in-memory implementation supporting Telegram and local login."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from app.schemas.telegram import TelegramCommandAudit
from app.schemas.user import UserCreate, UserPreferences, UserProfile, UserRole


class UserRepositoryProtocol(Protocol):
    """Repository interface implemented by in-memory and PostgreSQL stores."""

    def get_by_id(self, user_id: int) -> UserProfile | None:
        ...

    def get_by_telegram_id(self, telegram_user_id: int) -> UserProfile | None:
        ...

    def get_by_email(self, email: str) -> UserProfile | None:
        ...

    def get_credentials_by_email(self, email: str) -> tuple[UserProfile, str] | None:
        ...

    def has_local_admin(self) -> bool:
        ...

    def list_users(self) -> list[UserProfile]:
        ...

    def create(self, payload: UserCreate) -> UserProfile:
        ...

    def update_preferences(self, user_id: int, preferences: UserPreferences) -> UserProfile | None:
        ...

    def update_user_admin_fields(
        self,
        user_id: int,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
    ) -> UserProfile | None:
        ...

    def record_audit(self, event: TelegramCommandAudit) -> None:
        ...

    def list_audits_for_user(self, telegram_user_id: int) -> list[TelegramCommandAudit]:
        ...

    def list_all_audits(self, limit: int = 100) -> list[dict[str, Any]]:
        ...


class InMemoryUserRepository:
    """Process-local user store supporting both Telegram allowlist and email/password accounts."""

    def __init__(self) -> None:
        self._users_by_id: dict[int, UserProfile] = {}
        self._id_by_telegram: dict[int, int] = {}
        self._id_by_email: dict[str, int] = {}
        self._password_hashes: dict[int, str] = {}
        self._audits: list[TelegramCommandAudit] = []
        self._next_id = 1

    def get_by_id(self, user_id: int) -> UserProfile | None:
        return self._users_by_id.get(user_id)

    def get_by_telegram_id(self, telegram_user_id: int) -> UserProfile | None:
        user_id = self._id_by_telegram.get(telegram_user_id)
        if user_id is None:
            return None
        return self._users_by_id.get(user_id)

    def get_by_email(self, email: str) -> UserProfile | None:
        normalized = email.strip().lower()
        user_id = self._id_by_email.get(normalized)
        if user_id is None:
            return None
        return self._users_by_id.get(user_id)

    def get_credentials_by_email(self, email: str) -> tuple[UserProfile, str] | None:
        user = self.get_by_email(email)
        if user is None:
            return None
        pwd_hash = self._password_hashes.get(user.id)
        if not pwd_hash:
            return None
        return user, pwd_hash

    def has_local_admin(self) -> bool:
        return any(
            user.role == UserRole.ADMIN and user.id in self._password_hashes
            for user in self._users_by_id.values()
        )

    def list_users(self) -> list[UserProfile]:
        return sorted(self._users_by_id.values(), key=lambda u: u.id)

    def create(self, payload: UserCreate) -> UserProfile:
        if payload.telegram_user_id is not None:
            existing_tg = self.get_by_telegram_id(payload.telegram_user_id)
            if existing_tg is not None:
                return existing_tg

        normalized_email = payload.email.strip().lower() if payload.email else None
        if normalized_email is not None:
            existing_email = self.get_by_email(normalized_email)
            if existing_email is not None:
                return existing_email

        now = datetime.now(timezone.utc)
        profile = UserProfile(
            id=self._next_id,
            telegram_user_id=payload.telegram_user_id,
            telegram_username=payload.telegram_username,
            email=normalized_email,
            display_name=payload.display_name,
            role=payload.role,
            is_active=payload.is_active,
            has_password=bool(payload.password_hash),
            created_at=now,
            updated_at=now,
        )
        self._users_by_id[profile.id] = profile
        if profile.telegram_user_id is not None:
            self._id_by_telegram[profile.telegram_user_id] = profile.id
        if normalized_email is not None:
            self._id_by_email[normalized_email] = profile.id
        if payload.password_hash:
            self._password_hashes[profile.id] = payload.password_hash
        self._next_id += 1
        return profile

    def update_preferences(self, user_id: int, preferences: UserPreferences) -> UserProfile | None:
        profile = self._users_by_id.get(user_id)
        if profile is None:
            return None
        updated = profile.model_copy(
            update={
                "preferences": preferences,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        self._users_by_id[user_id] = updated
        return updated

    def update_user_admin_fields(
        self,
        user_id: int,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
    ) -> UserProfile | None:
        profile = self._users_by_id.get(user_id)
        if profile is None:
            return None
        updates: dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
        if role is not None:
            updates["role"] = role
        if is_active is not None:
            updates["is_active"] = is_active
        updated = profile.model_copy(update=updates)
        self._users_by_id[user_id] = updated
        return updated

    def record_audit(self, event: TelegramCommandAudit) -> None:
        self._audits.append(event)

    def list_audits_for_user(self, telegram_user_id: int) -> list[TelegramCommandAudit]:
        return [item for item in self._audits if item.telegram_user_id == telegram_user_id]

    def list_all_audits(self, limit: int = 100) -> list[dict[str, Any]]:
        items = list(reversed(self._audits))[:limit]
        return [
            {
                "id": idx + 1,
                "telegram_user_id": item.telegram_user_id,
                "action": item.command,
                "status": "success" if item.authorized else "denied",
                "details": item.details,
                "created_at": item.created_at.isoformat(),
            }
            for idx, item in enumerate(items)
        ]
