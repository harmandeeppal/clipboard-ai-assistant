"""JSON configuration loader with strict boundary validation."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from clipboard_ai.config.models import (
    EXPECTED_SCHEMA_VERSION,
    AppConfig,
    AudioConfig,
    ClipboardConfig,
    GeminiConfig,
    HotkeyConfig,
    LoggingConfig,
    OllamaConfig,
    SpeechConfig,
    UIConfig,
    WhisperConfig,
)
from clipboard_ai.config.secrets import ChainedSecretStore, EnvSecretStore, KeyringSecretStore, SecretStore
from clipboard_ai.config.user_settings import deep_merge_dicts, default_user_settings_path, load_user_overrides
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.providers.http_safety import require_safe_base_url

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
VALID_LLM_PROVIDERS = frozenset({"gemini", "ollama"})
VALID_STT_PROVIDERS = frozenset({"gemini", "google", "whisper"})


def default_config_path() -> Path:
    """Return the default configuration file path (source tree or PyInstaller bundle)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if isinstance(meipass, str) and meipass:
        bundled = Path(meipass) / "config" / "default_config.json"
        if bundled.is_file():
            return bundled
    return Path(__file__).resolve().parents[3] / "config" / "default_config.json"


def _require_mapping(parent: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = parent.get(key)
    if not isinstance(value, Mapping):
        raise ConfigError(f"Missing or invalid config section '{key}'.")
    return value


def _require_str(section: Mapping[str, Any], key: str, *, section_name: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Config '{section_name}.{key}' must be a non-empty string.")
    return value.strip()


def _require_bool(section: Mapping[str, Any], key: str, *, section_name: str) -> bool:
    value = section.get(key)
    if not isinstance(value, bool):
        raise ConfigError(f"Config '{section_name}.{key}' must be a boolean.")
    return value


def _require_int(section: Mapping[str, Any], key: str, *, section_name: str, minimum: int = 0) -> int:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigError(f"Config '{section_name}.{key}' must be an integer >= {minimum}.")
    return value


def _require_number(
    section: Mapping[str, Any],
    key: str,
    *,
    section_name: str,
    minimum: float = 0.0,
    maximum: float | None = None,
    strict_min: bool = False,
) -> float:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"Config '{section_name}.{key}' must be a number.")
    number = float(value)
    if (strict_min and number <= minimum) or (not strict_min and number < minimum):
        op = ">" if strict_min else ">="
        raise ConfigError(f"Config '{section_name}.{key}' must be {op} {minimum}.")
    if maximum is not None and number > maximum:
        raise ConfigError(f"Config '{section_name}.{key}' must be <= {maximum}.")
    return number


def _parse_gemini(raw: Mapping[str, Any], env: Mapping[str, str], secrets: SecretStore) -> GeminiConfig:
    section = _require_mapping(raw, "gemini")
    base_url = require_safe_base_url(_require_str(section, "base_url", section_name="gemini"))
    model = env.get("CLIPBOARD_AI_GEMINI_MODEL", "").strip() or _require_str(section, "model", section_name="gemini")
    api_key_env = _require_str(section, "api_key_env", section_name="gemini")
    api_key = secrets.get_secret(api_key_env)

    return GeminiConfig(
        base_url=base_url,
        model=model,
        api_key_env=api_key_env,
        api_key=api_key,
        temperature=_require_number(section, "temperature", section_name="gemini", minimum=0.0, maximum=2.0),
        top_k=_require_int(section, "top_k", section_name="gemini", minimum=1),
        top_p=_require_number(section, "top_p", section_name="gemini", minimum=0.0, maximum=1.0, strict_min=True),
        max_output_tokens=_require_int(section, "max_output_tokens", section_name="gemini", minimum=1),
        timeout_s=_require_number(section, "timeout_s", section_name="gemini", minimum=0.0, strict_min=True),
        max_retries=_require_int(section, "max_retries", section_name="gemini", minimum=0),
        retry_base_delay_s=_require_number(section, "retry_base_delay_s", section_name="gemini", minimum=0.0),
    )


def _parse_llm_provider(raw: Mapping[str, Any], env: Mapping[str, str]) -> str:
    raw_value = env.get("CLIPBOARD_AI_LLM_PROVIDER", "").strip() or raw.get("llm_provider", "gemini")
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise ConfigError("Config 'llm_provider' must be a non-empty string.")
    provider = raw_value.strip().lower()
    if provider not in VALID_LLM_PROVIDERS:
        raise ConfigError(f"Unsupported llm_provider '{provider}' (expected one of {sorted(VALID_LLM_PROVIDERS)}).")
    return provider


def _parse_ollama(raw: Mapping[str, Any], env: Mapping[str, str]) -> OllamaConfig:
    section = _require_mapping(raw, "ollama")
    raw_url = env.get("CLIPBOARD_AI_OLLAMA_BASE_URL", "").strip() or _require_str(
        section, "base_url", section_name="ollama"
    )
    base_url = require_safe_base_url(raw_url)
    model = env.get("CLIPBOARD_AI_OLLAMA_MODEL", "").strip() or _require_str(section, "model", section_name="ollama")
    return OllamaConfig(
        base_url=base_url,
        model=model,
        temperature=_require_number(section, "temperature", section_name="ollama", minimum=0.0, maximum=2.0),
        max_output_tokens=_require_int(section, "max_output_tokens", section_name="ollama", minimum=1),
        timeout_s=_require_number(section, "timeout_s", section_name="ollama", minimum=0.0, strict_min=True),
        max_retries=_require_int(section, "max_retries", section_name="ollama", minimum=0),
        retry_base_delay_s=_require_number(section, "retry_base_delay_s", section_name="ollama", minimum=0.0),
    )


def _parse_stt_provider(raw: Mapping[str, Any], env: Mapping[str, str]) -> str:
    raw_value = env.get("CLIPBOARD_AI_STT_PROVIDER", "").strip() or raw.get("stt_provider", "gemini")
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise ConfigError("Config 'stt_provider' must be a non-empty string.")
    provider = raw_value.strip().lower()
    if provider not in VALID_STT_PROVIDERS:
        raise ConfigError(f"Unsupported stt_provider '{provider}' (expected one of {sorted(VALID_STT_PROVIDERS)}).")
    return provider


def _parse_speech(raw: Mapping[str, Any], env: Mapping[str, str]) -> SpeechConfig:
    section = _require_mapping(raw, "speech")
    credentials_env = _require_str(section, "credentials_env", section_name="speech")
    raw_path = env.get(credentials_env)
    credentials_path = Path(raw_path.strip()) if raw_path and raw_path.strip() else None
    multimodal = (
        _require_bool(section, "multimodal_voice_refine", section_name="speech")
        if "multimodal_voice_refine" in section
        else True
    )
    return SpeechConfig(
        language_code=_require_str(section, "language_code", section_name="speech"),
        credentials_env=credentials_env,
        credentials_path=credentials_path,
        timeout_s=_require_number(section, "timeout_s", section_name="speech", minimum=0.0, strict_min=True),
        multimodal_voice_refine=multimodal,
    )


def _parse_whisper(raw: Mapping[str, Any], env: Mapping[str, str]) -> WhisperConfig:
    section_raw = raw.get("whisper")
    if section_raw is None:
        return WhisperConfig()
    if not isinstance(section_raw, Mapping):
        raise ConfigError("Config section 'whisper' must be an object.")
    model_size = env.get("CLIPBOARD_AI_WHISPER_MODEL", "").strip() or _require_str(
        section_raw, "model_size", section_name="whisper"
    )
    return WhisperConfig(
        model_size=model_size,
        device=_require_str(section_raw, "device", section_name="whisper"),
        compute_type=_require_str(section_raw, "compute_type", section_name="whisper"),
        language=_require_str(section_raw, "language", section_name="whisper"),
    )


def _parse_audio(raw: Mapping[str, Any]) -> AudioConfig:
    section = _require_mapping(raw, "audio")
    silence_timeout_s = (
        _require_number(section, "silence_timeout_s", section_name="audio", minimum=0.0)
        if "silence_timeout_s" in section
        else 0.8
    )
    no_speech_timeout_s = (
        _require_number(section, "no_speech_timeout_s", section_name="audio", minimum=0.0)
        if "no_speech_timeout_s" in section
        else 4.0
    )
    silence_threshold_rms = (
        _require_number(section, "silence_threshold_rms", section_name="audio", minimum=0.0)
        if "silence_threshold_rms" in section
        else 120.0
    )
    min_speech_ms = (
        _require_int(section, "min_speech_ms", section_name="audio", minimum=0) if "min_speech_ms" in section else 250
    )
    raw_device = section.get("input_device_index")
    input_device_index: int | None
    if raw_device is None:
        input_device_index = None
    elif isinstance(raw_device, bool) or not isinstance(raw_device, int) or raw_device < 0:
        raise ConfigError("Config 'audio.input_device_index' must be a non-negative integer or null.")
    else:
        input_device_index = raw_device
    return AudioConfig(
        sample_rate_hz=_require_int(section, "sample_rate_hz", section_name="audio", minimum=8000),
        channels=_require_int(section, "channels", section_name="audio", minimum=1),
        chunk_size=_require_int(section, "chunk_size", section_name="audio", minimum=64),
        max_duration_s=_require_number(section, "max_duration_s", section_name="audio", minimum=0.0, strict_min=True),
        silence_timeout_s=silence_timeout_s,
        no_speech_timeout_s=no_speech_timeout_s,
        silence_threshold_rms=silence_threshold_rms,
        min_speech_ms=min_speech_ms,
        input_device_index=input_device_index,
    )


def _parse_hotkeys(raw: Mapping[str, Any]) -> HotkeyConfig:
    section = _require_mapping(raw, "hotkeys")
    config = HotkeyConfig(
        dictate=_require_str(section, "dictate", section_name="hotkeys").lower(),
        refine_voice=_require_str(section, "refine_voice", section_name="hotkeys").lower(),
        refine_popup=_require_str(section, "refine_popup", section_name="hotkeys").lower(),
        stop_recording=_require_str(section, "stop_recording", section_name="hotkeys").lower(),
    )
    combos = (config.dictate, config.refine_voice, config.refine_popup, config.stop_recording)
    if len(set(combos)) != len(combos):
        raise ConfigError("Hotkey bindings must be distinct.")
    return config


def _parse_clipboard(raw: Mapping[str, Any]) -> ClipboardConfig:
    section = _require_mapping(raw, "clipboard")
    return ClipboardConfig(
        copy_retries=_require_int(section, "copy_retries", section_name="clipboard", minimum=1),
        copy_delay_ms=_require_int(section, "copy_delay_ms", section_name="clipboard", minimum=0),
        paste_delay_ms=_require_int(section, "paste_delay_ms", section_name="clipboard", minimum=0),
        max_text_chars=_require_int(section, "max_text_chars", section_name="clipboard", minimum=1),
    )


def _parse_ui(raw: Mapping[str, Any]) -> UIConfig:
    section = _require_mapping(raw, "ui")
    return UIConfig(
        popup_title=_require_str(section, "popup_title", section_name="ui"),
        popup_width_px=_require_int(section, "popup_width_px", section_name="ui", minimum=200),
        popup_height_px=_require_int(section, "popup_height_px", section_name="ui", minimum=120),
        tray_enabled=_require_bool(section, "tray_enabled", section_name="ui"),
        popup_auto_listen=_require_bool(section, "popup_auto_listen", section_name="ui"),
    )


def _parse_logging(raw: Mapping[str, Any], env: Mapping[str, str]) -> LoggingConfig:
    section = _require_mapping(raw, "logging")
    level = env.get("CLIPBOARD_AI_LOG_LEVEL", "").strip() or _require_str(section, "level", section_name="logging")
    level = level.upper()
    if level not in VALID_LOG_LEVELS:
        raise ConfigError(f"Config 'logging.level' must be one of {sorted(VALID_LOG_LEVELS)}.")
    return LoggingConfig(level=level)


def load_config(
    config_path: Path | None = None,
    *,
    env_path: Path | None = None,
    environ: Mapping[str, str] | None = None,
    user_settings_path: Path | None = None,
    secret_store: SecretStore | None = None,
) -> AppConfig:
    """Load and validate application configuration from JSON, user overrides, and secrets.

    When ``environ`` is explicitly supplied (e.g. unit tests), host ``%APPDATA%``
    overrides and OS keyring lookups are skipped unless explicitly passed.

    Args:
        config_path: Optional explicit path to a JSON configuration file.
        env_path: Optional ``.env`` file path (used only when ``environ`` is ``None``).
        environ: Optional mapping overriding ``os.environ`` for deterministic tests.
        user_settings_path: Optional path to per-user JSON overrides.
        secret_store: Optional ``SecretStore`` overriding env/keyring resolution.

    Returns:
        Validated immutable ``AppConfig`` instance.

    Raises:
        ConfigError: If the file cannot be read, JSON is invalid, or checks fail.
    """
    resolved_path = config_path if config_path is not None else default_config_path()
    try:
        raw_text = resolved_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Unable to read config file '{resolved_path}': {exc}") from exc

    try:
        base_raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in config file '{resolved_path}': {exc}") from exc

    if not isinstance(base_raw, Mapping):
        raise ConfigError("Top-level configuration must be a JSON object.")

    schema_version = base_raw.get("schema_version")
    if isinstance(schema_version, bool) or schema_version != EXPECTED_SCHEMA_VERSION:
        raise ConfigError(
            f"Unsupported config schema_version: {schema_version!r} (expected {EXPECTED_SCHEMA_VERSION})."
        )

    overrides_path = (
        user_settings_path
        if user_settings_path is not None
        else (default_user_settings_path() if environ is None else None)
    )
    raw: Mapping[str, Any]
    if overrides_path is not None and overrides_path.is_file():
        raw = deep_merge_dicts(base_raw, load_user_overrides(overrides_path))
    else:
        raw = base_raw

    if environ is None:
        if env_path is not None:
            load_dotenv(dotenv_path=env_path, override=False)
        else:
            load_dotenv(override=False)
        env: Mapping[str, str] = os.environ
        active_secrets: SecretStore = secret_store or ChainedSecretStore(KeyringSecretStore(), EnvSecretStore(env))
    else:
        env = environ
        active_secrets = secret_store or EnvSecretStore(env)

    return AppConfig(
        schema_version=schema_version,
        llm_provider=_parse_llm_provider(raw, env),
        gemini=_parse_gemini(raw, env, active_secrets),
        ollama=_parse_ollama(raw, env),
        speech=_parse_speech(raw, env),
        audio=_parse_audio(raw),
        hotkeys=_parse_hotkeys(raw),
        clipboard=_parse_clipboard(raw),
        ui=_parse_ui(raw),
        logging=_parse_logging(raw, env),
        stt_provider=_parse_stt_provider(raw, env),
        whisper=_parse_whisper(raw, env),
    )


def validate_live_credentials(config: AppConfig) -> list[str]:
    """Return human-readable problems for live cloud credentials.

    Offline demo mode works with zero credentials; live mode uses this helper
    for preflight diagnostics without printing secret values.
    """
    issues: list[str] = []
    needs_gemini = config.llm_provider == "gemini" or config.stt_provider == "gemini"
    if needs_gemini and (not config.gemini.api_key or config.gemini.api_key == "your-gemini-api-key-here"):
        issues.append(f"Missing environment variable '{config.gemini.api_key_env}' for Gemini API.")
    if config.stt_provider == "google":
        if config.speech.credentials_path is None:
            issues.append(f"Missing environment variable '{config.speech.credentials_env}' for Google Cloud Speech.")
        elif not config.speech.credentials_path.is_file():
            issues.append(
                f"Google Cloud credentials file not found at '{config.speech.credentials_path}' "
                f"(from '{config.speech.credentials_env}')."
            )
    return issues
