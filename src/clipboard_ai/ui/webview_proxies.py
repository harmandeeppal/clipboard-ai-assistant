"""Stable thread-safe JS API proxies for resident Edge WebView2 windows."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

    from clipboard_ai.ui.webview_command_bar import CommandBarBridge
    from clipboard_ai.ui.webview_settings import SettingsBridge


class CommandBarApiProxy:
    """Stable JS API proxy forwarding calls to the active ``CommandBarBridge``."""

    def __init__(self, *, on_fallback_cancel: Callable[[], None], on_fallback_minimize: Callable[[], None]) -> None:
        self._bridge: CommandBarBridge | None = None
        self._lock = threading.Lock()
        self._fallback_cancel = on_fallback_cancel
        self._fallback_minimize = on_fallback_minimize

    def set_bridge(self, bridge: CommandBarBridge | None) -> None:
        """Swap the active ``CommandBarBridge`` target."""
        with self._lock:
            self._bridge = bridge

    def current(self) -> CommandBarBridge | None:
        """Return the currently bound ``CommandBarBridge``, if any."""
        with self._lock:
            return self._bridge

    def ready(self) -> None:
        """Notify the active bridge that the HTML surface initialized."""
        if (bridge := self.current()) is not None:
            bridge.ready()

    def set_command(self, text: str) -> None:
        """Update the user's command text."""
        if (bridge := self.current()) is not None:
            bridge.set_command(text)

    def select_preset(self, preset_id: str) -> None:
        """Activate a preset chip."""
        if (bridge := self.current()) is not None:
            bridge.select_preset(preset_id)

    def run_preview(self, command: str) -> None:
        """Stream a live preview for ``command``."""
        if (bridge := self.current()) is not None:
            bridge.run_preview(command)

    def toggle_voice(self) -> None:
        """Start or stop microphone command capture."""
        if (bridge := self.current()) is not None:
            bridge.toggle_voice()

    def retry(self) -> None:
        """Re-run preview for the current command."""
        if (bridge := self.current()) is not None:
            bridge.retry()

    def accept(self, command: str, copy_only: bool = False) -> None:
        """Accept the current command and close the command bar."""
        if (bridge := self.current()) is not None:
            bridge.accept(command, copy_only=copy_only)

    def minimize(self) -> None:
        """Minimize the command bar window (with fallback if unbound)."""
        if (bridge := self.current()) is not None:
            bridge.minimize()
        else:
            self._fallback_minimize()

    def open_settings(self) -> None:
        """Dismiss the command bar and show the Settings tab."""
        if (bridge := self.current()) is not None:
            bridge.open_settings()
        else:
            self._fallback_cancel()

    def cancel(self) -> None:
        """Cancel and hide the command bar (with fallback if unbound)."""
        if (bridge := self.current()) is not None:
            bridge.cancel()
        else:
            self._fallback_cancel()


class MainAppApiProxy:
    """Stable JS API proxy forwarding calls to the permanent unified ``SettingsBridge``."""

    def __init__(self, *, on_fallback_close: Callable[[], None], on_fallback_minimize: Callable[[], None]) -> None:
        self._bridge: SettingsBridge | None = None
        self._lock = threading.Lock()
        self._fallback_close = on_fallback_close
        self._fallback_minimize = on_fallback_minimize

    def set_bridge(self, bridge: SettingsBridge | None) -> None:
        """Bind the permanent unified ``SettingsBridge``."""
        with self._lock:
            self._bridge = bridge

    def current(self) -> SettingsBridge | None:
        """Return the currently bound ``SettingsBridge``, if any."""
        with self._lock:
            return self._bridge

    def get_initial_state(self) -> dict[str, Any]:
        """Return sanitized runtime and settings state."""
        bridge = self.current()
        return bridge.get_initial_state() if bridge is not None else {}

    def fetch_gemini_models(self, api_key_override: str = "") -> dict[str, Any]:
        """Fetch live Gemini model choices."""
        bridge = self.current()
        return (
            bridge.fetch_gemini_models(api_key_override) if bridge is not None else {"models": [], "source": "fallback"}
        )

    def fetch_ollama_models(self, base_url_override: str = "") -> dict[str, Any]:
        """Detect locally installed Ollama models."""
        bridge = self.current()
        return (
            bridge.fetch_ollama_models(base_url_override)
            if bridge is not None
            else {"models": [], "source": "fallback"}
        )

    def minimize(self) -> None:
        """Minimize the unified main window (with fallback if unbound)."""
        if (bridge := self.current()) is not None:
            bridge.minimize()
        else:
            self._fallback_minimize()

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate, save, and hot-reload settings."""
        bridge = self.current()
        return bridge.save(payload) if bridge is not None else {"ok": False, "error": "Window is not ready yet."}

    def cancel(self) -> None:
        """Hide the main window to the system tray (with fallback if unbound)."""
        if (bridge := self.current()) is not None:
            bridge.cancel()
        else:
            self._fallback_close()

    def toggle_pause(self) -> dict[str, Any]:
        """Toggle assistant pause state."""
        bridge = self.current()
        return bridge.toggle_pause() if bridge is not None else {"ok": False, "paused": False}

    def open_command_bar(self, sample_text: str = "") -> None:
        """Open the Spotlight command bar overlay."""
        if (bridge := self.current()) is not None:
            bridge.open_command_bar(sample_text)

    def test_microphone(self, device_index: str = "") -> dict[str, Any]:
        """Run a short in-memory microphone level check."""
        bridge = self.current()
        return bridge.test_microphone(device_index) if bridge is not None else {"ok": False, "error": "Not ready."}

    def undo_last(self) -> None:
        """Undo the most recent clipboard replacement."""
        if (bridge := self.current()) is not None:
            bridge.undo_last()

    def refine_scratchpad(self, text: str, command: str) -> dict[str, Any]:
        """Run an in-memory AI test refinement."""
        bridge = self.current()
        return (
            bridge.refine_scratchpad(text, command)
            if bridge is not None
            else {"ok": False, "error": "Window is not ready yet."}
        )

    def quit_app(self) -> None:
        """Quit the entire desktop application."""
        if (bridge := self.current()) is not None:
            bridge.quit_app()
        else:
            self._fallback_close()
