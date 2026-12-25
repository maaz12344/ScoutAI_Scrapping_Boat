"""Unit tests for Phase 2 scraping adapters, redirect SSRF checks, and deduplication."""

from __future__ import annotations

import json

import httpx
import pytest

from app.schemas.scraping import AdapterType, ScrapeQuery, SourceConfig
from app.scrapers.adapters.generic_url import GenericURLAdapter
from app.scrapers.adapters.hackernews import HackerNewsAdapter
from app.scrapers.adapters.public_jobs import PublicJobsAdapter
from app.scrapers.adapters.rss_feed import RSSFeedAdapter
from app.scrapers.fetchers import BeautifulSoupParser, HTTPXFetcher
from app.scrapers.rate_limiter import DomainRateLimiter
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator
from app.services.processing import DataProcessingService, canonicalize_url


def _public_validator() -> URLSecurityValidator:
    return URLSecurityValidator(dns_resolver=lambda _host, _port: ["93.184.216.34"])


@pytest.mark.asyncio
async def test_httpx_fetcher_blocks_redirect_to_private_ip() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})

    fetcher = HTTPXFetcher(
        url_validator=_public_validator(),
        rate_limiter=DomainRateLimiter(),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(SSRFBlockedError):
        await fetcher.fetch_text("https://example.com/start")


@pytest.mark.asyncio
async def test_hackernews_rss_jobs_and_generic_adapters() -> None:
    hn_payload = {
        "hits": [
            {
                "objectID": "101",
                "title": "AI Agents in Python",
                "url": "https://example.com/ai?utm_source=hn",
                "author": "alice",
                "points": 42,
                "num_comments": 10,
                "created_at": "2026-12-20T10:00:00Z",
            }
        ]
    }
    rss_xml = """<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Tech Feed</title>
      <item>
        <title>AI Breakthrough</title>
        <link>https://example.com/ai/?fbclid=xyz</link>
        <description>&lt;p&gt;New AI research article.&lt;/p&gt;</description>
        <pubDate>Mon, 21 Dec 2026 09:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""
    jobs_payload = {
        "jobs": [
            {
                "title": "Senior Python Developer",
                "company_name": "Acme India",
                "candidate_required_location": "India (Remote)",
                "url": "https://jobs.example.com/python-1",
                "job_type": "full_time",
                "description": "<p>FastAPI and PostgreSQL experience required.</p>",
                "publication_date": "2026-12-22T08:00:00Z",
            }
        ]
    }
    html_page = """<html><head><title>Sample Page</title></head>
    <body><script>evil()</script><main><h1>Hello ScoutAI</h1><p>Clean article body.</p></main></body></html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "hn.algolia.com" in url:
            return httpx.Response(200, text=json.dumps(hn_payload), headers={"content-type": "application/json"})
        if "feed" in url:
            return httpx.Response(200, text=rss_xml, headers={"content-type": "application/rss+xml"})
        if "remotive.com" in url:
            return httpx.Response(200, text=json.dumps(jobs_payload), headers={"content-type": "application/json"})
        return httpx.Response(200, text=html_page, headers={"content-type": "text/html"})

    fetcher = HTTPXFetcher(
        url_validator=_public_validator(),
        rate_limiter=DomainRateLimiter(),
        transport=httpx.MockTransport(handler),
    )

    hn_src = SourceConfig(
        id=1, name="HN", slug="hackernews", category="tech",
        base_url="https://hn.algolia.com/api/v1/search_by_date", adapter_type=AdapterType.API,
    )
    rss_src = SourceConfig(
        id=2, name="RSS", slug="tech_rss", category="news",
        base_url="https://example.com/feed", adapter_type=AdapterType.RSS,
    )
    job_src = SourceConfig(
        id=3, name="Jobs", slug="public_jobs_remotive", category="jobs",
        base_url="https://remotive.com/api/remote-jobs", adapter_type=AdapterType.API,
    )
    url_src = SourceConfig(
        name="Direct", slug="direct", category="direct",
        base_url="https://example.com/page", adapter_type=AdapterType.BS4,
    )

    hn_items = await HackerNewsAdapter(fetcher).fetch_items(hn_src, ScrapeQuery(keywords="AI"))
    rss_items = await RSSFeedAdapter(fetcher).fetch_items(rss_src, ScrapeQuery(keywords="AI"))
    job_items = await PublicJobsAdapter(fetcher).fetch_items(job_src, ScrapeQuery(keywords="Python India"))
    page_items = await GenericURLAdapter(fetcher, BeautifulSoupParser()).fetch_items(
        url_src, ScrapeQuery(target_url="https://example.com/page")
    )

    assert len(hn_items) == 1
    assert len(rss_items) == 1
    assert len(job_items) == 1
    assert job_items[0].structured_data["company"] == "Acme India"
    assert "evil()" not in page_items[0].raw_excerpt if hasattr(page_items[0], "raw_excerpt") else "evil()" not in page_items[0].raw_text

    # Deduplication should collapse HN & RSS item pointing to same canonical URL
    assert canonicalize_url("https://example.com/ai?utm_source=hn") == canonicalize_url(
        "https://example.com/ai/?fbclid=xyz"
    )
    processor = DataProcessingService()
    batch = processor.process_batch(hn_items + rss_items, source_id_map={"hackernews": 1, "tech_rss": 2})
    assert len(batch.items) == 1
    assert batch.duplicates_skipped == 1
