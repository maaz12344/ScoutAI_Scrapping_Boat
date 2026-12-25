"""Phase 10 Semantic Search and RAG Question-Answering API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user, get_rag_service
from app.schemas.rag import (
    RagAnswerResponse,
    RagAskRequest,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from app.schemas.user import UserProfile
from app.services.rag_service import RagService

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/search", response_model=SemanticSearchResponse)
async def semantic_search_results(
    payload: SemanticSearchRequest,
    current_user: UserProfile = Depends(get_current_user),
    rag_service: RagService = Depends(get_rag_service),
) -> SemanticSearchResponse:
    """Perform semantic similarity search across the authenticated user's collected results."""
    hits = await rag_service.semantic_search(
        user_id=current_user.id,
        query=payload.query,
        top_k=payload.top_k,
    )
    return SemanticSearchResponse(query=payload.query, hits=hits)


@router.post("/ask", response_model=RagAnswerResponse)
async def ask_knowledge_base(
    payload: RagAskRequest,
    current_user: UserProfile = Depends(get_current_user),
    rag_service: RagService = Depends(get_rag_service),
) -> RagAnswerResponse:
    """Answer a question grounded in retrieved pgvector results with explicit citations."""
    return await rag_service.answer_question(
        user_id=current_user.id,
        question=payload.question,
        top_k=payload.top_k,
    )
