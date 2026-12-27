"""Modern floating command bar backed by CustomTkinter with Tkinter fallback."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import PopupSubmission
from clipboard_ai.ui.command_bar_state import CommandBarState
from clipboard_ai.ui.popup import TkinterCommandPopup, _format_preview
from clipboard_ai.ui.presets import DEFAULT_PRESETS, PromptPreset

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

logger = logging.getLogger(__name__)


class ModernCommandPopup:
    """Rounded floating command bar with presets, voice input, and live streaming preview.

    Uses ``customtkinter`` when installed and falls back gracefully to
    ``TkinterCommandPopup`` if CustomTkinter is unavailable.

    Args:
        title: Window title text.
        width_px: Initial popup width in pixels.
        height_px: Initial popup height in pixels.
        auto_listen: Whether voice capture starts automatically when opened.
        provider_badge: Short badge showing active LLM/STT providers (e.g. ``Gemini``).
        presets: Quick-action preset pills rendered above the command box.
    """

    def __init__(
        self,
        *,
        title: str = "Clipboard AI Assistant",
        width_px: int = 620,
        height_px: int = 440,
        auto_listen: bool = True,
        provider_badge: str = "Gemini",
        presets: Sequence[PromptPreset] = DEFAULT_PRESETS,
    ) -> None:
        self._title = title
        self._width_px = width_px
        self._height_px = height_px
        self._auto_listen = auto_listen
        self._provider_badge = provider_badge
        self._presets = tuple(presets)
        self._fallback = TkinterCommandPopup(
            title=title,
            width_px=520,
            height_px=260,
            auto_listen=auto_listen,
        )

    def prompt(
        self,
        *,
        selected_text: str,
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], Iterator[str]] | None = None,
    ) -> PopupSubmission:
        """Open the floating command bar and return the user's decision.

        Raises:
            ClipboardAIError: When no GUI display is available.
        """
        try:
            import customtkinter as ctk
        except ImportError:
            logger.info("CustomTkinter unavailable; falling back to classic Tkinter popup.")
            return self._fallback.prompt(
                selected_text=selected_text,
                transcribe_once=transcribe_once,
                stream_preview=stream_preview,
            )

        state = CommandBarState(
            selected_text=selected_text,
            auto_listen=self._auto_listen and transcribe_once is not None,
        )
        result_holder: list[PopupSubmission] = []

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        try:
            root = ctk.CTk()
        except Exception as exc:
            raise ClipboardAIError(f"Unable to open modern command bar (no GUI display available): {exc}") from exc

        root.title(self._title)
        root.geometry(f"{self._width_px}x{self._height_px}")
        root.attributes("-topmost", True)
        root.resizable(False, False)

        # Header row with selected preview + active provider badge
        header = ctk.CTkFrame(root, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 6))

        preview_lbl = ctk.CTkLabel(
            header,
            text=f"Selected: {_format_preview(selected_text, max_chars=90)}",
            font=("Segoe UI", 11),
            text_color="#94a3b8",
            anchor="w",
        )
        preview_lbl.pack(side="left", fill="x", expand=True)

        badge = ctk.CTkLabel(
            header,
            text=f" {self._provider_badge} ",
            font=("Segoe UI", 10, "bold"),
            fg_color="#1e3a5f",
            text_color="#93c5fd",
            corner_radius=8,
        )
        badge.pack(side="right", padx=(8, 0))

        # Status line
        initial_status = (
            "Listening... speak or type a command" if state.is_listening else "Pick a preset, speak, or type a command"
        )
        status_lbl = ctk.CTkLabel(
            root,
            text=initial_status,
            font=("Segoe UI", 11, "bold"),
            text_color="#60a5fa",
            anchor="w",
        )
        status_lbl.pack(fill="x", padx=16, pady=(0, 6))

        # 1-click preset pills
        preset_row = ctk.CTkFrame(root, fg_color="transparent")
        preset_row.pack(fill="x", padx=16, pady=(0, 8))

        command_box = ctk.CTkTextbox(root, height=62, font=("Segoe UI", 12), corner_radius=8)
        command_box.pack(fill="x", padx=16, pady=(0, 8))
        command_box.focus_set()

        output_label = ctk.CTkLabel(
            root,
            text="Live Preview (Before -> After)",
            font=("Segoe UI", 10, "bold"),
            text_color="#94a3b8",
            anchor="w",
        )
        output_label.pack(fill="x", padx=16, pady=(2, 2))

        output_box = ctk.CTkTextbox(root, height=130, font=("Segoe UI", 12), corner_radius=8)
        output_box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        output_box.insert("1.0", selected_text)

        def set_status(text: str, color: str = "#60a5fa") -> None:
            status_lbl.configure(text=text, text_color=color)

        def close_with(submission: PopupSubmission) -> None:
            if not result_holder:
                result_holder.append(submission)
            root.destroy()

        def current_command() -> str:
            return str(command_box.get("1.0", "end-1c")).strip()

        def run_stream_preview(command: str) -> None:
            if stream_preview is None:
                close_with(state.accept(command_override=command))
                return
            if not state.begin_streaming(command):
                set_status("Enter a command or click a preset first.", "#f59e0b")
                return
            output_box.delete("1.0", "end")
            set_status("Streaming preview...", "#f59e0b")

            def worker() -> None:
                try:
                    for chunk in stream_preview(command):
                        accumulated = state.append_chunk(chunk)
                        root.after(0, lambda val=accumulated: _replace_textbox(output_box, val))
                    final = state.finish_streaming()

                    def _apply_final(text: str = final) -> None:
                        _replace_textbox(output_box, text)
                        set_status("Preview ready — Accept, Copy, or Retry", "#22c55e")

                    root.after(0, _apply_final)
                except ClipboardAIError as exc:
                    state.fail_streaming(str(exc))
                    root.after(0, lambda msg=str(exc): set_status(f"Error: {msg}", "#ef4444"))

            threading.Thread(target=worker, daemon=True, name="popup-stream-worker").start()

        def _replace_textbox(box: object, value: str) -> None:
            box.delete("1.0", "end")  # type: ignore[attr-defined]
            box.insert("1.0", value)  # type: ignore[attr-defined]

        def on_preset(preset: PromptPreset) -> None:
            cmd = state.apply_preset(preset)
            _replace_textbox(command_box, cmd)
            if stream_preview is not None:
                run_stream_preview(cmd)
            else:
                set_status(f"Preset selected: {preset.label}", "#60a5fa")

        for preset in self._presets:
            btn = ctk.CTkButton(
                preset_row,
                text=preset.label,
                height=26,
                corner_radius=12,
                fg_color="#334155",
                hover_color="#475569",
                font=("Segoe UI", 11),
                command=lambda p=preset: on_preset(p),
            )
            btn.pack(side="left", padx=(0, 6))
            if preset.shortcut_index is not None:
                root.bind(f"<Alt-Key-{preset.shortcut_index}>", lambda _e, p=preset: on_preset(p))

        def begin_voice_capture() -> None:
            if transcribe_once is None:
                return
            stop_event = state.stop_voice_event

            def worker() -> None:
                try:
                    transcript = transcribe_once(stop_event)
                except ClipboardAIError as exc:
                    logger.warning("Voice capture inside command bar failed: %s", exc)
                    state.stop_voice()
                    root.after(0, lambda: set_status("Voice unavailable — type or pick a preset", "#ef4444"))
                    return
                if not transcript:
                    state.stop_voice()
                    root.after(0, lambda: set_status("No speech detected — try again or type", "#94a3b8"))
                    return
                updated = state.apply_voice_transcript(transcript)
                if updated is not None:

                    def _apply_transcript(val: str = updated) -> None:
                        _replace_textbox(command_box, val)
                        set_status("Transcript ready — Preview or Accept", "#22c55e")

                    root.after(0, _apply_transcript)

            threading.Thread(target=worker, daemon=True, name="popup-voice-worker").start()

        def on_toggle_voice() -> None:
            if transcribe_once is None:
                set_status("Voice input not configured", "#f59e0b")
                return
            if state.is_listening:
                state.stop_voice()
                set_status("Stopped listening", "#94a3b8")
            else:
                state.start_voice()
                set_status("Listening... speak a command", "#60a5fa")
                begin_voice_capture()

        def on_key_release(_event: object | None = None) -> None:
            if state.is_listening:
                state.set_command(current_command())
                set_status("Typing mode (Enter to apply, Esc to cancel)", "#60a5fa")

        def on_accept(_event: object | None = None) -> str:
            close_with(state.accept(command_override=current_command()))
            return "break"

        def on_copy_only() -> None:
            close_with(state.accept(command_override=current_command(), copy_only=True))

        def on_cancel(_event: object | None = None) -> str:
            close_with(state.cancel())
            return "break"

        def on_retry() -> None:
            state.retry()
            _replace_textbox(output_box, selected_text)
            run_stream_preview(current_command())

        btn_row = ctk.CTkFrame(root, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            btn_row,
            text="Listen",
            width=72,
            fg_color="#334155",
            hover_color="#475569",
            command=on_toggle_voice,
            state="normal" if transcribe_once is not None else "disabled",
        ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="Preview",
            width=78,
            fg_color="#334155",
            hover_color="#475569",
            command=lambda: run_stream_preview(current_command()),
            state="normal" if stream_preview is not None else "disabled",
        ).pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="Retry",
            width=66,
            fg_color="#334155",
            hover_color="#475569",
            command=on_retry,
            state="normal" if stream_preview is not None else "disabled",
        ).pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="Cancel",
            width=72,
            fg_color="#334155",
            hover_color="#475569",
            command=on_cancel,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="Copy",
            width=64,
            fg_color="#0f766e",
            hover_color="#115e59",
            command=on_copy_only,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            btn_row,
            text="Accept & Replace",
            width=128,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=on_accept,
        ).pack(side="right")

        command_box.bind("<Return>", on_accept)
        command_box.bind("<KeyRelease>", on_key_release)
        root.bind("<Control-Return>", on_accept)
        root.bind("<Escape>", on_cancel)
        root.protocol("WM_DELETE_WINDOW", on_cancel)

        if state.is_listening:
            begin_voice_capture()

        root.mainloop()
        return result_holder[0] if result_holder else PopupSubmission(command="", cancelled=True)
