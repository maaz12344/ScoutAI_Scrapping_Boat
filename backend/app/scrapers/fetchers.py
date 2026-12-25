"""HTTPX fetcher, BeautifulSoup HTML parser, and bounded Playwright renderer."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, Comment

from app.config.logging import get_logger
from app.scrapers.rate_limiter import DomainRateLimiter
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator

logger = get_logger(__name__)

_ALLOWED_TEXT_CONTENT_TYPES = (
    "text/",
    "application/json",
    "application/xml",
    "application/rss+xml",
    "application/atom+xml",
    "application/xhtml+xml",
)


class FetchError(RuntimeError):
    """Raised when fetching a permitted URL fails."""


@dataclass(slots=True)
class FetchedResponse:
    """Validated HTTP response payload."""

    final_url: str
    status_code: int
    content_type: str
    text: str


@dataclass(slots=True)
class ExtractedPage:
    """Structured content extracted from HTML."""

    url: str
    title: str
    text: str
    meta_description: str = ""
    canonical_link: str = ""
    links: list[str] = field(default_factory=list)


class HTTPXFetcher:
    """Async HTTP fetcher with SSRF hop validation, byte caps, rate limiting, and retries."""

    def __init__(
        self,
        url_validator: URLSecurityValidator,
        rate_limiter: DomainRateLimiter,
        user_agent: str = "ScoutAI-ResearchBot/0.2",
        timeout_seconds: float = 15.0,
        max_bytes: int = 5 * 1024 * 1024,
        max_redirects: int = 3,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._validator = url_validator
        self._rate_limiter = rate_limiter
        self._user_agent = user_agent
        self._timeout = timeout_seconds
        self._max_bytes = max_bytes
        self._max_redirects = max_redirects
        self._max_retries = max_retries
        self._transport = transport

    async def fetch_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        rate_limit_per_min: int | None = None,
    ) -> FetchedResponse:
        """Fetch URL safely, validating redirects and enforcing response size caps."""
        current_url = self._validator.validate(url)
        merged_headers = {"User-Agent": self._user_agent, **(headers or {})}

        async with httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            hops = 0
            request_params = params
            while True:
                await self._rate_limiter.acquire(current_url, rate_limit_per_min)
                response = await self._request_with_retries(
                    client, current_url, params=request_params, headers=merged_headers
                )
                request_params = None  # Query params only apply to initial request

                if response.is_redirect:
                    if hops >= self._max_redirects:
                        raise FetchError(f"Exceeded max redirects ({self._max_redirects}) for {url}.")
                    location = response.headers.get("location", "").strip()
                    if not location:
                        raise FetchError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = self._validator.validate(next_url)
                    hops += 1
                    continue

                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if content_type and not any(
                    allowed in content_type for allowed in _ALLOWED_TEXT_CONTENT_TYPES
                ):
                    raise FetchError(f"Unsupported content-type '{content_type}'.")

                raw_bytes = response.content
                if len(raw_bytes) > self._max_bytes:
                    raise FetchError(
                        f"Response exceeded max allowed size ({self._max_bytes} bytes)."
                    )

                encoding = response.encoding or "utf-8"
                decoded = raw_bytes.decode(encoding, errors="replace")
                return FetchedResponse(
                    final_url=current_url,
                    status_code=response.status_code,
                    content_type=content_type,
                    text=decoded,
                )

    async def _request_with_retries(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        params: dict[str, Any] | None,
        headers: dict[str, str],
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = await client.get(url, params=params, headers=headers)
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                return resp
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise FetchError(f"HTTP error fetching {url}: {exc}") from exc
        raise FetchError(f"Failed fetching {url}: {last_exc}")


class BeautifulSoupParser:
    """Deterministic HTML cleaner and extractor using BeautifulSoup + lxml fallback."""

    def extract(self, html: str, base_url: str) -> ExtractedPage:
        soup = BeautifulSoup(html, "html.parser")

        for tag in soup(["script", "style", "noscript", "svg", "iframe", "template"]):
            tag.decompose()
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            comment.extract()

        title = ""
        if soup.title and soup.title.string:
            title = " ".join(soup.title.string.split())
        if not title:
            h1 = soup.find("h1")
            if h1:
                title = " ".join(h1.get_text(" ", strip=True).split())

        meta_desc = ""
        meta_tag = soup.find("meta", attrs={"name": "description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = " ".join(str(meta_tag["content"]).split())

        canonical_link = ""
        canonical_tag = soup.find("link", attrs={"rel": "canonical"})
        if canonical_tag and canonical_tag.get("href"):
            canonical_link = urljoin(base_url, str(canonical_tag["href"]).strip())

        main_container = soup.find("main") or soup.find("article") or soup.body or soup
        raw_text = main_container.get_text("\n", strip=True)
        lines = [" ".join(line.split()) for line in raw_text.splitlines()]
        clean_text = "\n".join(line for line in lines if line)

        links: list[str] = []
        for anchor in main_container.find_all("a", href=True):
            href = urljoin(base_url, str(anchor["href"]).strip())
            if href.startswith(("http://", "https://")) and href not in links:
                links.append(href)
                if len(links) >= 50:
                    break

        return ExtractedPage(
            url=base_url,
            title=title or base_url,
            text=clean_text,
            meta_description=meta_desc,
            canonical_link=canonical_link,
            links=links,
        )


class PlaywrightRenderer:
    """Bounded headless Chromium renderer with SSRF route interception."""

    def __init__(
        self,
        url_validator: URLSecurityValidator,
        timeout_seconds: float = 25.0,
        max_concurrency: int = 2,
    ) -> None:
        self._validator = url_validator
        self._timeout_ms = int(timeout_seconds * 1000)
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))

    async def render_html(self, url: str) -> str:
        """Render a JS-heavy page safely inside a bounded browser context."""
        validated_url = self._validator.validate(url)

        async with self._semaphore:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(java_script_enabled=True)
                    page = await context.new_page()

                    async def _intercept(route: Any) -> None:
                        req_url = route.request.url
                        try:
                            self._validator.validate(req_url)
                        except SSRFBlockedError:
                            await route.abort()
                            return
                        await route.continue_()

                    await page.route("**/*", _intercept)
                    await page.goto(
                        validated_url,
                        wait_until="domcontentloaded",
                        timeout=self._timeout_ms,
                    )
                    await page.wait_for_timeout(1000)
                    return await page.content()
                finally:
                    await browser.close()
