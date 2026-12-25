"""Phase 8 Admin Dashboard, Sources, Results, Settings, and RBAC REST routes."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.dependencies import (
    get_app_settings,
    get_auth_service,
    get_current_user,
    get_job_repo,
    get_source_repo,
    get_user_repo,
)
from app.config.settings import Settings
from app.repositories.job_repository import JobRepositoryProtocol
from app.repositories.source_repository import SourceRepositoryProtocol
from app.repositories.user_repository import UserRepositoryProtocol
from app.schemas.job import ScrapedResultRecord, ScrapingJobRecord
from app.schemas.scraping import AdapterType, SourceConfig
from app.schemas.user import UserPreferences, UserProfile, UserRole
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator
from app.services.auth_service import TelegramAuthService

router = APIRouter(tags=["dashboard"])

_url_validator = URLSecurityValidator()


def require_admin(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Enforce Admin RBAC role on privileged routes."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges are required for this action.",
        )
    return current_user


class DashboardOverviewResponse(BaseModel):
    total_jobs: int
    total_results: int
    duplicates_skipped: int
    active_sources: int
    total_tokens: int
    status_breakdown: dict[str, int]
    recent_jobs: list[ScrapingJobRecord]


class SourceCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9_]+$")
    category: str = Field(default="general", min_length=2, max_length=50)
    base_url: str = Field(min_length=8, max_length=2048)
    adapter_type: AdapterType = AdapterType.RSS
    requires_js: bool = False
    rate_limit_per_min: int = Field(default=20, ge=1, le=120)


class UserAdminPatchPayload(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


@router.get("/dashboard/overview", response_model=DashboardOverviewResponse)
async def dashboard_overview(
    current_user: UserProfile = Depends(get_current_user),
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),
    source_repo: SourceRepositoryProtocol = Depends(get_source_repo),
) -> DashboardOverviewResponse:
    """Compute real overview metrics strictly from the user's stored jobs and sources."""
    jobs = job_repo.list_jobs(user_id=current_user.id, limit=100, offset=0)
    results = job_repo.list_user_results(user_id=current_user.id, limit=500)
    sources = source_repo.list_active()

    status_counts = Counter(job.status.value for job in jobs)
    duplicates = sum(job.duplicates_skipped for job in jobs)
    total_tokens = sum(
        int((job.token_usage or {}).get("total_tokens", 0))
        for job in jobs
    )
    return DashboardOverviewResponse(
        total_jobs=len(jobs),
        total_results=len(results),
        duplicates_skipped=duplicates,
        active_sources=len(sources),
        total_tokens=total_tokens,
        status_breakdown=dict(status_counts),
        recent_jobs=jobs[:8],
    )


@router.get("/results", response_model=list[ScrapedResultRecord])
async def list_collected_results(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=100, ge=1, le=300),
    current_user: UserProfile = Depends(get_current_user),
    job_repo: JobRepositoryProtocol = Depends(get_job_repo),
) -> list[ScrapedResultRecord]:
    """List collected results owned by the authenticated user with optional search filter."""
    items = job_repo.list_user_results(user_id=current_user.id, limit=limit)
    needle = q.strip().lower()
    if not needle:
        return items
    return [
        item
        for item in items
        if needle in item.title.lower()
        or needle in item.raw_excerpt.lower()
        or needle in item.source_name.lower()
    ]


@router.get("/sources", response_model=list[SourceConfig])
async def list_sources(
    _current_user: UserProfile = Depends(get_current_user),
    source_repo: SourceRepositoryProtocol = Depends(get_source_repo),
) -> list[SourceConfig]:
    """List all configured permitted scraping sources."""
    return source_repo.list_all()


@router.post("/sources", response_model=SourceConfig, status_code=status.HTTP_201_CREATED)
async def upsert_source(
    payload: SourceCreatePayload,
    _admin: UserProfile = Depends(require_admin),
    source_repo: SourceRepositoryProtocol = Depends(get_source_repo),
) -> SourceConfig:
    """Create or update a permitted public scraping source (Admin only, SSRF-validated)."""
    try:
        validated_url = _url_validator.validate(payload.base_url)
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return source_repo.upsert_source(
        SourceConfig(
            name=payload.name.strip(),
            slug=payload.slug.strip(),
            category=payload.category.strip().lower(),
            base_url=validated_url,
            adapter_type=payload.adapter_type,
            requires_js=payload.requires_js,
            is_active=True,
            rate_limit_per_min=payload.rate_limit_per_min,
        )
    )


@router.patch("/sources/{slug}/toggle", response_model=SourceConfig)
async def toggle_source(
    slug: str,
    _admin: UserProfile = Depends(require_admin),
    source_repo: SourceRepositoryProtocol = Depends(get_source_repo),
) -> SourceConfig:
    """Enable or disable a configured scraping source (Admin only)."""
    existing = source_repo.get_by_slug(slug)
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    updated = source_repo.set_active(slug, not existing.is_active)
    assert updated is not None
    return updated


@router.put("/settings/preferences", response_model=UserProfile)
async def update_my_preferences(
    prefs: UserPreferences,
    current_user: UserProfile = Depends(get_current_user),
    auth_service: TelegramAuthService = Depends(get_auth_service),
) -> UserProfile:
    """Update preferences for the authenticated user."""
    return auth_service.update_user_preferences(current_user, current_user.id, prefs)


@router.get("/integrations/status")
async def integration_status(
    _current_user: UserProfile = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Return current status of Telegram, Gemini LLM, Local Login, and bypassed Gmail OAuth."""
    return {
        "telegram": {
            "configured": settings.is_telegram_configured,
            "mode": settings.telegram_mode.value,
        },
        "llm": {
            "provider": settings.llm_provider.value,
            "configured": settings.is_llm_configured,
            "intent_model": settings.gemini_model_intent,
            "analysis_model": settings.gemini_model_analysis,
        },
        "gmail": {
            "enabled": settings.gmail_enabled,
            "configured": settings.is_gmail_configured,
            "status": "bypassed",
        },
        "local_auth": {
            "enabled": True,
        },
    }


@router.get("/admin/users", response_model=list[UserProfile])
async def list_users_admin(
    _admin: UserProfile = Depends(require_admin),
    user_repo: UserRepositoryProtocol = Depends(get_user_repo),
) -> list[UserProfile]:
    """List registered users (Admin only)."""
    return user_repo.list_users()


@router.patch("/admin/users/{user_id}", response_model=UserProfile)
async def update_user_admin(
    user_id: int,
    payload: UserAdminPatchPayload,
    admin: UserProfile = Depends(require_admin),
    user_repo: UserRepositoryProtocol = Depends(get_user_repo),
) -> UserProfile:
    """Update a user's role or activation flag (Admin only)."""
    if user_id == admin.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account.",
        )
    updated = user_repo.update_user_admin_fields(
        user_id,
        role=payload.role,
        is_active=payload.is_active,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return updated


@router.get("/admin/audit-logs")
async def list_audit_logs_admin(
    limit: int = Query(default=100, ge=1, le=500),
    _admin: UserProfile = Depends(require_admin),
    user_repo: UserRepositoryProtocol = Depends(get_user_repo),
) -> list[dict[str, Any]]:
    """Return security and operational audit records (Admin only)."""
    return user_repo.list_all_audits(limit=limit)
