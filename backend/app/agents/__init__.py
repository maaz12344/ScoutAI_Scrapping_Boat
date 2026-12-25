"""LangGraph AI agents and orchestration package."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.agents.graph import ScoutAIAgentOrchestrator
    from app.agents.nodes import (
        AnalysisAgent,
        IntentAgent,
        PlanningAgent,
        ReportingAgent,
        SourceDiscoveryAgent,
    )
    from app.agents.prompts import build_fenced_analysis_prompt, sanitize_untrusted_text

__all__ = [
    "AnalysisAgent",
    "IntentAgent",
    "PlanningAgent",
    "ReportingAgent",
    "ScoutAIAgentOrchestrator",
    "SourceDiscoveryAgent",
    "build_fenced_analysis_prompt",
    "sanitize_untrusted_text",
]


def __getattr__(name: str) -> Any:
    if name == "ScoutAIAgentOrchestrator":
        from app.agents.graph import ScoutAIAgentOrchestrator

        return ScoutAIAgentOrchestrator
    if name in {
        "AnalysisAgent",
        "IntentAgent",
        "PlanningAgent",
        "ReportingAgent",
        "SourceDiscoveryAgent",
    }:
        from app.agents import nodes

        return getattr(nodes, name)
    if name in {"build_fenced_analysis_prompt", "sanitize_untrusted_text"}:
        from app.agents import prompts

        return getattr(prompts, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
