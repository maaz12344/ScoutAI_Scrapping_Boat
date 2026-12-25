"""Hacker News public Algolia Search API adapter."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.schemas.scraping import RawScrapedItem, ScrapeQuery, SourceConfig
from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.fetchers import HTTPXFetcher


class HackerNewsAdapter(BaseScraperAdapter):
    """Collects articles and discussions via hn.algolia.com public JSON API."""

    def __init__(self, fetcher: HTTPXFetcher) -> None:
        self._fetcher = fetcher

    async def fetch_items(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> list[RawScrapedItem]:
        endpoint = source.config.get("search_endpoint", "https://hn.algolia.com/api/v1/search_by_date")
        params: dict[str, Any] = {
            "tags": "story",
            "hitsPerPage": min(max(query.max_results, 1), 50),
        }
        if query.keywords.strip():
            params["query"] = query.keywords.strip()

        resp = await self._fetcher.fetch_text(
            endpoint,
            params=params,
            rate_limit_per_min=source.rate_limit_per_min,
        )
        payload = json.loads(resp.text)
        hits = payload.get("hits", [])

        results: list[RawScrapedItem] = []
        for hit in hits:
            object_id = str(hit.get("objectID", "")).strip()
            title = str(hit.get("title") or hit.get("story_title") or "").strip()
            url = str(
                hit.get("url")
                or hit.get("story_url")
                or (f"https://news.ycombinator.com/item?id={object_id}" if object_id else "")
            ).strip()
            if not title or not url:
                continue

            published_at = _parse_iso(hit.get("created_at"))
            excerpt = str(hit.get("story_text") or "").strip()
            if not excerpt:
                author = hit.get("author", "unknown")
                points = hit.get("points", 0)
                comments = hit.get("num_comments", 0)
                excerpt = f"Hacker News story by {author} ({points} points, {comments} comments)."

            results.append(
                RawScrapedItem(
                    source_slug=source.slug,
                    source_name=source.name,
                    title=title,
                    url=url,
                    raw_text=excerpt,
                    structured_data={
                        "author": hit.get("author"),
                        "points": hit.get("points"),
                        "num_comments": hit.get("num_comments"),
                        "hn_id": object_id,
                    },
                    published_at=published_at,
                )
            )
        return results


def _parse_iso(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
