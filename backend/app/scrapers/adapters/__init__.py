"""Permitted website & public API scraper adapters."""

from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.adapters.generic_url import GenericURLAdapter
from app.scrapers.adapters.hackernews import HackerNewsAdapter
from app.scrapers.adapters.public_jobs import PublicJobsAdapter
from app.scrapers.adapters.registry import ScraperRegistry, build_default_sources
from app.scrapers.adapters.rss_feed import RSSFeedAdapter

__all__ = [
    "BaseScraperAdapter",
    "GenericURLAdapter",
    "HackerNewsAdapter",
    "PublicJobsAdapter",
    "RSSFeedAdapter",
    "ScraperRegistry",
    "build_default_sources",
]
