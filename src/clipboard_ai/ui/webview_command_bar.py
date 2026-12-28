"""Edge WebView2 floating command bar bridge and popup adapter."""

from __future__ import annotations

import json
import logging
import threading
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import PopupSubmission
from clipboard_ai.ui.command_bar_state import CommandBarPhase, CommandBarState
from clipboard_ai.ui.diff import compute_diff_stats, compute_word_diff
from clipboard_ai.ui.modern_popup import ModernCommandPopup
from clipboard_ai.ui.presets import DEFAULT_PRESETS, PromptPreset
from clipboard_ai.ui.web_assets import app_icon_path, load_web_document
from clipboard_ai.ui.win32_window import (
    apply_windows_chrome,
    get_primary_screen_size,
    is_windows,
    set_window_icon,
    wait_for_window_hwnd,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

logger = logging.getLogger(__name__)


class CommandBarHost(Protocol):
    """Host capable of presenting the resident WebView2 command bar."""

    def prompt_command_bar(
        self,
        *,
        selected_text: str,
        provider_badge: str,
        auto_listen: bool,
        presets: Sequence[PromptPreset],
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], Iterator[str]] | None = None,
    ) -> PopupSubmission:
        """Open the command bar for one interaction and return the user's decision."""


class CommandBarBridge:
    """JS-callable controller bridging ``command_bar.html`` and ``CommandBarState``.

    Kept decoupled from ``pywebview`` so every state transition, streaming delta,
    diff calculation, and action outcome is unit-tested deterministically offline.
    """

    def __init__(
        self,
        *,
        selected_text: str,
        provider_badge: str,
        auto_listen: bool,
        presets: Sequence[PromptPreset],
        transcribe_once: Callable[[threading.Event], str | None] | None,
        stream_preview: Callable[[str], Iterator[str]] | None,
        emit_js: Callable[[str], None],
        on_finish: Callable[[PopupSubmission], None],
        on_minimize: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
    ) -> None:
        self._selected_text = selected_text
        self._provider_badge = provider_badge
        self._presets = tuple(presets)
        self._transcribe_once = transcribe_once
        self._stream_preview = stream_preview
        self._emit_js = emit_js
        self._on_finish = on_finish
        self._on_minimize = on_minimize
        self._on_open_settings = on_open_settings
        self._state = CommandBarState(
            selected_text=selected_text,
            auto_listen=auto_listen and transcribe_once is not None,
        )
        self._active_preset_id: str | None = None
        self._finished = False
        self._finish_lock = threading.Lock()
        self._stream_generation = 0

    def build_state_payload(self) -> dict[str, Any]:
        """Build a JSON-serializable view model snapshot for the HTML surface."""
        phase = self._state.phase
        preview = self._state.preview_text
        diff_segments: list[dict[str, str]] = []
        diff_stats: dict[str, int] | None = None
        if phase is CommandBarPhase.PREVIEW and preview:
            diff_segments = [
                {"kind": seg.kind, "text": seg.text} for seg in compute_word_diff(self._selected_text, preview)
            ]
            stats = compute_diff_stats(self._selected_text, preview)
            diff_stats = {
                "added_words": stats.added_words,
                "removed_words": stats.removed_words,
                "original_chars": stats.original_chars,
                "revised_chars": stats.revised_chars,
            }
        return {
            "selected_text": self._selected_text,
            "selected_chars": len(self._selected_text),
            "provider_badge": self._provider_badge,
            "command": self._state.command,
            "active_preset_id": self._active_preset_id,
            "phase": phase.value,
            "is_listening": self._state.is_listening,
            "has_voice": self._transcribe_once is not None,
            "has_stream": self._stream_preview is not None,
            "preview_text": preview,
            "diff_segments": diff_segments,
            "diff_stats": diff_stats,
            "error": self._state.error_message,
            "presets": [
                {
                    "id": p.preset_id,
                    "label": p.label,
                    "command": p.command,
                    "shortcut_index": p.shortcut_index,
                }
                for p in self._presets
            ],
        }

    def push_state(self) -> None:
        """Push the latest state snapshot into the WebView JS runtime."""
        payload = json.dumps(self.build_state_payload())
        self._emit_js(f"window.__clipboardAI && window.__clipboardAI.applyState({payload});")

    def _finish_once(self, submission: PopupSubmission) -> None:
        with self._finish_lock:
            if self._finished:
                return
            self._finished = True
            self._stream_generation += 1
        self._on_finish(submission)

    def ready(self) -> None:
        """Called by JS once the document finishes initializing."""
        self.push_state()
        if self._state.is_listening:
            self._start_voice_worker()

    def set_command(self, text: str) -> None:
        """Update typed instruction text from JS."""
        self._active_preset_id = None
        self._state.set_command(text)

    def select_preset(self, preset_id: str) -> None:
        """Activate a preset chip and immediately stream a preview when available."""
        preset = next((p for p in self._presets if p.preset_id == preset_id), None)
        if preset is None:
            return
        self._active_preset_id = preset.preset_id
        cmd = self._state.apply_preset(preset)
        if self._stream_preview is not None:
            self.run_preview(cmd)
        else:
            self.push_state()

    def run_preview(self, command: str) -> None:
        """Stream a live preview for ``command`` on a background worker thread."""
        if self._stream_preview is None:
            self.accept(command, copy_only=False)
            return
        if not self._state.begin_streaming(command):
            self.push_state()
            return

        with self._finish_lock:
            self._stream_generation += 1
            generation = self._stream_generation

        self.push_state()
        stream_fn = self._stream_preview

        def worker() -> None:
            try:
                for chunk in stream_fn(command):
                    if self._is_stale(generation):
                        return
                    self._state.append_chunk(chunk)
                    self.push_state()
                if self._is_stale(generation):
                    return
                self._state.finish_streaming()
                self.push_state()
            except ClipboardAIError as exc:
                if self._is_stale(generation):
                    return
                self._state.fail_streaming(str(exc))
                self.push_state()

        threading.Thread(target=worker, daemon=True, name="webview-stream-worker").start()

    def _is_stale(self, generation: int) -> bool:
        with self._finish_lock:
            return self._finished or self._stream_generation != generation

    def _start_voice_worker(self) -> None:
        if self._transcribe_once is None:
            return
        stop_event = self._state.stop_voice_event
        transcribe_fn = self._transcribe_once

        def worker() -> None:
            try:
                transcript = transcribe_fn(stop_event)
            except ClipboardAIError as exc:
                logger.warning("Voice capture inside WebView command bar failed: %s", exc)
                self._state.stop_voice()
                self._state.fail_streaming(f"Voice error: {exc}")
                self.push_state()
                return
            if not transcript:
                self._state.stop_voice()
                self._state.fail_streaming(
                    "No speech heard — check your microphone in Voice & Audio, type a command, or pick a preset."
                )
                self.push_state()
                return
            updated = self._state.apply_voice_transcript(transcript)
            if updated is not None:
                self._active_preset_id = None
                if self._stream_preview is not None:
                    self.run_preview(updated)
                    return
            self.push_state()

        threading.Thread(target=worker, daemon=True, name="webview-voice-worker").start()

    def toggle_voice(self) -> None:
        """Start or stop microphone command capture."""
        if self._transcribe_once is None:
            return
        if self._state.is_listening:
            self._state.stop_voice()
            self.push_state()
        else:
            self._state.start_voice()
            self.push_state()
            self._start_voice_worker()

    def retry(self) -> None:
        """Clear previous output and re-run streaming preview for the current command."""
        cmd = self._state.command
        self._state.retry()
        if self._stream_preview is not None and cmd.strip():
            self.run_preview(cmd)
        else:
            self.push_state()

    def accept(self, command: str, copy_only: bool = False) -> None:
        """Accept the current command (and streamed preview if available)."""
        self._finish_once(self._state.accept(command_override=command, copy_only=copy_only))

    def cancel(self) -> None:
        """Cancel the command bar and halt any active voice capture."""
        self._finish_once(self._state.cancel())

    def minimize(self) -> None:
        """Minimize the command bar window."""
        if self._on_minimize is not None:
            self._on_minimize()

    def open_settings(self) -> None:
        """Close the command bar cleanly and switch focus to the Settings Studio."""
        self._finish_once(self._state.cancel())
        if self._on_open_settings is not None:
            self._on_open_settings()


class WebViewCommandPopup:
    """Modern frameless Edge WebView2 Spotlight command bar with CustomTkinter fallback.

    Delegates to a resident ``CommandBarHost`` in live daemon mode for instant
    show/hide, or opens a one-shot standalone window when invoked directly.
    Falls back seamlessly to ``ModernCommandPopup`` if ``pywebview`` is unavailable.
    """

    def __init__(
        self,
        *,
        title: str = "Clipboard AI Assistant",
        width_px: int = 696,
        height_px: int = 516,
        auto_listen: bool = True,
        provider_badge: str = "Gemini",
        presets: Sequence[PromptPreset] = DEFAULT_PRESETS,
        host: CommandBarHost | None = None,
    ) -> None:
        self._title = title
        self._width_px = max(width_px, 696)
        self._height_px = max(height_px, 516)
        self._auto_listen = auto_listen
        self._provider_badge = provider_badge
        self._presets = tuple(presets)
        self._host = host
        self._fallback = ModernCommandPopup(
            title=title,
            width_px=620,
            height_px=440,
            auto_listen=auto_listen,
            provider_badge=provider_badge,
            presets=presets,
        )

    def prompt(
        self,
        *,
        selected_text: str,
        transcribe_once: Callable[[threading.Event], str | None] | None = None,
        stream_preview: Callable[[str], Iterator[str]] | None = None,
    ) -> PopupSubmission:
        """Open the floating Spotlight command bar and return the user's decision."""
        if self._host is not None:
            return self._host.prompt_command_bar(
                selected_text=selected_text,
                provider_badge=self._provider_badge,
                auto_listen=self._auto_listen,
                presets=self._presets,
                transcribe_once=transcribe_once,
                stream_preview=stream_preview,
            )

        try:
            import webview
        except ImportError:
            logger.info("pywebview unavailable; falling back to CustomTkinter command bar.")
            return self._fallback.prompt(
                selected_text=selected_text,
                transcribe_once=transcribe_once,
                stream_preview=stream_preview,
            )

        result_holder: list[PopupSubmission] = []
        window_holder: list[Any] = []

        def emit_js(script: str) -> None:
            if window_holder:
                try:
                    window_holder[0].evaluate_js(script)
                except Exception:
                    logger.debug("Ignoring WebView evaluate_js error during close.", exc_info=True)

        def on_finish(submission: PopupSubmission) -> None:
            if not result_holder:
                result_holder.append(submission)
            if window_holder:
                win = window_holder[0]

                def _destroy() -> None:
                    try:
                        win.destroy()
                    except Exception:
                        logger.debug("Ignoring WebView destroy error.", exc_info=True)

                timer = threading.Timer(0.025, _destroy)
                timer.daemon = True
                timer.start()

        bridge = CommandBarBridge(
            selected_text=selected_text,
            provider_badge=self._provider_badge,
            auto_listen=self._auto_listen,
            presets=self._presets,
            transcribe_once=transcribe_once,
            stream_preview=stream_preview,
            emit_js=emit_js,
            on_finish=on_finish,
        )

        screen_w, screen_h = get_primary_screen_size()
        pos_x = max(0, (screen_w - self._width_px) // 2)
        pos_y = max(0, int((screen_h - self._height_px) * 0.32))

        window = webview.create_window(
            self._title,
            html=load_web_document("command_bar.html"),
            js_api=bridge,
            width=self._width_px,
            height=self._height_px,
            x=pos_x,
            y=pos_y,
            frameless=True,
            on_top=True,
            resizable=False,
            easy_drag=False,
            transparent=is_windows(),
            background_color="#13161e",
        )
        window_holder.append(window)

        icon_file = app_icon_path()

        def on_started() -> None:
            hwnd = wait_for_window_hwnd(window, timeout_s=3.0)
            if hwnd is not None:
                apply_windows_chrome(hwnd, rounded=True, dark=True, acrylic=True)
                set_window_icon(hwnd, icon_file)

        webview.start(func=on_started, gui="edgechromium", icon=str(icon_file) if icon_file else None)
        return result_holder[0] if result_holder else PopupSubmission(command="", cancelled=True)
