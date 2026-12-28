import json
from pathlib import Path

import pytest

from clipboard_ai.config.loader import default_config_path, load_config, validate_live_credentials
from clipboard_ai.domain.errors import ConfigError, UnsafeUrlError


def _write_config(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _valid_raw_config() -> dict:
    return json.loads(default_config_path().read_text(encoding="utf-8"))


def test_load_default_config_with_env_overrides():
    cfg = load_config(
        environ={
            "GEMINI_API_KEY": "test-key-123456",
            "CLIPBOARD_AI_GEMINI_MODEL": "gemini-2.5-pro",
            "CLIPBOARD_AI_LOG_LEVEL": "debug",
        }
    )
    assert cfg.schema_version == 1
    assert cfg.gemini.api_key == "test-key-123456"
    assert cfg.gemini.model == "gemini-2.5-pro"
    assert cfg.logging.level == "DEBUG"


def test_rejects_bad_schema_version(tmp_path: Path):
    raw = _valid_raw_config()
    raw["schema_version"] = 2
    with pytest.raises(ConfigError, match="schema_version"):
        load_config(_write_config(tmp_path, raw), environ={})


def test_rejects_invalid_temperature_and_tokens(tmp_path: Path):
    raw = _valid_raw_config()
    raw["gemini"]["temperature"] = 2.5
    with pytest.raises(ConfigError, match="temperature"):
        load_config(_write_config(tmp_path, raw), environ={})

    raw = _valid_raw_config()
    raw["gemini"]["max_output_tokens"] = 0
    with pytest.raises(ConfigError, match="max_output_tokens"):
        load_config(_write_config(tmp_path, raw), environ={})


def test_rejects_duplicate_hotkeys(tmp_path: Path):
    raw = _valid_raw_config()
    raw["hotkeys"]["refine_voice"] = raw["hotkeys"]["dictate"]
    with pytest.raises(ConfigError, match="distinct"):
        load_config(_write_config(tmp_path, raw), environ={})


def test_rejects_remote_http_base_url(tmp_path: Path):
    raw = _valid_raw_config()
    raw["gemini"]["base_url"] = "http://example.com"
    with pytest.raises(UnsafeUrlError):
        load_config(_write_config(tmp_path, raw), environ={})


def test_validate_live_credentials_reports_missing_and_valid(tmp_path: Path):
    cfg_missing = load_config(environ={})
    issues = validate_live_credentials(cfg_missing)
    # Default stt_provider is "gemini", so only GEMINI_API_KEY is required.
    assert len(issues) == 1
    assert "GEMINI_API_KEY" in issues[0]

    creds_file = tmp_path / "creds.json"
    creds_file.write_text("{}", encoding="utf-8")
    cfg_google = load_config(
        environ={
            "CLIPBOARD_AI_STT_PROVIDER": "google",
        }
    )
    assert len(validate_live_credentials(cfg_google)) == 2

    cfg_ok = load_config(
        environ={
            "GEMINI_API_KEY": "real-looking-key-value",
            "CLIPBOARD_AI_STT_PROVIDER": "google",
            "GOOGLE_APPLICATION_CREDENTIALS": str(creds_file),
        }
    )
    assert validate_live_credentials(cfg_ok) == []


def test_ollama_and_whisper_require_zero_cloud_credentials():
    cfg = load_config(
        environ={
            "CLIPBOARD_AI_LLM_PROVIDER": "ollama",
            "CLIPBOARD_AI_STT_PROVIDER": "whisper",
            "CLIPBOARD_AI_WHISPER_MODEL": "small.en",
            "CLIPBOARD_AI_OLLAMA_BASE_URL": "http://localhost:11434",
            "CLIPBOARD_AI_OLLAMA_MODEL": "mistral",
        }
    )
    assert cfg.llm_provider == "ollama"
    assert cfg.stt_provider == "whisper"
    assert cfg.whisper.model_size == "small.en"
    assert cfg.ollama.base_url == "http://localhost:11434"
    assert cfg.ollama.model == "mistral"
    assert validate_live_credentials(cfg) == []


def test_rejects_invalid_stt_provider():
    with pytest.raises(ConfigError, match="stt_provider"):
        load_config(environ={"CLIPBOARD_AI_STT_PROVIDER": "invalid"})


def test_rejects_invalid_llm_provider():
    with pytest.raises(ConfigError, match="llm_provider"):
        load_config(environ={"CLIPBOARD_AI_LLM_PROVIDER": "unknown"})


def test_rejects_negative_audio_vad_settings(tmp_path: Path):
    raw = _valid_raw_config()
    raw["audio"]["silence_timeout_s"] = -0.5
    with pytest.raises(ConfigError, match="silence_timeout_s"):
        load_config(_write_config(tmp_path, raw), environ={})


def test_default_config_path_uses_meipass_when_frozen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import sys

    bundled = tmp_path / "config" / "default_config.json"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert default_config_path() == bundled


def test_keyring_precedes_env_when_both_exist(monkeypatch: pytest.MonkeyPatch):
    from clipboard_ai.config import secrets as secrets_mod

    monkeypatch.setenv("GEMINI_API_KEY", "env-fallback-key")
    monkeypatch.setattr(secrets_mod.KeyringSecretStore, "get_secret", lambda _self, _key: "keyring-primary-key")
    cfg = load_config()
    assert cfg.gemini.api_key == "keyring-primary-key"


def test_audio_input_device_index_validation(tmp_path: Path):
    raw = _valid_raw_config()
    raw["audio"]["input_device_index"] = 3
    cfg = load_config(_write_config(tmp_path, raw), environ={})
    assert cfg.audio.input_device_index == 3

    raw["audio"]["input_device_index"] = -1
    with pytest.raises(ConfigError, match="input_device_index"):
        load_config(_write_config(tmp_path, raw), environ={})
