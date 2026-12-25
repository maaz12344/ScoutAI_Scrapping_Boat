"""Source repository protocol, in-memory store, and SQLAlchemy implementation."""

from __future__ import annotations

from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ScrapingSource
from app.schemas.scraping import SourceConfig
from app.scrapers.adapters.registry import build_default_sources


class SourceRepositoryProtocol(Protocol):
    """Access interface for permitted scraping sources."""

    def list_active(self, category: str | None = None) -> list[SourceConfig]:
        ...

    def list_all(self) -> list[SourceConfig]:
        ...

    def get_by_slug(self, slug: str) -> SourceConfig | None:
        ...

    def upsert_source(self, source: SourceConfig) -> SourceConfig:
        ...

    def set_active(self, slug: str, is_active: bool) -> SourceConfig | None:
        ...

    def ensure_defaults(self) -> None:
        ...


class InMemorySourceRepository:
    """In-memory source repository seeded with starter permitted public sources."""

    def __init__(self, sources: list[SourceConfig] | None = None) -> None:
        self._sources = list(sources if sources is not None else build_default_sources())

    def list_active(self, category: str | None = None) -> list[SourceConfig]:
        active = [src for src in self._sources if src.is_active]
        if category:
            cat = category.lower()
            filtered = [src for src in active if src.category.lower() == cat]
            return filtered or active
        return active

    def list_all(self) -> list[SourceConfig]:
        self.ensure_defaults()
        return list(self._sources)

    def get_by_slug(self, slug: str) -> SourceConfig | None:
        for src in self._sources:
            if src.slug == slug:
                return src
        return None

    def upsert_source(self, source: SourceConfig) -> SourceConfig:
        for idx, existing in enumerate(self._sources):
            if existing.slug == source.slug:
                updated = source.model_copy(update={"id": existing.id})
                self._sources[idx] = updated
                return updated
        next_id = max((s.id or 0 for s in self._sources), default=0) + 1
        created = source.model_copy(update={"id": next_id})
        self._sources.append(created)
        return created

    def set_active(self, slug: str, is_active: bool) -> SourceConfig | None:
        for idx, existing in enumerate(self._sources):
            if existing.slug == slug:
                updated = existing.model_copy(update={"is_active": is_active})
                self._sources[idx] = updated
                return updated
        return None

    def ensure_defaults(self) -> None:
        if not self._sources:
            self._sources = build_default_sources()


class SQLAlchemySourceRepository:
    """PostgreSQL source repository backed by SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_active(self, category: str | None = None) -> list[SourceConfig]:
        stmt = select(ScrapingSource).where(ScrapingSource.is_active.is_(True))
        if category:
            cat_stmt = stmt.where(ScrapingSource.category == category.lower())
            rows = list(self._session.scalars(cat_stmt))
            if rows:
                return [self._to_dto(row) for row in rows]
        rows = list(self._session.scalars(stmt))
        return [self._to_dto(row) for row in rows]

    def list_all(self) -> list[SourceConfig]:
        self.ensure_defaults()
        rows = list(self._session.scalars(select(ScrapingSource).order_by(ScrapingSource.id)))
        return [self._to_dto(row) for row in rows]

    def get_by_slug(self, slug: str) -> SourceConfig | None:
        row = self._session.scalar(select(ScrapingSource).where(ScrapingSource.slug == slug))
        return self._to_dto(row) if row is not None else None

    def upsert_source(self, source: SourceConfig) -> SourceConfig:
        row = self._session.scalar(select(ScrapingSource).where(ScrapingSource.slug == source.slug))
        if row is None:
            row = ScrapingSource(
                name=source.name,
                slug=source.slug,
                category=source.category,
                base_url=source.base_url,
                adapter_type=source.adapter_type,
                requires_js=source.requires_js,
                is_active=source.is_active,
                rate_limit_per_min=source.rate_limit_per_min,
                config=dict(source.config),
            )
            self._session.add(row)
        else:
            row.name = source.name
            row.category = source.category
            row.base_url = source.base_url
            row.adapter_type = source.adapter_type
            row.requires_js = source.requires_js
            row.is_active = source.is_active
            row.rate_limit_per_min = source.rate_limit_per_min
            row.config = dict(source.config)
        self._session.flush()
        return self._to_dto(row)

    def set_active(self, slug: str, is_active: bool) -> SourceConfig | None:
        row = self._session.scalar(select(ScrapingSource).where(ScrapingSource.slug == slug))
        if row is None:
            return None
        row.is_active = is_active
        self._session.flush()
        return self._to_dto(row)

    def ensure_defaults(self) -> None:
        for default_src in build_default_sources():
            existing = self._session.scalar(
                select(ScrapingSource).where(ScrapingSource.slug == default_src.slug)
            )
            if existing is None:
                self._session.add(
                    ScrapingSource(
                        name=default_src.name,
                        slug=default_src.slug,
                        category=default_src.category,
                        base_url=default_src.base_url,
                        adapter_type=default_src.adapter_type,
                        requires_js=default_src.requires_js,
                        is_active=default_src.is_active,
                        rate_limit_per_min=default_src.rate_limit_per_min,
                        config=default_src.config,
                    )
                )
        self._session.flush()

    @staticmethod
    def _to_dto(row: ScrapingSource) -> SourceConfig:
        return SourceConfig(
            id=row.id,
            name=row.name,
            slug=row.slug,
            category=row.category,
            base_url=row.base_url,
            adapter_type=row.adapter_type,
            requires_js=row.requires_js,
            is_active=row.is_active,
            rate_limit_per_min=row.rate_limit_per_min,
            config=dict(row.config or {}),
        )
