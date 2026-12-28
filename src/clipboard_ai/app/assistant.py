"""Core workflow orchestrator decoupled from OS, GUI, and HTTP adapters."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import TYPE_CHECKING

from clipboard_ai.app.logging_setup import bind_action_context, set_session_id
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import ActionKind, ActionResult, ActionStatus
from clipboard_ai.ui.history import RefinementHistory

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from clipboard_ai.domain.protocols import (
        AudioCommandRefiner,
        AudioRecorder,
        ClipboardBackend,
        CommandPopup,
        LLMProvider,
        SpeechToTextProvider,
        StatusSink,
    )

logger = logging.getLogger(__name__)


def _new_id(length: int = 8) -> str:
    return uuid.uuid4().hex[:length]


class ClipboardAssistant:
    """Coordinates voice dictation, voice refinement, and hybrid popup workflows.

    All side effects enter through injected protocols. A non-blocking lock
    ensures overlapping hotkey presses never race on the clipboard or mic.

    Args:
        llm: Text refinement provider.
        stt: Speech-to-text transcription provider.
        recorder: Microphone recorder backend.
        clipboard: Selection capture and paste backend.
        popup: Optional interactive voice/text command popup.
        status_sink: Receiver for non-sensitive status notifications.
        max_recording_s: Maximum audio capture duration in seconds.
        session_id: Optional explicit session identifier for deterministic tests.
        monotonic: Injectable monotonic clock in seconds.
    """

    def __init__(
        self,
        *,
        llm: LLMProvider,
        stt: SpeechToTextProvider,
        recorder: AudioRecorder,
        clipboard: ClipboardBackend,
        status_sink: StatusSink,
        popup: CommandPopup | None = None,
        audio_refiner: AudioCommandRefiner | None = None,
        max_recording_s: float = 15.0,
        session_id: str | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_recording_s <= 0.0:
            raise ValueError("max_recording_s must be > 0.")
        self._llm = llm
        self._stt = stt
        self._recorder = recorder
        self._clipboard = clipboard
        self._popup = popup
        self._audio_refiner = audio_refiner
        self._status = status_sink
        self._max_recording_s = max_recording_s
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._paused = False
        self.history = RefinementHistory()
        self.session_id = session_id or _new_id(10)
        set_session_id(self.session_id)

    @property
    def paused(self) -> bool:
        """Return whether hotkey actions are currently paused."""
        return self._paused

    def toggle_paused(self) -> bool:
        """Toggle paused state and return the new value."""
        self._paused = not self._paused
        state = "paused" if self._paused else "ready"
        self._status.notify(state, "Paused" if self._paused else "Ready")
        return self._paused

    def _elapsed_ms(self, started: float) -> int:
        return max(0, int((self._monotonic() - started) * 1000))

    def _emit(self, state: str, message: str) -> None:
        self._status.notify(state, message)

    def _result(
        self,
        *,
        action_id: str,
        kind: ActionKind,
        status: ActionStatus,
        started: float,
        message: str,
        input_chars: int = 0,
        output_text: str | None = None,
        command: str | None = None,
    ) -> ActionResult:
        return ActionResult(
            action_id=action_id,
            kind=kind,
            status=status,
            input_chars=input_chars,
            output_text=output_text,
            command=command,
            latency_ms=self._elapsed_ms(started),
            message=message,
        )

    def _transcribe_once(self, stop_event: threading.Event | None = None) -> str:
        capture = self._recorder.record(max_duration_s=self._max_recording_s, stop_event=stop_event)
        return self._stt.transcribe(capture).strip()

    def _run_guarded(self, kind: ActionKind, fn: Callable[[str, float], ActionResult]) -> ActionResult:
        action_id = _new_id()
        started = self._monotonic()
        with bind_action_context(action_id, session_id=self.session_id):
            if self._paused:
                return self._result(
                    action_id=action_id,
                    kind=kind,
                    status=ActionStatus.PAUSED,
                    started=started,
                    message="Assistant is paused.",
                )
            if not self._lock.acquire(blocking=False):
                logger.debug("Ignoring %s trigger because another action is active.", kind.value)
                return self._result(
                    action_id=action_id,
                    kind=kind,
                    status=ActionStatus.BUSY,
                    started=started,
                    message="Another action is already in progress.",
                )
            logger.info("Starting %s...", kind.value)
            try:
                result = fn(action_id, started)
                logger.info(
                    "Completed %s [%s] in %d ms: %s",
                    kind.value,
                    result.status.value,
                    result.latency_ms,
                    result.message,
                )
                return result
            except ClipboardAIError as exc:
                logger.warning("Action %s failed: %s", kind.value, exc)
                self._emit("error", "Action failed")
                return self._result(
                    action_id=action_id,
                    kind=kind,
                    status=ActionStatus.FAILED,
                    started=started,
                    message=str(exc),
                )
            finally:
                self._lock.release()

    def dictate(self, stop_event: threading.Event | None = None) -> ActionResult:
        """Record speech, transcribe it, and insert text at the active cursor."""

        def _execute(action_id: str, started: float) -> ActionResult:
            self._emit("listening", "Listening for dictation")
            transcript = self._transcribe_once(stop_event)
            if not transcript:
                self._emit("error", "No speech heard — check mic in Voice & Audio")
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.DICTATE,
                    status=ActionStatus.EMPTY_INPUT,
                    started=started,
                    message="No speech detected.",
                )
            self._clipboard.insert_text(transcript)
            self._emit("ready", "Dictation inserted")
            return self._result(
                action_id=action_id,
                kind=ActionKind.DICTATE,
                status=ActionStatus.SUCCEEDED,
                started=started,
                output_text=transcript,
                message=f"Inserted {len(transcript)} dictated characters.",
            )

        return self._run_guarded(ActionKind.DICTATE, _execute)

    def refine_selection_by_voice(self, stop_event: threading.Event | None = None) -> ActionResult:
        """Capture selected text, record a voice command, refine via LLM, and replace."""

        def _execute(action_id: str, started: float) -> ActionResult:
            self._emit("processing", "Capturing selection")
            selected = self._clipboard.capture_selection()
            if not selected:
                self._emit("error", "Highlight text first, then press Voice Refine")
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_VOICE,
                    status=ActionStatus.EMPTY_INPUT,
                    started=started,
                    message="No text selected.",
                )
            self._emit("listening", "Listening for command")
            if self._audio_refiner is not None:
                capture = self._recorder.record(max_duration_s=self._max_recording_s, stop_event=stop_event)
                if not capture.pcm_bytes:
                    self._emit("error", "No voice command heard — check mic")
                    return self._result(
                        action_id=action_id,
                        kind=ActionKind.REFINE_VOICE,
                        status=ActionStatus.EMPTY_INPUT,
                        started=started,
                        input_chars=len(selected),
                        message="No voice command detected.",
                    )
                self._emit("processing", "Refining text (multimodal)")
                refined = self._audio_refiner.refine_with_audio(text=selected, capture=capture)
                command = "<voice-multimodal>"
            else:
                command = self._transcribe_once(stop_event)
                if not command:
                    self._emit("error", "No voice command heard — check mic")
                    return self._result(
                        action_id=action_id,
                        kind=ActionKind.REFINE_VOICE,
                        status=ActionStatus.EMPTY_INPUT,
                        started=started,
                        input_chars=len(selected),
                        message="No voice command detected.",
                    )
                self._emit("processing", "Refining text")
                refined = self._llm.refine_text(text=selected, command=command)
            self._clipboard.replace_selection(refined)
            self.history.record(
                action_id=action_id,
                command=command,
                original_text=selected,
                refined_text=refined,
            )
            self._emit("ready", "Text refined")
            return self._result(
                action_id=action_id,
                kind=ActionKind.REFINE_VOICE,
                status=ActionStatus.SUCCEEDED,
                started=started,
                input_chars=len(selected),
                output_text=refined,
                command=command,
                message=f"Refined {len(selected)} characters into {len(refined)} characters.",
            )

        return self._run_guarded(ActionKind.REFINE_VOICE, _execute)

    def refine_selection_with_popup(self, *, selected_override: str | None = None) -> ActionResult:
        """Capture selection, prompt via hybrid voice+text popup, refine, and replace."""

        def _execute(action_id: str, started: float) -> ActionResult:
            if self._popup is None:
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_POPUP,
                    status=ActionStatus.FAILED,
                    started=started,
                    message="Command popup is not configured.",
                )
            if selected_override is not None and selected_override.strip():
                selected: str | None = selected_override.strip()
            else:
                self._emit("processing", "Capturing selection")
                selected = self._clipboard.capture_selection()
            if not selected:
                self._emit("error", "Highlight text first, then press Command Bar")
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_POPUP,
                    status=ActionStatus.EMPTY_INPUT,
                    started=started,
                    message="No text selected.",
                )
            self._emit("listening", "Awaiting command")

            def _stream_preview(cmd: str) -> Iterator[str]:
                streamer = getattr(self._llm, "stream_refine_text", None)
                if callable(streamer):
                    chunks: Iterator[str] = streamer(text=selected, command=cmd)
                    yield from chunks
                else:
                    yield self._llm.refine_text(text=selected, command=cmd)

            submission = self._popup.prompt(
                selected_text=selected,
                transcribe_once=self._transcribe_once,
                stream_preview=_stream_preview,
            )
            if submission.cancelled or not submission.command.strip():
                self._emit("ready", "Ready")
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_POPUP,
                    status=ActionStatus.CANCELLED,
                    started=started,
                    input_chars=len(selected),
                    message="Command cancelled.",
                )
            command = submission.command.strip()
            if submission.preview_output and submission.preview_output.strip():
                refined = submission.preview_output.strip()
            else:
                self._emit("processing", "Refining text")
                refined = self._llm.refine_text(text=selected, command=command)

            if submission.copy_only or selected_override is not None:
                self._emit("ready", "Output copied")
                self._clipboard.insert_text(refined)
                msg = f"Copied {len(refined)} refined characters."
            else:
                self._clipboard.replace_selection(refined)
                self.history.record(
                    action_id=action_id,
                    command=command,
                    original_text=selected,
                    refined_text=refined,
                )
                self._emit("ready", "Text refined")
                msg = f"Refined {len(selected)} characters via popup."
            return self._result(
                action_id=action_id,
                kind=ActionKind.REFINE_POPUP,
                status=ActionStatus.SUCCEEDED,
                started=started,
                input_chars=len(selected),
                output_text=refined,
                command=command,
                message=msg,
            )

        return self._run_guarded(ActionKind.REFINE_POPUP, _execute)

    def undo_last_refinement(self) -> ActionResult:
        """Restore the original text from the most recent in-memory refinement."""

        def _execute(action_id: str, started: float) -> ActionResult:
            entry = self.history.latest()
            if entry is None:
                self._emit("ready", "Nothing to undo")
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_TEXT,
                    status=ActionStatus.EMPTY_INPUT,
                    started=started,
                    message="No refinement history available to undo.",
                )
            self._clipboard.replace_selection(entry.original_text)
            self._emit("ready", "Undo applied")
            return self._result(
                action_id=action_id,
                kind=ActionKind.REFINE_TEXT,
                status=ActionStatus.SUCCEEDED,
                started=started,
                input_chars=len(entry.refined_text),
                output_text=entry.original_text,
                command="undo",
                message=f"Restored {len(entry.original_text)} original characters.",
            )

        return self._run_guarded(ActionKind.REFINE_TEXT, _execute)

    def refine_text(self, *, text: str, command: str) -> ActionResult:
        """Refine explicit ``text`` with ``command`` without touching clipboard or mic."""

        def _execute(action_id: str, started: float) -> ActionResult:
            if not text.strip() or not command.strip():
                return self._result(
                    action_id=action_id,
                    kind=ActionKind.REFINE_TEXT,
                    status=ActionStatus.EMPTY_INPUT,
                    started=started,
                    input_chars=len(text),
                    message="Both text and command must be non-empty.",
                )
            self._emit("processing", "Refining text")
            refined = self._llm.refine_text(text=text, command=command)
            self._emit("ready", "Text refined")
            return self._result(
                action_id=action_id,
                kind=ActionKind.REFINE_TEXT,
                status=ActionStatus.SUCCEEDED,
                started=started,
                input_chars=len(text),
                output_text=refined,
                command=command,
                message=f"Refined {len(text)} characters into {len(refined)} characters.",
            )

        return self._run_guarded(ActionKind.REFINE_TEXT, _execute)
