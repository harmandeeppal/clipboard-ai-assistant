"""Per-user mutable settings stored outside the repository config."""

from __future__ import annotations

import json
import os
import platform
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from clipboard_ai.domain.errors import ConfigError

_FORBIDDEN_SECRET_KEYS = frozenset({"api_key", "gemini_api_key", "password", "secret", "private_key", "token"})


def default_user_settings_path() -> Path:
    """Return the platform-appropriate per-user settings JSON path."""
    if platform.system() == "Windows":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "ClipboardAIAssistant" / "settings.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "clipboard-ai-assistant" / "settings.json"


def _assert_no_secrets(data: Mapping[str, Any], *, prefix: str = "") -> None:
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if key.lower() in _FORBIDDEN_SECRET_KEYS:
            raise ConfigError(
                f"Refusing to persist secret field '{path}' in user settings JSON. Use the OS keyring instead."
            )
        if isinstance(value, Mapping):
            _assert_no_secrets(value, prefix=path)


def deep_merge_dicts(base: Mapping[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge ``overrides`` onto a shallow copy of ``base``."""
    merged: dict[str, Any] = dict(base)
    for key, value in overrides.items():
        existing = merged.get(key)
        if isinstance(existing, Mapping) and isinstance(value, Mapping):
            merged[key] = deep_merge_dicts(existing, value)
        else:
            merged[key] = value
    return merged


def load_user_overrides(path: Path) -> dict[str, Any]:
    """Load per-user JSON overrides, returning ``{}`` if the file does not exist."""
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Unable to read user settings '{path}': {exc}") from exc
    if not isinstance(raw, Mapping):
        raise ConfigError(f"User settings file '{path}' must contain a JSON object.")
    _assert_no_secrets(raw)
    return dict(raw)


def save_user_overrides(path: Path, overrides: Mapping[str, Any]) -> None:
    """Atomically write non-secret user overrides to ``path``."""
    _assert_no_secrets(overrides)
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(dict(overrides), indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(serialized)
        tmp_path.replace(path)
    except OSError as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise ConfigError(f"Unable to save user settings '{path}': {exc}") from exc
