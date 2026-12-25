"""Deterministic heuristic LLM fallback for offline tests and API outages."""

from __future__ import annotations

import hashlib
import math
import re
from typing import TypeVar

from pydantic import BaseModel

from app.integrations.llm.base import LLMUsage

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_URL_RE = re.compile(r"https?://[^\s]+", re.IGNORECASE)
_COUNT_RE = re.compile(r"\b(\d{1,2})\b")
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


class DeterministicFallbackLLMProvider:
    """Rule-based fallback producing valid Pydantic schemas and deterministic vectors offline."""

    async def generate_structured(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_schema: type[SchemaT],
        model_name: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> tuple[SchemaT, LLMUsage]:
        schema_name = response_schema.__name__
        usage = LLMUsage(provider="deterministic_fallback", model="heuristic-v1")

        if schema_name == "IntentOutput":
            payload = self._heuristic_intent(prompt)
            return response_schema.model_validate(payload), usage

        if schema_name == "AnalysisOutput":
            payload = self._heuristic_analysis(prompt)
            return response_schema.model_validate(payload), usage

        if schema_name == "RagLLMAnswer":
            payload = self._heuristic_rag_answer(prompt)
            return response_schema.model_validate(payload), usage

        return response_schema.model_validate({}), usage

    async def embed_texts(
        self,
        texts: list[str],
        *,
        model_name: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> list[list[float]]:
        """Produce deterministic 768-dim L2-normalized feature-hashed vectors."""
        return [self._hash_embed(text) for text in texts]

    @staticmethod
    def _hash_embed(text: str, dims: int = 768) -> list[float]:
        vec = [0.0] * dims
        tokens = _TOKEN_RE.findall((text or "").lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % dims
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]

    @staticmethod
    def _heuristic_intent(prompt: str) -> dict[str, object]:
        lowered = prompt.lower()
        url_match = _URL_RE.search(prompt)
        if url_match and any(w in lowered for w in ("scrape", "extract", "fetch", "read", "summarize")):
            return {
                "intent": "scrape",
                "keywords": "",
                "target_url": url_match.group(0),
                "category": "direct",
                "max_results": 1,
                "confidence": 0.9,
                "needs_clarification": False,
            }

        count_match = _COUNT_RE.search(prompt)
        max_results = max(1, min(50, int(count_match.group(1)))) if count_match else 10

        category: str | None = None
        if any(w in lowered for w in ("job", "jobs", "hiring", "developer", "engineer", "career")):
            category = "jobs"
        elif any(w in lowered for w in ("news", "article", "articles", "headline", "headlines")):
            category = "news"

        cleaned_keywords = _COUNT_RE.sub("", prompt)
        for filler in (
            "find",
            "search",
            "latest",
            "articles",
            "article",
            "about",
            "please",
            "get me",
            "collect",
            "the",
        ):
            cleaned_keywords = re.sub(rf"\b{filler}\b", " ", cleaned_keywords, flags=re.IGNORECASE)
        keywords = " ".join(cleaned_keywords.split()).strip() or prompt.strip()

        return {
            "intent": "news" if category == "news" else "search",
            "keywords": keywords[:200],
            "target_url": None,
            "category": category,
            "max_results": max_results,
            "confidence": 0.78,
            "needs_clarification": False,
        }

    @staticmethod
    def _heuristic_analysis(prompt: str) -> dict[str, object]:
        titles = re.findall(r"Title:\s*(.+)", prompt)
        top_titles = [t.strip() for t in titles[:3] if t.strip()]
        summary = (
            f"Collected {len(titles)} source record(s)."
            + (f" Top items include: {'; '.join(top_titles)}." if top_titles else "")
        )
        return {
            "executive_summary": summary,
            "key_takeaways": [f"Source item: {t}" for t in top_titles],
            "source_highlights": [],
            "trend_notes": "Generated via deterministic fallback (Gemini API key not active or unavailable).",
            "is_ai_generated": False,
        }

    @staticmethod
    def _heuristic_rag_answer(prompt: str) -> dict[str, object]:
        titles = re.findall(r"Title:\s*(.+)", prompt)
        excerpts = re.findall(r"Excerpt:\s*(.+)", prompt)
        cited_indices = list(range(1, min(len(titles), 3) + 1))
        snippets = [
            f"[{idx}] {titles[idx - 1].strip()}: {excerpts[idx - 1].strip()[:180]}"
            for idx in cited_indices
            if idx - 1 < len(excerpts)
        ]
        answer = (
            "Based on your collected research records:\n" + "\n".join(snippets)
            if snippets
            else "No relevant collected records matched your question yet."
        )
        return {
            "answer": answer,
            "cited_indices": cited_indices,
            "is_ai_generated": False,
        }
