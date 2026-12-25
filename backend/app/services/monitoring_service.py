"""Website content change detection and diffing for Phase 9 scheduled monitors."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher, unified_diff
import hashlib


@dataclass(frozen=True)
class ContentChangeResult:
    """Outcome of comparing a newly scraped website snapshot against its baseline."""

    changed: bool
    meaningful: bool
    new_hash: str
    new_excerpt: str
    change_ratio: float
    diff_summary: str


def compute_content_change(
    *,
    previous_hash: str | None,
    previous_excerpt: str | None,
    current_text: str,
    min_change_ratio: float = 0.03,
) -> ContentChangeResult:
    """Compare normalized page text against saved baseline hash & excerpt."""
    normalized = " ".join((current_text or "").split())
    new_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    new_excerpt = normalized[:2000]

    if not previous_hash:
        return ContentChangeResult(
            changed=False,
            meaningful=False,
            new_hash=new_hash,
            new_excerpt=new_excerpt,
            change_ratio=0.0,
            diff_summary="Initial monitoring baseline captured.",
        )

    if new_hash == previous_hash:
        return ContentChangeResult(
            changed=False,
            meaningful=False,
            new_hash=new_hash,
            new_excerpt=new_excerpt,
            change_ratio=0.0,
            diff_summary="No content changes detected.",
        )

    old_text = " ".join((previous_excerpt or "").split())
    similarity = SequenceMatcher(None, old_text, new_excerpt).ratio()
    change_ratio = round(max(0.0, 1.0 - similarity), 4)
    meaningful = change_ratio >= min_change_ratio

    diff_lines = list(
        unified_diff(
            old_text.split(". "),
            new_excerpt.split(". "),
            fromfile="previous",
            tofile="current",
            lineterm="",
            n=1,
        )
    )
    preview = "\n".join(diff_lines[:12]).strip()
    summary = (
        f"Content changed (~{round(change_ratio * 100, 1)}% delta)."
        + (f"\n{preview[:500]}" if preview else "")
    )
    return ContentChangeResult(
        changed=True,
        meaningful=meaningful,
        new_hash=new_hash,
        new_excerpt=new_excerpt,
        change_ratio=change_ratio,
        diff_summary=summary,
    )
