"""Shared application enums with zero dependencies to prevent circular imports."""

from __future__ import annotations

from enum import Enum


class UserRole(str, Enum):
    """Supported application roles."""

    ADMIN = "admin"
    USER = "user"


class AdapterType(str, Enum):
    """Supported scraper adapter implementations."""

    API = "api"
    RSS = "rss"
    BS4 = "bs4"
    PLAYWRIGHT = "playwright"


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
