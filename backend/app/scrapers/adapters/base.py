"""Abstract base adapter defining the scraping contract."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod

from app.schemas.scraping import RawScrapedItem, ScrapeQuery, SourceAdapterResult, SourceConfig, SourceError


class BaseScraperAdapter(ABC):
    """Contract implemented by every source-specific or generic scraper adapter."""

    @abstractmethod
    async def fetch_items(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> list[RawScrapedItem]:
        """Collect raw items from the configured permitted source."""

    async def execute(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> SourceAdapterResult:
        """Execute adapter with timing and isolated error capture."""
        started = time.perf_counter()
        try:
            items = await self.fetch_items(source, query)
            duration_ms = int((time.perf_counter() - started) * 1000)
            return SourceAdapterResult(
                source_slug=source.slug,
                source_name=source.name,
                items=items[: query.max_results],
                duration_ms=duration_ms,
            )
        except Exception as exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            return SourceAdapterResult(
                source_slug=source.slug,
                source_name=source.name,
                items=[],
                error=SourceError(
                    source_slug=source.slug,
                    source_name=source.name,
                    error_type=type(exc).__name__,
                    message=str(exc),
                ),
                duration_ms=duration_ms,
            )
