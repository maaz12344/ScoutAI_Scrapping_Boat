"""Bounded agent implementations for Intent, Planning, Source Discovery, Analysis, and Reporting."""

from __future__ import annotations

from app.config.logging import get_logger
from app.integrations.llm.base import LLMProviderError, LLMProviderProtocol, LLMUsage
from app.integrations.llm.deterministic_provider import DeterministicFallbackLLMProvider
from app.repositories.source_repository import SourceRepositoryProtocol
from app.schemas.agents import (
    AnalysisOutput,
    ExecutionPlanOutput,
    IntentOutput,
    IntentType,
    SourceSelectionOutput,
)
from app.schemas.job import ScrapedResultRecord, ScrapingJobRecord
from app.schemas.scraping import SourceConfig
from app.schemas.user import UserPreferences
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator
from app.agents.prompts import (
    ANALYSIS_SYSTEM_INSTRUCTION,
    INTENT_SYSTEM_INSTRUCTION,
    build_fenced_analysis_prompt,
)

logger = get_logger(__name__)


class IntentAgent:
    """Interprets natural-language requests into validated IntentOutput."""

    def __init__(
        self,
        llm_provider: LLMProviderProtocol,
        model_name: str = "gemini-3.5-flash-lite",
    ) -> None:
        self._llm = llm_provider
        self._fallback = DeterministicFallbackLLMProvider()
        self._model_name = model_name

    async def run(self, user_message: str) -> tuple[IntentOutput, LLMUsage]:
        text = user_message.strip()
        if not text:
            return (
                IntentOutput(
                    intent=IntentType.CLARIFY,
                    confidence=1.0,
                    needs_clarification=True,
                    clarification_prompt="Please describe what topic, jobs, or URL you want ScoutAI to research.",
                ),
                LLMUsage(provider="deterministic", model="none"),
            )

        try:
            return await self._llm.generate_structured(
                prompt=text,
                system_instruction=INTENT_SYSTEM_INSTRUCTION,
                response_schema=IntentOutput,
                model_name=self._model_name,
                timeout_seconds=15.0,
            )
        except LLMProviderError as exc:
            logger.warning("intent_agent_fallback", reason=str(exc))
            return await self._fallback.generate_structured(
                prompt=text,
                system_instruction=INTENT_SYSTEM_INSTRUCTION,
                response_schema=IntentOutput,
            )


class PlanningAgent:
    """Deterministic policy-bounded planner turning IntentOutput into ExecutionPlanOutput."""

    def __init__(self, url_validator: URLSecurityValidator) -> None:
        self._validator = url_validator

    def build_plan(
        self,
        intent: IntentOutput,
        preferences: UserPreferences,
    ) -> ExecutionPlanOutput:
        max_results = max(1, min(50, intent.max_results or preferences.default_max_results))

        if intent.intent == IntentType.SCRAPE and intent.target_url:
            validated_url = self._validator.validate(intent.target_url)
            return ExecutionPlanOutput(
                operation_type="scrape",
                category="direct",
                target_urls=[validated_url],
                max_results=1,
            )

        if intent.intent in {IntentType.HELP, IntentType.CLARIFY, IntentType.UNSUPPORTED}:
            return ExecutionPlanOutput(
                operation_type="direct_reply",
                max_results=max_results,
            )

        op_type = "news" if intent.intent == IntentType.NEWS else "search"
        terms = [t for t in intent.keywords.split() if t.strip()]
        return ExecutionPlanOutput(
            operation_type=op_type,
            category=intent.category,
            query_terms=terms,
            max_results=max_results,
        )


class SourceDiscoveryAgent:
    """Selects permitted active scraping sources matching plan category."""

    def __init__(self, source_repo: SourceRepositoryProtocol) -> None:
        self._source_repo = source_repo

    def select_sources(self, plan: ExecutionPlanOutput) -> SourceSelectionOutput:
        if plan.operation_type == "scrape":
            return SourceSelectionOutput(
                selected_slugs=["direct_url"],
                selection_rationale="Direct URL scraping requested.",
            )
        if plan.operation_type == "direct_reply":
            return SourceSelectionOutput(selected_slugs=[], selection_rationale="No scraping needed.")

        self._source_repo.ensure_defaults()
        candidates: list[SourceConfig] = self._source_repo.list_active(category=plan.category)

        # For general/AI news, include both news RSS and Hacker News if available
        if plan.category == "news":
            all_active = self._source_repo.list_active()
            extra = [s for s in all_active if s.slug == "hackernews" and all(c.slug != s.slug for c in candidates)]
            candidates.extend(extra)

        selected = [src.slug for src in candidates]
        rationale = f"Selected {len(selected)} approved active source(s) for category={plan.category or 'all'}."
        return SourceSelectionOutput(selected_slugs=selected, selection_rationale=rationale)


class AnalysisAgent:
    """Synthesizes structured AI insights from fenced, untrusted scraped records."""

    def __init__(
        self,
        llm_provider: LLMProviderProtocol,
        model_name: str = "gemini-3.5-flash-lite",
    ) -> None:
        self._llm = llm_provider
        self._fallback = DeterministicFallbackLLMProvider()
        self._model_name = model_name

    async def summarize(
        self,
        *,
        query: str,
        results: list[ScrapedResultRecord],
    ) -> AnalysisOutput:
        if not results:
            return AnalysisOutput(
                executive_summary="No matching records were collected from configured sources.",
                is_ai_generated=False,
            )

        fenced_prompt = build_fenced_analysis_prompt(query=query, items=results)
        try:
            analysis, usage = await self._llm.generate_structured(
                prompt=fenced_prompt,
                system_instruction=ANALYSIS_SYSTEM_INSTRUCTION,
                response_schema=AnalysisOutput,
                model_name=self._model_name,
                timeout_seconds=45.0,
            )
            analysis.token_usage = usage
            return analysis
        except LLMProviderError as exc:
            logger.warning("analysis_agent_fallback", reason=str(exc))
            fallback_analysis, fallback_usage = await self._fallback.generate_structured(
                prompt=fenced_prompt,
                system_instruction=ANALYSIS_SYSTEM_INSTRUCTION,
                response_schema=AnalysisOutput,
            )
            fallback_analysis.executive_summary = (
                "AI summary temporarily unavailable; showing collected source records. "
                + fallback_analysis.executive_summary
            )
            fallback_analysis.is_ai_generated = False
            fallback_analysis.token_usage = fallback_usage
            return fallback_analysis


class ReportingAgent:
    """Formats separated AI-generated insights and source-attributed records for Telegram."""

    @staticmethod
    def format_telegram_report(
        *,
        job: ScrapingJobRecord,
        results: list[ScrapedResultRecord],
        analysis: AnalysisOutput | None = None,
        max_items: int = 8,
    ) -> list[str]:
        """Format report into <=4000 char Telegram message chunks."""
        sections: list[str] = [
            f"ScoutAI Job #{job.id} ({job.status.value})",
            f"Collected: {job.total_found} | Duplicates skipped: {job.duplicates_skipped}",
        ]
        if job.error_message:
            sections.append(f"Notice: {job.error_message}")

        summary_text = (analysis.executive_summary if analysis else job.ai_summary) or ""
        if summary_text:
            is_ai = (
                analysis.is_ai_generated
                if analysis is not None
                else bool((job.ai_insights or {}).get("is_ai_generated", True))
            )
            label = "AI-Generated Summary" if is_ai else "Collection Summary"
            sections.append(f"\n[{label}]\n{summary_text}")

        takeaways = analysis.key_takeaways if analysis else (job.ai_insights or {}).get("key_takeaways", [])
        if takeaways:
            sections.append("\n[Key Takeaways]")
            for bullet in takeaways[:5]:
                sections.append(f"- {bullet}")

        if results:
            sections.append("\n[Extracted Source Records]")
            for idx, item in enumerate(results[:max_items], start=1):
                src = item.source_name or "Source"
                ts = item.collected_at.strftime("%Y-%m-%d %H:%M UTC")
                sections.append(f"{idx}. {item.title}\n   Source: {src} | Collected: {ts}\n   {item.url}")
            if len(results) > max_items:
                sections.append(f"\n...and {len(results) - max_items} more. Use /results {job.id} to inspect.")

        full_text = "\n".join(sections)
        return _chunk_telegram_text(full_text, limit=3900)


def _chunk_telegram_text(text: str, limit: int = 3900) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return chunks
