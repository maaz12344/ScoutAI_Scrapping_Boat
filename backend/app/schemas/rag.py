"""Schemas for Phase 10 semantic search and grounded RAG Q&A."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=6, ge=1, le=20)


class SemanticSearchHit(BaseModel):
    result_id: int
    job_id: int
    title: str
    url: str
    source_name: str
    raw_excerpt: str
    similarity: float
    collected_at: datetime


class SemanticSearchResponse(BaseModel):
    query: str
    hits: list[SemanticSearchHit] = Field(default_factory=list)


class RagAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=12)


class RagCitation(BaseModel):
    index: int
    result_id: int
    job_id: int
    title: str
    url: str
    source_name: str
    similarity: float


class RagLLMAnswer(BaseModel):
    answer: str = ""
    cited_indices: list[int] = Field(default_factory=list)
    is_ai_generated: bool = False


class RagAnswerResponse(BaseModel):
    question: str
    answer: str
    citations: list[RagCitation] = Field(default_factory=list)
    is_ai_generated: bool = False
