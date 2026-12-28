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
