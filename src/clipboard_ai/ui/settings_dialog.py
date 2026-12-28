"""In-app Settings dialog backed by OS keyring and per-user settings JSON."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.config.loader import load_config
from clipboard_ai.config.user_settings import default_user_settings_path, load_user_overrides, save_user_overrides
from clipboard_ai.domain.errors import ClipboardAIError, ConfigError

if TYPE_CHECKING:
    from pathlib import Path

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SettingsFormValues:
    """Editable values collected from the Settings dialog."""

    llm_provider: str
    stt_provider: str
    gemini_model: str
    ollama_base_url: str
    ollama_model: str
    whisper_model_size: str
    hotkey_dictate: str
    hotkey_refine_voice: str
    hotkey_refine_popup: str
    silence_timeout_s: str
    max_duration_s: str | None = None
    input_device_index: str | None = None
    new_gemini_api_key: str = ""
    clear_gemini_api_key: bool = False


class SettingsFormController:
    """Validates and persists non-secret preferences and keyring secrets.

    Kept decoupled from GUI toolkits so every validation and persistence rule
    is unit-tested deterministically offline.
    """

    def __init__(
        self,
        *,
        settings_path: Path,
        secret_store: SecretStore,
        config_path: Path | None = None,
    ) -> None:
        self._settings_path = settings_path
        self._secret_store = secret_store
        self._config_path = config_path

    def save(self, values: SettingsFormValues) -> AppConfig:
        """Validate ``values`` against schema rules before saving.

        Returns:
            Re-validated ``AppConfig`` reflecting the saved preferences.

        Raises:
            ConfigError: If any field fails validation.
        """
        try:
            silence_timeout = float(values.silence_timeout_s.strip())
        except ValueError as exc:
            raise ConfigError("Silence timeout must be a valid number.") from exc

        audio_overrides: dict[str, Any] = {"silence_timeout_s": silence_timeout}
        if values.max_duration_s is not None and values.max_duration_s.strip():
            try:
                audio_overrides["max_duration_s"] = float(values.max_duration_s.strip())
            except ValueError as exc:
                raise ConfigError("Max recording duration must be a valid number.") from exc
        if values.input_device_index is not None:
            raw_dev = values.input_device_index.strip().lower()
            if not raw_dev or raw_dev == "default":
                audio_overrides["input_device_index"] = None
            else:
                try:
                    audio_overrides["input_device_index"] = int(raw_dev)
                except ValueError as exc:
                    raise ConfigError("Input microphone selection must be a valid device index.") from exc

        overrides: dict[str, Any] = {
            "llm_provider": values.llm_provider.strip().lower(),
            "stt_provider": values.stt_provider.strip().lower(),
            "gemini": {"model": values.gemini_model.strip()},
            "ollama": {
                "base_url": values.ollama_base_url.strip(),
                "model": values.ollama_model.strip(),
            },
            "whisper": {"model_size": values.whisper_model_size.strip()},
            "hotkeys": {
                "dictate": values.hotkey_dictate.strip().lower(),
                "refine_voice": values.hotkey_refine_voice.strip().lower(),
                "refine_popup": values.hotkey_refine_popup.strip().lower(),
            },
            "audio": audio_overrides,
        }

        existing = load_user_overrides(self._settings_path)
        save_user_overrides(self._settings_path, overrides)
        try:
            validated = load_config(
                self._config_path,
                environ={},
                user_settings_path=self._settings_path,
                secret_store=self._secret_store,
            )
        except ClipboardAIError:
            # Roll back invalid settings immediately so disk stays clean.
            save_user_overrides(self._settings_path, existing)
            raise

        key_env = validated.gemini.api_key_env
        if values.clear_gemini_api_key:
            self._secret_store.delete_secret(key_env)
        elif values.new_gemini_api_key.strip():
            self._secret_store.set_secret(key_env, values.new_gemini_api_key.strip())

        return load_config(
            self._config_path,
            environ={},
            user_settings_path=self._settings_path,
            secret_store=self._secret_store,
        )


class _TextEntry(Protocol):
    def get(self) -> str: ...


def open_settings_dialog(
    *,
    config: AppConfig,
    secret_store: SecretStore,
    settings_path: Path | None = None,
    config_path: Path | None = None,
) -> bool:
    """Open the in-app Settings dialog using WebView2 with CustomTkinter fallback.

    Returns:
        ``True`` if settings were saved, ``False`` if cancelled.

    Raises:
        ClipboardAIError: When GUI display or UI dependencies are unavailable.
    """
    try:
        from clipboard_ai.ui.webview_host import is_webview_available
        from clipboard_ai.ui.webview_settings import open_webview_settings_dialog

        if is_webview_available():
            return open_webview_settings_dialog(
                config=config,
                secret_store=secret_store,
                settings_path=settings_path,
                config_path=config_path,
            )
    except ClipboardAIError as exc:
        logger.info("WebView2 Settings Studio unavailable (%s); falling back to CustomTkinter.", exc)

    try:
        import customtkinter as ctk
    except ImportError as exc:
        raise ClipboardAIError(
            "Missing optional dependency 'customtkinter'. Install with: pip install '.[desktop]'"
        ) from exc

    controller = SettingsFormController(
        settings_path=settings_path or default_user_settings_path(),
        secret_store=secret_store,
        config_path=config_path,
    )
    saved_flag = [False]

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    try:
        root = ctk.CTk()
    except Exception as exc:
        raise ClipboardAIError(f"Unable to open Settings dialog (no GUI display available): {exc}") from exc

    root.title("Clipboard AI Assistant — Settings")
    root.geometry("520x590")
    root.attributes("-topmost", True)
    root.resizable(False, False)

    scroll = ctk.CTkScrollableFrame(root, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=16, pady=(12, 8))

    def add_entry(label: str, default: str, *, show: str = "") -> _TextEntry:
        ctk.CTkLabel(scroll, text=label, anchor="w", font=("Segoe UI", 11, "bold")).pack(fill="x", pady=(8, 2))
        entry: _TextEntry = ctk.CTkEntry(scroll, show=show)
        entry.insert(0, default)  # type: ignore[attr-defined]
        entry.pack(fill="x")  # type: ignore[attr-defined]
        return entry

    ctk.CTkLabel(scroll, text="LLM Provider", anchor="w", font=("Segoe UI", 11, "bold")).pack(fill="x", pady=(4, 2))
    llm_var = ctk.StringVar(value=config.llm_provider)
    ctk.CTkOptionMenu(scroll, values=["gemini", "ollama"], variable=llm_var).pack(fill="x")

    ctk.CTkLabel(scroll, text="Voice / STT Provider", anchor="w", font=("Segoe UI", 11, "bold")).pack(
        fill="x", pady=(8, 2)
    )
    stt_var = ctk.StringVar(value=config.stt_provider)
    ctk.CTkOptionMenu(scroll, values=["gemini", "whisper", "google"], variable=stt_var).pack(fill="x")

    gemini_model = add_entry("Gemini Model", config.gemini.model)
    key_status = "configured" if secret_store.get_secret(config.gemini.api_key_env) else "not set"
    api_key_entry = add_entry(f"Gemini API Key (OS Keyring — currently {key_status})", "", show="*")
    ollama_url = add_entry("Ollama Base URL", config.ollama.base_url)
    ollama_model = add_entry("Ollama Model", config.ollama.model)
    whisper_model = add_entry("Whisper Model Size", config.whisper.model_size)
    hk_dictate = add_entry("Hotkey: Dictate", config.hotkeys.dictate)
    hk_voice = add_entry("Hotkey: Voice Refine", config.hotkeys.refine_voice)
    hk_popup = add_entry("Hotkey: Command Bar", config.hotkeys.refine_popup)
    silence_entry = add_entry("Silence Auto-Stop (seconds)", str(config.audio.silence_timeout_s))

    clear_key_var = ctk.BooleanVar(value=False)
    ctk.CTkCheckBox(scroll, text="Clear stored Gemini API key", variable=clear_key_var).pack(anchor="w", pady=(8, 4))

    status_lbl = ctk.CTkLabel(root, text="", text_color="#ef4444", font=("Segoe UI", 11))
    status_lbl.pack(fill="x", padx=16)

    def on_save() -> None:
        values = SettingsFormValues(
            llm_provider=llm_var.get(),
            stt_provider=stt_var.get(),
            gemini_model=gemini_model.get(),
            ollama_base_url=ollama_url.get(),
            ollama_model=ollama_model.get(),
            whisper_model_size=whisper_model.get(),
            hotkey_dictate=hk_dictate.get(),
            hotkey_refine_voice=hk_voice.get(),
            hotkey_refine_popup=hk_popup.get(),
            silence_timeout_s=silence_entry.get(),
            new_gemini_api_key=api_key_entry.get(),
            clear_gemini_api_key=bool(clear_key_var.get()),
        )
        try:
            controller.save(values)
        except ClipboardAIError as exc:
            status_lbl.configure(text=str(exc))
            return
        saved_flag[0] = True
        root.destroy()

    btn_row = ctk.CTkFrame(root, fg_color="transparent")
    btn_row.pack(fill="x", padx=16, pady=(6, 14))
    ctk.CTkButton(btn_row, text="Cancel", width=90, fg_color="#334155", command=root.destroy).pack(side="right")
    ctk.CTkButton(btn_row, text="Save Settings", width=130, fg_color="#2563eb", command=on_save).pack(
        side="right", padx=(0, 8)
    )

    root.mainloop()
    return saved_flag[0]
