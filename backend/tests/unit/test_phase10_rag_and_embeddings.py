"""Unit & API integration tests for Phase 10 RAG embeddings, citations, and tenant isolation."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.database.models import JobType
from app.integrations.llm.deterministic_provider import DeterministicFallbackLLMProvider
from app.main import create_app
from app.repositories.embedding_repository import InMemoryEmbeddingRepository
from app.repositories.job_repository import InMemoryJobRepository
from app.repositories.user_repository import InMemoryUserRepository
from app.schemas.job import JobCreateRequest, ScrapedResultInput


class _FakeDispatcher:
    def enqueue_scraping_job(self, job_id: int) -> str:
        return f"task-{job_id}"

    def revoke_job(self, job_id: int, celery_task_id: str | None) -> None:
        return None


def test_phase10_rag_search_qa_citations_and_tenant_isolation(phase1_settings: Settings) -> None:
    user_repo = InMemoryUserRepository()
    job_repo = InMemoryJobRepository()
    embedding_repo = InMemoryEmbeddingRepository()

    app = create_app(
        phase1_settings,
        user_repo=user_repo,
        job_repo=job_repo,
        embedding_repo=embedding_repo,
        dispatcher=_FakeDispatcher(),
        llm_provider=DeterministicFallbackLLMProvider(),
    )
    client = TestClient(app)

    alice_tok = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={"email": "alice@scoutai.local", "password": "AdminPassword!2026"},
    ).json()["access_token"]
    bob_tok = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@scoutai.local", "password": "UserPassword!2026"},
    ).json()["access_token"]

    alice_id = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {alice_tok}"}
    ).json()["id"]
    bob_id = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {bob_tok}"}
    ).json()["id"]

    job_a = job_repo.create_job(JobCreateRequest(user_id=alice_id, job_type=JobType.SEARCH, query_text="rust"))
    saved_a = job_repo.save_results(
        job_id=job_a.id,
        user_id=alice_id,
        items=[
            ScrapedResultInput(
                source_name="Remotive",
                title="Senior Rust Distributed Engineer",
                url="https://example.com/alice-rust",
                canonical_url="https://example.com/alice-rust",
                content_hash="hash-alice-1",
                raw_excerpt="Alice confidential salary research on Rust distributed storage.",
            )
        ],
    )

    job_b = job_repo.create_job(JobCreateRequest(user_id=bob_id, job_type=JobType.SEARCH, query_text="baking"))
    saved_b = job_repo.save_results(
        job_id=job_b.id,
        user_id=bob_id,
        items=[
            ScrapedResultInput(
                source_name="BBC Tech",
                title="Sourdough Bakery Automation",
                url="https://example.com/bob-bread",
                canonical_url="https://example.com/bob-bread",
                content_hash="hash-bob-1",
                raw_excerpt="Bob collected baking temperatures for artisan loaves.",
            )
        ],
    )

    asyncio.run(app.state.rag_service.index_results(user_id=alice_id, job_id=job_a.id, results=saved_a))
    asyncio.run(app.state.rag_service.index_results(user_id=bob_id, job_id=job_b.id, results=saved_b))

    # Semantic search strict tenant isolation
    alice_search = client.post(
        "/api/v1/rag/search",
        headers={"Authorization": f"Bearer {alice_tok}"},
        json={"query": "Rust distributed storage", "top_k": 5},
    )
    assert alice_search.status_code == 200
    hits_a = alice_search.json()["hits"]
    assert len(hits_a) == 1
    assert hits_a[0]["url"] == "https://example.com/alice-rust"

    bob_search = client.post(
        "/api/v1/rag/search",
        headers={"Authorization": f"Bearer {bob_tok}"},
        json={"query": "Rust distributed storage", "top_k": 5},
    )
    assert bob_search.status_code == 200
    hits_b = bob_search.json()["hits"]
    assert len(hits_b) == 1
    assert hits_b[0]["url"] == "https://example.com/bob-bread"

    # Grounded RAG Q&A returns answer and verified citations only from Alice's tenant
    ask_res = client.post(
        "/api/v1/rag/ask",
        headers={"Authorization": f"Bearer {alice_tok}"},
        json={"question": "What Rust roles did we collect?", "top_k": 4},
    )
    assert ask_res.status_code == 200
    body = ask_res.json()
    assert "Senior Rust Distributed Engineer" in body["answer"]
    assert len(body["citations"]) == 1
    assert body["citations"][0]["url"] == "https://example.com/alice-rust"
