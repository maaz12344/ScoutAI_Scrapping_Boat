"""Direct permitted URL scraping adapter (HTTPX+BS4 with optional Playwright fallback)."""

from __future__ import annotations

from app.schemas.scraping import RawScrapedItem, ScrapeQuery, SourceConfig
from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.fetchers import BeautifulSoupParser, HTTPXFetcher, PlaywrightRenderer


class GenericURLAdapter(BaseScraperAdapter):
    """Extracts structured text and metadata from a user-provided permitted URL."""

    def __init__(
        self,
        fetcher: HTTPXFetcher,
        parser: BeautifulSoupParser,
        renderer: PlaywrightRenderer | None = None,
    ) -> None:
        self._fetcher = fetcher
        self._parser = parser
        self._renderer = renderer

    async def fetch_items(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> list[RawScrapedItem]:
        target_url = (query.target_url or source.base_url).strip()
        if not target_url:
            raise ValueError("Target URL is required for GenericURLAdapter.")

        used_playwright = False
        if source.requires_js and self._renderer is not None:
            html = await self._renderer.render_html(target_url)
            used_playwright = True
            final_url = target_url
        else:
            fetched = await self._fetcher.fetch_text(
                target_url,
                rate_limit_per_min=source.rate_limit_per_min,
            )
            html = fetched.text
            final_url = fetched.final_url

        extracted = self._parser.extract(html, final_url)
        if not extracted.text and not used_playwright and self._renderer is not None:
            rendered_html = await self._renderer.render_html(final_url)
            extracted = self._parser.extract(rendered_html, final_url)
            used_playwright = True

        return [
            RawScrapedItem(
                source_slug=source.slug,
                source_name=source.name,
                title=extracted.title,
                url=extracted.url,
                raw_text=extracted.text,
                structured_data={
                    "meta_description": extracted.meta_description,
                    "canonical_link": extracted.canonical_link,
                    "outbound_links_count": len(extracted.links),
                    "rendered_with_playwright": used_playwright,
                },
            )
        ]
