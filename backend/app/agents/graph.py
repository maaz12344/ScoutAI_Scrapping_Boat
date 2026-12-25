"""Bounded LangGraph intake workflow orchestrating Intent, Planning, and Source Discovery."""

from __future__ import annotations

from typing import Any, TypedDict

from app.agents.nodes import IntentAgent, PlanningAgent, SourceDiscoveryAgent
from app.integrations.llm.base import LLMUsage
from app.repositories.source_repository import SourceRepositoryProtocol
from app.schemas.agents import (
    ExecutionPlanOutput,
    IntentOutput,
    IntentType,
    ResearchIntakeOutcome,
    SourceSelectionOutput,
)
from app.schemas.user import UserPreferences
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator


class IntakeGraphState(TypedDict, total=False):
    """Typed LangGraph state for natural-language research intake."""

    user_message: str
    preferences: UserPreferences
    step_count: int
    intent: IntentOutput
    plan: ExecutionPlanOutput
    selected_sources: SourceSelectionOutput
    token_usage: LLMUsage
    needs_clarification: bool
    direct_message: str | None


class ScoutAIAgentOrchestrator:
    """Executes the bounded LangGraph workflow for natural-language user requests."""

    def __init__(
        self,
        *,
        intent_agent: IntentAgent,
        planning_agent: PlanningAgent,
        source_discovery_agent: SourceDiscoveryAgent,
    ) -> None:
        self._intent_agent = intent_agent
        self._planning_agent = planning_agent
        self._source_agent = source_discovery_agent
        self._compiled_graph = self._try_build_langgraph()

    def _try_build_langgraph(self) -> Any:
        """Build LangGraph StateGraph when langgraph package is installed."""
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError:
            return None

        async def intent_node(state: IntakeGraphState) -> IntakeGraphState:
            intent, usage = await self._intent_agent.run(state["user_message"])
            needs_clar = bool(intent.needs_clarification or intent.intent == IntentType.CLARIFY)
            msg = intent.clarification_prompt if needs_clar else None
            return {
                "intent": intent,
                "token_usage": usage,
                "needs_clarification": needs_clar,
                "direct_message": msg,
                "step_count": state.get("step_count", 0) + 1,
            }

        def route_after_intent(state: IntakeGraphState) -> str:
            if state.get("needs_clarification"):
                return "end"
            intent = state["intent"]
            if intent.intent in {IntentType.HELP, IntentType.UNSUPPORTED}:
                return "end"
            return "plan"

        def planning_node(state: IntakeGraphState) -> IntakeGraphState:
            try:
                plan = self._planning_agent.build_plan(
                    state["intent"],
                    state.get("preferences", UserPreferences()),
                )
                return {
                    "plan": plan,
                    "step_count": state.get("step_count", 0) + 1,
                }
            except SSRFBlockedError as exc:
                return {
                    "needs_clarification": True,
                    "direct_message": f"URL rejected by security policy: {exc}",
                    "step_count": state.get("step_count", 0) + 1,
                }

        def route_after_plan(state: IntakeGraphState) -> str:
            if state.get("needs_clarification") or "plan" not in state:
                return "end"
            return "discover"

        def source_discovery_node(state: IntakeGraphState) -> IntakeGraphState:
            selection = self._source_agent.select_sources(state["plan"])
            return {
                "selected_sources": selection,
                "step_count": state.get("step_count", 0) + 1,
            }

        builder = StateGraph(IntakeGraphState)
        builder.add_node("intent", intent_node)
        builder.add_node("plan", planning_node)
        builder.add_node("discover", source_discovery_node)

        builder.add_edge(START, "intent")
        builder.add_conditional_edges("intent", route_after_intent, {"plan": "plan", "end": END})
        builder.add_conditional_edges("plan", route_after_plan, {"discover": "discover", "end": END})
        builder.add_edge("discover", END)
        return builder.compile()

    async def run_intake(
        self,
        *,
        user_message: str,
        preferences: UserPreferences,
    ) -> ResearchIntakeOutcome:
        """Run bounded intake graph (LangGraph when installed, identical state machine otherwise)."""
        initial_state: IntakeGraphState = {
            "user_message": user_message,
            "preferences": preferences,
            "step_count": 0,
            "needs_clarification": False,
            "direct_message": None,
        }

        if self._compiled_graph is not None:
            final_state: IntakeGraphState = await self._compiled_graph.ainvoke(
                initial_state,
                config={"recursion_limit": 8},
            )
        else:
            final_state = await self._run_sequential_fallback(initial_state)

        return ResearchIntakeOutcome(
            intent=final_state["intent"],
            plan=final_state.get("plan"),
            selected_sources=final_state.get("selected_sources"),
            needs_clarification=bool(final_state.get("needs_clarification", False)),
            direct_message=final_state.get("direct_message"),
            token_usage=final_state.get("token_usage", LLMUsage()),
        )

    async def _run_sequential_fallback(self, state: IntakeGraphState) -> IntakeGraphState:
        intent, usage = await self._intent_agent.run(state["user_message"])
        state["intent"] = intent
        state["token_usage"] = usage
        if intent.needs_clarification or intent.intent in {
            IntentType.CLARIFY,
            IntentType.HELP,
            IntentType.UNSUPPORTED,
        }:
            state["needs_clarification"] = True
            state["direct_message"] = intent.clarification_prompt
            return state

        try:
            plan = self._planning_agent.build_plan(intent, state["preferences"])
        except SSRFBlockedError as exc:
            state["needs_clarification"] = True
            state["direct_message"] = f"URL rejected by security policy: {exc}"
            return state

        state["plan"] = plan
        state["selected_sources"] = self._source_agent.select_sources(plan)
        return state
