"""Immutable domain models and status enumerations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ActionKind(StrEnum):
    """Kinds of user-triggered assistant actions."""

    DICTATE = "dictate"
    REFINE_VOICE = "refine_voice"
    REFINE_POPUP = "refine_popup"
    REFINE_TEXT = "refine_text"


class ActionStatus(StrEnum):
    """Outcome status for an assistant action."""

    SUCCEEDED = "succeeded"
    CANCELLED = "cancelled"
    EMPTY_INPUT = "empty_input"
    BUSY = "busy"
    PAUSED = "paused"
    FAILED = "failed"


@dataclass(frozen=True)
class AudioCapture:
    """Recorded linear PCM audio payload.

    Attributes:
        pcm_bytes: Raw 16-bit signed little-endian PCM bytes.
        sample_rate_hz: Audio sampling rate in Hertz.
        channels: Number of audio channels.
        duration_ms: Captured duration in milliseconds.
    """

    pcm_bytes: bytes
    sample_rate_hz: int
    channels: int
    duration_ms: int


@dataclass(frozen=True)
class PopupSubmission:
    """Result returned by a command popup dialog.

    Attributes:
        command: User instruction entered via text, voice, or both.
        cancelled: Whether the user cancelled the dialog.
        used_voice: Whether voice transcription contributed to the command.
        preview_output: Optional pre-streamed result already reviewed by the user.
        copy_only: When ``True``, copy output to clipboard without replacing selection.
    """

    command: str
    cancelled: bool
    used_voice: bool = False
    preview_output: str | None = None
    copy_only: bool = False


@dataclass(frozen=True)
class ActionResult:
    """Structured result emitted by every assistant workflow.

    Attributes:
        action_id: Short correlation ID for log tracing.
        kind: Workflow type that produced this result.
        status: Final outcome status.
        input_chars: Length of captured input text (0 for dictation).
        output_text: Resulting text written or returned, if any.
        command: Refinement instruction applied, if any.
        latency_ms: End-to-end execution duration in milliseconds.
        message: Human-readable status summary without sensitive content.
    """

    action_id: str
    kind: ActionKind
    status: ActionStatus
    input_chars: int
    output_text: str | None
    command: str | None
    latency_ms: int
    message: str
