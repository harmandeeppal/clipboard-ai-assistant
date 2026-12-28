"""Structured logging with correlation IDs and automatic secret redaction."""

from __future__ import annotations

import logging
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

_session_id_var: ContextVar[str] = ContextVar("clipboard_ai_session_id", default="-")
_action_id_var: ContextVar[str] = ContextVar("clipboard_ai_action_id", default="-")

_REDACTED = "[REDACTED]"
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(?i)(x-goog-api-key['\"]?\s*[:=]\s*['\"]?)([^\s'\",}]+)"),
    re.compile(r"(?i)([?&]key=)([^&\s'\"]+)"),
    re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9\-._~+/]+=*)"),
)


def set_session_id(session_id: str) -> None:
    """Bind the active session identifier for structured log records."""
    _session_id_var.set(session_id)


@contextmanager
def bind_action_context(action_id: str, *, session_id: str | None = None) -> Iterator[None]:
    """Temporarily bind ``action_id`` (and optional ``session_id``) to log records."""
    action_token = _action_id_var.set(action_id)
    session_token = _session_id_var.set(session_id) if session_id is not None else None
    try:
        yield
    finally:
        _action_id_var.reset(action_token)
        if session_token is not None:
            _session_id_var.reset(session_token)


class ContextFilter(logging.Filter):
    """Attach ``session_id`` and ``action_id`` attributes to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Populate correlation IDs on ``record``."""
        record.session_id = _session_id_var.get()
        record.action_id = _action_id_var.get()
        return True


class SecretRedactingFilter(logging.Filter):
    """Scrub registered secrets and common API token formats from log records.

    Args:
        secrets: Exact secret strings to redact whenever present.
    """

    def __init__(self, secrets: Sequence[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s and len(s) >= 6)

    def _scrub(self, value: str) -> str:
        result = value
        for secret in self._secrets:
            if secret in result:
                result = result.replace(secret, _REDACTED)
        result = _SECRET_PATTERNS[0].sub(_REDACTED, result)
        for pattern in _SECRET_PATTERNS[1:]:
            result = pattern.sub(rf"\1{_REDACTED}", result)
        return result

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact secrets from the formatted log message."""
        try:
            rendered = record.getMessage()
        except (TypeError, ValueError):
            rendered = str(record.msg)
        record.msg = self._scrub(rendered)
        record.args = None
        return True


def configure_logging(level: str = "INFO", *, secrets: Sequence[str] = ()) -> None:
    """Configure root logging with correlation IDs and secret scrubbing."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler: logging.Handler
    if sys.stderr is None:
        # Windowless Windows GUI builds (console=False) set sys.stderr to None.
        handler = logging.NullHandler()
    else:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s [session=%(session_id)s action=%(action_id)s] %(name)s: %(message)s"
            )
        )
        handler.addFilter(ContextFilter())
        handler.addFilter(SecretRedactingFilter(secrets=secrets))

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(numeric_level)
    root.addHandler(handler)
