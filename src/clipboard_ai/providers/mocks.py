"""Deterministic offline mock adapters for tests and ``--demo`` mode."""

from __future__ import annotations

from typing import TYPE_CHECKING

from clipboard_ai.domain.models import AudioCapture, PopupSubmission

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable, Iterator


class MockLLMProvider:
    """Deterministic local text transformer implementing ``LLMProvider``."""

    def refine_text(self, *, text: str, command: str) -> str:
        """Apply a deterministic rule-based transformation for offline demos and tests."""
        normalized = command.strip().lower()
        if "upper" in normalized:
            return text.upper()
        if "lower" in normalized:
            return text.lower()
        if "summar" in normalized or "shorter" in normalized:
            first_sentence = text.split(".", maxsplit=1)[0].strip()
            return f"{first_sentence}." if first_sentence else text
        if "professional" in normalized or "formal" in normalized:
            cleaned = text.strip().rstrip("!")
            if cleaned and cleaned[0].islower():
                cleaned = cleaned[0].upper() + cleaned[1:]
            return cleaned if cleaned.endswith(".") else f"{cleaned}."
        return f"[{command.strip()}] {text.strip()}"

    def stream_refine_text(self, *, text: str, command: str) -> Iterator[str]:
        """Yield word-by-word chunks of ``refine_text`` for offline streaming tests."""
        full = self.refine_text(text=text, command=command)
        words = full.split(" ")
        for index, word in enumerate(words):
            yield word if index == 0 else f" {word}"


class MockSTTProvider:
    """Deterministic speech-to-text provider returning queued transcripts.

    Args:
        transcripts: Sequence of transcripts returned in order; falls back to
            ``default_transcript`` once exhausted.
        default_transcript: Default string returned when no queued transcript remains.
    """

    def __init__(self, transcripts: list[str] | None = None, default_transcript: str = "make it more formal") -> None:
        self._transcripts = list(transcripts) if transcripts is not None else []
        self._default = default_transcript

    def transcribe(self, capture: AudioCapture) -> str:
        """Return the next canned transcript if audio is non-empty."""
        if not capture.pcm_bytes:
            return ""
        if self._transcripts:
            return self._transcripts.pop(0)
        return self._default


class MockAudioRecorder:
    """Deterministic microphone recorder emitting synthetic PCM bytes."""

    def __init__(self, pcm_bytes: bytes = b"\x00\x01" * 160, sample_rate_hz: int = 16000) -> None:
        self._pcm_bytes = pcm_bytes
        self._sample_rate_hz = sample_rate_hz

    def record(self, *, max_duration_s: float, stop_event: threading.Event | None = None) -> AudioCapture:
        """Return a synthetic audio capture without touching microphone hardware."""
        _ = (max_duration_s, stop_event)
        return AudioCapture(
            pcm_bytes=self._pcm_bytes,
            sample_rate_hz=self._sample_rate_hz,
            channels=1,
            duration_ms=250,
        )


class MockClipboardBackend:
    """In-memory clipboard implementation recording written values."""

    def __init__(self, selected_text: str | None = "") -> None:
        self.selected_text = selected_text
        self.replaced_texts: list[str] = []
        self.inserted_texts: list[str] = []

    def capture_selection(self) -> str | None:
        """Return the configured selection text stripped, or ``None`` if blank."""
        if self.selected_text is None:
            return None
        stripped = self.selected_text.strip()
        return stripped or None

    def replace_selection(self, text: str) -> None:
        """Record replacement text and update the simulated selection."""
        self.replaced_texts.append(text)
        self.selected_text = text

    def insert_text(self, text: str) -> None:
        """Record inserted text."""
        self.inserted_texts.append(text)


class MockCommandPopup:
    """Deterministic command popup returning a preconfigured submission."""

    def __init__(self, submission: PopupSubmission) -> None:
        self._submission = submission

    def prompt(
        self,
        *,
        selected_text: str,
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], Iterator[str]] | None = None,
    ) -> PopupSubmission:
        """Return the preconfigured popup result without opening a GUI window."""
        _ = (selected_text, transcribe_once, stream_preview)
        return self._submission


class InMemoryStatusSink:
    """Status sink storing emitted state transitions for inspection."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def notify(self, state: str, message: str) -> None:
        """Append ``(state, message)`` to ``self.events``."""
        self.events.append((state, message))
