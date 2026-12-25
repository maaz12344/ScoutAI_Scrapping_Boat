"""Pydantic v2 data transfer schemas."""

from app.schemas.common import HealthResponse, ReadinessResponse
from app.schemas.job import (
    JobCreateRequest,
    ScrapedResultInput,
    ScrapedResultRecord,
    ScrapingJobRecord,
)
from app.schemas.scraping import (
    AdapterType,
    NormalizedResult,
    ProcessedResultBatch,
    RawScrapedItem,
    ScrapeQuery,
    SourceAdapterResult,
    SourceConfig,
    SourceError,
)
from app.schemas.telegram import TelegramAuthContext, TelegramCommandAudit
from app.schemas.user import UserCreate, UserPreferences, UserProfile, UserRole

__all__ = [
    "AdapterType",
    "HealthResponse",
    "JobCreateRequest",
    "NormalizedResult",
    "ProcessedResultBatch",
    "RawScrapedItem",
    "ReadinessResponse",
    "ScrapeQuery",
    "ScrapedResultInput",
    "ScrapedResultRecord",
    "ScrapingJobRecord",
    "SourceAdapterResult",
    "SourceConfig",
    "SourceError",
    "TelegramAuthContext",
    "TelegramCommandAudit",
    "UserCreate",
    "UserPreferences",
    "UserProfile",
    "UserRole",
]
