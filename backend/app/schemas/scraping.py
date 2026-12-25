"""Pydantic schemas for web scraping, normalization, and job execution."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class AdapterType(str, Enum):
    """Supported scraper adapter implementations."""

    API = "api"
    RSS = "rss"
    BS4 = "bs4"
    PLAYWRIGHT = "playwright"


class SourceConfig(BaseModel):
    """Runtime configuration for a permitted scraping source."""

    id: int | None = None
    name: str
    slug: str
    category: str = "general"
    base_url: str
    adapter_type: AdapterType
    requires_js: bool = False
    is_active: bool = True
    rate_limit_per_min: int = Field(default=20, ge=1, le=300)
    config: dict[str, Any] = Field(default_factory=dict)


class ScrapeQuery(BaseModel):
    """Input query passed to scraper adapters."""

    keywords: str = ""
    target_url: str | None = None
    max_results: int = Field(default=10, ge=1, le=50)


class RawScrapedItem(BaseModel):
    """Raw item returned by an adapter prior to normalization and deduplication."""

    source_slug: str
    source_name: str
    title: str
    url: str
    raw_text: str = ""
    structured_data: dict[str, Any] = Field(default_factory=dict)
    published_at: datetime | None = None
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SourceError(BaseModel):
    """Non-fatal per-source error recorded for partial-failure transparency."""

    source_slug: str
    source_name: str
    error_type: str
    message: str


class SourceAdapterResult(BaseModel):
    """Outcome from running a single scraping source adapter."""

    source_slug: str
    source_name: str
    items: list[RawScrapedItem] = Field(default_factory=list)
    error: SourceError | None = None
    duration_ms: int = 0


class NormalizedResult(BaseModel):
    """Cleaned, canonicalized, deduplicated record ready for persistence."""

    source_id: int | None = None
    source_slug: str
    source_name: str
    title: str
    url: str
    canonical_url: str
    content_hash: str
    raw_excerpt: str
    structured_data: dict[str, Any] = Field(default_factory=dict)
    published_at: datetime | None = None
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_duplicate: bool = False


class ProcessedResultBatch(BaseModel):
    """Aggregated output of DataProcessingService."""

    items: list[NormalizedResult] = Field(default_factory=list)
    duplicates_skipped: int = 0
    filtered_out: int = 0
