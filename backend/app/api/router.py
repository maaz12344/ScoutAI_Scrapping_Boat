"""Top-level API router wiring."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import admin, auth, exports, health, jobs, rag, schedules, telegram

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/api/v1")
api_router.include_router(telegram.router, prefix="/api/v1")
api_router.include_router(jobs.router, prefix="/api/v1")
api_router.include_router(exports.router, prefix="/api/v1")
api_router.include_router(schedules.router, prefix="/api/v1")
api_router.include_router(rag.router, prefix="/api/v1")
api_router.include_router(admin.router, prefix="/api/v1")
