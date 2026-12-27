"""Ephemeral in-memory refinement history supporting quick undo."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class HistoryEntry:
    """Single completed text refinement held in RAM only.

    Never persisted to disk to protect clipboard privacy.
    """

    action_id: str
    created_at_iso: str
    command: str
    original_text: str
    refined_text: str


class RefinementHistory:
    """Thread-safe bounded ring buffer of recent refinements in memory.

    Args:
        max_entries: Maximum number of entries retained in RAM.
    """

    def __init__(self, *, max_entries: int = 20) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be >= 1.")
        self._lock = threading.Lock()
        self._entries: deque[HistoryEntry] = deque(maxlen=max_entries)

    def record(self, *, action_id: str, command: str, original_text: str, refined_text: str) -> HistoryEntry:
        """Append a completed refinement and return the stored entry."""
        entry = HistoryEntry(
            action_id=action_id,
            created_at_iso=datetime.now(tz=UTC).isoformat(),
            command=command,
            original_text=original_text,
            refined_text=refined_text,
        )
        with self._lock:
            self._entries.append(entry)
        return entry

    def recent(self, limit: int = 10) -> tuple[HistoryEntry, ...]:
        """Return up to ``limit`` most recent entries (newest first)."""
        if limit < 1:
            return ()
        with self._lock:
            return tuple(reversed(self._entries))[:limit]

    def latest(self) -> HistoryEntry | None:
        """Return the most recent entry, or ``None`` if empty."""
        with self._lock:
            return self._entries[-1] if self._entries else None

    def clear(self) -> None:
        """Erase all entries from memory."""
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        """Return the number of entries currently stored in memory."""
        with self._lock:
            return len(self._entries)
