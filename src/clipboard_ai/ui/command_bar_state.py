"""Pure state machine for the streaming floating command bar."""

from __future__ import annotations

import threading
from enum import StrEnum
from typing import TYPE_CHECKING

from clipboard_ai.domain.models import PopupSubmission

if TYPE_CHECKING:
    from clipboard_ai.ui.presets import PromptPreset


class CommandBarPhase(StrEnum):
    """UI lifecycle phase for the floating command bar."""

    INPUT = "input"
    STREAMING = "streaming"
    PREVIEW = "preview"
    DONE = "done"
    CANCELLED = "cancelled"


class CommandBarState:
    """Thread-safe controller state for presets, streaming preview, and actions.

    Kept decoupled from CustomTkinter/Tkinter so every transition is tested offline.
    """

    def __init__(self, *, selected_text: str, auto_listen: bool = False) -> None:
        self._lock = threading.Lock()
        self._selected_text = selected_text
        self._command = ""
        self._preview_parts: list[str] = []
        self._phase = CommandBarPhase.INPUT
        self._listening = auto_listen
        self._used_voice = False
        self._error: str | None = None
        self.stop_voice_event = threading.Event()

    @property
    def phase(self) -> CommandBarPhase:
        """Return the current command bar phase."""
        with self._lock:
            return self._phase

    @property
    def command(self) -> str:
        """Return the current instruction string."""
        with self._lock:
            return self._command

    @property
    def preview_text(self) -> str:
        """Return the accumulated streamed or completed preview output."""
        with self._lock:
            return "".join(self._preview_parts)

    @property
    def is_listening(self) -> bool:
        """Return whether voice capture is active."""
        with self._lock:
            return self._listening

    @property
    def error_message(self) -> str | None:
        """Return the most recent preview error, if any."""
        with self._lock:
            return self._error

    def set_command(self, command: str) -> None:
        """Update the typed instruction and stop active voice capture."""
        with self._lock:
            self._command = command
            if self._listening:
                self._listening = False
                self.stop_voice_event.set()

    def apply_preset(self, preset: PromptPreset) -> str:
        """Apply a one-click preset command and return it."""
        with self._lock:
            self._command = preset.command
            if self._listening:
                self._listening = False
                self.stop_voice_event.set()
            return self._command

    def apply_voice_transcript(self, transcript: str) -> str | None:
        """Merge a recognized voice transcript if the session is still active."""
        cleaned = transcript.strip()
        with self._lock:
            self._listening = False
            if not cleaned or self._phase in {CommandBarPhase.DONE, CommandBarPhase.CANCELLED}:
                return None
            self._command = f"{self._command.strip()} {cleaned}".strip()
            self._used_voice = True
            return self._command

    def start_voice(self) -> None:
        """Reset stop event and mark voice capture active."""
        with self._lock:
            self.stop_voice_event = threading.Event()
            self._listening = True

    def stop_voice(self) -> None:
        """Stop voice capture without changing the command text."""
        with self._lock:
            self._listening = False
            self.stop_voice_event.set()

    def begin_streaming(self, command: str) -> bool:
        """Transition into ``STREAMING`` phase for ``command``."""
        cleaned = command.strip()
        if not cleaned:
            return False
        with self._lock:
            self._command = cleaned
            self._preview_parts.clear()
            self._error = None
            self._phase = CommandBarPhase.STREAMING
            self._listening = False
            self.stop_voice_event.set()
            return True

    def append_chunk(self, chunk: str) -> str:
        """Append a streamed output delta and return the accumulated preview."""
        with self._lock:
            self._preview_parts.append(chunk)
            return "".join(self._preview_parts)

    def finish_streaming(self) -> str:
        """Transition from ``STREAMING`` to ``PREVIEW``."""
        with self._lock:
            if self._phase is CommandBarPhase.STREAMING:
                self._phase = CommandBarPhase.PREVIEW
            return "".join(self._preview_parts).strip()

    def fail_streaming(self, message: str) -> None:
        """Return to ``INPUT`` phase recording the non-sensitive error message."""
        with self._lock:
            self._error = message
            self._phase = CommandBarPhase.INPUT

    def retry(self) -> None:
        """Clear preview text and return to ``INPUT`` phase for re-generation."""
        with self._lock:
            self._preview_parts.clear()
            self._error = None
            self._phase = CommandBarPhase.INPUT

    def accept(self, *, command_override: str | None = None, copy_only: bool = False) -> PopupSubmission:
        """Accept the current command (and pre-streamed preview if present)."""
        with self._lock:
            if command_override is not None:
                self._command = command_override
            final_cmd = self._command.strip()
            preview = "".join(self._preview_parts).strip() or None
            self._phase = CommandBarPhase.DONE
            self._listening = False
            self.stop_voice_event.set()
            return PopupSubmission(
                command=final_cmd,
                cancelled=not bool(final_cmd),
                used_voice=self._used_voice,
                preview_output=preview,
                copy_only=copy_only,
            )

    def cancel(self) -> PopupSubmission:
        """Cancel the command bar and halt any active voice capture."""
        with self._lock:
            self._phase = CommandBarPhase.CANCELLED
            self._listening = False
            self.stop_voice_event.set()
            return PopupSubmission(command="", cancelled=True, used_voice=self._used_voice)
