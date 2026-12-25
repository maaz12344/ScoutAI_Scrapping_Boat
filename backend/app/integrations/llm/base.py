"""LLM provider protocol, usage DTOs, and factory."""

from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel, Field

from app.config.settings import LLMProvider as LLMProviderEnum
from app.config.settings import Settings

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMUsage(BaseModel):
    """Token accounting metadata for an LLM call."""

    provider: str = "gemini"
    model: str = "gemini-3.5-flash-lite"
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class LLMProviderError(RuntimeError):
    """Raised when an upstream LLM provider call fails."""


class LLMProviderProtocol(Protocol):
    """Structured JSON generation and embedding contract implemented by Gemini and fallback providers."""

    async def generate_structured(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_schema: type[SchemaT],
        model_name: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> tuple[SchemaT, LLMUsage]:
        ...

    async def embed_texts(
        self,
        texts: list[str],
        *,
        model_name: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> list[list[float]]:
        ...


def build_llm_provider(settings: Settings) -> LLMProviderProtocol:
    """Instantiate the configured LLM provider or deterministic fallback if unconfigured."""
    from app.integrations.llm.deterministic_provider import DeterministicFallbackLLMProvider
    from app.integrations.llm.gemini_provider import GeminiLLMProvider

    if settings.llm_provider == LLMProviderEnum.GEMINI and settings.is_llm_configured:
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            default_model=settings.gemini_model_analysis,
        )
    return DeterministicFallbackLLMProvider()
