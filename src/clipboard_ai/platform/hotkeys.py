"""Global hotkey registration backend wrapping ``keyboard`` lazily."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Protocol, cast

from clipboard_ai.domain.errors import ClipboardAIError

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class _KeyboardModule(Protocol):
    """Minimal subset of the ``keyboard`` module used by this adapter."""

    def add_hotkey(self, hotkey: str, callback: Callable[[], None]) -> object: ...

    def remove_hotkey(self, hotkey_or_callback: object) -> None: ...


class KeyboardHotkeyBackend:
    """Global hotkey backend satisfying ``HotkeyBackend``.

    Args:
        keyboard_module: Optional pre-imported replacement for the ``keyboard`` library.
    """

    def __init__(self, *, keyboard_module: _KeyboardModule | None = None) -> None:
        self._keyboard = keyboard_module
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
        """Register a global hotkey combination.

        Args:
            combo: Hotkey string (for example ``ctrl+alt+p``).
            callback: Zero-argument callable invoked when pressed.
        """
        if not combo.strip():
            raise ValueError("Hotkey combination must be non-empty.")
        kb = self._get_keyboard()
        handle = kb.add_hotkey(combo.strip(), callback)
        self._handles.append(handle)
        logger.info("Registered global hotkey '%s'.", combo.strip())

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

    def wait(self, stop_event: threading.Event) -> None:
        """Block until ``stop_event`` is signalled."""
        stop_event.wait()
