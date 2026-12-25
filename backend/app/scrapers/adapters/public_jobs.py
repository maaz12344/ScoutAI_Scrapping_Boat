"""Public job board API adapter (Remotive / Arbeitnow public JSON APIs)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

from app.schemas.scraping import RawScrapedItem, ScrapeQuery, SourceConfig
from app.scrapers.adapters.base import BaseScraperAdapter
from app.scrapers.fetchers import HTTPXFetcher


class PublicJobsAdapter(BaseScraperAdapter):
    """Collects public job listings with company, title, location, and application URL."""

    def __init__(self, fetcher: HTTPXFetcher) -> None:
        self._fetcher = fetcher

    async def fetch_items(
        self,
        source: SourceConfig,
        query: ScrapeQuery,
    ) -> list[RawScrapedItem]:
        provider = str(source.config.get("provider", "remotive")).lower()
        endpoint = str(source.config.get("api_endpoint") or source.base_url).strip()

        params: dict[str, Any] = {}
        if provider == "remotive" and query.keywords.strip():
            params["search"] = query.keywords.strip()

        resp = await self._fetcher.fetch_text(
            endpoint,
            params=params or None,
            rate_limit_per_min=source.rate_limit_per_min,
        )
        payload = json.loads(resp.text)

        if provider == "arbeitnow":
            raw_jobs = payload.get("data", [])
        else:
            raw_jobs = payload.get("jobs", [])

        terms = [t.lower() for t in query.keywords.split() if len(t.strip()) >= 2]
        collected: list[RawScrapedItem] = []

        for job in raw_jobs:
            title = str(job.get("title", "")).strip()
            company = str(job.get("company_name") or job.get("company") or "Unknown").strip()
            location = str(
                job.get("candidate_required_location") or job.get("location") or "Remote / Unspecified"
            ).strip()
            app_url = str(job.get("url") or "").strip()
            job_type = str(job.get("job_type") or (", ".join(job.get("job_types", [])) if isinstance(job.get("job_types"), list) else "")).strip()
            desc_html = str(job.get("description") or "")
            desc_text = " ".join(BeautifulSoup(desc_html, "html.parser").get_text(" ", strip=True).split())

            if not title or not app_url:
                continue

            searchable = f"{title} {company} {location} {desc_text}".lower()
            if terms and not any(term in searchable for term in terms):
                continue

            published_at = _parse_job_date(job.get("publication_date") or job.get("created_at"))
            collected.append(
                RawScrapedItem(
                    source_slug=source.slug,
                    source_name=source.name,
                    title=f"{title} — {company}",
                    url=app_url,
                    raw_text=desc_text[:1500],
                    structured_data={
                        "company": company,
                        "position": title,
                        "location": location,
                        "employment_type": job_type or "Not specified",
                        "application_url": app_url,
                        "salary": job.get("salary") or "Not specified",
                    },
                    published_at=published_at,
                )
            )
            if len(collected) >= query.max_results:
                break

        return collected


def _parse_job_date(value: object) -> datetime | None:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None
