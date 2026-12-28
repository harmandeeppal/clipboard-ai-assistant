"""Resident main-thread Edge WebView2 host for the unified desktop assistant."""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.config.user_settings import default_user_settings_path
from clipboard_ai.domain.models import PopupSubmission
from clipboard_ai.ui.web_assets import app_icon_path, load_web_document
from clipboard_ai.ui.webview_command_bar import CommandBarBridge
from clipboard_ai.ui.webview_proxies import CommandBarApiProxy, MainAppApiProxy
from clipboard_ai.ui.win32_window import (
    apply_windows_chrome,
    get_foreground_hwnd,
    get_primary_screen_size,
    get_window_hwnd,
    is_windows,
    move_window,
    restore_foreground_hwnd,
    set_window_icon,
    wait_for_window_hwnd,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from pathlib import Path

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore
    from clipboard_ai.ui.presets import PromptPreset
    from clipboard_ai.ui.webview_settings import SettingsBridge

logger = logging.getLogger(__name__)
_OFFSCREEN_POS = -32000


def is_webview_available() -> bool:
    """Return ``True`` when optional ``pywebview`` is importable."""
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return True


def _schedule_ui(action: Callable[[], None], delay_s: float = 0.025) -> None:
    """Dispatch a WinForms window operation off the WebView2 COM callback thread."""
    timer = threading.Timer(delay_s, action)
    timer.daemon = True
    timer.start()


class _WebViewWindow(Protocol):
    events: Any

    def evaluate_js(self, script: str) -> object: ...
    def show(self) -> None: ...
    def hide(self) -> None: ...
    def minimize(self) -> None: ...
    def restore(self) -> None: ...
    def destroy(self) -> None: ...


class WebViewDesktopHost:
    """Owns the single main-thread ``pywebview`` event loop for the unified app."""

    def __init__(self, *, stop_event: threading.Event, title: str = "Clipboard AI Assistant") -> None:
        self._stop_event = stop_event
        self._title = title
        self._cmd_proxy = CommandBarApiProxy(
            on_fallback_cancel=lambda: _schedule_ui(self._hide_cmd_overlay),
            on_fallback_minimize=lambda: _schedule_ui(lambda: self._minimize(self._cmd_window)),
        )
        self._main_proxy = MainAppApiProxy(
            on_fallback_close=self.hide_main_window,
            on_fallback_minimize=self.minimize_main_window,
        )
        self._main_window: _WebViewWindow | None = None
        self._cmd_window: _WebViewWindow | None = None
        self._hud_window: _WebViewWindow | None = None
        self._cmd_active = False
        self._hud_active = False
        self._hud_timer: threading.Timer | None = None
        self._hud_lock = threading.Lock()
        self._ready = threading.Event()
        self._shutting_down = False
        self._initial_section = "home"
        self._cmd_pos = (100, 100)
        self._hud_pos = (100, 100)

    def attach_main_bridge(self, bridge: SettingsBridge, *, initial_section: str = "home") -> None:
        """Attach the permanent unified bridge before ``run_forever()`` starts."""
        self._initial_section = initial_section
        self._main_proxy.set_bridge(bridge)

    def _eval(self, window: _WebViewWindow | None, script: str) -> None:
        if window is None or self._shutting_down:
            return
        try:
            window.evaluate_js(script)
        except Exception:
            logger.debug("Ignoring WebView evaluate_js error.", exc_info=True)

    def _show(self, window: _WebViewWindow | None) -> None:
        if window is None or self._shutting_down:
            return
        try:
            window.show()
        except Exception:
            logger.debug("Ignoring WebView show error.", exc_info=True)

    def _restore(self, window: _WebViewWindow | None) -> None:
        if window is None or self._shutting_down:
            return
        try:
            window.restore()
        except Exception:
            logger.debug("Ignoring WebView restore error.", exc_info=True)

    def _hide(self, window: _WebViewWindow | None) -> None:
        if window is None:
            return
        try:
            window.hide()
        except Exception:
            logger.debug("Ignoring WebView hide error.", exc_info=True)

    def _minimize(self, window: _WebViewWindow | None) -> None:
        if window is None:
            return
        try:
            window.minimize()
        except Exception:
            logger.debug("Ignoring WebView minimize error.", exc_info=True)

    def _move_and_show(self, window: _WebViewWindow | None, pos: tuple[int, int]) -> None:
        if window is None or self._shutting_down:
            return
        hwnd = get_window_hwnd(window)
        if hwnd is not None:
            move_window(hwnd, pos[0], pos[1])
        self._show(window)

    def _hide_cmd_overlay(self) -> None:
        self._cmd_active = False
        self._hide(self._cmd_window)
        self._cmd_proxy.set_bridge(None)

    def hide_main_window(self) -> None:
        """Hide the unified main window to the system tray off the COM thread."""
        _schedule_ui(lambda: self._hide(self._main_window))

    def minimize_main_window(self) -> None:
        """Minimize the unified main window off the COM thread."""
        _schedule_ui(lambda: self._minimize(self._main_window))

    def push_main_state(self, state: dict[str, Any]) -> None:
        """Push an updated sanitized runtime/settings snapshot to the main window."""
        if not self._ready.is_set() or self._shutting_down:
            return
        payload = json.dumps(state)
        self._eval(
            self._main_window,
            f"window.__clipboardSettings && window.__clipboardSettings.applyState({payload});",
        )

    def show_main_window(self, section: str = "home") -> None:
        """Restore and bring the unified main window to the requested tab."""
        if not self._ready.wait(timeout=5.0) or self._main_window is None:
            return
        bridge = self._main_proxy.current()
        if bridge is not None:
            self.push_main_state(bridge.get_initial_state())
        safe_section = json.dumps(section)
        self._eval(
            self._main_window,
            f"window.__clipboardSettings && window.__clipboardSettings.switchSection({safe_section});",
        )

        def _restore_and_show() -> None:
            self._restore(self._main_window)
            self._show(self._main_window)

        _schedule_ui(_restore_and_show, delay_s=0.01)

    def notify_hud(self, state: str, message: str) -> None:
        """Update and show the non-activating floating pill HUD."""
        if not self._ready.is_set() or self._shutting_down or self._hud_window is None:
            return
        payload = json.dumps({"state": state, "message": message})
        with self._hud_lock:
            if self._hud_timer is not None:
                self._hud_timer.cancel()
                self._hud_timer = None
            self._hud_active = True
            self._eval(self._hud_window, f"window.__clipboardHUD && window.__clipboardHUD.update({payload});")
            self._move_and_show(self._hud_window, self._hud_pos)
            if state in {"ready", "error", "paused"}:
                delay_s = 1.4 if state == "ready" else 2.2

                def _auto_hide() -> None:
                    self._hud_active = False
                    self._hide(self._hud_window)

                timer = threading.Timer(delay_s, _auto_hide)
                timer.daemon = True
                self._hud_timer = timer
                timer.start()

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
        """Show the resident Spotlight command bar and block until finished."""
        if not self._ready.wait(timeout=5.0) or self._cmd_window is None:
            return PopupSubmission(command="", cancelled=True)

        done = threading.Event()
        holder: list[PopupSubmission] = []
        prev_hwnd = get_foreground_hwnd()

        def on_finish(submission: PopupSubmission) -> None:
            if not holder:
                holder.append(submission)
            self._cmd_active = False

            def _hide_and_release() -> None:
                if not submission.cancelled and not submission.copy_only and prev_hwnd is not None:
                    # Restore focus BEFORE hiding so Windows honours SetForegroundWindow.
                    restore_foreground_hwnd(prev_hwnd)
                self._hide(self._cmd_window)
                self._cmd_proxy.set_bridge(None)
                if not submission.cancelled and not submission.copy_only and prev_hwnd is not None:
                    time.sleep(0.12)
                done.set()

            _schedule_ui(_hide_and_release)

        bridge = CommandBarBridge(
            selected_text=selected_text,
            provider_badge=provider_badge,
            auto_listen=auto_listen,
            presets=presets,
            transcribe_once=transcribe_once,
            stream_preview=stream_preview,
            emit_js=lambda script: self._eval(self._cmd_window, script),
            on_finish=on_finish,
            on_minimize=lambda: _schedule_ui(lambda: self._minimize(self._cmd_window)),
            on_open_settings=lambda: self.show_main_window("providers"),
        )
        self._cmd_proxy.set_bridge(bridge)
        self._cmd_active = True
        self._eval(self._cmd_window, "window.__clipboardAI && window.__clipboardAI.setTab('preview');")
        bridge.push_state()
        self._move_and_show(self._cmd_window, self._cmd_pos)
        if auto_listen and transcribe_once is not None:
            bridge.ready()

        while not done.wait(timeout=0.1):
            if self._stop_event.is_set() or self._shutting_down:
                bridge.cancel()
                break

        return holder[0] if holder else PopupSubmission(command="", cancelled=True)

    def open_settings(
        self,
        *,
        config: AppConfig,
        secret_store: SecretStore,
        settings_path: Path | None = None,
        config_path: Path | None = None,
    ) -> bool:
        """Focus the unified main window on its Providers tab."""
        _ = (config, secret_store, settings_path or default_user_settings_path(), config_path)
        self.show_main_window("providers")
        return False

    def run_forever(self, *, start_hidden: bool = False) -> None:
        """Create the unified main window and hidden overlays, then run the GUI loop."""
        import webview

        screen_w, screen_h = get_primary_screen_size()
        use_transparent = is_windows()
        icon_file = app_icon_path()

        main_w, main_h = 780, 690
        cmd_w, cmd_h = 696, 516
        hud_w, hud_h = 308, 46
        self._cmd_pos = (max(0, (screen_w - cmd_w) // 2), max(0, int((screen_h - cmd_h) * 0.32)))
        self._hud_pos = (max(0, (screen_w - hud_w) // 2), max(0, screen_h - 96))

        main_win = webview.create_window(
            self._title,
            html=load_web_document("settings.html"),
            js_api=self._main_proxy,
            width=main_w,
            height=main_h,
            x=max(0, (screen_w - main_w) // 2),
            y=max(0, (screen_h - main_h) // 2),
            frameless=True,
            on_top=False,
            hidden=start_hidden,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#13161e",
        )
        cmd_win = webview.create_window(
            f"{self._title} — Command Bar",
            html=load_web_document("command_bar.html"),
            js_api=self._cmd_proxy,
            width=cmd_w,
            height=cmd_h,
            x=_OFFSCREEN_POS,
            y=_OFFSCREEN_POS,
            frameless=True,
            on_top=True,
            hidden=True,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#13161e",
        )
        hud_win = webview.create_window(
            f"{self._title} HUD",
            html=load_web_document("hud.html"),
            width=hud_w,
            height=hud_h,
            min_size=(200, 36),
            x=_OFFSCREEN_POS,
            y=_OFFSCREEN_POS,
            frameless=True,
            on_top=True,
            focus=False,
            hidden=True,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#12151d",
        )
        if main_win is None or cmd_win is None or hud_win is None:
            raise RuntimeError("pywebview failed to create application windows.")
        self._main_window = main_win
        self._cmd_window = cmd_win
        self._hud_window = hud_win

        def _hide_cmd_if_idle() -> None:
            if not self._cmd_active:
                self._hide(cmd_win)

        def _hide_hud_if_idle() -> None:
            if not self._hud_active:
                self._hide(hud_win)

        def _on_main_closing() -> bool | None:
            if self._shutting_down:
                return None
            self.hide_main_window()
            return False

        def _on_cmd_closing() -> bool | None:
            if self._shutting_down:
                return None
            _schedule_ui(self._hide_cmd_overlay)
            return False

        cmd_win.events.loaded += _hide_cmd_if_idle
        hud_win.events.loaded += _hide_hud_if_idle
        main_win.events.closing += _on_main_closing
        cmd_win.events.closing += _on_cmd_closing

        def on_started() -> None:
            for win in (main_win, cmd_win):
                hwnd = wait_for_window_hwnd(win, timeout_s=3.0)
                if hwnd is not None:
                    apply_windows_chrome(hwnd, rounded=True, dark=True, acrylic=True)
                    set_window_icon(hwnd, icon_file)
            hud_hwnd = wait_for_window_hwnd(hud_win, timeout_s=3.0)
            if hud_hwnd is not None:
                apply_windows_chrome(
                    hud_hwnd,
                    rounded=True,
                    dark=True,
                    acrylic=True,
                    no_activate=True,
                    tool_window=True,
                    pill_radius_px=23,
                    exact_size=(hud_w, hud_h),
                )
                set_window_icon(hud_hwnd, icon_file)
            _hide_cmd_if_idle()
            _hide_hud_if_idle()
            if start_hidden:
                self._hide(main_win)
            self._ready.set()
            if not start_hidden:
                self._show(main_win)
                bridge = self._main_proxy.current()
                if bridge is not None:
                    self.push_main_state(bridge.get_initial_state())
                safe_sec = json.dumps(self._initial_section)
                self._eval(
                    main_win,
                    f"window.__clipboardSettings && window.__clipboardSettings.switchSection({safe_sec});",
                )

            def _watch_stop() -> None:
                self._stop_event.wait()
                self._shutting_down = True
                with self._hud_lock:
                    if self._hud_timer is not None:
                        self._hud_timer.cancel()
                        self._hud_timer = None
                for win in (hud_win, cmd_win, main_win):
                    try:
                        win.destroy()
                    except Exception:
                        logger.debug("Ignoring WebView shutdown error.", exc_info=True)

            threading.Thread(target=_watch_stop, daemon=True, name="webview-shutdown-watcher").start()

        webview.start(func=on_started, gui="edgechromium", icon=str(icon_file) if icon_file else None)
