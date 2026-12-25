"""SQLAlchemy implementation of UserRepositoryProtocol."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database.models import AuditLog, User
from app.schemas.telegram import TelegramCommandAudit
from app.schemas.user import UserCreate, UserPreferences, UserProfile, UserRole


class SQLAlchemyUserRepository:
    """PostgreSQL-backed user repository implementing UserRepositoryProtocol."""

    def __init__(self, session: Session, *, auto_commit: bool = False) -> None:
        self._session = session
        self._auto_commit = auto_commit

    def _persist(self) -> None:
        if self._auto_commit:
            self._session.commit()
        else:
            self._session.flush()

    def get_by_id(self, user_id: int) -> UserProfile | None:
        row = self._session.scalar(select(User).where(User.id == user_id))
        return self._to_dto(row) if row is not None else None

    def get_by_telegram_id(self, telegram_user_id: int) -> UserProfile | None:
        row = self._session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))
        return self._to_dto(row) if row is not None else None

    def get_by_email(self, email: str) -> UserProfile | None:
        normalized = email.strip().lower()
        row = self._session.scalar(select(User).where(func.lower(User.email) == normalized))
        return self._to_dto(row) if row is not None else None

    def get_credentials_by_email(self, email: str) -> tuple[UserProfile, str] | None:
        normalized = email.strip().lower()
        row = self._session.scalar(select(User).where(func.lower(User.email) == normalized))
        if row is None or not row.password_hash:
            return None
        return self._to_dto(row), row.password_hash

    def has_local_admin(self) -> bool:
        row = self._session.scalar(
            select(User.id).where(
                User.role == UserRole.ADMIN,
                User.password_hash.is_not(None),
            )
        )
        return row is not None

    def list_users(self) -> list[UserProfile]:
        rows = list(self._session.scalars(select(User).order_by(User.id)))
        return [self._to_dto(row) for row in rows]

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

        row = User(
            telegram_user_id=payload.telegram_user_id,
            telegram_username=payload.telegram_username,
            email=normalized_email,
            password_hash=payload.password_hash,
            display_name=payload.display_name,
            role=payload.role,
            is_active=payload.is_active,
            settings=UserPreferences().model_dump(),
        )
        self._session.add(row)
        self._persist()
        return self._to_dto(row)

    def update_preferences(self, user_id: int, preferences: UserPreferences) -> UserProfile | None:
        row = self._session.scalar(select(User).where(User.id == user_id))
        if row is None:
            return None
        row.settings = preferences.model_dump()
        self._persist()
        return self._to_dto(row)

    def update_user_admin_fields(
        self,
        user_id: int,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
    ) -> UserProfile | None:
        row = self._session.scalar(select(User).where(User.id == user_id))
        if row is None:
            return None
        if role is not None:
            row.role = role
        if is_active is not None:
            row.is_active = is_active
        self._persist()
        return self._to_dto(row)

    def record_audit(self, event: TelegramCommandAudit) -> None:
        user_row = self._session.scalar(
            select(User).where(User.telegram_user_id == event.telegram_user_id)
        )
        self._session.add(
            AuditLog(
                user_id=user_row.id if user_row is not None else None,
                actor_type="user",
                action=f"telegram.{event.command.lstrip('/') or 'event'}",
                resource_type="telegram_command",
                status="success" if event.authorized else "denied",
                details={"details": event.details, "telegram_user_id": event.telegram_user_id},
            )
        )
        self._persist()

    def list_audits_for_user(self, telegram_user_id: int) -> list[TelegramCommandAudit]:
        user_row = self._session.scalar(
            select(User).where(User.telegram_user_id == telegram_user_id)
        )
        if user_row is None:
            return []
        rows = list(
            self._session.scalars(
                select(AuditLog).where(AuditLog.user_id == user_row.id).order_by(AuditLog.id)
            )
        )
        return [
            TelegramCommandAudit(
                telegram_user_id=telegram_user_id,
                command=row.action.removeprefix("telegram."),
                authorized=row.status == "success",
                details=str((row.details or {}).get("details", "")),
                created_at=row.created_at,
            )
            for row in rows
        ]

    def list_all_audits(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = list(
            self._session.scalars(select(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.id)).limit(limit))
        )
        return [
            {
                "id": row.id,
                "user_id": row.user_id,
                "action": row.action,
                "status": row.status,
                "details": str((row.details or {}).get("details", "")),
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    @staticmethod
    def _to_dto(row: User) -> UserProfile:
        prefs = UserPreferences(**(row.settings or {})) if row.settings else UserPreferences()
        return UserProfile(
            id=row.id,
            telegram_user_id=row.telegram_user_id,
            telegram_username=row.telegram_username,
            email=row.email,
            display_name=row.display_name,
            role=row.role,
            is_active=row.is_active,
            has_password=bool(row.password_hash),
            preferences=prefs,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
