"""Google Gemini LLM provider implementation using the google-genai SDK."""

from __future__ import annotations

import asyncio
import json
from typing import TypeVar

from pydantic import BaseModel

from app.config.logging import get_logger
from app.integrations.llm.base import LLMProviderError, LLMUsage

logger = get_logger(__name__)
SchemaT = TypeVar("SchemaT", bound=BaseModel)


class GeminiLLMProvider:
    """Calls Google Gemini (e.g., gemini-3.5-flash-lite) with strict Pydantic JSON schemas."""

    def __init__(self, api_key: str, default_model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for GeminiLLMProvider.")
        self._api_key = api_key.strip()
        self._default_model = default_model

    async def generate_structured(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_schema: type[SchemaT],
        model_name: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> tuple[SchemaT, LLMUsage]:
        target_model = model_name or self._default_model

        def _invoke_sync() -> tuple[SchemaT, LLMUsage]:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self._api_key)
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=response_schema,
            )
            response = client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            )
            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                raise LLMProviderError("Gemini returned an empty response.")

            parsed_obj = response_schema.model_validate(json.loads(raw_text))
            usage_meta = getattr(response, "usage_metadata", None)
            in_tok = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(usage_meta, "candidates_token_count", 0) or 0)
            tot_tok = int(getattr(usage_meta, "total_token_count", in_tok + out_tok) or 0)

            return parsed_obj, LLMUsage(
                provider="gemini",
                model=target_model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
            )

        try:
            return await asyncio.wait_for(asyncio.to_thread(_invoke_sync), timeout=timeout_seconds)
        except Exception as exc:
            detail = str(exc) or repr(exc)
            logger.warning("gemini_call_failed", model=target_model, error=detail)
            raise LLMProviderError(f"Gemini request failed: {detail}") from exc

    async def embed_texts(
        self,
        texts: list[str],
        *,
        model_name: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> list[list[float]]:
        """Generate 768-dimension normalized embeddings via gemini-embedding-2."""
        if not texts:
            return []
        target_model = model_name or "gemini-embedding-2"

        def _embed_sync() -> list[list[float]]:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self._api_key)
            response = client.models.embed_content(
                model=target_model,
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=768),
            )
            vectors: list[list[float]] = []
            for emb in getattr(response, "embeddings", []) or []:
                vals = [float(v) for v in (getattr(emb, "values", []) or [])]
                if len(vals) < 768:
                    vals.extend([0.0] * (768 - len(vals)))
                vectors.append(vals[:768])
            if len(vectors) != len(texts):
                raise LLMProviderError("Gemini embedding count mismatch.")
            return vectors

        try:
            return await asyncio.wait_for(asyncio.to_thread(_embed_sync), timeout=timeout_seconds)
        except Exception as exc:
            detail = str(exc) or repr(exc)
            logger.warning("gemini_embedding_failed", model=target_model, error=detail)
            raise LLMProviderError(f"Gemini embedding request failed: {detail}") from exc
