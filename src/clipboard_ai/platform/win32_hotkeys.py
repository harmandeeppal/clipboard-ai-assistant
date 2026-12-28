"""Native Win32 global hotkey backend using ``RegisterHotKey`` with ``MOD_NOREPEAT``."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import logging
import platform
import queue
import threading
import time
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.domain.errors import ClipboardAIError, ConfigError

if TYPE_CHECKING:
    from collections.abc import Callable


class _User32Lib(Protocol):
    def RegisterHotKey(self, hwnd: object, id: int, fsModifiers: int, vk: int) -> int: ...
    def UnregisterHotKey(self, hwnd: object, id: int) -> int: ...
    def PeekMessageW(self, lpMsg: object, hwnd: object, wMin: int, wMax: int, wRemove: int) -> int: ...
    def GetMessageW(self, lpMsg: object, hwnd: object, wMin: int, wMax: int) -> int: ...
    def PostThreadMessageW(self, idThread: int, msg: int, wParam: int, lParam: int) -> int: ...
    def GetAsyncKeyState(self, vKey: int) -> int: ...


class _Kernel32Lib(Protocol):
    def GetCurrentThreadId(self) -> int: ...
    def GetLastError(self) -> int: ...


logger = logging.getLogger(__name__)

_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_WIN = 0x0008
_MOD_NOREPEAT = 0x4000

_WM_HOTKEY = 0x0312
_WM_APP_CMD = 0x8001
_WM_QUIT = 0x0012
_PM_NOREMOVE = 0x0000
_ERROR_HOTKEY_ALREADY_REGISTERED = 1409

_MODIFIER_VKS = (0x11, 0x12, 0x10, 0x5B, 0x5C)  # CTRL, ALT, SHIFT, LWIN, RWIN
_MODIFIER_MAP: dict[str, int] = {
    "ctrl": _MOD_CONTROL,
    "control": _MOD_CONTROL,
    "alt": _MOD_ALT,
    "shift": _MOD_SHIFT,
    "win": _MOD_WIN,
    "windows": _MOD_WIN,
    "meta": _MOD_WIN,
}
_SPECIAL_VKS: dict[str, int] = {
    "space": 0x20,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "home": 0x24,
    "end": 0x23,
    "insert": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "backspace": 0x08,
    "pageup": 0x21,
    "page up": 0x21,
    "pagedown": 0x22,
    "page down": 0x22,
}


class _Win32MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


def parse_win32_hotkey(combo: str) -> tuple[int, int]:
    """Parse a human hotkey string into ``(modifiers, vk_code)`` for ``RegisterHotKey``.

    Args:
        combo: Shortcut string such as ``ctrl+alt+p``, ``ctrl+alt+d``, or ``ctrl+alt+right``.

    Returns:
        Tuple ``(modifiers_with_norepeat, virtual_key_code)``.

    Raises:
        ConfigError: If ``combo`` is empty, lacks a main key, or contains unknown tokens.
    """
    raw = combo.strip()
    if not raw:
        raise ConfigError("Hotkey combination must be non-empty.")

    parts = [token.strip().lower() for token in raw.split("+") if token.strip()]
    if not parts:
        raise ConfigError(f"Invalid hotkey combination: '{combo}'.")

    modifiers = 0
    vk_code: int | None = None
    for token in parts:
        if token in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[token]
            continue
        if vk_code is not None:
            raise ConfigError(f"Hotkey '{combo}' must contain exactly one non-modifier key.")
        if token in _SPECIAL_VKS:
            vk_code = _SPECIAL_VKS[token]
        elif len(token) == 1 and "a" <= token <= "z":
            vk_code = ord(token.upper())
        elif len(token) == 1 and "0" <= token <= "9":
            vk_code = ord(token)
        elif token.startswith("f") and token[1:].isdigit():
            num = int(token[1:])
            if 1 <= num <= 12:
                vk_code = 0x6F + num
            else:
                raise ConfigError(f"Unsupported function key '{token}' in hotkey '{combo}'.")
        else:
            raise ConfigError(f"Unsupported key '{token}' in hotkey '{combo}'.")

    if vk_code is None:
        raise ConfigError(f"Hotkey '{combo}' must include a non-modifier key.")
    return (modifiers | _MOD_NOREPEAT, vk_code)


def _get_win32_libs() -> tuple[_User32Lib, _Kernel32Lib]:
    if platform.system() != "Windows":
        raise ClipboardAIError("Win32HotkeyBackend is only supported on Windows.")
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        raise ClipboardAIError("Win32 ctypes bindings are unavailable.")
    return windll.user32, windll.kernel32


def _wait_for_modifiers_release(user32: _User32Lib, timeout_s: float) -> None:
    if timeout_s <= 0.0:
        return
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not any(int(user32.GetAsyncKeyState(vk)) & 0x8000 for vk in _MODIFIER_VKS):
            return
        time.sleep(0.01)


class Win32HotkeyBackend:
    """Global hotkey backend using native Win32 ``RegisterHotKey`` on a message-loop thread.

    Avoids low-level ``WH_KEYBOARD_LL`` keylogger hooks and fires reliably on Windows
    even when other apps (such as Electron/Chrome) monitor modifier keys.
    """

    def __init__(
        self,
        *,
        debounce_s: float = 0.35,
        modifier_release_timeout_s: float = 0.40,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if debounce_s < 0.0:
            raise ValueError("debounce_s must be >= 0.")
        self._debounce_s = debounce_s
        self._modifier_release_timeout_s = max(0.0, modifier_release_timeout_s)
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._cmds: queue.Queue[tuple[str, tuple[Any, ...], threading.Event, list[Exception | None]]] = queue.Queue()
        self._callbacks: dict[int, tuple[str, Callable[[], None]]] = {}
        self._last_trigger: dict[str, float] = {}
        self._next_id = 1
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._loop_ready = threading.Event()

    def _ensure_loop_started(self) -> tuple[_User32Lib, int]:
        user32, kernel32 = _get_win32_libs()
        with self._lock:
            if self._thread is not None and self._thread.is_alive() and self._thread_id is not None:
                return user32, self._thread_id
            self._loop_ready.clear()
            thread = threading.Thread(
                target=self._run_loop,
                args=(user32, kernel32),
                daemon=True,
                name="win32-hotkey-loop",
            )
            self._thread = thread
            thread.start()
        if not self._loop_ready.wait(timeout=3.0) or self._thread_id is None:
            raise ClipboardAIError("Timed out starting Win32 hotkey message loop.")
        return user32, self._thread_id

    def _dispatch_command(self, op: str, args: tuple[Any, ...] = ()) -> None:
        user32, tid = self._ensure_loop_started()
        done = threading.Event()
        err_holder: list[Exception | None] = [None]
        self._cmds.put((op, args, done, err_holder))
        user32.PostThreadMessageW(tid, _WM_APP_CMD, 0, 0)
        if not done.wait(timeout=3.0):
            raise ClipboardAIError(f"Timed out executing Win32 hotkey command '{op}'.")
        if err_holder[0] is not None:
            raise err_holder[0]

    def _process_pending_commands(self, user32: _User32Lib, kernel32: _Kernel32Lib) -> None:
        while True:
            try:
                op, args, done, err_holder = self._cmds.get_nowait()
            except queue.Empty:
                return
            try:
                if op == "register":
                    combo, modifiers, vk_code, callback = args
                    hotkey_id = self._next_id
                    self._next_id += 1
                    ok = bool(user32.RegisterHotKey(None, hotkey_id, modifiers, vk_code))
                    if not ok:
                        code = int(kernel32.GetLastError())
                        if code == _ERROR_HOTKEY_ALREADY_REGISTERED:
                            raise ClipboardAIError(
                                f"Hotkey '{combo}' is already in use by another application. "
                                "Pick a different shortcut in Hotkeys."
                            )
                        raise ClipboardAIError(f"Failed to register hotkey '{combo}' (Win32 error {code}).")
                    self._callbacks[hotkey_id] = (combo, callback)
                    logger.info("Registered Win32 global hotkey '%s' (id=%d).", combo, hotkey_id)
                elif op == "unregister_all":
                    for hotkey_id in list(self._callbacks):
                        user32.UnregisterHotKey(None, hotkey_id)
                    self._callbacks.clear()
                    with self._lock:
                        self._last_trigger.clear()
            except Exception as exc:  # noqa: BLE001 - marshal error back to caller thread
                err_holder[0] = exc
            finally:
                done.set()

    def _fire_hotkey(self, user32: _User32Lib, hotkey_id: int) -> None:
        entry = self._callbacks.get(hotkey_id)
        if entry is None:
            return
        combo, callback = entry
        now = self._monotonic()
        with self._lock:
            previous = self._last_trigger.get(combo)
            if previous is not None and (now - previous) < self._debounce_s:
                return
            self._last_trigger[combo] = now

        def _invoke() -> None:
            _wait_for_modifiers_release(user32, self._modifier_release_timeout_s)
            callback()

        threading.Thread(target=_invoke, daemon=True, name="win32-hotkey-dispatch").start()

    def _run_loop(self, user32: _User32Lib, kernel32: _Kernel32Lib) -> None:
        msg = _Win32MSG()
        # Force Windows to allocate this thread's message queue before accepting posts.
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, _PM_NOREMOVE)
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._loop_ready.set()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == _WM_APP_CMD:
                    self._process_pending_commands(user32, kernel32)
                elif msg.message == _WM_HOTKEY:
                    self._fire_hotkey(user32, int(msg.wParam))
        finally:
            for hotkey_id in list(self._callbacks):
                user32.UnregisterHotKey(None, hotkey_id)
            self._callbacks.clear()
            self._thread_id = None

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        """Register a global shortcut on the Win32 message-loop thread."""
        normalized = combo.strip()
        modifiers, vk_code = parse_win32_hotkey(normalized)
        self._dispatch_command("register", (normalized, modifiers, vk_code, callback))

    def unregister_all(self) -> None:
        """Unregister all Win32 hotkeys owned by this backend."""
        with self._lock:
            thread = self._thread
        if thread is None or not thread.is_alive():
            self._callbacks.clear()
            return
        self._dispatch_command("unregister_all")

    def close(self) -> None:
        """Unregister all hotkeys and exit the Win32 message-loop thread."""
        self.unregister_all()
        with self._lock:
            tid = self._thread_id
            thread = self._thread
        if tid is not None and platform.system() == "Windows":
            windll: Any = getattr(ctypes, "windll", None)
            if windll is not None:
                windll.user32.PostThreadMessageW(tid, _WM_QUIT, 0, 0)
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def wait(self, stop_event: threading.Event) -> None:
        """Block until ``stop_event`` is signalled."""
        stop_event.wait()
