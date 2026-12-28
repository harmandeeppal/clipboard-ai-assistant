# Clipboard AI Assistant

[![Test Suite](https://github.com/harmandeeppal/clipboard-ai-assistant/actions/workflows/test-suite.yml/badge.svg)](https://github.com/harmandeeppal/clipboard-ai-assistant/actions/workflows/test-suite.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Ruff](https://img.shields.io/badge/lint-ruff-261230)
![Mypy Strict](https://img.shields.io/badge/typing-mypy%20strict-2b5b84)

A security-hardened, modular Python 3.12+ desktop AI assistant for voice dictation and hotkey-driven text refinement. Highlight text in any application, speak or type an instruction (or click a preset), watch a **live streaming Before → After preview**, and replace or copy the result — while preserving your original clipboard.

Supports **1-key Cloud AI** (Google Gemini text + native audio + 1-hop multimodal refinement), **0-key Local AI** (Ollama + `faster-whisper`), and optional **Google Cloud Speech-to-Text**.

## Key Features (`v2.0.0`)

- **Zero-Friction Voice & Multimodal AI:**
  - **Gemini Native Audio (default):** 1 API key powers both voice transcription and text refinement — with **one-hop multimodal refinement** sending audio + selected text in a single request (no GCP service account required).
  - **Local Whisper (`faster-whisper`) + Ollama:** Run 100% offline/private with zero API keys via `--provider ollama --stt-provider whisper`.
  - **Google Cloud STT (optional):** Retained for existing GCP IAM setups (`--stt-provider google`).
  - **RMS Silence Auto-Stop (VAD):** Pure stdlib energy detection with ambient noise calibration stops recording automatically after `0.8s` of trailing silence (cutting live smoke test latency from `~20 s` down to **`6.65 s` warm end-to-end**).
- **Modern Floating Command Bar & Status HUD:**
  - Rounded dark **CustomTkinter** command bar (`ctrl+alt+p`, graceful classic Tkinter fallback) with **live SSE/NDJSON streaming output**, **1-click presets** (`Alt+1..5`: *Fix Grammar*, *Professional*, *Concise*, *Bullets*, *Explain*), **Before → After preview**, and **Accept & Replace / Copy / Retry / Cancel**.
  - Borderless topmost **Floating Status Pill HUD** showing live *Listening… → Processing… → Done* feedback.
  - Ephemeral in-memory **Undo history** (`Undo Last Refinement` in the system tray) — never persisted to disk.
- **In-App Settings UI & OS Keyring Security:**
  - Configure providers, models, hotkeys, silence timeout, and API keys via **Settings…** in the system tray or `--settings`.
  - Secrets are encrypted inside **Windows Credential Manager / macOS Keychain / Linux Secret Service** (`keyring`), never written to plaintext JSON.
  - Non-secret preferences are stored atomically in `%APPDATA%/ClipboardAIAssistant/settings.json` (never mutating `config/default_config.json`).
- **Defense-in-Depth Engineering:**
  - Protocol-based hexagonal architecture (`typing.Protocol` + frozen dataclasses + lazy optional imports).
  - `x-goog-api-key` header auth (never `?key=` URL query strings), HTTPS/loopback URL guard (`require_safe_base_url`), `systemInstruction` + XML delimiter framing with closing-tag escaping, automatic log secret redaction (`SecretRedactingFilter`), and clipboard preservation in `finally`.
  - Release-triggered, debounced (`0.35s`) global hotkeys with non-blocking concurrency lock and worker-thread `session_id` correlation IDs.
- **Automated Windows `.exe` Releases:** GitHub Actions (`.github/workflows/release-windows.yml`) builds, smoke-tests, checksums, and publishes `ClipboardAIAssistant-windows-x64.zip` + `SHA256SUMS.txt` on every `v*` tag.

## Architecture

```mermaid
flowchart LR
    CLI["app.cli / app.factory"] --> Assistant["app.assistant (ClipboardAssistant)"]
    CLI --> Config["config (loader, secrets/keyring, user_settings)"]
    CLI --> Logging["app.logging_setup (SecretRedactingFilter)"]
    Assistant --> Domain["domain (models, errors, protocols)"]
    Providers["providers (Gemini text/audio, Ollama, Whisper, Google STT, Mocks)"] -. implements .-> Domain
    Platform["platform (Audio + RMS VAD, Clipboard, Release Hotkeys)"] -. implements .-> Domain
    UI["ui (ModernCommandPopup, FloatingStatusHUD, SettingsDialog, Tray)"] -. implements .-> Domain
    CLI --> Providers
    CLI --> Platform
    CLI --> UI
```

See [docs/architecture/architecture.md](docs/architecture/architecture.md) and ADRs `adr-001` through `adr-005` in `docs/architecture/adr/`.

## Default Hotkeys

| Mode | Default Hotkey | Behaviour |
|---|---|---|
| **Voice Dictation** | `ctrl+alt+d` | Records speech (RMS VAD auto-stop or `Esc`), transcribes, inserts at cursor |
| **Voice Refinement** | `ctrl+alt+right` | Captures selection, records command, refines (1-hop multimodal with Gemini), replaces selection |
| **Floating Command Bar** | `ctrl+alt+p` | Opens CustomTkinter bar with presets, voice/text input, streaming preview, Accept/Copy/Retry/Cancel |
| **System Tray** | Enabled by default | Pause/Resume, Open Command Bar, Undo Last Refinement, Settings…, Quit |

## Quickstart

### Option A: Install on Windows (No Python Needed)
Download **`ClipboardAIAssistant-Setup.exe`** (recommended — includes Start Menu/Desktop shortcuts and clean Uninstall) or the portable **`ClipboardAIAssistant-windows-x64.zip`** (and verify with `SHA256SUMS.txt`) from the [Releases](https://github.com/harmandeeppal/clipboard-ai-assistant/releases) page. Run the installer, launch **Clipboard AI Assistant**, open **Providers** to enter your Gemini API key (stored in Windows Credential Manager), and you're ready to go.

*(Unsigned builds show a standard Windows SmartScreen prompt on first launch — click **More info → Run anyway**.)*

### Option B: Run from Source

```powershell
python -m venv .venv

# Lightweight core + lint/type/test tooling
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Full desktop UX (CustomTkinter, keyring, tray, hotkeys, PyAudio, Google STT)
.venv\Scripts\python.exe -m pip install -e ".[all,dev]"

# Optional: 100% offline local STT via faster-whisper
.venv\Scripts\python.exe -m pip install -e ".[whisper]"
```

Try the offline demo immediately with zero API keys or hardware:

```powershell
.venv\Scripts\python.exe -m clipboard_ai --demo
```

Open the Settings dialog or launch the desktop app:

```powershell
.venv\Scripts\python.exe -m clipboard_ai --settings
.\launch.bat
```

Switch providers anytime via Settings, environment variables (`CLIPBOARD_AI_LLM_PROVIDER`, `CLIPBOARD_AI_STT_PROVIDER`), or CLI flags:

```powershell
.venv\Scripts\python.exe -m clipboard_ai --check-config --provider ollama --stt-provider whisper
.venv\Scripts\python.exe -m clipboard_ai --refine-text "pls send update!" --command "make professional" --mock
```

## Development & Verification

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\dev\Install-GitHooks.ps1
powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1
```

Runs `ruff check .`, `ruff format --check .`, `mypy src` (strict), `pytest -v`, and `python -m clipboard_ai --demo`. GitHub Actions runs the same matrix on `ubuntu-latest` and `windows-latest` across Python `3.12` and `3.13`.

## Documentation

- [AGENTS.md](AGENTS.md) — canonical contributor & agent rules
- [docs/README.md](docs/README.md) — documentation index
- [docs/standards/](docs/standards/) — design principles, engineering standards, security, testing, and workflow
- [docs/architecture/architecture.md](docs/architecture/architecture.md) — architecture & diagrams
- [docs/plan/roadmap.md](docs/plan/roadmap.md) — roadmap & engineering debt register
- [docs/plan/changelog.md](docs/plan/changelog.md) — change history
