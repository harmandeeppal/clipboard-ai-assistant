"""Typed immutable configuration models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

EXPECTED_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class GeminiConfig:
    """Configuration for the Google Gemini REST adapter."""

    base_url: str
    model: str
    api_key_env: str
    api_key: str | None
    temperature: float
    top_k: int
    top_p: float
    max_output_tokens: int
    timeout_s: float
    max_retries: int
    retry_base_delay_s: float


@dataclass(frozen=True)
class OllamaConfig:
    """Configuration for the local Ollama REST adapter."""

    base_url: str
    model: str
    temperature: float
    max_output_tokens: int
    timeout_s: float
    max_retries: int
    retry_base_delay_s: float


@dataclass(frozen=True)
class SpeechConfig:
    """Configuration for speech-to-text and multimodal voice refinement."""

    language_code: str
    credentials_env: str
    credentials_path: Path | None
    timeout_s: float
    multimodal_voice_refine: bool = True


@dataclass(frozen=True)
class WhisperConfig:
    """Configuration for the optional local ``faster-whisper`` STT adapter."""

    model_size: str = "base.en"
    device: str = "cpu"
    compute_type: str = "int8"
    language: str = "en"


@dataclass(frozen=True)
class AudioConfig:
    """Microphone capture parameters."""

    sample_rate_hz: int
    channels: int
    chunk_size: int
    max_duration_s: float
    silence_timeout_s: float = 0.8
    no_speech_timeout_s: float = 4.0
    silence_threshold_rms: float = 120.0
    min_speech_ms: int = 250
    input_device_index: int | None = None


@dataclass(frozen=True)
class HotkeyConfig:
    """Global hotkey combinations."""

    dictate: str
    refine_voice: str
    refine_popup: str
    stop_recording: str


@dataclass(frozen=True)
class ClipboardConfig:
    """Clipboard capture and replacement parameters."""

    copy_retries: int
    copy_delay_ms: int
    paste_delay_ms: int
    max_text_chars: int


@dataclass(frozen=True)
class UIConfig:
    """Desktop popup and system tray appearance options."""

    popup_title: str
    popup_width_px: int
    popup_height_px: int
    tray_enabled: bool
    popup_auto_listen: bool


@dataclass(frozen=True)
class LoggingConfig:
    """Logging configuration."""

    level: str


@dataclass(frozen=True)
class AppConfig:
    """Top-level validated application configuration."""

    schema_version: int
    llm_provider: str
    gemini: GeminiConfig
    ollama: OllamaConfig
    speech: SpeechConfig
    audio: AudioConfig
    hotkeys: HotkeyConfig
    clipboard: ClipboardConfig
    ui: UIConfig
    logging: LoggingConfig
    stt_provider: str = "gemini"
    whisper: WhisperConfig = WhisperConfig()
