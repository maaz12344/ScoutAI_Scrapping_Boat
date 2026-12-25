"""Deterministic HTML cleanup, URL canonicalization, hashing, and deduplication."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

from app.schemas.scraping import NormalizedResult, ProcessedResultBatch, RawScrapedItem

_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", "ref_src", "igshid")
_WHITESPACE_RE = re.compile(r"\s+")


def canonicalize_url(raw_url: str) -> str:
    """Normalize URL scheme/host, drop fragments, and strip common tracking parameters."""
    parsed = urlparse(raw_url.strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not any(k.lower().startswith(prefix) for prefix in _TRACKING_PARAM_PREFIXES)
    ]
    filtered_params.sort(key=lambda pair: (pair[0], pair[1]))
    query = urlencode(filtered_params)

    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_text(raw_text: str, max_length: int = 2000) -> str:
    """Strip residual HTML tags, unescape entities, and collapse excessive whitespace."""
    if not raw_text:
        return ""
    text = raw_text
    if "<" in text and ">" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    text = html.unescape(text)
    cleaned = _WHITESPACE_RE.sub(" ", text).strip()
    return cleaned[:max_length]


def compute_content_hash(title: str, canonical_url: str, body_text: str) -> str:
    """Compute deterministic SHA-256 content fingerprint."""
    payload = f"{title.strip().lower()}|{canonical_url}|{body_text[:500].strip().lower()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_datetime(dt: datetime | None) -> datetime | None:
    """Ensure datetime is timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DataProcessingService:
    """Cleans, normalizes, keyword-filters, and deduplicates scraped records."""

    def process_batch(
        self,
        raw_items: list[RawScrapedItem],
        *,
        source_id_map: dict[str, int | None] | None = None,
        existing_canonical_urls: set[str] | None = None,
        existing_hashes: set[str] | None = None,
        keyword_filter: str = "",
        max_results: int = 50,
    ) -> ProcessedResultBatch:
        """Process raw scraped items into deduplicated NormalizedResult items."""
        seen_urls = set(existing_canonical_urls or set())
        seen_hashes = set(existing_hashes or set())
        source_ids = source_id_map or {}
        terms = [t.lower() for t in keyword_filter.split() if len(t.strip()) >= 2]

        normalized_items: list[NormalizedResult] = []
        duplicates_skipped = 0
        filtered_out = 0

        for item in raw_items:
            clean_title = normalize_text(item.title, max_length=500)
            clean_excerpt = normalize_text(item.raw_text, max_length=2000)
            if not clean_title or not item.url.strip():
                filtered_out += 1
                continue

            if terms:
                haystack = f"{clean_title} {clean_excerpt}".lower()
                if not any(term in haystack for term in terms):
                    filtered_out += 1
                    continue

            canonical = canonicalize_url(item.url)
            content_hash = compute_content_hash(clean_title, canonical, clean_excerpt)

            if canonical in seen_urls or content_hash in seen_hashes:
                duplicates_skipped += 1
                continue

            seen_urls.add(canonical)
            seen_hashes.add(content_hash)

            normalized_items.append(
                NormalizedResult(
                    source_id=source_ids.get(item.source_slug),
                    source_slug=item.source_slug,
                    source_name=item.source_name,
                    title=clean_title,
                    url=item.url.strip(),
                    canonical_url=canonical,
                    content_hash=content_hash,
                    raw_excerpt=clean_excerpt,
                    structured_data=item.structured_data,
                    published_at=normalize_datetime(item.published_at),
                    collected_at=normalize_datetime(item.collected_at) or datetime.now(timezone.utc),
                    is_duplicate=False,
                )
            )
            if len(normalized_items) >= max_results:
                break

        return ProcessedResultBatch(
            items=normalized_items,
            duplicates_skipped=duplicates_skipped,
            filtered_out=filtered_out,
        )
