from pathlib import Path

import pytest

from clipboard_ai.config.loader import load_config
from clipboard_ai.config.secrets import InMemorySecretStore
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.ui.settings_dialog import SettingsFormController, SettingsFormValues


def _valid_values(**overrides: object) -> SettingsFormValues:
    base = {
        "llm_provider": "ollama",
        "stt_provider": "whisper",
        "gemini_model": "gemini-3.5-flash-lite",
        "ollama_base_url": "http://127.0.0.1:11434",
        "ollama_model": "mistral",
        "whisper_model_size": "small.en",
        "hotkey_dictate": "ctrl+alt+space",
        "hotkey_refine_voice": "ctrl+alt+right",
        "hotkey_refine_popup": "ctrl+alt+p",
        "silence_timeout_s": "0.6",
        "new_gemini_api_key": "stored-in-keyring",
        "clear_gemini_api_key": False,
    }
    base.update(overrides)
    return SettingsFormValues(**base)  # type: ignore[arg-type]


def test_settings_controller_saves_preferences_and_secret_separately(tmp_path: Path):
    settings_path = tmp_path / "settings.json"
    secrets = InMemorySecretStore()
    controller = SettingsFormController(settings_path=settings_path, secret_store=secrets)

    updated = controller.save(_valid_values())
    assert updated.llm_provider == "ollama"
    assert updated.stt_provider == "whisper"
    assert updated.ollama.model == "mistral"
    assert updated.audio.silence_timeout_s == pytest.approx(0.6)
    assert secrets.get_secret("GEMINI_API_KEY") == "stored-in-keyring"
    # Secret must never appear inside JSON settings file.
    assert "stored-in-keyring" not in settings_path.read_text(encoding="utf-8")

    # Clearing removes key from secret store.
    controller.save(_valid_values(new_gemini_api_key="", clear_gemini_api_key=True))
    assert secrets.get_secret("GEMINI_API_KEY") is None


def test_settings_controller_rolls_back_invalid_updates(tmp_path: Path):
    settings_path = tmp_path / "settings.json"
    secrets = InMemorySecretStore()
    controller = SettingsFormController(settings_path=settings_path, secret_store=secrets)
    controller.save(_valid_values())

    with pytest.raises(ConfigError):
        controller.save(_valid_values(ollama_base_url="http://remote.example.com:11434"))

    reloaded = load_config(environ={}, user_settings_path=settings_path, secret_store=secrets)
    assert reloaded.ollama.base_url == "http://127.0.0.1:11434"
