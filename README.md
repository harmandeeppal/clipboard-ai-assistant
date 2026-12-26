# Clipboard AI Assistant

[![Test Suite](https://github.com/harmandeeppal/clipboard-ai-assistant/actions/workflows/test-suite.yml/badge.svg)](https://github.com/harmandeeppal/clipboard-ai-assistant/actions/workflows/test-suite.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Ruff](https://img.shields.io/badge/lint-ruff-261230)
![Mypy Strict](https://img.shields.io/badge/typing-mypy%20strict-2b5b84)

A security-hardened, modular Python 3.12+ desktop assistant for voice dictation and hotkey-driven AI text refinement. Highlight text in any application, speak or type an editing instruction, and replace the selection via **Google Gemini** (cloud) or **Ollama** (100% local/private) — while preserving the user's original clipboard.

Built with strict protocol-based dependency injection, defense-in-depth prompt isolation, automatic secret scrubbing in logs, lazy optional imports, and a fast deterministic offline test suite.

## Engineering Highlights

- **Clean Hexagonal / Protocol Architecture:** Workflows in `src/clipboard_ai/app/assistant.py` depend solely on small `typing.Protocol` interfaces (`LLMProvider`, `SpeechToTextProvider`, `AudioRecorder`, `ClipboardBackend`, `HotkeyBackend`, `CommandPopup`, `StatusSink`) and frozen dataclasses — zero direct coupling to HTTP, GUI, or OS libraries.
- **Security by Design:**
  - Gemini API keys are transmitted exclusively in the `x-goog-api-key` HTTP header (never `?key=` URL query strings).
  - Outbound base URLs pass `require_safe_base_url()` (`https://`, or `http://` to loopback only).
  - Untrusted clipboard text and voice transcripts are isolated from `systemInstruction` inside XML delimiters with closing-tag breakout escaping.
  - `SecretRedactingFilter` scrubs API keys, `x-goog-api-key` headers, `?key=` parameters, and `Bearer` tokens across formatted log messages.
  - Least-privilege launch (`launch.py` / `launch.bat`) with no blind Administrator elevation wrapper.
- **Privacy & Clipboard Safety:** Microphone remains off until explicit user trigger; no raw audio or clipboard text is persisted to disk; original clipboard contents are always restored inside `try/finally` blocks.
- **Resilience & Concurrency:** Non-blocking `threading.Lock` rejects overlapping hotkey triggers (`ActionStatus.BUSY`); bounded exponential backoff with jitter retries only transient failures (`429`, `5xx`, timeouts, connection errors); audio streams always close cleanly on error.
- **Cloud + Local Hybrid LLM Support:** Swap between Google Gemini and local Ollama (`http://127.0.0.1:11434`) via `llm_provider` in config, `CLIPBOARD_AI_LLM_PROVIDER`, or `--provider ollama` with zero extra dependencies.
- **Deterministic Offline Verification:** Unit and integration tests, strict `mypy` type checking, `ruff` lint/format, and an end-to-end `--demo` mode run without a microphone, display server, API key, or network connection.

## Architecture

```mermaid
flowchart LR
    CLI["app.cli / app.factory"] --> Assistant["app.assistant (ClipboardAssistant)"]
    CLI --> Config["config.loader"]
    CLI --> Logging["app.logging_setup"]
    Assistant --> Domain["domain (models, errors, protocols)"]
    Providers["providers (Gemini, Ollama, Google STT, Mocks)"] -. implements .-> Domain
    Platform["platform (Audio, Clipboard, Hotkeys)"] -. implements .-> Domain
    UI["ui (Popup, Tray)"] -. implements .-> Domain
    CLI --> Providers
    CLI --> Platform
    CLI --> UI
```

See [docs/architecture/architecture.md](docs/architecture/architecture.md) and ADRs in `docs/architecture/adr/` for full design details.

## Features & Default Hotkeys

| Mode | Default Hotkey | Behaviour |
|---|---|---|
| **Voice Dictation** | `ctrl+alt+space` | Records speech (auto-stops on trailing silence or `Esc`), transcribes via Google Cloud STT, inserts text at cursor |
| **Voice Refinement** | `ctrl+alt+right` | Captures selected text, listens for a voice command (auto-stops on silence or `Esc`), refines with Gemini/Ollama, replaces selection |
| **Hybrid Popup Refinement** | `ctrl+alt+p` | Opens a lightweight topmost Tkinter popup supporting voice, typed, or hybrid commands (`Enter` applies, `Esc` cancels) |
| **System Tray** | Enabled by default | Shows live state (`ready`, `listening`, `processing`, `paused`, `error`) with Pause/Resume, Open Command Popup, and Quit |
| **Headless CLI & Demo** | `python -m clipboard_ai` | Run `--demo`, `--check-config`, or `--refine-text` (with optional `--mock` and stdin `-`) |

## Quickstart

### 1. Create a virtual environment and install dependencies

```powershell
python -m venv .venv
# Lightweight core + test/lint tooling (works anywhere, no audio/GUI deps required)
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Optional: full desktop + voice hardware support
.venv\Scripts\python.exe -m pip install -e ".[all,dev]"
```

### 2. Try the offline demo (zero API keys or hardware required)

```powershell
.venv\Scripts\python.exe -m clipboard_ai --demo
```

Example output:

```text
Clipboard AI Assistant — Offline Demo
==========================================
1. Dictation       [succeeded] -> 'meeting notes captured offline'
2. Voice Refine    [succeeded] ('make this more professional') -> 'Hey team pls send the q3 report asap thanks.'
3. Popup Refine    [succeeded] ('summarize in one sentence') -> 'First sentence is here.'
4. Pause Gate      [paused] -> Assistant is paused.
Status events recorded: 12
==========================================
```

### 3. Configure live credentials

```powershell
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` and `GOOGLE_APPLICATION_CREDENTIALS` in `.env` (gitignored). Then verify readiness without making API calls:

```powershell
.venv\Scripts\python.exe -m clipboard_ai --check-config
```

### 4. Run the assistant

```powershell
# Desktop mode with hotkeys + system tray
.\launch.bat
# or: .venv\Scripts\python.exe -m clipboard_ai

# Headless text refinement (mock, Gemini, or local Ollama)
.venv\Scripts\python.exe -m clipboard_ai --refine-text "pls send update!" --command "make professional" --mock
.venv\Scripts\python.exe -m clipboard_ai --provider ollama --refine-text "pls send update!" --command "make professional"
```

## Configuration

Static defaults live in [config/default_config.json](config/default_config.json) (`schema_version: 1`) and are strictly validated on load. Supported environment overrides:

- `CLIPBOARD_AI_LLM_PROVIDER` — active LLM provider (`gemini` or `ollama`; default: `gemini`)
- `GEMINI_API_KEY` — Gemini REST API key (read from env, sent via `x-goog-api-key` header)
- `GOOGLE_APPLICATION_CREDENTIALS` — path to Google Cloud Speech service-account JSON
- `CLIPBOARD_AI_GEMINI_MODEL` — optional Gemini model override (default: `gemini-3.5-flash-lite`)
- `CLIPBOARD_AI_OLLAMA_BASE_URL` — optional Ollama loopback/HTTPS URL (default: `http://127.0.0.1:11434`)
- `CLIPBOARD_AI_OLLAMA_MODEL` — optional Ollama model override (default: `llama3.2`)
- `CLIPBOARD_AI_LOG_LEVEL` — optional log level override (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`)

## Development & Verification

```powershell
# Install repo-managed pre-push hook (blocks direct pushes to main/dev and runs suite)
powershell -ExecutionPolicy Bypass -File .\tools\dev\Install-GitHooks.ps1

# Run full automated verification (ruff check, ruff format --check, mypy src, pytest, --demo)
powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1
```

GitHub Actions (`.github/workflows/test-suite.yml`) runs the same checks on `ubuntu-latest` and `windows-latest` across Python 3.12 and 3.13.

## Documentation & Standards

- [AGENTS.md](AGENTS.md) — canonical rules for AI coding agents and contributors
- [docs/README.md](docs/README.md) — documentation index and reading order
- [docs/standards/](docs/standards/) — design principles, engineering standards, operations/security, testing, and agent workflow
- [docs/architecture/architecture.md](docs/architecture/architecture.md) — architecture & diagrams
- [docs/plan/roadmap.md](docs/plan/roadmap.md) — roadmap & engineering debt register
- [docs/plan/changelog.md](docs/plan/changelog.md) — change history

## Security & Privacy Notes

- Never commit `.env` or service-account JSON files under `config/credentials/`.
- Manual hardware smoke testing lives in `tools/dev/smoke_live_audio.py` and is not executed in automated CI (`NOT RUN:` without microphone and cloud credentials).
