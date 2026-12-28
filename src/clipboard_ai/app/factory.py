"""Composition root wiring live or offline mock collaborators."""

from __future__ import annotations

from typing import TYPE_CHECKING

from clipboard_ai.app.assistant import ClipboardAssistant
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.platform.audio import PyAudioRecorder
from clipboard_ai.platform.clipboard import SystemClipboardBackend
from clipboard_ai.providers.gemini import GeminiLLMProvider
from clipboard_ai.providers.gemini_stt import GeminiAudioCommandRefiner, GeminiSTTProvider
from clipboard_ai.providers.google_stt import GoogleCloudSTTProvider
from clipboard_ai.providers.mocks import (
    InMemoryStatusSink,
    MockAudioRecorder,
    MockClipboardBackend,
    MockCommandPopup,
    MockLLMProvider,
    MockSTTProvider,
)
from clipboard_ai.providers.ollama import OllamaLLMProvider
from clipboard_ai.providers.whisper_stt import FasterWhisperSTTProvider
from clipboard_ai.ui.webview_command_bar import WebViewCommandPopup

if TYPE_CHECKING:
    from collections.abc import Callable

    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.domain.models import PopupSubmission
    from clipboard_ai.domain.protocols import (
        AudioCommandRefiner,
        CommandPopup,
        LLMProvider,
        SpeechToTextProvider,
        StatusSink,
    )


def make_stop_key_checker(combo: str) -> Callable[[], bool]:
    """Return a polling predicate checking if ``combo`` is currently pressed.

    Uses ``GetAsyncKeyState`` directly on Windows for ``esc``/``escape`` to avoid
    low-level ``keyboard`` hooks; falls back lazily to ``keyboard`` otherwise.
    """
    normalized = combo.strip().lower()

    def _is_pressed() -> bool:
        if normalized in {"esc", "escape"}:
            import ctypes
            import platform

            if platform.system() == "Windows":
                windll = getattr(ctypes, "windll", None)
                if windll is not None:
                    return bool(int(windll.user32.GetAsyncKeyState(0x1B)) & 0x8000)
        try:
            import keyboard

            return bool(keyboard.is_pressed(combo))
        except (ImportError, OSError, RuntimeError, ValueError):
            return False

    return _is_pressed


def build_offline_assistant(
    config: AppConfig,
    *,
    selected_text: str = "hey team pls send the q3 report asap thanks!",
    popup_submission: PopupSubmission | None = None,
    transcripts: list[str] | None = None,
    status_sink: StatusSink | None = None,
) -> tuple[ClipboardAssistant, MockClipboardBackend, InMemoryStatusSink]:
    """Create a fully wired offline assistant using deterministic mock adapters."""
    clipboard = MockClipboardBackend(selected_text=selected_text)
    sink = status_sink if isinstance(status_sink, InMemoryStatusSink) else InMemoryStatusSink()
    popup = MockCommandPopup(popup_submission) if popup_submission is not None else None
    assistant = ClipboardAssistant(
        llm=MockLLMProvider(),
        stt=MockSTTProvider(transcripts=transcripts),
        recorder=MockAudioRecorder(sample_rate_hz=config.audio.sample_rate_hz),
        clipboard=clipboard,
        popup=popup,
        status_sink=status_sink or sink,
        max_recording_s=config.audio.max_duration_s,
        session_id="offline-demo",
    )
    return assistant, clipboard, sink


def _has_gemini_key(config: AppConfig) -> bool:
    return bool(config.gemini.api_key and config.gemini.api_key != "your-gemini-api-key-here")


def _build_llm_provider(config: AppConfig, provider_name: str) -> LLMProvider:
    if provider_name == "gemini":
        if not _has_gemini_key(config) or config.gemini.api_key is None:
            raise ConfigError(f"Set environment variable '{config.gemini.api_key_env}' before running with Gemini.")
        return GeminiLLMProvider(
            base_url=config.gemini.base_url,
            model=config.gemini.model,
            api_key=config.gemini.api_key,
            temperature=config.gemini.temperature,
            top_k=config.gemini.top_k,
            top_p=config.gemini.top_p,
            max_output_tokens=config.gemini.max_output_tokens,
            timeout_s=config.gemini.timeout_s,
            max_retries=config.gemini.max_retries,
            retry_base_delay_s=config.gemini.retry_base_delay_s,
        )
    if provider_name == "ollama":
        return OllamaLLMProvider(
            base_url=config.ollama.base_url,
            model=config.ollama.model,
            temperature=config.ollama.temperature,
            max_output_tokens=config.ollama.max_output_tokens,
            timeout_s=config.ollama.timeout_s,
            max_retries=config.ollama.max_retries,
            retry_base_delay_s=config.ollama.retry_base_delay_s,
        )
    raise ConfigError(f"Unsupported LLM provider '{provider_name}' (expected 'gemini' or 'ollama').")


def _build_stt_provider(config: AppConfig, stt_name: str, *, require_stt: bool) -> SpeechToTextProvider:
    if stt_name == "gemini":
        if require_stt and (not _has_gemini_key(config) or config.gemini.api_key is None):
            raise ConfigError(f"Set environment variable '{config.gemini.api_key_env}' for Gemini audio STT.")
        api_key = config.gemini.api_key or "unused-headless-placeholder"
        return GeminiSTTProvider(
            base_url=config.gemini.base_url,
            model=config.gemini.model,
            api_key=api_key,
            timeout_s=config.gemini.timeout_s,
            max_retries=config.gemini.max_retries,
            retry_base_delay_s=config.gemini.retry_base_delay_s,
        )
    if stt_name == "google":
        if require_stt and (config.speech.credentials_path is None or not config.speech.credentials_path.is_file()):
            raise ConfigError(
                f"Set '{config.speech.credentials_env}' to a valid Google Cloud credentials file for Google STT."
            )
        return GoogleCloudSTTProvider(
            credentials_path=config.speech.credentials_path,
            language_code=config.speech.language_code,
            timeout_s=config.speech.timeout_s,
        )
    if stt_name == "whisper":
        return FasterWhisperSTTProvider(
            model_size=config.whisper.model_size,
            device=config.whisper.device,
            compute_type=config.whisper.compute_type,
            language=config.whisper.language,
        )
    raise ConfigError(f"Unsupported STT provider '{stt_name}' (expected 'gemini', 'google', or 'whisper').")


def _build_audio_refiner(
    config: AppConfig,
    *,
    llm_name: str,
    stt_name: str,
) -> AudioCommandRefiner | None:
    if (
        llm_name == "gemini"
        and stt_name == "gemini"
        and config.speech.multimodal_voice_refine
        and _has_gemini_key(config)
        and config.gemini.api_key is not None
    ):
        return GeminiAudioCommandRefiner(
            base_url=config.gemini.base_url,
            model=config.gemini.model,
            api_key=config.gemini.api_key,
            temperature=config.gemini.temperature,
            max_output_tokens=config.gemini.max_output_tokens,
            timeout_s=config.gemini.timeout_s,
            max_retries=config.gemini.max_retries,
            retry_base_delay_s=config.gemini.retry_base_delay_s,
        )
    return None


def build_live_assistant(
    config: AppConfig,
    *,
    status_sink: StatusSink,
    require_stt: bool = True,
    provider_override: str | None = None,
    stt_provider_override: str | None = None,
    popup_override: CommandPopup | None = None,
) -> ClipboardAssistant:
    """Create a live assistant wired to configured LLM, STT, multimodal refiner, and OS adapters.

    Raises:
        ConfigError: If a provider is unsupported or required live credentials are missing.
    """
    active_llm = (provider_override or config.llm_provider).strip().lower()
    active_stt = (stt_provider_override or config.stt_provider).strip().lower()

    llm = _build_llm_provider(config, active_llm)
    stt = _build_stt_provider(config, active_stt, require_stt=require_stt)
    audio_refiner = _build_audio_refiner(config, llm_name=active_llm, stt_name=active_stt)

    recorder = PyAudioRecorder(
        sample_rate_hz=config.audio.sample_rate_hz,
        channels=config.audio.channels,
        chunk_size=config.audio.chunk_size,
        silence_timeout_s=config.audio.silence_timeout_s,
        no_speech_timeout_s=config.audio.no_speech_timeout_s,
        silence_threshold_rms=config.audio.silence_threshold_rms,
        min_speech_ms=config.audio.min_speech_ms,
        input_device_index=config.audio.input_device_index,
        should_stop=make_stop_key_checker(config.hotkeys.stop_recording),
    )
    clipboard = SystemClipboardBackend(
        copy_retries=config.clipboard.copy_retries,
        copy_delay_ms=config.clipboard.copy_delay_ms,
        paste_delay_ms=config.clipboard.paste_delay_ms,
        max_text_chars=config.clipboard.max_text_chars,
    )
    badge = f"{active_llm.title()} · {active_stt.title()}"
    popup: CommandPopup = popup_override or WebViewCommandPopup(
        title=config.ui.popup_title,
        width_px=max(config.ui.popup_width_px, 696),
        height_px=max(config.ui.popup_height_px, 516),
        auto_listen=config.ui.popup_auto_listen,
        provider_badge=badge,
    )
    return ClipboardAssistant(
        llm=llm,
        stt=stt,
        recorder=recorder,
        clipboard=clipboard,
        popup=popup,
        audio_refiner=audio_refiner,
        status_sink=status_sink,
        max_recording_s=config.audio.max_duration_s,
    )
