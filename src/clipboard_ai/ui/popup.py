"""Hybrid voice-and-text command popup with pure testable state transitions."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import PopupSubmission

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class PopupSessionState:
    """Thread-safe state machine for a hybrid voice/text command popup.

    Keeps interaction rules pure and unit-testable without Tkinter:
    - Typing stops active voice capture so user edits are never overwritten.
    - Voice transcripts append cleanly when the user has not switched to manual edit.
    - Submitting or cancelling signals any active voice capture to stop.
    """

    def __init__(self, *, auto_listen: bool = True) -> None:
        self._lock = threading.Lock()
        self._command = ""
        self._listening = auto_listen
        self._used_voice = False
        self._manual_edit = False
        self._submitted = False
        self._cancelled = False
        self.stop_voice_event = threading.Event()

    @property
    def is_listening(self) -> bool:
        """Return whether voice capture is currently active."""
        with self._lock:
            return self._listening

    @property
    def command(self) -> str:
        """Return the current command buffer."""
        with self._lock:
            return self._command

    def on_user_typed(self, current_text: str) -> None:
        """Record manual text edits and stop any active voice recording."""
        with self._lock:
            self._command = current_text
            self._manual_edit = True
            if self._listening:
                self._listening = False
                self.stop_voice_event.set()

    def apply_voice_transcript(self, transcript: str) -> str | None:
        """Merge a recognized voice transcript if the session is still open.

        Returns:
            Updated command string, or ``None`` if ignored (blank, cancelled, or submitted).
        """
        cleaned = transcript.strip()
        with self._lock:
            self._listening = False
            if not cleaned or self._cancelled or self._submitted:
                return None
            if self._command.strip():
                self._command = f"{self._command.strip()} {cleaned}"
            else:
                self._command = cleaned
            self._used_voice = True
            return self._command

    def mark_voice_stopped(self) -> None:
        """Mark listening inactive without modifying text."""
        with self._lock:
            self._listening = False
            self.stop_voice_event.set()

    def start_voice(self) -> None:
        """Prepare a fresh voice capture event."""
        with self._lock:
            self.stop_voice_event = threading.Event()
            self._listening = True

    def submit(self, current_text: str | None = None) -> PopupSubmission:
        """Finalize and return a submitted ``PopupSubmission``."""
        with self._lock:
            if current_text is not None:
                self._command = current_text
            self._submitted = True
            self._listening = False
            self.stop_voice_event.set()
            final_cmd = self._command.strip()
            return PopupSubmission(
                command=final_cmd,
                cancelled=not bool(final_cmd),
                used_voice=self._used_voice,
            )

    def cancel(self) -> PopupSubmission:
        """Cancel the session and stop any active recording."""
        with self._lock:
            self._cancelled = True
            self._listening = False
            self.stop_voice_event.set()
            return PopupSubmission(command="", cancelled=True, used_voice=self._used_voice)


def _format_preview(text: str, max_chars: int = 120) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return f"{collapsed[: max_chars - 3]}..."


class TkinterCommandPopup:
    """Lightweight topmost Tkinter popup supporting voice and typed commands.

    Imports ``tkinter`` lazily inside ``prompt()`` so headless tests and CLI
    modes work without a display server.

    Args:
        title: Window title text.
        width_px: Initial popup width in pixels.
        height_px: Initial popup height in pixels.
        auto_listen: Whether voice capture begins automatically when opened.
    """

    def __init__(
        self,
        *,
        title: str = "Clipboard AI Assistant",
        width_px: int = 520,
        height_px: int = 260,
        auto_listen: bool = True,
    ) -> None:
        self._title = title
        self._width_px = width_px
        self._height_px = height_px
        self._auto_listen = auto_listen

    def prompt(
        self,
        *,
        selected_text: str,
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], object] | None = None,
    ) -> PopupSubmission:
        """Display the modal popup and return the user's command or cancellation.

        Raises:
            ClipboardAIError: When Tkinter cannot initialize a display.
        """
        _ = stream_preview
        try:
            import tkinter as tk
        except ImportError as exc:
            raise ClipboardAIError("Tkinter is not available in this Python installation.") from exc

        state = PopupSessionState(auto_listen=self._auto_listen and transcribe_once is not None)
        result_holder: list[PopupSubmission] = []

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            raise ClipboardAIError(f"Unable to open popup window (no GUI display available): {exc}") from exc

        root.title(self._title)
        root.geometry(f"{self._width_px}x{self._height_px}")
        root.configure(bg="#1e2430")
        root.attributes("-topmost", True)
        root.resizable(False, False)

        preview_label = tk.Label(
            root,
            text=f"Selected: {_format_preview(selected_text)}",
            bg="#1e2430",
            fg="#9aa5b4",
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=self._width_px - 32,
        )
        preview_label.pack(fill="x", padx=16, pady=(12, 4))

        status_var = tk.StringVar(
            value="Listening... speak or type a command" if state.is_listening else "Type a command or click Listen"
        )
        status_label = tk.Label(
            root,
            textvariable=status_var,
            bg="#1e2430",
            fg="#61afef",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        status_label.pack(fill="x", padx=16, pady=(0, 6))

        text_box = tk.Text(
            root,
            height=4,
            bg="#283040",
            fg="#f0f4f8",
            insertbackground="#f0f4f8",
            relief="flat",
            font=("Segoe UI", 10),
            wrap="word",
        )
        text_box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        text_box.focus_set()

        def close_with(submission: PopupSubmission) -> None:
            if not result_holder:
                result_holder.append(submission)
            root.destroy()

        def on_submit(_event: object | None = None) -> str:
            close_with(state.submit(text_box.get("1.0", "end-1c")))
            return "break"

        def on_cancel(_event: object | None = None) -> str:
            close_with(state.cancel())
            return "break"

        def on_key_release(_event: object | None = None) -> None:
            if state.is_listening:
                state.on_user_typed(text_box.get("1.0", "end-1c"))
                status_var.set("Typing mode (press Enter to run, Esc to cancel)")

        def begin_voice_capture() -> None:
            if transcribe_once is None:
                return
            stop_event = state.stop_voice_event

            def worker() -> None:
                try:
                    transcript = transcribe_once(stop_event)
                except ClipboardAIError as exc:
                    logger.warning("Voice capture inside popup failed: %s", exc)
                    root.after(0, lambda: status_var.set("Voice unavailable — type your command"))
                    state.mark_voice_stopped()
                    return
                if not transcript:
                    state.mark_voice_stopped()
                    root.after(0, lambda: status_var.set("No speech detected — type or click Listen"))
                    return
                updated = state.apply_voice_transcript(transcript)
                if updated is not None:

                    def update_ui() -> None:
                        text_box.delete("1.0", "end")
                        text_box.insert("1.0", updated)
                        status_var.set("Transcript captured — edit or press Enter")

                    root.after(0, update_ui)

            threading.Thread(target=worker, daemon=True, name="popup-voice-worker").start()

        def on_toggle_listen() -> None:
            if transcribe_once is None:
                status_var.set("Voice input is not configured")
                return
            if state.is_listening:
                state.mark_voice_stopped()
                status_var.set("Stopped listening — edit or press Enter")
            else:
                state.start_voice()
                status_var.set("Listening... speak or type a command")
                begin_voice_capture()

        button_frame = tk.Frame(root, bg="#1e2430")
        button_frame.pack(fill="x", padx=16, pady=(0, 14))

        listen_btn = tk.Button(
            button_frame,
            text="Listen / Stop",
            command=on_toggle_listen,
            bg="#3b4559",
            fg="#f0f4f8",
            relief="flat",
            padx=12,
            pady=4,
            state="normal" if transcribe_once is not None else "disabled",
        )
        listen_btn.pack(side="left")

        cancel_btn = tk.Button(
            button_frame,
            text="Cancel (Esc)",
            command=on_cancel,
            bg="#3b4559",
            fg="#f0f4f8",
            relief="flat",
            padx=12,
            pady=4,
        )
        cancel_btn.pack(side="right", padx=(8, 0))

        submit_btn = tk.Button(
            button_frame,
            text="Apply (Enter)",
            command=on_submit,
            bg="#2d7ff9",
            fg="#ffffff",
            relief="flat",
            padx=14,
            pady=4,
        )
        submit_btn.pack(side="right")

        text_box.bind("<Return>", on_submit)
        text_box.bind("<Shift-Return>", lambda _e: None)
        text_box.bind("<KeyRelease>", on_key_release)
        root.bind("<Escape>", on_cancel)
        root.protocol("WM_DELETE_WINDOW", on_cancel)

        if state.is_listening:
            begin_voice_capture()

        root.mainloop()
        return result_holder[0] if result_holder else PopupSubmission(command="", cancelled=True)
