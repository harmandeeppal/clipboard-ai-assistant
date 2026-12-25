"""Composition root wiring live or offline mock collaborators."""

from __future__ import annotations

from typing import TYPE_CHECKING

from clipboard_ai.app.assistant import ClipboardAssistant
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.platform.audio import PyAudioRecorder
from clipboard_ai.platform.clipboard import SystemClipboardBackend
from clipboard_ai.providers.gemini import GeminiLLMProvider
from clipboard_ai.providers.google_stt import GoogleCloudSTTProvider
from clipboard_ai.providers.mocks import (
    InMemoryStatusSink,
    MockAudioRecorder,
    MockClipboardBackend,
    MockCommandPopup,
    MockLLMProvider,
    MockSTTProvider,
)
from clipboard_ai.ui.popup import TkinterCommandPopup

if TYPE_CHECKING:
    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.domain.models import PopupSubmission
    from clipboard_ai.domain.protocols import StatusSink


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


def build_live_assistant(
    config: AppConfig,
    *,
    status_sink: StatusSink,
    require_stt: bool = True,
) -> ClipboardAssistant:
    """Create a live assistant wired to Gemini, Google Cloud STT, OS adapters, and Tkinter popup.

    Raises:
        ConfigError: If required live credentials are missing.
    """
    if not config.gemini.api_key or config.gemini.api_key == "your-gemini-api-key-here":
        raise ConfigError(f"Set environment variable '{config.gemini.api_key_env}' before running in live mode.")
    if require_stt and (config.speech.credentials_path is None or not config.speech.credentials_path.is_file()):
        raise ConfigError(
            f"Set '{config.speech.credentials_env}' to a valid Google Cloud credentials file for voice mode."
        )

    llm = GeminiLLMProvider(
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
    stt = GoogleCloudSTTProvider(
        credentials_path=config.speech.credentials_path,
        language_code=config.speech.language_code,
        timeout_s=config.speech.timeout_s,
    )
    recorder = PyAudioRecorder(
        sample_rate_hz=config.audio.sample_rate_hz,
        channels=config.audio.channels,
        chunk_size=config.audio.chunk_size,
    )
    clipboard = SystemClipboardBackend(
        copy_retries=config.clipboard.copy_retries,
        copy_delay_ms=config.clipboard.copy_delay_ms,
        paste_delay_ms=config.clipboard.paste_delay_ms,
        max_text_chars=config.clipboard.max_text_chars,
    )
    popup = TkinterCommandPopup(
        title=config.ui.popup_title,
        width_px=config.ui.popup_width_px,
        height_px=config.ui.popup_height_px,
        auto_listen=config.ui.popup_auto_listen,
    )
    return ClipboardAssistant(
        llm=llm,
        stt=stt,
        recorder=recorder,
        clipboard=clipboard,
        popup=popup,
        status_sink=status_sink,
        max_recording_s=config.audio.max_duration_s,
    )
