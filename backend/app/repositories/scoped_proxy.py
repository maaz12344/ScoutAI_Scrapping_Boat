"""Thread- and async-safe per-call SQLAlchemy repository proxy."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.database.session import sync_session_scope


class ScopedRepoProxy:
    """Wrap a SQLAlchemy repository class so every call runs in a fresh sync_session_scope."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        repo_cls: Callable[..., Any],
        **repo_kwargs: Any,
    ) -> None:
        self._session_factory = session_factory
        self._repo_cls = repo_cls
        self._repo_kwargs = repo_kwargs

    def __getattr__(self, method_name: str) -> Callable[..., Any]:
        def _invoke(*args: Any, **kwargs: Any) -> Any:
            with sync_session_scope(self._session_factory) as session:
                repo = self._repo_cls(session, **self._repo_kwargs)
                return getattr(repo, method_name)(*args, **kwargs)

        return _invoke
