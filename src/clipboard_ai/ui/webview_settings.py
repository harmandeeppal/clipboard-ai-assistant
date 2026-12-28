"""Edge WebView2 tabbed Settings Studio bridge and standalone opener."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from clipboard_ai.config.user_settings import default_user_settings_path
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.ui.settings_dialog import SettingsFormController, SettingsFormValues
from clipboard_ai.ui.web_assets import load_web_document
from clipboard_ai.ui.win32_window import apply_windows_chrome, get_primary_screen_size, get_window_hwnd, is_windows

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore

logger = logging.getLogger(__name__)


def build_sanitized_settings_state(config: AppConfig, secret_store: SecretStore) -> dict[str, Any]:
    """Serialize editable settings without ever exposing raw API key values to JS."""
    has_key = bool(secret_store.get_secret(config.gemini.api_key_env))
    return {
        "llm_provider": config.llm_provider,
        "stt_provider": config.stt_provider,
        "gemini_model": config.gemini.model,
        "has_gemini_api_key": has_key,
        "ollama_base_url": config.ollama.base_url,
        "ollama_model": config.ollama.model,
        "whisper_model_size": config.whisper.model_size,
        "hotkey_dictate": config.hotkeys.dictate,
        "hotkey_refine_voice": config.hotkeys.refine_voice,
        "hotkey_refine_popup": config.hotkeys.refine_popup,
        "silence_timeout_s": str(config.audio.silence_timeout_s),
    }


class SettingsBridge:
    """JS-callable bridge for ``settings.html`` backed by ``SettingsFormController``."""

    def __init__(
        self,
        *,
        config: AppConfig,
        secret_store: SecretStore,
        settings_path: Path,
        config_path: Path | None,
        on_close: Callable[[bool], None],
    ) -> None:
        self._config = config
        self._secret_store = secret_store
        self._controller = SettingsFormController(
            settings_path=settings_path,
            secret_store=secret_store,
            config_path=config_path,
        )
        self._on_close = on_close

    def get_initial_state(self) -> dict[str, Any]:
        """Return sanitized settings payload for rendering in the WebView."""
        return build_sanitized_settings_state(self._config, self._secret_store)

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate and persist updated preferences and keyring secret changes."""
        values = SettingsFormValues(
            llm_provider=str(payload.get("llm_provider", self._config.llm_provider)),
            stt_provider=str(payload.get("stt_provider", self._config.stt_provider)),
            gemini_model=str(payload.get("gemini_model", self._config.gemini.model)),
            ollama_base_url=str(payload.get("ollama_base_url", self._config.ollama.base_url)),
            ollama_model=str(payload.get("ollama_model", self._config.ollama.model)),
            whisper_model_size=str(payload.get("whisper_model_size", self._config.whisper.model_size)),
            hotkey_dictate=str(payload.get("hotkey_dictate", self._config.hotkeys.dictate)),
            hotkey_refine_voice=str(payload.get("hotkey_refine_voice", self._config.hotkeys.refine_voice)),
            hotkey_refine_popup=str(payload.get("hotkey_refine_popup", self._config.hotkeys.refine_popup)),
            silence_timeout_s=str(payload.get("silence_timeout_s", self._config.audio.silence_timeout_s)),
            new_gemini_api_key=str(payload.get("new_gemini_api_key", "")),
            clear_gemini_api_key=bool(payload.get("clear_gemini_api_key", False)),
        )
        try:
            self._controller.save(values)
        except ClipboardAIError as exc:
            return {"ok": False, "error": str(exc)}
        self._on_close(True)
        return {"ok": True}

    def cancel(self) -> None:
        """Close the Settings Studio without persisting changes."""
        self._on_close(False)


def open_webview_settings_dialog(
    *,
    config: AppConfig,
    secret_store: SecretStore,
    settings_path: Path | None = None,
    config_path: Path | None = None,
) -> bool:
    """Open the standalone frameless WebView2 Settings Studio window.

    Raises:
        ClipboardAIError: When ``pywebview`` is unavailable or fails to start.
    """
    try:
        import webview
    except ImportError as exc:
        raise ClipboardAIError("Optional dependency 'pywebview' is not installed.") from exc

    saved_flag = [False]
    window_holder: list[Any] = []

    def on_close(saved: bool) -> None:
        saved_flag[0] = saved
        if window_holder:
            try:
                window_holder[0].destroy()
            except Exception:
                logger.debug("Ignoring WebView Settings destroy error.", exc_info=True)

    bridge = SettingsBridge(
        config=config,
        secret_store=secret_store,
        settings_path=settings_path or default_user_settings_path(),
        config_path=config_path,
        on_close=on_close,
    )

    width, height = 760, 610
    screen_w, screen_h = get_primary_screen_size()
    pos_x = max(0, (screen_w - width) // 2)
    pos_y = max(0, (screen_h - height) // 2)

    window = webview.create_window(
        "Clipboard AI Assistant — Settings",
        html=load_web_document("settings.html"),
        js_api=bridge,
        width=width,
        height=height,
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

    def on_started() -> None:
        hwnd = get_window_hwnd(window)
        if hwnd is not None:
            apply_windows_chrome(hwnd, rounded=True, dark=True, acrylic=True)

    webview.start(func=on_started, gui="edgechromium")
    return saved_flag[0]
