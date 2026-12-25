"""SQLAlchemy 2.x ORM models for all 8 core ScoutAI entities."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin
from app.schemas.scraping import AdapterType
from app.schemas.user import UserRole


class JobType(str, Enum):
    """Supported scraping job operation types."""

    SEARCH = "search"
    SCRAPE = "scrape"
    NEWS = "news"
    MONITOR = "monitor"
    SCHEDULED = "scheduled"


class JobStatus(str, Enum):
    """7-state background job lifecycle."""

    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class IntegrationStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"


class ScheduledJobType(str, Enum):
    RESEARCH = "research"
    MONITOR = "monitor"


class NotificationChannel(str, Enum):
    TELEGRAM = "telegram"
    GMAIL = "gmail"


class NotificationStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class User(TimestampMixin, Base):
    """Registered Telegram/Admin user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    display_name: Mapped[str] = mapped_column(String(120), default="ScoutAI User", nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", values_callable=lambda x: [e.value for e in x]),
        default=UserRole.USER,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    jobs: Mapped[list[ScrapingJob]] = relationship(back_populates="user", cascade="all, delete-orphan")
    results: Mapped[list[ScrapedResult]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    integrations: Mapped[list[UserIntegration]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    scheduled_jobs: Mapped[list[ScheduledJob]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class ScrapingSource(TimestampMixin, Base):
    """Permitted public scraping source configuration."""

    __tablename__ = "scraping_sources"
    __table_args__ = (Index("ix_sources_category_active", "category", "is_active"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="general", nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    adapter_type: Mapped[AdapterType] = mapped_column(
        SAEnum(AdapterType, name="adapter_type", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    requires_js: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rate_limit_per_min: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class ScheduledJob(TimestampMixin, Base):
    """Recurring research or website change monitoring schedule."""

    __tablename__ = "scheduled_jobs"
    __table_args__ = (
        Index("ix_sched_active_next_run", "is_active", "next_run_at"),
        Index("ix_sched_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("scraping_sources.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    job_type: Mapped[ScheduledJobType] = mapped_column(
        SAEnum(
            ScheduledJobType,
            name="scheduled_job_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    query_or_url: Mapped[str] = mapped_column(Text, nullable=False)
    cron_expression: Mapped[str] = mapped_column(String(64), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    delivery_channels: Mapped[list[str]] = mapped_column(
        JSONB, default=lambda: ["telegram"], nullable=False
    )
    last_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_snapshot_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="scheduled_jobs")


class ScrapingJob(Base):
    """Asynchronous or immediate web scraping job."""

    __tablename__ = "scraping_jobs"
    __table_args__ = (
        CheckConstraint("progress_pct >= 0 AND progress_pct <= 100", name="progress_range"),
        Index("ix_jobs_user_created", "user_id", "created_at"),
        Index("ix_jobs_status", "status"),
        Index("ix_jobs_celery_task_id", "celery_task_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scheduled_job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("scheduled_jobs.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[JobType] = mapped_column(
        SAEnum(JobType, name="job_type", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    status: Mapped[JobStatus] = mapped_column(
        SAEnum(JobStatus, name="job_status", values_callable=lambda x: [e.value for e in x]),
        default=JobStatus.PENDING,
        nullable=False,
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    query_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    progress_pct: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    total_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_insights: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    token_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="jobs")
    results: Mapped[list[ScrapedResult]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class ScrapedResult(Base):
    """Normalized, deduplicated scraped item with strict source attribution."""

    __tablename__ = "scraped_results"
    __table_args__ = (
        UniqueConstraint("job_id", "canonical_url", name="uq_results_job_canonical"),
        UniqueConstraint("job_id", "content_hash", name="uq_results_job_hash"),
        Index("ix_results_user_collected", "user_id", "collected_at"),
        Index("ix_results_content_hash", "content_hash"),
        Index("ix_results_canonical_url", "canonical_url"),
        Index("ix_results_structured_gin", "structured_data", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scraping_jobs.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("scraping_sources.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    structured_data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    ai_item_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    job: Mapped[ScrapingJob] = relationship(back_populates="results")
    user: Mapped[User] = relationship(back_populates="results")


class UserIntegration(TimestampMixin, Base):
    """Encrypted OAuth integration credentials (e.g., Gmail when enabled)."""

    __tablename__ = "user_integrations"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_user_provider"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), default="gmail", nullable=False)
    external_account_email: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[IntegrationStatus] = mapped_column(
        SAEnum(
            IntegrationStatus,
            name="integration_status",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=IntegrationStatus.ACTIVE,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="integrations")


class Notification(Base):
    """Delivery receipt log for Telegram and Gmail notifications."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("scraping_jobs.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        SAEnum(
            NotificationChannel,
            name="notification_channel",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    status: Mapped[NotificationStatus] = mapped_column(
        SAEnum(
            NotificationStatus,
            name="notification_status",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=NotificationStatus.PENDING,
        nullable=False,
    )
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payload_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class AuditLog(Base):
    """Append-only security and operational audit trail."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_created", "created_at"),
        Index("ix_audit_user_action", "user_id", "action"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_type: Mapped[str] = mapped_column(String(32), default="user", nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class ResultEmbedding(Base):
    """768-dimension pgvector embeddings scoped per user and scraped result."""

    __tablename__ = "result_embeddings"
    __table_args__ = (
        UniqueConstraint("result_id", name="uq_result_embeddings_result_id"),
        Index("ix_embeddings_user_result", "user_id", "result_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scraping_jobs.id", ondelete="CASCADE"), nullable=False
    )
    result_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scraped_results.id", ondelete="CASCADE"), nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(80), default="gemini-embedding-2", nullable=False)
    document_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
