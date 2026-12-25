"""Domain services package."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.services.auth_service import TelegramAuthService
    from app.services.export_service import ExportService
    from app.services.job_service import CeleryTaskDispatcher, JobService, TaskDispatcherProtocol
    from app.services.local_auth_service import LocalAuthService
    from app.services.processing import DataProcessingService

__all__ = [
    "CeleryTaskDispatcher",
    "DataProcessingService",
    "ExportService",
    "JobService",
    "LocalAuthService",
    "TaskDispatcherProtocol",
    "TelegramAuthService",
]


def __getattr__(name: str) -> Any:
    if name == "TelegramAuthService":
        from app.services.auth_service import TelegramAuthService

        return TelegramAuthService
    if name == "LocalAuthService":
        from app.services.local_auth_service import LocalAuthService

        return LocalAuthService
    if name == "ExportService":
        from app.services.export_service import ExportService

        return ExportService
    if name == "DataProcessingService":
        from app.services.processing import DataProcessingService

        return DataProcessingService
    if name in {"CeleryTaskDispatcher", "JobService", "TaskDispatcherProtocol"}:
        from app.services import job_service

        return getattr(job_service, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
