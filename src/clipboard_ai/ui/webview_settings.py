"""Edge WebView2 tabbed Settings Studio bridge and standalone opener."""

from __future__ import annotations

import importlib.util
import logging
import threading
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.config.user_settings import default_user_settings_path
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.platform.audio import list_input_devices, probe_microphone
from clipboard_ai.providers.model_catalog import (
    DEFAULT_GEMINI_MODELS,
    ModelOption,
    list_gemini_models,
    list_ollama_models,
    probe_voice_backend_status,
)
from clipboard_ai.ui.settings_dialog import SettingsFormController, SettingsFormValues
from clipboard_ai.ui.web_assets import app_icon_path, load_web_document
from clipboard_ai.ui.win32_window import (
    apply_windows_chrome,
    get_primary_screen_size,
    is_windows,
    set_window_icon,
    wait_for_window_hwnd,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore

logger = logging.getLogger(__name__)


def _ensure_model_included(models: list[ModelOption], current_id: str) -> list[dict[str, str]]:
    items = [{"id": m.id, "label": m.label} for m in models]
    cleaned = current_id.strip()
    if cleaned and not any(item["id"] == cleaned for item in items):
        items.insert(0, {"id": cleaned, "label": f"{cleaned} (current)"})
    return items


def _resolve_api_key_source(config: AppConfig, secret_store: SecretStore) -> tuple[bool, bool, str]:
    has_keyring = bool(secret_store.get_secret(config.gemini.api_key_env))
    has_env = bool(config.gemini.api_key and config.gemini.api_key != "your-gemini-api-key-here")
    if has_keyring:
        return True, has_env, "keyring"
    if has_env:
        return False, True, "env"
    return False, False, "none"


def build_sanitized_settings_state(config: AppConfig, secret_store: SecretStore) -> dict[str, Any]:
    """Serialize editable settings without ever exposing raw API key values to JS."""
    has_keyring, has_env, source = _resolve_api_key_source(config, secret_store)
    return {
        "llm_provider": config.llm_provider,
        "stt_provider": config.stt_provider,
        "gemini_model": config.gemini.model,
        "gemini_models": _ensure_model_included(list(DEFAULT_GEMINI_MODELS), config.gemini.model),
        "has_keyring_key": has_keyring,
        "has_env_key": has_env,
        "api_key_source": source,
        "has_gemini_api_key": has_keyring or has_env,
        "ollama_base_url": config.ollama.base_url,
        "ollama_model": config.ollama.model,
        "whisper_model_size": config.whisper.model_size,
        "hotkey_dictate": config.hotkeys.dictate,
        "hotkey_refine_voice": config.hotkeys.refine_voice,
        "hotkey_refine_popup": config.hotkeys.refine_popup,
        "hotkey_stop_recording": config.hotkeys.stop_recording,
        "silence_timeout_s": str(config.audio.silence_timeout_s),
        "max_duration_s": str(config.audio.max_duration_s),
        "input_device_index": config.audio.input_device_index,
        "audio_devices": list_input_devices(),
        "pyaudio_installed": importlib.util.find_spec("pyaudio") is not None,
        "voice_status": probe_voice_backend_status(config, secret_store),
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
        on_minimize: Callable[[], None] | None = None,
        unified_mode: bool = False,
        get_config: Callable[[], AppConfig] | None = None,
        get_app_status: Callable[[], dict[str, Any]] | None = None,
        on_saved: Callable[[AppConfig], dict[str, Any] | None] | None = None,
        on_toggle_pause: Callable[[], bool] | None = None,
        on_open_command_bar: Callable[[str | None], None] | None = None,
        on_undo: Callable[[], None] | None = None,
        on_refine_scratchpad: Callable[[str, str], dict[str, Any]] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self._config = config
        self._secret_store = secret_store
        self._controller = SettingsFormController(
            settings_path=settings_path,
            secret_store=secret_store,
            config_path=config_path,
        )
        self._on_close = on_close
        self._on_minimize = on_minimize
        self._unified_mode = unified_mode
        self._get_config = get_config
        self._get_app_status = get_app_status
        self._on_saved = on_saved
        self._on_toggle_pause = on_toggle_pause
        self._on_open_command_bar = on_open_command_bar
        self._on_undo = on_undo
        self._on_refine_scratchpad = on_refine_scratchpad
        self._on_quit = on_quit

    def _active_config(self) -> AppConfig:
        if self._get_config is not None:
            return self._get_config()
        return self._config

    def get_initial_state(self) -> dict[str, Any]:
        """Return sanitized settings payload for rendering in the WebView."""
        current_cfg = self._active_config()
        self._config = current_cfg
        payload = build_sanitized_settings_state(current_cfg, self._secret_store)
        payload["unified_mode"] = self._unified_mode
        payload["app_status"] = self._get_app_status() if self._get_app_status is not None else None
        return payload

    def fetch_gemini_models(self, api_key_override: str = "") -> dict[str, Any]:
        """Fetch available Gemini ``generateContent`` models using header auth."""
        cfg = self._active_config()
        effective_key = (
            api_key_override.strip() or self._secret_store.get_secret(cfg.gemini.api_key_env) or cfg.gemini.api_key
        )
        try:
            models, source = list_gemini_models(
                base_url=cfg.gemini.base_url,
                api_key=effective_key,
            )
        except ClipboardAIError:
            models, source = list(DEFAULT_GEMINI_MODELS), "fallback"
        return {
            "models": _ensure_model_included(models, cfg.gemini.model),
            "source": source,
        }

    def fetch_ollama_models(self, base_url_override: str = "") -> dict[str, Any]:
        """Detect locally installed Ollama models from ``GET /api/tags``."""
        cfg = self._active_config()
        target = base_url_override.strip() or cfg.ollama.base_url
        try:
            models, source = list_ollama_models(base_url=target)
        except ClipboardAIError:
            return {"models": [], "source": "fallback"}
        return {
            "models": [{"id": m.id, "label": m.label} for m in models],
            "source": source,
        }

    def minimize(self) -> None:
        """Minimize the Settings Studio window."""
        if self._on_minimize is not None:
            self._on_minimize()

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate and persist updated preferences and keyring secret changes."""
        cfg = self._active_config()
        raw_max_dur = payload.get("max_duration_s")
        raw_device = payload.get("input_device_index")
        values = SettingsFormValues(
            llm_provider=str(payload.get("llm_provider", cfg.llm_provider)),
            stt_provider=str(payload.get("stt_provider", cfg.stt_provider)),
            gemini_model=str(payload.get("gemini_model", cfg.gemini.model)),
            ollama_base_url=str(payload.get("ollama_base_url", cfg.ollama.base_url)),
            ollama_model=str(payload.get("ollama_model", cfg.ollama.model)),
            whisper_model_size=str(payload.get("whisper_model_size", cfg.whisper.model_size)),
            hotkey_dictate=str(payload.get("hotkey_dictate", cfg.hotkeys.dictate)),
            hotkey_refine_voice=str(payload.get("hotkey_refine_voice", cfg.hotkeys.refine_voice)),
            hotkey_refine_popup=str(payload.get("hotkey_refine_popup", cfg.hotkeys.refine_popup)),
            silence_timeout_s=str(payload.get("silence_timeout_s", cfg.audio.silence_timeout_s)),
            max_duration_s=str(raw_max_dur) if raw_max_dur is not None else None,
            input_device_index=(str(raw_device) if raw_device is not None else "")
            if "input_device_index" in payload
            else None,
            new_gemini_api_key=str(payload.get("new_gemini_api_key", "")),
            clear_gemini_api_key=bool(payload.get("clear_gemini_api_key", False)),
        )
        try:
            updated_cfg = self._controller.save(values)
        except ClipboardAIError as exc:
            return {"ok": False, "error": str(exc)}
        self._config = updated_cfg
        if self._unified_mode:
            if self._on_saved is not None:
                self._on_saved(updated_cfg)
            return {"ok": True, "reloaded": True, "state": self.get_initial_state()}
        self._on_close(True)
        return {"ok": True}

    def cancel(self) -> None:
        """Close (or hide to tray in unified mode) without persisting changes."""
        self._on_close(False)

    def toggle_pause(self) -> dict[str, Any]:
        """Toggle assistant pause state from the Home dashboard."""
        paused = self._on_toggle_pause() if self._on_toggle_pause is not None else False
        return {"ok": True, "paused": paused, "state": self.get_initial_state()}

    def open_command_bar(self, sample_text: str = "") -> None:
        """Open the Spotlight command bar from the Home dashboard."""
        if self._on_open_command_bar is not None:
            self._on_open_command_bar(sample_text.strip() or None)

    def test_microphone(self, device_index: str = "") -> dict[str, Any]:
        """Record a brief in-memory mic sample and return RMS level diagnostics."""
        raw = str(device_index).strip().lower()
        parsed: int | None
        if not raw or raw == "default":
            parsed = None
        else:
            try:
                parsed = int(raw)
            except ValueError:
                return {"ok": False, "error": "Invalid microphone selection."}
        return probe_microphone(device_index=parsed, duration_s=1.5)

    def undo_last(self) -> None:
        """Undo the most recent clipboard replacement from the Home dashboard."""
        if self._on_undo is not None:
            self._on_undo()

    def refine_scratchpad(self, text: str, command: str) -> dict[str, Any]:
        """Run an in-memory AI test refinement on the Home dashboard."""
        if self._on_refine_scratchpad is None:
            return {"ok": False, "error": "Live assistant is not active in standalone settings mode."}
        return self._on_refine_scratchpad(str(text), str(command))

    def quit_app(self) -> None:
        """Terminate the entire desktop assistant cleanly."""
        if self._on_quit is not None:
            self._on_quit()


class _Destroyable(Protocol):
    def destroy(self) -> None: ...


def _destroy_later(window: _Destroyable, delay_s: float = 0.025) -> None:
    def _do() -> None:
        try:
            window.destroy()
        except Exception:
            logger.debug("Ignoring WebView Settings destroy error.", exc_info=True)

    timer = threading.Timer(delay_s, _do)
    timer.daemon = True
    timer.start()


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
            _destroy_later(window_holder[0])

    def on_minimize() -> None:
        if window_holder:
            win = window_holder[0]

            def _do_min() -> None:
                try:
                    win.minimize()
                except Exception:
                    logger.debug("Ignoring WebView minimize error.", exc_info=True)

            timer = threading.Timer(0.025, _do_min)
            timer.daemon = True
            timer.start()

    bridge = SettingsBridge(
        config=config,
        secret_store=secret_store,
        settings_path=settings_path or default_user_settings_path(),
        config_path=config_path,
        on_close=on_close,
        on_minimize=on_minimize,
    )

    width, height = 760, 680
    screen_w, screen_h = get_primary_screen_size()
    pos_x = max(0, (screen_w - width) // 2)
    pos_y = max(0, (screen_h - height) // 2)
    icon_file = app_icon_path()

    window = webview.create_window(
        "Clipboard AI Assistant — Settings",
        html=load_web_document("settings.html"),
        js_api=bridge,
        width=width,
        height=height,
        x=pos_x,
        y=pos_y,
        frameless=True,
        on_top=False,
        resizable=False,
        easy_drag=False,
        transparent=is_windows(),
        background_color="#13161e",
    )
    window_holder.append(window)

    def on_started() -> None:
        hwnd = wait_for_window_hwnd(window, timeout_s=3.0)
        if hwnd is not None:
            apply_windows_chrome(hwnd, rounded=True, dark=True, acrylic=True)
            set_window_icon(hwnd, icon_file)

    webview.start(func=on_started, gui="edgechromium", icon=str(icon_file) if icon_file else None)
    return saved_flag[0]
