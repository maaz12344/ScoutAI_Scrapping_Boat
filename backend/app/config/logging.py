"""Structured JSON logging with automatic secret redaction."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

_SENSITIVE_KEY_TOKENS = ("token", "secret", "password", "api_key", "authorization", "cookie")


def redact_sensitive_fields(
    _logger: Any,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Structlog processor that masks sensitive keys recursively."""
    return _scrub_mapping(event_dict)


def _scrub_mapping(data: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        lower_key = str(key).lower()
        if any(token in lower_key for token in _SENSITIVE_KEY_TOKENS):
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = _scrub_mapping(value)
        else:
            sanitized[key] = value
    return sanitized


def configure_logging(log_level: str = "INFO", *, reset_root_handlers: bool = True) -> None:
    """Configure stdlib and structlog for JSON structured output."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    if reset_root_handlers:
        logging.basicConfig(
            format="%(message)s",
            stream=sys.stdout,
            level=numeric_level,
            force=True,
        )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_sensitive_fields,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger instance."""
    return structlog.get_logger(name)
