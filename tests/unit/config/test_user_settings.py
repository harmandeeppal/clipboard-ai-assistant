from pathlib import Path

import pytest

from clipboard_ai.config.user_settings import deep_merge_dicts, load_user_overrides, save_user_overrides
from clipboard_ai.domain.errors import ConfigError


def test_save_and_load_user_overrides_atomically(tmp_path: Path):
    target = tmp_path / "settings.json"
    assert load_user_overrides(target) == {}

    save_user_overrides(target, {"llm_provider": "ollama", "ollama": {"model": "mistral"}})
    loaded = load_user_overrides(target)
    assert loaded == {"llm_provider": "ollama", "ollama": {"model": "mistral"}}

    merged = deep_merge_dicts(
        {"llm_provider": "gemini", "ollama": {"model": "llama3.2", "timeout_s": 60.0}},
        loaded,
    )
    assert merged["llm_provider"] == "ollama"
    assert merged["ollama"] == {"model": "mistral", "timeout_s": 60.0}


def test_refuses_to_persist_secret_keys(tmp_path: Path):
    target = tmp_path / "settings.json"
    with pytest.raises(ConfigError, match="secret field"):
        save_user_overrides(target, {"gemini": {"api_key": "plaintext-nope"}})
    assert not target.exists()
