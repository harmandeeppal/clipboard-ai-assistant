"""Optional Win32/DWM window styling helpers for frameless WebView2 surfaces."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import logging
import platform
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_SYSTEMBACKDROP_TYPE = 38
_DWMWCP_ROUND = 2
_DWMSBT_TRANSIENTWINDOW = 3

_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_NOACTIVATE = 0x08000000

_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020

_WM_SETICON = 0x0080
_ICON_SMALL = 0
_ICON_BIG = 1
_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x0010
_LR_DEFAULTSIZE = 0x0040

_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_VK_CONTROL = 0x11


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def get_foreground_hwnd() -> int | None:
    """Return the currently focused Win32 window handle, or ``None``."""
    if not is_windows():
        return None
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return None
    try:
        hwnd = int(windll.user32.GetForegroundWindow())
        return hwnd if hwnd > 0 else None
    except (AttributeError, OSError):
        return None


def restore_foreground_hwnd(hwnd: int | None) -> None:
    """Restore keyboard focus to a previously captured Win32 window handle."""
    if not is_windows() or hwnd is None or hwnd <= 0:
        return
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        windll.user32.SetForegroundWindow(wintypes.HWND(hwnd))
    except (AttributeError, OSError):
        logger.debug("Skipping optional foreground restore.", exc_info=True)


def send_ctrl_key(vk_code: int) -> bool:
    """Send an atomic ``Ctrl+<vk_code>`` shortcut via Win32 ``SendInput``."""
    if not is_windows():
        return False
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return False
    events = (
        (_VK_CONTROL, 0),
        (vk_code, 0),
        (vk_code, _KEYEVENTF_KEYUP),
        (_VK_CONTROL, _KEYEVENTF_KEYUP),
    )
    inputs = (_INPUT * len(events))()
    for idx, (vk, flags) in enumerate(events):
        inputs[idx].type = _INPUT_KEYBOARD
        inputs[idx].u.ki = _KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    try:
        sent = int(windll.user32.SendInput(len(events), ctypes.byref(inputs), ctypes.sizeof(_INPUT)))
        return sent == len(events)
    except (AttributeError, OSError):
        logger.debug("Win32 SendInput failed for ctrl+vk=%#x.", vk_code, exc_info=True)
        return False


class _MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


def is_windows() -> bool:
    """Return ``True`` when running on Windows."""
    return platform.system() == "Windows"


def get_primary_screen_size() -> tuple[int, int]:
    """Return primary display ``(width, height)`` in pixels with safe fallback."""
    if not is_windows():
        return (1920, 1080)
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return (1920, 1080)
    try:
        user32 = windll.user32
        width = int(user32.GetSystemMetrics(0))
        height = int(user32.GetSystemMetrics(1))
        if width > 0 and height > 0:
            return (width, height)
    except (AttributeError, OSError):
        logger.debug("Falling back to default screen metrics.", exc_info=True)
    return (1920, 1080)


def get_window_hwnd(window: object) -> int | None:
    """Extract a Win32 HWND integer from a ``pywebview`` WinForms window if available."""
    if not is_windows():
        return None
    try:
        native = getattr(window, "native", None)
        handle = getattr(native, "Handle", None)
        if handle is None:
            return None
        to_int64 = getattr(handle, "ToInt64", None)
        if callable(to_int64):
            hwnd = int(to_int64())
            return hwnd if hwnd > 0 else None
        return int(handle) or None
    except (AttributeError, TypeError, ValueError, OSError):
        logger.debug("Unable to read native HWND from WebView window.", exc_info=True)
        return None


def wait_for_window_hwnd(window: object, *, timeout_s: float = 3.0) -> int | None:
    """Poll until the native WinForms window handle is created or ``timeout_s`` elapses."""
    if not is_windows():
        return None
    deadline = time.monotonic() + max(0.1, timeout_s)
    while time.monotonic() < deadline:
        hwnd = get_window_hwnd(window)
        if hwnd is not None:
            return hwnd
        time.sleep(0.04)
    return get_window_hwnd(window)


def move_window(hwnd: int, x: int, y: int) -> None:
    """Reposition a Win32 window without changing size, Z-order, or focus."""
    if not is_windows() or hwnd <= 0:
        return
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        windll.user32.SetWindowPos(
            wintypes.HWND(hwnd),
            0,
            int(x),
            int(y),
            0,
            0,
            _SWP_NOSIZE | _SWP_NOZORDER | _SWP_NOACTIVATE,
        )
    except (AttributeError, OSError):
        logger.debug("Skipping optional Win32 window reposition.", exc_info=True)


def set_window_icon(hwnd: int, icon_path: Path | None) -> None:
    """Apply a ``.ico`` file to a Win32 window title bar, taskbar button, and Alt+Tab."""
    if not is_windows() or hwnd <= 0 or icon_path is None or not icon_path.is_file():
        return
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        user32 = windll.user32
        icon_handle = user32.LoadImageW(
            0,
            str(icon_path),
            _IMAGE_ICON,
            0,
            0,
            _LR_LOADFROMFILE | _LR_DEFAULTSIZE,
        )
        if icon_handle:
            user32.SendMessageW(wintypes.HWND(hwnd), _WM_SETICON, _ICON_SMALL, icon_handle)
            user32.SendMessageW(wintypes.HWND(hwnd), _WM_SETICON, _ICON_BIG, icon_handle)
    except (AttributeError, OSError):
        logger.debug("Skipping optional Win32 window icon update.", exc_info=True)


def apply_windows_chrome(
    hwnd: int,
    *,
    rounded: bool = True,
    dark: bool = True,
    acrylic: bool = False,
    no_activate: bool = False,
    tool_window: bool = False,
    pill_radius_px: int | None = None,
    exact_size: tuple[int, int] | None = None,
) -> None:
    """Apply subtle DWM dark mode, rounded corners, and HUD style flags on Windows.

    Safe no-op on non-Windows platforms or if an individual DWM attribute is
    unsupported (e.g. older Windows 10 builds).
    """
    if not is_windows() or hwnd <= 0:
        return
    windll: Any = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        dwmapi = windll.dwmapi
        user32 = windll.user32
        gdi32 = windll.gdi32
    except (AttributeError, OSError):
        return

    try:
        if dark:
            dark_val = wintypes.DWORD(1)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                _DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(dark_val),
                ctypes.sizeof(dark_val),
            )
        if rounded:
            corner_val = wintypes.DWORD(_DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                _DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(corner_val),
                ctypes.sizeof(corner_val),
            )
        if acrylic:
            margins = _MARGINS(-1, -1, -1, -1)
            dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd), ctypes.byref(margins))
            backdrop_val = wintypes.DWORD(_DWMSBT_TRANSIENTWINDOW)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                _DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(backdrop_val),
                ctypes.sizeof(backdrop_val),
            )

        if no_activate or tool_window:
            get_style = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_style = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            current = int(get_style(wintypes.HWND(hwnd), _GWL_EXSTYLE))
            updated = current
            if no_activate:
                updated |= _WS_EX_NOACTIVATE
            if tool_window:
                updated |= _WS_EX_TOOLWINDOW
            if updated != current:
                set_style(wintypes.HWND(hwnd), _GWL_EXSTYLE, updated)

        if exact_size is not None:
            target_w, target_h = exact_size
            user32.SetWindowPos(
                wintypes.HWND(hwnd),
                0,
                0,
                0,
                target_w,
                target_h,
                _SWP_NOMOVE | _SWP_NOZORDER | _SWP_NOACTIVATE | _SWP_FRAMECHANGED,
            )
        elif no_activate or tool_window:
            user32.SetWindowPos(
                wintypes.HWND(hwnd),
                0,
                0,
                0,
                0,
                0,
                _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOZORDER | _SWP_NOACTIVATE | _SWP_FRAMECHANGED,
            )

        if pill_radius_px is not None and pill_radius_px > 0:
            rect = wintypes.RECT()
            if user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                if width > 0 and height > 0:
                    diameter = min(pill_radius_px * 2, height)
                    region = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
                    if region:
                        user32.SetWindowRgn(wintypes.HWND(hwnd), region, True)
    except (AttributeError, OSError):
        logger.debug("Skipping optional DWM/Win32 chrome styling.", exc_info=True)
