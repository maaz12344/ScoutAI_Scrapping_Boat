"""Registry mapping scraping sources to adapter instances and starter public defaults."""

from __future__ import annotations

from app.schemas.scraping import AdapterType, SourceConfig
from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.adapters.generic_url import GenericURLAdapter
from app.scrapers.adapters.hackernews import HackerNewsAdapter
from app.scrapers.adapters.public_jobs import PublicJobsAdapter
from app.scrapers.adapters.rss_feed import RSSFeedAdapter
from app.scrapers.fetchers import BeautifulSoupParser, HTTPXFetcher, PlaywrightRenderer


def build_default_sources() -> list[SourceConfig]:
    """Starter 3 permitted public sources per ADR-004."""
    return [
        SourceConfig(
            id=1,
            name="Hacker News (Algolia Public API)",
            slug="hackernews",
            category="tech",
            base_url="https://hn.algolia.com/api/v1/search_by_date",
            adapter_type=AdapterType.API,
            requires_js=False,
            is_active=True,
            rate_limit_per_min=30,
            config={"search_endpoint": "https://hn.algolia.com/api/v1/search_by_date"},
        ),
        SourceConfig(
            id=2,
            name="Tech & AI News RSS (MIT Technology Review)",
            slug="tech_rss_mit",
            category="news",
            base_url="https://www.technologyreview.com/feed/",
            adapter_type=AdapterType.RSS,
            requires_js=False,
            is_active=True,
            rate_limit_per_min=15,
            config={"feed_url": "https://www.technologyreview.com/feed/"},
        ),
        SourceConfig(
            id=3,
            name="Public Remote & Tech Jobs (Remotive API)",
            slug="public_jobs_remotive",
            category="jobs",
            base_url="https://remotive.com/api/remote-jobs",
            adapter_type=AdapterType.API,
            requires_js=False,
            is_active=True,
            rate_limit_per_min=15,
            config={
                "provider": "remotive",
                "api_endpoint": "https://remotive.com/api/remote-jobs",
            },
        ),
    ]


class ScraperRegistry:
    """Resolves the concrete BaseScraperAdapter for a given SourceConfig."""

    def __init__(
        self,
        fetcher: HTTPXFetcher,
        parser: BeautifulSoupParser,
        renderer: PlaywrightRenderer | None = None,
    ) -> None:
        self._hn = HackerNewsAdapter(fetcher)
        self._rss = RSSFeedAdapter(fetcher)
        self._jobs = PublicJobsAdapter(fetcher)
        self._generic = GenericURLAdapter(fetcher, parser, renderer)

    def resolve(self, source: SourceConfig) -> BaseScraperAdapter:
        """Select adapter by slug first, falling back to adapter_type."""
        if source.slug == "hackernews":
            return self._hn
        if source.slug.startswith("public_jobs"):
            return self._jobs
        if source.adapter_type == AdapterType.RSS:
            return self._rss
        if source.adapter_type in {AdapterType.BS4, AdapterType.PLAYWRIGHT}:
            return self._generic
        if source.category == "jobs":
            return self._jobs
        return self._generic
