"""Pure word-level diff helpers for comparing original and refined text."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Literal

DiffKind = Literal["equal", "insert", "delete"]

_TOKEN_RE = re.compile(r"\S+|\s+")


@dataclass(frozen=True)
class DiffSegment:
    """Single contiguous span inside a word-level diff."""

    kind: DiffKind
    text: str


@dataclass(frozen=True)
class DiffStats:
    """Summary metrics for a text refinement diff."""

    added_words: int
    removed_words: int
    original_chars: int
    revised_chars: int


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text)


def compute_word_diff(original: str, revised: str) -> tuple[DiffSegment, ...]:
    """Compute a contiguous word-level diff preserving whitespace and punctuation.

    Args:
        original: Source text before refinement.
        revised: Refined text returned by the assistant.

    Returns:
        Tuple of merged ``DiffSegment`` entries with kind ``equal``, ``insert``, or ``delete``.
    """
    orig_tokens = _tokenize(original)
    rev_tokens = _tokenize(revised)
    matcher = difflib.SequenceMatcher(a=orig_tokens, b=rev_tokens, autojunk=False)

    segments: list[DiffSegment] = []

    def append(kind: DiffKind, text: str) -> None:
        if not text:
            return
        if segments and segments[-1].kind == kind:
            segments[-1] = DiffSegment(kind=kind, text=segments[-1].text + text)
        else:
            segments.append(DiffSegment(kind=kind, text=text))

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            append("equal", "".join(orig_tokens[i1:i2]))
        elif tag == "insert":
            append("insert", "".join(rev_tokens[j1:j2]))
        elif tag == "delete":
            append("delete", "".join(orig_tokens[i1:i2]))
        elif tag == "replace":
            append("delete", "".join(orig_tokens[i1:i2]))
            append("insert", "".join(rev_tokens[j1:j2]))

    return tuple(segments)


def compute_diff_stats(original: str, revised: str) -> DiffStats:
    """Return non-whitespace word addition/deletion counts and character lengths."""
    segments = compute_word_diff(original, revised)
    added = 0
    removed = 0
    for seg in segments:
        word_count = len(seg.text.split())
        if seg.kind == "insert":
            added += word_count
        elif seg.kind == "delete":
            removed += word_count
    return DiffStats(
        added_words=added,
        removed_words=removed,
        original_chars=len(original),
        revised_chars=len(revised),
    )
