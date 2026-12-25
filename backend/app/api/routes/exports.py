"""Phase 7 tenant-isolated report export REST endpoint (CSV, XLSX, JSON)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.dependencies import get_current_user, get_job_service
from app.schemas.user import UserProfile
from app.services.export_service import ExportService
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["exports"])

_export_service = ExportService()


@router.get("/{job_id}/export")
async def export_job_results(
    job_id: int,
    format: Literal["csv", "xlsx", "json"] = Query(default="csv"),
    current_user: UserProfile = Depends(get_current_user),
    job_service: JobService = Depends(get_job_service),
) -> Response:
    """Download user-owned job results as CSV, Excel (.xlsx), or JSON."""
    try:
        job, items = job_service.get_results_for_user(current_user.id, job_id=job_id, limit=500)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    artifact = _export_service.export_job(job=job, results=items, fmt=format)
    return Response(
        content=artifact.content,
        media_type=artifact.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
