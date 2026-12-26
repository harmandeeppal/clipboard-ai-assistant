r"""Manual opt-in smoke test for live microphone, Google STT, and Gemini APIs.

Prints measured timings and recognized transcript without pasting into your terminal.
Not collected by pytest. Run explicitly:
    .venv\Scripts\python.exe tools\dev\smoke_live_audio.py
"""

from __future__ import annotations

import sys
import time

from clipboard_ai.app.factory import make_stop_key_checker
from clipboard_ai.app.logging_setup import configure_logging
from clipboard_ai.config.loader import load_config, validate_live_credentials
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.platform.audio import PyAudioRecorder
from clipboard_ai.providers.gemini import GeminiLLMProvider
from clipboard_ai.providers.google_stt import GoogleCloudSTTProvider


def main() -> int:
    """Run an interactive live microphone, Google STT, and Gemini latency check."""
    config = load_config()
    secrets = (config.gemini.api_key,) if config.gemini.api_key else ()
    configure_logging(config.logging.level, secrets=secrets)

    issues = validate_live_credentials(config)
    if issues:
        print("Cannot run live smoke test:")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    recorder = PyAudioRecorder(
        sample_rate_hz=config.audio.sample_rate_hz,
        channels=config.audio.channels,
        chunk_size=config.audio.chunk_size,
        silence_timeout_s=config.audio.silence_timeout_s,
        no_speech_timeout_s=config.audio.no_speech_timeout_s,
        silence_threshold_rms=config.audio.silence_threshold_rms,
        min_speech_ms=config.audio.min_speech_ms,
        should_stop=make_stop_key_checker(config.hotkeys.stop_recording),
    )
    stt = GoogleCloudSTTProvider(
        credentials_path=config.speech.credentials_path,
        language_code=config.speech.language_code,
        timeout_s=config.speech.timeout_s,
    )

    print("Live audio smoke test (does not paste into your terminal).")
    input(
        f"Press Enter, then speak a short command "
        f"(auto-stops after {config.audio.silence_timeout_s:.1f}s silence, or press {config.hotkeys.stop_recording})..."
    )

    try:
        total_start = time.monotonic()
        capture = recorder.record(max_duration_s=config.audio.max_duration_s)
        print(f"Recorded: {capture.duration_ms} ms ({len(capture.pcm_bytes)} bytes)")

        stt_start = time.monotonic()
        transcript = stt.transcribe(capture)
        stt_ms = int((time.monotonic() - stt_start) * 1000)
        print(f"STT:      {stt_ms} ms -> {transcript!r}")

        if transcript and config.llm_provider == "gemini" and config.gemini.api_key:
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
            sample = "hey team pls send the q3 report asap thanks!"
            llm_start = time.monotonic()
            refined = llm.refine_text(text=sample, command=transcript)
            llm_ms = int((time.monotonic() - llm_start) * 1000)
            print(f"Gemini:   {llm_ms} ms -> {refined!r}")

        total_ms = int((time.monotonic() - total_start) * 1000)
        print(f"Total:    {total_ms} ms")
        return 0
    except ClipboardAIError as exc:
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
