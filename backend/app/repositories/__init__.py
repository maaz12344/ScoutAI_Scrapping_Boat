"""Data access repositories."""

from app.repositories.job_repository import (
    InMemoryJobRepository,
    JobRepositoryProtocol,
    SQLAlchemyJobRepository,
)
from app.repositories.source_repository import (
    InMemorySourceRepository,
    SourceRepositoryProtocol,
    SQLAlchemySourceRepository,
)
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.repositories.user_repository import InMemoryUserRepository, UserRepositoryProtocol

__all__ = [
    "InMemoryJobRepository",
    "InMemorySourceRepository",
    "InMemoryUserRepository",
    "JobRepositoryProtocol",
    "SQLAlchemyJobRepository",
    "SQLAlchemySourceRepository",
    "SQLAlchemyUserRepository",
    "SourceRepositoryProtocol",
    "UserRepositoryProtocol",
]
