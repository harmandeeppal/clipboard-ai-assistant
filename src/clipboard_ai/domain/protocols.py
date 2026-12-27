"""Focused protocol interfaces decoupling workflows from external adapters."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import threading

    from clipboard_ai.domain.models import AudioCapture, PopupSubmission


class LLMProvider(Protocol):
    """Text refinement provider contract."""

    def refine_text(self, *, text: str, command: str) -> str:
        """Transform ``text`` according to ``command``.

        Args:
            text: Untrusted source text to transform.
            command: Untrusted user instruction describing the edit.

        Returns:
            Refined text returned by the provider.

        Raises:
            ProviderError: When the provider call fails or returns invalid output.
        """


class StreamingLLMProvider(Protocol):
    """Optional streaming text refinement capability."""

    def stream_refine_text(self, *, text: str, command: str) -> Iterator[str]:
        """Yield incremental text deltas transforming ``text`` according to ``command``."""


class SpeechToTextProvider(Protocol):
    """Speech-to-text transcription provider contract."""

    def transcribe(self, capture: AudioCapture) -> str:
        """Transcribe PCM audio bytes into text.

        Args:
            capture: Recorded linear PCM audio payload.

        Returns:
            Recognized transcript text (may be empty if no speech was detected).

        Raises:
            ProviderError: When transcription fails.
        """


class AudioCommandRefiner(Protocol):
    """One-hop multimodal refiner applying a spoken audio command directly to text."""

    def refine_with_audio(self, *, text: str, capture: AudioCapture) -> str:
        """Transform ``text`` according to the spoken command inside ``capture``.

        Args:
            text: Untrusted source text to transform.
            capture: Recorded linear PCM16 audio containing the spoken instruction.

        Returns:
            Refined text returned by the provider.

        Raises:
            ProviderError: When the multimodal request fails or returns invalid output.
        """


class AudioRecorder(Protocol):
    """Microphone recording backend contract."""

    def record(self, *, max_duration_s: float, stop_event: threading.Event | None = None) -> AudioCapture:
        """Capture audio until ``stop_event`` is set or ``max_duration_s`` elapses.

        Args:
            max_duration_s: Upper bound on recording duration in seconds.
            stop_event: Optional event allowing early cancellation.

        Returns:
            Captured PCM audio data.

        Raises:
            RecordingError: When audio device access or reading fails.
        """


class ClipboardBackend(Protocol):
    """Operating-system clipboard and paste contract."""

    def capture_selection(self) -> str | None:
        """Copy and return the currently selected text while preserving the clipboard.

        Returns:
            Selected text stripped of surrounding whitespace, or ``None`` if empty.

        Raises:
            ClipboardError: When selection exceeds limits or clipboard access fails.
        """

    def replace_selection(self, text: str) -> None:
        """Replace the active selection with ``text`` while preserving the clipboard.

        Raises:
            ClipboardError: When ``text`` is invalid or pasting fails.
        """

    def insert_text(self, text: str) -> None:
        """Insert ``text`` at the active cursor while preserving the clipboard.

        Raises:
            ClipboardError: When ``text`` is invalid or pasting fails.
        """


class HotkeyBackend(Protocol):
    """Global hotkey registration backend contract."""

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        """Register a global hotkey combination invoking ``callback``."""

    def unregister_all(self) -> None:
        """Remove all hotkeys registered by this backend."""

    def wait(self, stop_event: threading.Event) -> None:
        """Block until ``stop_event`` is set."""


class CommandPopup(Protocol):
    """Interactive command prompt UI contract."""

    def prompt(
        self,
        *,
        selected_text: str,
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], Iterator[str]] | None = None,
    ) -> PopupSubmission:
        """Prompt the user for a typed or spoken command.

        Args:
            selected_text: Selected source text for preview only.
            transcribe_once: Optional callable that records/transcribes until its
                ``threading.Event`` is set.
            stream_preview: Optional callable streaming refined output deltas for preview.

        Returns:
            Submitted command or cancellation outcome.
        """


class StatusSink(Protocol):
    """Receiver for non-sensitive assistant status updates."""

    def notify(self, state: str, message: str) -> None:
        """Publish a status transition such as ``ready``, ``listening``, or ``error``."""
