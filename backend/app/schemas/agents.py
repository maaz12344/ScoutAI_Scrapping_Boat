"""Pydantic v2 structured schemas for LangGraph agents."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from app.integrations.llm.base import LLMUsage


class IntentType(str, Enum):
    """Supported user intents recognized by IntentAgent."""

    SEARCH = "search"
    NEWS = "news"
    SCRAPE = "scrape"
    STATUS = "status"
    RESULTS = "results"
    HISTORY = "history"
    HELP = "help"
    CLARIFY = "clarify"
    UNSUPPORTED = "unsupported"


class IntentOutput(BaseModel):
    """Structured classification output from IntentAgent."""

    intent: IntentType
    keywords: str = ""
    target_url: str | None = None
    category: Literal["tech", "news", "jobs", "direct"] | None = None
    max_results: int = Field(default=10, ge=1, le=50)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    needs_clarification: bool = False
    clarification_prompt: str | None = None


class ExecutionPlanOutput(BaseModel):
    """Bounded execution plan produced by PlanningAgent."""

    operation_type: Literal["search", "news", "scrape", "direct_reply"]
    category: str | None = None
    query_terms: list[str] = Field(default_factory=list)
    target_urls: list[str] = Field(default_factory=list)
    source_slugs: list[str] = Field(default_factory=list)
    max_results: int = Field(default=10, ge=1, le=50)
    requires_js: bool = False
    delivery_channels: list[Literal["telegram"]] = Field(default_factory=lambda: ["telegram"])


class SourceSelectionOutput(BaseModel):
    """Approved sources chosen by SourceDiscoveryAgent."""

    selected_slugs: list[str] = Field(default_factory=list)
    selection_rationale: str = ""


class ItemInsight(BaseModel):
    """Single item takeaway produced by AnalysisAgent."""

    title: str
    takeaway: str


class AnalysisOutput(BaseModel):
    """Structured summary & insights separated from raw scraped facts."""

    executive_summary: str
    key_takeaways: list[str] = Field(default_factory=list)
    source_highlights: list[ItemInsight] = Field(default_factory=list)
    trend_notes: str | None = None
    is_ai_generated: bool = True
    token_usage: LLMUsage = Field(default_factory=LLMUsage)


class ResearchIntakeOutcome(BaseModel):
    """End result of running the bounded intake graph on a natural-language request."""

    intent: IntentOutput
    plan: ExecutionPlanOutput | None = None
    selected_sources: SourceSelectionOutput | None = None
    needs_clarification: bool = False
    direct_message: str | None = None
    token_usage: LLMUsage = Field(default_factory=LLMUsage)
