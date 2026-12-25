"""Phase 9 REST endpoints for recurring research and website change monitors."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.dependencies import get_current_user, get_job_service, get_schedule_repo
from app.database.models import ScheduledJobType
from app.repositories.schedule_repository import ScheduleRepositoryProtocol
from app.schemas.job import ScrapingJobRecord
from app.schemas.schedule import ScheduleCreateRequest, ScheduleRecord
from app.schemas.user import UserProfile
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator
from app.services.cron_utils import CronValidationError, compute_next_run, parse_cron_expression
from app.services.job_service import JobService

router = APIRouter(prefix="/schedules", tags=["schedules"])

_url_validator = URLSecurityValidator()


@router.get("", response_model=list[ScheduleRecord])
async def list_schedules(
    current_user: UserProfile = Depends(get_current_user),
    schedule_repo: ScheduleRepositoryProtocol = Depends(get_schedule_repo),
) -> list[ScheduleRecord]:
    """List recurring research and monitor schedules owned by the authenticated user."""
    return schedule_repo.list_schedules(user_id=current_user.id)


@router.post("", response_model=ScheduleRecord, status_code=status.HTTP_201_CREATED)
async def create_schedule(
    payload: ScheduleCreateRequest,
    current_user: UserProfile = Depends(get_current_user),
    schedule_repo: ScheduleRepositoryProtocol = Depends(get_schedule_repo),
) -> ScheduleRecord:
    """Create a recurring research or SSRF-validated website change monitor."""
    try:
        parse_cron_expression(payload.cron_expression)
    except CronValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    tz_name = (payload.timezone or current_user.preferences.timezone or "UTC").strip()
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid timezone '{tz_name}'.",
        ) from exc

    cleaned_target = payload.query_or_url.strip()
    if payload.job_type == ScheduledJobType.MONITOR:
        try:
            cleaned_target = _url_validator.validate(cleaned_target)
        except SSRFBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    normalized_payload = payload.model_copy(
        update={
            "name": payload.name.strip(),
            "query_or_url": cleaned_target,
            "cron_expression": payload.cron_expression.strip(),
            "timezone": tz_name,
        }
    )
    return schedule_repo.create_schedule(current_user.id, normalized_payload)


@router.patch("/{schedule_id}/toggle", response_model=ScheduleRecord)
async def toggle_schedule(
    schedule_id: int,
    current_user: UserProfile = Depends(get_current_user),
    schedule_repo: ScheduleRepositoryProtocol = Depends(get_schedule_repo),
) -> ScheduleRecord:
    """Pause or resume a user-owned schedule."""
    updated = schedule_repo.toggle_schedule(schedule_id, user_id=current_user.id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    return updated


@router.post("/{schedule_id}/run", response_model=ScrapingJobRecord, status_code=status.HTTP_202_ACCEPTED)
async def run_schedule_now(
    schedule_id: int,
    current_user: UserProfile = Depends(get_current_user),
    schedule_repo: ScheduleRepositoryProtocol = Depends(get_schedule_repo),
    job_service: JobService = Depends(get_job_service),
) -> ScrapingJobRecord:
    """Trigger immediate execution of a user-owned schedule."""
    sched = schedule_repo.get_schedule(schedule_id, user_id=current_user.id)
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

    try:
        job = job_service.submit_scheduled_job(
            current_user,
            schedule_id=sched.id,
            is_monitor=sched.job_type == ScheduledJobType.MONITOR,
            query_or_url=sched.query_or_url,
        )
    except (SSRFBlockedError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    next_run = compute_next_run(sched.cron_expression, after=now)
    schedule_repo.mark_run(sched.id, run_at=now, next_run_at=next_run)
    return job


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: int,
    current_user: UserProfile = Depends(get_current_user),
    schedule_repo: ScheduleRepositoryProtocol = Depends(get_schedule_repo),
) -> Response:
    """Delete a user-owned schedule."""
    deleted = schedule_repo.delete_schedule(schedule_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
