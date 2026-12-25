"""Unit tests for Phase 3 SQLAlchemy schema metadata and tenant-isolated repositories."""

from __future__ import annotations

from app.database.base import Base
from app.database.models import JobType
from app.repositories.job_repository import InMemoryJobRepository
from app.schemas.job import JobCreateRequest
from app.schemas.scraping import NormalizedResult


def test_all_eight_core_tables_are_registered_in_metadata() -> None:
    expected_tables = {
        "users",
        "scraping_sources",
        "scraping_jobs",
        "scraped_results",
        "user_integrations",
        "scheduled_jobs",
        "notifications",
        "audit_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))

    results_table = Base.metadata.tables["scraped_results"]
    constraint_names = {c.name for c in results_table.constraints}
    assert "uq_results_job_canonical" in constraint_names
    assert "uq_results_job_hash" in constraint_names


def test_job_repository_enforces_user_isolation_and_dedup() -> None:
    repo = InMemoryJobRepository()
    job_user1 = repo.create_job(JobCreateRequest(user_id=1, job_type=JobType.SEARCH, query_text="ai"))
    job_user2 = repo.create_job(JobCreateRequest(user_id=2, job_type=JobType.SEARCH, query_text="ml"))

    # User 2 must not see User 1's job
    assert repo.get_job(job_user1.id, user_id=2) is None
    assert repo.get_job(job_user1.id, user_id=1) is not None
    assert [j.id for j in repo.list_jobs(user_id=2)] == [job_user2.id]

    item = NormalizedResult(
        source_id=1,
        source_slug="hackernews",
        source_name="Hacker News",
        title="AI Post",
        url="https://example.com/post",
        canonical_url="https://example.com/post",
        content_hash="a" * 64,
        raw_excerpt="Summary text",
    )
    saved = repo.save_results(job_id=job_user1.id, user_id=1, items=[item, item])
    assert len(saved) == 1
    assert repo.list_results(job_id=job_user1.id, user_id=2) == []
