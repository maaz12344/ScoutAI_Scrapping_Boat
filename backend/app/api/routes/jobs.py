"""Tenant-isolated scraping job REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.agents.graph import ScoutAIAgentOrchestrator
from app.api.dependencies import (
    get_agent_orchestrator,
    get_current_telegram_user,
    get_job_service,
)
from app.schemas.job import ScrapedResultRecord, ScrapingJobRecord
from app.schemas.user import UserProfile
from app.scrapers.url_validator import SSRFBlockedError
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


class SearchJobPayload(BaseModel):
    keywords: str = Field(min_length=1, max_length=300)
    category: str | None = Field(default=None, max_length=50)
    max_results: int | None = Field(default=None, ge=1, le=50)


class ScrapeUrlPayload(BaseModel):
    url: str = Field(min_length=4, max_length=2048)
    requires_js: bool = False


class NaturalLanguageResearchPayload(BaseModel):
    prompt: str = Field(min_length=2, max_length=1000)


class NaturalLanguageResearchResponse(BaseModel):
    message: str
    job: ScrapingJobRecord | None = None


@router.post(
    "/research",
    response_model=NaturalLanguageResearchResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_natural_language_research(
    payload: NaturalLanguageResearchPayload,
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
    orchestrator: ScoutAIAgentOrchestrator = Depends(get_agent_orchestrator),
) -> NaturalLanguageResearchResponse:
    """Interpret a natural-language research request via LangGraph and enqueue a job."""
    job, message = await job_service.submit_natural_language_request(
        current_user,
        text=payload.prompt,
        orchestrator=orchestrator,
    )
    return NaturalLanguageResearchResponse(message=message, job=job)


@router.post("/search", response_model=ScrapingJobRecord, status_code=status.HTTP_202_ACCEPTED)
async def create_search_job(
    payload: SearchJobPayload,
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> ScrapingJobRecord:
    """Create and enqueue a permitted multi-source search job."""
    try:
        return job_service.submit_search_job(
            current_user,
            keywords=payload.keywords,
            category=payload.category,
            max_results=payload.max_results,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/scrape", response_model=ScrapingJobRecord, status_code=status.HTTP_202_ACCEPTED)
async def create_scrape_job(
    payload: ScrapeUrlPayload,
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> ScrapingJobRecord:
    """Validate URL against SSRF policy and enqueue a scrape job."""
    try:
        return job_service.submit_scrape_url_job(
            current_user,
            url=payload.url,
            requires_js=payload.requires_js,
        )
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=list[ScrapingJobRecord])
async def list_jobs(
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> list[ScrapingJobRecord]:
    """List jobs belonging to the authenticated user."""
    return job_service.list_user_history(current_user.id, limit=limit, offset=offset)


@router.get("/{job_id}", response_model=ScrapingJobRecord)
async def get_job(
    job_id: int,
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> ScrapingJobRecord:
    """Fetch a specific job owned by the authenticated user."""
    try:
        return job_service.get_job_for_user(current_user.id, job_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{job_id}/results", response_model=list[ScrapedResultRecord])
async def get_job_results(
    job_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> list[ScrapedResultRecord]:
    """Fetch deduplicated results for a job owned by the authenticated user."""
    try:
        _, items = job_service.get_results_for_user(current_user.id, job_id, limit=limit)
        return items
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{job_id}/cancel", response_model=ScrapingJobRecord)
async def cancel_job(
    job_id: int,
    current_user: UserProfile = Depends(get_current_telegram_user),
    job_service: JobService = Depends(get_job_service),
) -> ScrapingJobRecord:
    """Cancel a queued or running job owned by the authenticated user."""
    try:
        return job_service.cancel_job_for_user(current_user.id, job_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
