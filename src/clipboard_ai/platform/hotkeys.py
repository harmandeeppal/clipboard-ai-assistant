"""Global hotkey registration backend wrapping ``keyboard`` lazily."""

from __future__ import annotations

import logging
import platform
import threading
import time
from typing import TYPE_CHECKING, Any, Protocol, cast

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.platform.win32_hotkeys import Win32HotkeyBackend

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class _KeyboardModule(Protocol):
    """Minimal subset of the ``keyboard`` module used by this adapter."""

    def add_hotkey(
        self,
        hotkey: str,
        callback: Callable[[], None],
        *,
        trigger_on_release: bool = False,
    ) -> object: ...

    def remove_hotkey(self, hotkey_or_callback: object) -> None: ...


class KeyboardHotkeyBackend:
    """Global hotkey backend satisfying ``HotkeyBackend``.

    Registers hotkeys with ``trigger_on_release=True`` and per-combo debouncing
    so OS key-repeat never floods worker threads and modifier keys (``Alt``/``Ctrl``)
    are released before clipboard capture runs.

    Args:
        keyboard_module: Optional pre-imported replacement for the ``keyboard`` library.
        debounce_s: Minimum elapsed seconds between accepted triggers of the same hotkey.
        monotonic: Injectable monotonic clock in seconds.
    """

    def __init__(
        self,
        *,
        keyboard_module: _KeyboardModule | None = None,
        debounce_s: float = 0.35,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if debounce_s < 0.0:
            raise ValueError("debounce_s must be >= 0.")
        self._keyboard = keyboard_module
        self._debounce_s = debounce_s
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._last_trigger: dict[str, float] = {}
        self._handles: list[Any] = []

    def _get_keyboard(self) -> _KeyboardModule:
        if self._keyboard is not None:
            return self._keyboard
        try:
            import keyboard
        except ImportError as exc:
            raise ClipboardAIError(
                "Missing optional dependency 'keyboard'. Install with: pip install '.[desktop]'"
            ) from exc
        typed_keyboard = cast("_KeyboardModule", keyboard)
        self._keyboard = typed_keyboard
        return typed_keyboard

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        """Register a debounced release-triggered global hotkey combination.

        Args:
            combo: Hotkey string (for example ``ctrl+alt+p``).
            callback: Zero-argument callable invoked on key release.
        """
        normalized = combo.strip()
        if not normalized:
            raise ValueError("Hotkey combination must be non-empty.")
        kb = self._get_keyboard()

        def _debounced() -> None:
            now = self._monotonic()
            with self._lock:
                previous = self._last_trigger.get(normalized)
                if previous is not None and (now - previous) < self._debounce_s:
                    return
                self._last_trigger[normalized] = now
            callback()

        handle = kb.add_hotkey(normalized, _debounced, trigger_on_release=False)
        self._handles.append(handle)
        logger.info("Registered global hotkey '%s'.", normalized)

    def unregister_all(self) -> None:
        """Unregister all hotkeys owned by this backend."""
        if not self._handles:
            return
        kb = self._get_keyboard()
        for handle in self._handles:
            try:
                kb.remove_hotkey(handle)
            except Exception:
                logger.debug("Ignoring error removing hotkey handle.", exc_info=True)
        self._handles.clear()
        with self._lock:
            self._last_trigger.clear()

    def wait(self, stop_event: threading.Event) -> None:
        """Block until ``stop_event`` is signalled."""
        stop_event.wait()


def create_hotkey_backend() -> Win32HotkeyBackend | KeyboardHotkeyBackend:
    """Return the native Win32 hotkey backend on Windows, or ``keyboard`` fallback elsewhere."""
    if platform.system() == "Windows":
        return Win32HotkeyBackend()
    return KeyboardHotkeyBackend()
