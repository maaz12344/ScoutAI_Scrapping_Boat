"""Tenant-isolated pgvector & in-memory embedding repository for Phase 10 RAG."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ResultEmbedding, ScrapedResult
from app.schemas.job import ScrapedResultRecord
from app.schemas.rag import SemanticSearchHit
from app.services.vector_math import cosine_similarity


@dataclass(frozen=True)
class StoredEmbeddingItem:
    user_id: int
    job_id: int
    result_id: int
    title: str
    url: str
    source_name: str
    raw_excerpt: str
    collected_at: datetime
    embedding: list[float]


class EmbeddingRepositoryProtocol(Protocol):
    """Repository interface strictly enforcing user_id isolation on vector search."""

    def upsert_embeddings(
        self,
        *,
        user_id: int,
        job_id: int,
        results: list[ScrapedResultRecord],
        vectors: list[list[float]],
        model_name: str,
    ) -> int:
        ...

    def search_similar(
        self,
        *,
        user_id: int,
        query_vector: list[float],
        top_k: int = 6,
    ) -> list[SemanticSearchHit]:
        ...


class InMemoryEmbeddingRepository:
    """In-memory cosine-similarity embedding repository enforcing user_id isolation."""

    def __init__(self) -> None:
        self._items: dict[int, StoredEmbeddingItem] = {}

    def upsert_embeddings(
        self,
        *,
        user_id: int,
        job_id: int,
        results: list[ScrapedResultRecord],
        vectors: list[list[float]],
        model_name: str,
    ) -> int:
        count = 0
        for rec, vec in zip(results, vectors):
            self._items[rec.id] = StoredEmbeddingItem(
                user_id=user_id,
                job_id=job_id,
                result_id=rec.id,
                title=rec.title,
                url=rec.url,
                source_name=rec.source_name,
                raw_excerpt=rec.raw_excerpt,
                collected_at=rec.collected_at,
                embedding=list(vec),
            )
            count += 1
        return count

    def search_similar(
        self,
        *,
        user_id: int,
        query_vector: list[float],
        top_k: int = 6,
    ) -> list[SemanticSearchHit]:
        scored: list[SemanticSearchHit] = []
        for item in self._items.values():
            if item.user_id != user_id:
                continue
            sim = cosine_similarity(query_vector, item.embedding)
            scored.append(
                SemanticSearchHit(
                    result_id=item.result_id,
                    job_id=item.job_id,
                    title=item.title,
                    url=item.url,
                    source_name=item.source_name,
                    raw_excerpt=item.raw_excerpt,
                    similarity=sim,
                    collected_at=item.collected_at,
                )
            )
        scored.sort(key=lambda h: h.similarity, reverse=True)
        return scored[:top_k]


class SQLAlchemyEmbeddingRepository:
    """PostgreSQL + pgvector embedding repository strictly filtered by user_id."""

    def __init__(self, session: Session, *, auto_commit: bool = False) -> None:
        self._session = session
        self._auto_commit = auto_commit

    def _persist(self) -> None:
        if self._auto_commit:
            self._session.commit()
        else:
            self._session.flush()

    def upsert_embeddings(
        self,
        *,
        user_id: int,
        job_id: int,
        results: list[ScrapedResultRecord],
        vectors: list[list[float]],
        model_name: str,
    ) -> int:
        count = 0
        for rec, vec in zip(results, vectors):
            doc_text = f"{rec.title}\n{rec.raw_excerpt}"[:4000]
            existing = self._session.scalar(
                select(ResultEmbedding).where(
                    ResultEmbedding.result_id == rec.id,
                    ResultEmbedding.user_id == user_id,
                )
            )
            if existing is not None:
                existing.embedding = list(vec)
                existing.model_name = model_name
                existing.document_text = doc_text
            else:
                self._session.add(
                    ResultEmbedding(
                        user_id=user_id,
                        job_id=job_id,
                        result_id=rec.id,
                        model_name=model_name,
                        document_text=doc_text,
                        embedding=list(vec),
                        created_at=datetime.now(timezone.utc),
                    )
                )
            count += 1
        self._persist()
        return count

    def search_similar(
        self,
        *,
        user_id: int,
        query_vector: list[float],
        top_k: int = 6,
    ) -> list[SemanticSearchHit]:
        distance_expr = ResultEmbedding.embedding.cosine_distance(query_vector)
        stmt = (
            select(ResultEmbedding, ScrapedResult, distance_expr.label("distance"))
            .join(ScrapedResult, ScrapedResult.id == ResultEmbedding.result_id)
            .where(
                ResultEmbedding.user_id == user_id,
                ScrapedResult.user_id == user_id,
            )
            .order_by(distance_expr)
            .limit(top_k)
        )
        hits: list[SemanticSearchHit] = []
        for _emb, res, dist in self._session.execute(stmt):
            structured = dict(res.structured_data or {})
            similarity = round(max(0.0, min(1.0, 1.0 - float(dist))), 6)
            hits.append(
                SemanticSearchHit(
                    result_id=res.id,
                    job_id=res.job_id,
                    title=res.title,
                    url=res.url,
                    source_name=str(structured.get("source_name", "")),
                    raw_excerpt=res.raw_excerpt,
                    similarity=similarity,
                    collected_at=res.collected_at,
                )
            )
        return hits
