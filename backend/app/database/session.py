"""Async and sync SQLAlchemy session factories."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings, get_settings


def create_async_db_engine(settings: Settings | None = None) -> AsyncEngine:
    """Create an async SQLAlchemy engine for FastAPI and async workers."""
    cfg = settings or get_settings()
    return create_async_engine(cfg.database_url, echo=cfg.database_echo, pool_pre_ping=True)


def create_sync_db_engine(settings: Settings | None = None) -> Engine:
    """Create a sync SQLAlchemy engine for Alembic and Celery workers."""
    cfg = settings or get_settings()
    return create_engine(cfg.sync_database_url, echo=cfg.database_echo, pool_pre_ping=True)


def create_async_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return async sessionmaker bound to engine."""
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def create_sync_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return sync sessionmaker bound to engine."""
    return sessionmaker(engine, expire_on_commit=False, class_=Session)


async def get_async_session(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield an async session with rollback on error."""
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@contextmanager
def sync_session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Context manager for synchronous Celery worker database transactions."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
