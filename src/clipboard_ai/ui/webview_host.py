"""Resident main-thread Edge WebView2 host managing Command Bar, HUD, and Settings windows."""

from __future__ import annotations

import json
import logging
import threading
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.config.user_settings import default_user_settings_path
from clipboard_ai.domain.models import PopupSubmission
from clipboard_ai.ui.web_assets import app_icon_path, load_web_document
from clipboard_ai.ui.webview_command_bar import CommandBarBridge
from clipboard_ai.ui.webview_settings import SettingsBridge
from clipboard_ai.ui.win32_window import (
    apply_windows_chrome,
    get_primary_screen_size,
    is_windows,
    set_window_icon,
    wait_for_window_hwnd,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from pathlib import Path

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore
    from clipboard_ai.ui.presets import PromptPreset

logger = logging.getLogger(__name__)


def is_webview_available() -> bool:
    """Return ``True`` when optional ``pywebview`` is importable."""
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return True


class _CommandBarApiProxy:
    """Stable JS API proxy forwarding calls to the active ``CommandBarBridge``."""

    def __init__(self) -> None:
        self._bridge: CommandBarBridge | None = None
        self._lock = threading.Lock()

    def set_bridge(self, bridge: CommandBarBridge | None) -> None:
        with self._lock:
            self._bridge = bridge

    def _current(self) -> CommandBarBridge | None:
        with self._lock:
            return self._bridge

    def ready(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.ready()

    def set_command(self, text: str) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.set_command(text)

    def select_preset(self, preset_id: str) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.select_preset(preset_id)

    def run_preview(self, command: str) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.run_preview(command)

    def toggle_voice(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.toggle_voice()

    def retry(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.retry()

    def accept(self, command: str, copy_only: bool = False) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.accept(command, copy_only=copy_only)

    def cancel(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.cancel()


class _SettingsApiProxy:
    """Stable JS API proxy forwarding calls to the active ``SettingsBridge``."""

    def __init__(self) -> None:
        self._bridge: SettingsBridge | None = None
        self._lock = threading.Lock()

    def set_bridge(self, bridge: SettingsBridge | None) -> None:
        with self._lock:
            self._bridge = bridge

    def _current(self) -> SettingsBridge | None:
        with self._lock:
            return self._bridge

    def get_initial_state(self) -> dict[str, Any]:
        bridge = self._current()
        return bridge.get_initial_state() if bridge is not None else {}

    def fetch_gemini_models(self, api_key_override: str = "") -> dict[str, Any]:
        bridge = self._current()
        if bridge is None:
            return {"models": [], "source": "fallback"}
        return bridge.fetch_gemini_models(api_key_override)

    def fetch_ollama_models(self, base_url_override: str = "") -> dict[str, Any]:
        bridge = self._current()
        if bridge is None:
            return {"models": [], "source": "fallback"}
        return bridge.fetch_ollama_models(base_url_override)

    def minimize(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.minimize()

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        bridge = self._current()
        if bridge is None:
            return {"ok": False, "error": "Settings dialog is not active."}
        return bridge.save(payload)

    def cancel(self) -> None:
        bridge = self._current()
        if bridge is not None:
            bridge.cancel()


class _WebViewWindow(Protocol):
    def evaluate_js(self, script: str) -> object: ...
    def show(self) -> None: ...
    def hide(self) -> None: ...
    def minimize(self) -> None: ...
    def destroy(self) -> None: ...


class WebViewDesktopHost:
    """Owns the single main-thread ``pywebview`` event loop for instant show/hide UX."""

    def __init__(self, *, stop_event: threading.Event, title: str = "Clipboard AI Assistant") -> None:
        self._stop_event = stop_event
        self._title = title
        self._cmd_proxy = _CommandBarApiProxy()
        self._settings_proxy = _SettingsApiProxy()
        self._cmd_window: _WebViewWindow | None = None
        self._hud_window: _WebViewWindow | None = None
        self._settings_window: _WebViewWindow | None = None
        self._hud_timer: threading.Timer | None = None
        self._hud_lock = threading.Lock()
        self._ready = threading.Event()
        self._shutting_down = False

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

    def notify_hud(self, state: str, message: str) -> None:
        """Update and show the non-activating floating pill HUD."""
        if not self._ready.is_set() or self._shutting_down or self._hud_window is None:
            return
        payload = json.dumps({"state": state, "message": message})
        with self._hud_lock:
            if self._hud_timer is not None:
                self._hud_timer.cancel()
                self._hud_timer = None
            self._eval(self._hud_window, f"window.__clipboardHUD && window.__clipboardHUD.update({payload});")
            self._show(self._hud_window)
            if state in {"ready", "error", "paused"}:
                delay_s = 1.4 if state == "ready" else 2.2
                timer = threading.Timer(delay_s, lambda: self._hide(self._hud_window))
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
        """Show the resident Spotlight command bar and block until the user finishes."""
        if not self._ready.wait(timeout=5.0) or self._cmd_window is None:
            return PopupSubmission(command="", cancelled=True)

        done = threading.Event()
        holder: list[PopupSubmission] = []

        def on_finish(submission: PopupSubmission) -> None:
            if not holder:
                holder.append(submission)
            self._hide(self._cmd_window)
            self._cmd_proxy.set_bridge(None)
            done.set()

        bridge = CommandBarBridge(
            selected_text=selected_text,
            provider_badge=provider_badge,
            auto_listen=auto_listen,
            presets=presets,
            transcribe_once=transcribe_once,
            stream_preview=stream_preview,
            emit_js=lambda script: self._eval(self._cmd_window, script),
            on_finish=on_finish,
        )
        self._cmd_proxy.set_bridge(bridge)
        self._eval(self._cmd_window, "window.__clipboardAI && window.__clipboardAI.setTab('preview');")
        bridge.push_state()
        self._show(self._cmd_window)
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
        """Show the resident Settings Studio window and return whether settings were saved."""
        if not self._ready.wait(timeout=5.0) or self._settings_window is None:
            return False

        done = threading.Event()
        saved_flag = [False]

        def on_close(saved: bool) -> None:
            saved_flag[0] = saved

            def _hide_settings() -> None:
                self._hide(self._settings_window)
                self._settings_proxy.set_bridge(None)
                done.set()

            timer = threading.Timer(0.025, _hide_settings)
            timer.daemon = True
            timer.start()

        bridge = SettingsBridge(
            config=config,
            secret_store=secret_store,
            settings_path=settings_path or default_user_settings_path(),
            config_path=config_path,
            on_close=on_close,
            on_minimize=lambda: self._minimize(self._settings_window),
        )
        self._settings_proxy.set_bridge(bridge)
        payload = json.dumps(bridge.get_initial_state())
        self._eval(
            self._settings_window,
            f"window.__clipboardSettings && window.__clipboardSettings.applyState({payload});",
        )
        self._eval(
            self._settings_window,
            "window.__clipboardSettings && window.__clipboardSettings.switchSection('providers');",
        )
        self._show(self._settings_window)

        while not done.wait(timeout=0.1):
            if self._stop_event.is_set() or self._shutting_down:
                on_close(False)
                break
        return saved_flag[0]

    def run_forever(self) -> None:
        """Create hidden resident windows and block on the ``pywebview`` GUI loop."""
        import webview

        screen_w, screen_h = get_primary_screen_size()

        cmd_w, cmd_h = 696, 516
        use_transparent = is_windows()
        self._cmd_window = webview.create_window(
            self._title,
            html=load_web_document("command_bar.html"),
            js_api=self._cmd_proxy,
            width=cmd_w,
            height=cmd_h,
            x=max(0, (screen_w - cmd_w) // 2),
            y=max(0, int((screen_h - cmd_h) * 0.32)),
            frameless=True,
            on_top=True,
            hidden=True,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#13161e",
        )

        hud_w, hud_h = 308, 46
        self._hud_window = webview.create_window(
            f"{self._title} HUD",
            html=load_web_document("hud.html"),
            width=hud_w,
            height=hud_h,
            min_size=(200, 36),
            x=max(0, (screen_w - hud_w) // 2),
            y=max(0, screen_h - 96),
            frameless=True,
            on_top=True,
            focus=False,
            hidden=True,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#12151d",
        )

        set_w, set_h = 760, 680
        icon_file = app_icon_path()
        self._settings_window = webview.create_window(
            f"{self._title} — Settings",
            html=load_web_document("settings.html"),
            js_api=self._settings_proxy,
            width=set_w,
            height=set_h,
            x=max(0, (screen_w - set_w) // 2),
            y=max(0, (screen_h - set_h) // 2),
            frameless=True,
            on_top=False,
            hidden=True,
            resizable=False,
            easy_drag=False,
            transparent=use_transparent,
            background_color="#13161e",
        )

        def on_started() -> None:
            for win in (self._cmd_window, self._settings_window):
                hwnd = wait_for_window_hwnd(win, timeout_s=3.0)
                if hwnd is not None:
                    apply_windows_chrome(hwnd, rounded=True, dark=True, acrylic=True)
                    set_window_icon(hwnd, icon_file)
            hud_hwnd = wait_for_window_hwnd(self._hud_window, timeout_s=3.0)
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
            self._ready.set()

            def _watch_stop() -> None:
                self._stop_event.wait()
                self._shutting_down = True
                with self._hud_lock:
                    if self._hud_timer is not None:
                        self._hud_timer.cancel()
                        self._hud_timer = None
                for win in (self._hud_window, self._cmd_window, self._settings_window):
                    if win is not None:
                        try:
                            win.destroy()
                        except Exception:
                            logger.debug("Ignoring WebView shutdown error.", exc_info=True)

            threading.Thread(target=_watch_stop, daemon=True, name="webview-shutdown-watcher").start()

        webview.start(func=on_started, gui="edgechromium", icon=str(icon_file) if icon_file else None)
