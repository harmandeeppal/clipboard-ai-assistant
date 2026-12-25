r"""Manual opt-in smoke test for live microphone, Google STT, and Gemini APIs.

Not collected by pytest. Run explicitly by the owner after rotating credentials:
    .venv\Scripts\python.exe tools\dev\smoke_live_audio.py
"""

from __future__ import annotations

import sys

from clipboard_ai.app.factory import build_live_assistant
from clipboard_ai.app.logging_setup import configure_logging
from clipboard_ai.config.loader import load_config, validate_live_credentials
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.providers.mocks import InMemoryStatusSink


def main() -> int:
    """Run an interactive live microphone-to-Gemini smoke test."""
    config = load_config()
    secrets = (config.gemini.api_key,) if config.gemini.api_key else ()
    configure_logging(config.logging.level, secrets=secrets)

    issues = validate_live_credentials(config)
    if issues:
        print("Cannot run live smoke test:")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    print("Live audio smoke test (requires microphone and network).")
    input("Press Enter, then speak a short command (e.g. 'make it more formal')...")

    try:
        assistant = build_live_assistant(config, status_sink=InMemoryStatusSink(), require_stt=True)
        result = assistant.dictate()
        print(f"Dictation status: {result.status.value} ({result.latency_ms} ms)")
        print(f"Message: {result.message}")
        return 0
    except ClipboardAIError as exc:
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
