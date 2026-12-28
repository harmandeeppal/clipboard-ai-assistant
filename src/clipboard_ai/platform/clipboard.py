"""System clipboard adapter that preserves the user's original clipboard."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, cast

from clipboard_ai.domain.errors import ClipboardError

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class SystemClipboardBackend:
    """Clipboard backend using ``pyperclip`` and ``keyboard`` with restoration.

    Always restores the prior clipboard contents inside a ``finally`` block so
    capture and paste operations never silently clobber user data.

    Args:
        copy_retries: Number of attempts to copy selected text.
        copy_delay_ms: Delay in milliseconds between clearing, copying, and reading.
        paste_delay_ms: Delay in milliseconds after sending paste before restoring clipboard.
        max_text_chars: Maximum permitted selection or output character length.
        get_clipboard: Optional callable replacing ``pyperclip.paste``.
        set_clipboard: Optional callable replacing ``pyperclip.copy``.
        send_hotkey: Optional callable replacing ``keyboard.press_and_release``.
        sleep: Injectable sleep callable in seconds.
    """

    def __init__(
        self,
        *,
        copy_retries: int = 3,
        copy_delay_ms: int = 150,
        paste_delay_ms: int = 120,
        max_text_chars: int = 20000,
        get_clipboard: Callable[[], str] | None = None,
        set_clipboard: Callable[[str], None] | None = None,
        send_hotkey: Callable[[str], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if copy_retries < 1:
            raise ValueError("copy_retries must be >= 1.")
        if max_text_chars < 1:
            raise ValueError("max_text_chars must be >= 1.")
        self._copy_retries = copy_retries
        self._copy_delay_s = max(0, copy_delay_ms) / 1000.0
        self._paste_delay_s = max(0, paste_delay_ms) / 1000.0
        self._max_text_chars = max_text_chars
        self._get_clipboard = get_clipboard
        self._set_clipboard = set_clipboard
        self._send_hotkey = send_hotkey
        self._sleep = sleep

    def _resolve_clipboard_fns(self) -> tuple[Callable[[], str], Callable[[str], None]]:
        if self._get_clipboard is not None and self._set_clipboard is not None:
            return self._get_clipboard, self._set_clipboard
        try:
            import pyperclip
        except ImportError as exc:
            raise ClipboardError(
                "Missing optional dependency 'pyperclip'. Install with: pip install '.[desktop]'"
            ) from exc
        get_fn = self._get_clipboard or pyperclip.paste
        set_fn = self._set_clipboard or pyperclip.copy
        return get_fn, set_fn

    def _resolve_hotkey_fn(self) -> Callable[[str], None]:
        if self._send_hotkey is not None:
            return self._send_hotkey
        from clipboard_ai.ui.win32_window import is_windows, send_ctrl_key

        if is_windows():

            def _win32_send(combo: str) -> None:
                normalized = combo.strip().lower()
                if normalized == "ctrl+c" and send_ctrl_key(ord("C")):
                    return
                if normalized == "ctrl+v" and send_ctrl_key(ord("V")):
                    return
                import keyboard

                keyboard.press_and_release(combo)

            return _win32_send
        try:
            import keyboard
        except ImportError as exc:
            raise ClipboardError(
                "Missing optional dependency 'keyboard'. Install with: pip install '.[desktop]'"
            ) from exc
        return cast("Callable[[str], None]", keyboard.press_and_release)

    def _validate_length(self, text: str) -> None:
        if len(text) > self._max_text_chars:
            raise ClipboardError(f"Text length {len(text)} exceeds configured limit of {self._max_text_chars} chars.")

    def capture_selection(self) -> str | None:
        """Copy currently selected text while restoring the original clipboard.

        Returns:
            Stripped selected text, or ``None`` if no text was selected.

        Raises:
            ClipboardError: When selection exceeds ``max_text_chars`` or OS access fails.
        """
        get_fn, set_fn = self._resolve_clipboard_fns()
        hotkey_fn = self._resolve_hotkey_fn()
        original = get_fn()
        selected: str | None = None
        try:
            for _ in range(self._copy_retries):
                set_fn("")
                if self._copy_delay_s > 0.0:
                    self._sleep(self._copy_delay_s)
                hotkey_fn("ctrl+c")
                if self._copy_delay_s > 0.0:
                    self._sleep(self._copy_delay_s)
                candidate = get_fn()
                if candidate and candidate.strip():
                    selected = candidate.strip()
                    break
        except ClipboardError:
            raise
        except Exception as exc:
            raise ClipboardError(f"Failed to capture selected text: {exc}") from exc
        finally:
            try:
                set_fn(original)
            except Exception:
                logger.warning("Failed to restore original clipboard after capture.", exc_info=True)

        if selected is not None:
            self._validate_length(selected)
        return selected

    def _paste_text(self, text: str) -> None:
        if not text:
            raise ClipboardError("Cannot paste empty text.")
        self._validate_length(text)

        get_fn, set_fn = self._resolve_clipboard_fns()
        hotkey_fn = self._resolve_hotkey_fn()
        original = get_fn()
        try:
            set_fn(text)
            if self._copy_delay_s > 0.0:
                self._sleep(self._copy_delay_s)
            hotkey_fn("ctrl+v")
            if self._paste_delay_s > 0.0:
                self._sleep(self._paste_delay_s)
        except ClipboardError:
            raise
        except Exception as exc:
            raise ClipboardError(f"Failed to paste text: {exc}") from exc
        finally:
            try:
                set_fn(original)
            except Exception:
                logger.warning("Failed to restore original clipboard after paste.", exc_info=True)

    def replace_selection(self, text: str) -> None:
        """Replace active selection by pasting ``text`` and restoring the clipboard."""
        self._paste_text(text)

    def insert_text(self, text: str) -> None:
        """Insert ``text`` at the active cursor and restore the clipboard."""
        self._paste_text(text)
