"""Safe RSS/Atom feed adapter using defusedxml and BeautifulSoup."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree.ElementTree import Element

from bs4 import BeautifulSoup
from defusedxml import ElementTree as DefusedET

from app.schemas.scraping import RawScrapedItem, ScrapeQuery, SourceConfig
from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.fetchers import HTTPXFetcher


class RSSFeedAdapter(BaseScraperAdapter):
    """Collects and keyword-filters articles from public RSS 2.0 or Atom feeds."""

    def __init__(self, fetcher: HTTPXFetcher) -> None:
        self._fetcher = fetcher

    async def fetch_items(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> list[RawScrapedItem]:
        feed_url = str(source.config.get("feed_url") or source.base_url).strip()
        resp = await self._fetcher.fetch_text(
            feed_url,
            rate_limit_per_min=source.rate_limit_per_min,
        )
        root = DefusedET.fromstring(resp.text)

        raw_entries = _extract_rss_entries(root, source)
        if not raw_entries:
            raw_entries = _extract_atom_entries(root, source)

        terms = [t.lower() for t in query.keywords.split() if len(t.strip()) >= 2]
        if not terms:
            return raw_entries[: query.max_results]

        matched = [
            item
            for item in raw_entries
            if any(term in f"{item.title} {item.raw_text}".lower() for term in terms)
        ]
        return (matched or raw_entries)[: query.max_results]


def _clean_html_snippet(raw_html: str) -> str:
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    return " ".join(soup.get_text(" ", strip=True).split())


def _parse_pub_date(raw_date: str | None) -> datetime | None:
    if not raw_date or not raw_date.strip():
        return None
    text = raw_date.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(text)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _child_text(parent: Element, *names: str) -> str:
    for child in parent:
        local = child.tag.split("}")[-1].lower()
        if local in names and child.text:
            return child.text.strip()
    return ""


def _extract_rss_entries(root: Element, source: SourceConfig) -> list[RawScrapedItem]:
    items: list[RawScrapedItem] = []
    for elem in root.iter():
        if elem.tag.split("}")[-1].lower() != "item":
            continue
        title = _child_text(elem, "title")
        link = _child_text(elem, "link")
        desc = _clean_html_snippet(_child_text(elem, "description", "encoded", "summary"))
        pub = _parse_pub_date(_child_text(elem, "pubdate", "published", "updated"))
        if title and link:
            items.append(
                RawScrapedItem(
                    source_slug=source.slug,
                    source_name=source.name,
                    title=title,
                    url=link,
                    raw_text=desc,
                    published_at=pub,
                )
            )
    return items


def _extract_atom_entries(root: Element, source: SourceConfig) -> list[RawScrapedItem]:
    items: list[RawScrapedItem] = []
    for elem in root.iter():
        if elem.tag.split("}")[-1].lower() != "entry":
            continue
        title = _child_text(elem, "title")
        link = ""
        for child in elem:
            if child.tag.split("}")[-1].lower() == "link":
                href = child.attrib.get("href", "").strip()
                if href:
                    link = href
                    break
        summary = _clean_html_snippet(_child_text(elem, "summary", "content"))
        pub = _parse_pub_date(_child_text(elem, "published", "updated"))
        if title and link:
            items.append(
                RawScrapedItem(
                    source_slug=source.slug,
                    source_name=source.name,
                    title=title,
                    url=link,
                    raw_text=summary,
                    published_at=pub,
                )
            )
    return items
