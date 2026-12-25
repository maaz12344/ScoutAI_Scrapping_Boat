"""Unit tests for Phase 4 job lifecycle, partial failure handling, cancellation, and bot commands."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.config.settings import Settings
from app.database.models import JobStatus
from app.repositories.job_repository import InMemoryJobRepository
from app.repositories.source_repository import InMemorySourceRepository
from app.schemas.scraping import AdapterType, SourceConfig
from app.scrapers.adapters.registry import ScraperRegistry
from app.scrapers.fetchers import BeautifulSoupParser, HTTPXFetcher
from app.scrapers.rate_limiter import DomainRateLimiter
from app.scrapers.url_validator import URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.job_service import JobService
from app.services.processing import DataProcessingService
from app.telegram_bot.handlers import TelegramCommandHandlers
from app.workers.tasks import run_job_execution_pipeline


class _FakeDispatcher:
    def __init__(self) -> None:
        self.enqueued: list[int] = []
        self.revoked: list[tuple[int, str | None]] = []

    def enqueue_scraping_job(self, job_id: int) -> str:
        self.enqueued.append(job_id)
        return f"task-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        self.revoked.append((job_id, celery_task_id))


def _make_update(user_id: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id, username="tester", first_name="Test", last_name="User"),
        effective_message=SimpleNamespace(text=text, reply_text=AsyncMock()),
    )


@pytest.mark.asyncio
async def test_pipeline_partial_failure_yields_partially_completed() -> None:
    validator = URLSecurityValidator(dns_resolver=lambda _h, _p: ["93.184.216.34"])

    def handler(request: httpx.Request) -> httpx.Response:
        if "hn.algolia.com" in str(request.url):
            return httpx.Response(
                200,
                json={"hits": [{"objectID": "1", "title": "Working Item", "url": "https://example.com/1"}]},
                headers={"content-type": "application/json"},
            )
        return httpx.Response(503, text="Upstream failure")

    fetcher = HTTPXFetcher(
        url_validator=validator,
        rate_limiter=DomainRateLimiter(),
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )
    registry = ScraperRegistry(fetcher=fetcher, parser=BeautifulSoupParser())

    sources = [
        SourceConfig(
            id=1, name="HN", slug="hackernews", category="tech",
            base_url="https://hn.algolia.com/api/v1/search_by_date", adapter_type=AdapterType.API,
        ),
        SourceConfig(
            id=2, name="Broken RSS", slug="broken_rss", category="tech",
            base_url="https://broken.example.com/feed", adapter_type=AdapterType.RSS,
        ),
    ]
    source_repo = InMemorySourceRepository(sources=sources)
    job_repo = InMemoryJobRepository()

    dispatcher = _FakeDispatcher()
    service = JobService(job_repo=job_repo, url_validator=validator, dispatcher=dispatcher)
    from app.schemas.user import UserProfile, UserRole

    user = UserProfile(id=1, telegram_user_id=1002, display_name="Tester", role=UserRole.USER, is_active=True)
    job = service.submit_search_job(user, keywords="AI")
    assert job.status == JobStatus.QUEUED

    final_job = await run_job_execution_pipeline(
        job.id,
        job_repo=job_repo,
        source_repo=source_repo,
        scraper_registry=registry,
        processor=DataProcessingService(),
    )
    assert final_job is not None
    assert final_job.status == JobStatus.PARTIALLY_COMPLETED
    assert final_job.total_found == 1
    assert "Broken RSS" in (final_job.error_message or "")


@pytest.mark.asyncio
async def test_telegram_search_scrape_ssrf_and_cancel_handlers(
    auth_service: TelegramAuthService,
    phase1_settings: Settings,
) -> None:
    validator = URLSecurityValidator(dns_resolver=lambda _h, _p: ["93.184.216.34"])
    job_repo = InMemoryJobRepository()
    dispatcher = _FakeDispatcher()
    job_service = JobService(job_repo=job_repo, url_validator=validator, dispatcher=dispatcher)
    handlers = TelegramCommandHandlers(
        auth_service=auth_service,
        job_service=job_service,
        settings=phase1_settings,
    )

    search_upd = _make_update(1002, "/search python")
    await handlers.search(search_upd, SimpleNamespace(args=["python"]))
    assert "Queued Job #1" in search_upd.effective_message.reply_text.call_args.args[0]

    ssrf_upd = _make_update(1002, "/scrape http://169.254.169.254/latest/meta-data/")
    await handlers.scrape(ssrf_upd, SimpleNamespace(args=["http://169.254.169.254/latest/meta-data/"]))
    assert "rejected by security policy" in ssrf_upd.effective_message.reply_text.call_args.args[0]

    cancel_upd = _make_update(1002, "/cancel 1")
    await handlers.cancel(cancel_upd, SimpleNamespace(args=["1"]))
    assert "CANCELLED" in cancel_upd.effective_message.reply_text.call_args.args[0]
    assert dispatcher.revoked == [(1, "task-1")]
