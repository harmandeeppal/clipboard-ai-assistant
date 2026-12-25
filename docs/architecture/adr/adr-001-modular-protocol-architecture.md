# ADR-001: Modular Protocol-Based Architecture

## Status
Accepted (2026-12-25)

## Context
The original `src/ai_assistant.py` combined global hotkeys, PyAudio recording (duplicated twice with resource leaks on error), clipboard manipulation, Google Cloud STT, and Gemini HTTP calls into a single 361-line script with mutable global state. It could not be imported or tested without hardware and credentials, and `config/config.py` contained a duplicate trailing block that overwrote `GEMINI_API_KEY` from `.env`.

## Options Considered
1. **Patch `src/ai_assistant.py` in place:** Low effort, but leaves tight coupling, global state, and untestable hardware dependencies.
2. **Bounded-context `src/clipboard_ai/` package with `typing.Protocol` interfaces and lazy imports:** Clear separation of concerns, deterministic offline unit/integration tests, seamless swap between live providers and offline mocks, and easy extensibility for future local STT/LLM backends.

## Decision
Adopt Option 2. Split the application into `domain/`, `config/`, `providers/`, `platform/`, `ui/`, and `app/` packages under `src/clipboard_ai/`. Workflows depend solely on small `Protocol` interfaces and frozen dataclasses. Heavy/OS dependencies (`pyaudio`, `keyboard`, `pyperclip`, `pystray`, `PIL`, `tkinter`, `google.cloud.speech`) are imported lazily inside concrete adapters.

## Consequences
- Every workflow, retry policy, popup state transition, and clipboard safety guarantee is tested offline in `pytest` and GitHub Actions.
- `--demo` runs end-to-end with zero API keys or hardware.
- Adding a new LLM (e.g. Ollama, OpenAI) or STT (e.g. Whisper) requires only a new adapter class and wiring in `app/factory.py`.
- Slightly more files than a single script, mitigated by strict cohesive naming and keeping every module well below 450 lines.
