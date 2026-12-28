# Architecture

`clipboard_ai_assistant` separates pure workflow orchestration and data contracts from OS, GUI, and cloud integrations using `typing.Protocol` interfaces and dependency injection.

## Bounded Contexts

| Package | Responsibility | External dependencies |
|---|---|---|
| `clipboard_ai.domain` | Frozen models, enums, exception hierarchy, `Protocol` interfaces | stdlib only |
| `clipboard_ai.config` | Typed config dataclasses, `schema_version` & range validation, OS Keyring `SecretStore`, atomic per-user `settings.json`, env lookup | `python-dotenv`, lazy `keyring` |
| `clipboard_ai.providers` | URL safety guard, retry backoff, shared XML prompt framing, Gemini LLM/STT/1-hop audio refiner, live model catalog, Ollama REST client, Whisper STT, Google STT, offline mocks | `requests`, lazy `google-cloud-speech`, lazy `faster-whisper` |
| `clipboard_ai.platform` | Thread-safe audio recording + mic enumeration/probing (`_PORTAUDIO_LOCK`), clipboard capture/restore, native Win32 `RegisterHotKey` backend + non-Windows fallback | lazy `pyaudio`, `pyperclip`, `keyboard`; Win32 `ctypes` on Windows |
| `clipboard_ai.ui` | Unified WebView2 Desktop Studio (`settings.html`, `command_bar.html`, `hud.html`), word-level diff, offline CSP asset loader, Win32 Acrylic & `SendInput` helpers, CustomTkinter/Tkinter fallbacks, System Tray | lazy `pywebview`, `customtkinter`, `tkinter`, `pystray`, `Pillow` |
| `clipboard_ai.app` | Secret-redacting rotating logging, `ClipboardAssistant` orchestrator, `LiveAppController` hot-reload runtime, composition root (`factory.py`), CLI | stdlib + internal packages |

## Dependency Direction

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

Core logic in `app.assistant` and `domain` never imports `requests`, `pyaudio`, `keyboard`, `pyperclip`, `tkinter`, `pystray`, or `google.cloud.speech`.

## Refinement Sequence (Voice or Hybrid Popup)

```mermaid
sequenceDiagram
    actor User
    participant Hotkey as HotkeyBackend
    participant Asst as ClipboardAssistant
    participant Clip as ClipboardBackend
    participant UI as CommandPopup / AudioRecorder
    participant STT as SpeechToTextProvider
    participant LLM as LLMProvider

    User->>Hotkey: Press ctrl+alt+p (or ctrl+alt+right)
    Hotkey->>Asst: Trigger action (non-blocking lock)
    Asst->>Clip: capture_selection() (restores original clipboard)
    Clip-->>Asst: selected_text
    Asst->>UI: prompt() / record()
    UI->>STT: transcribe(AudioCapture) [if voice used]
    STT-->>UI: command transcript
    UI-->>Asst: command
    Asst->>LLM: refine_text(text, command) [x-goog-api-key + XML delimiters]
    LLM-->>Asst: refined_text
    Asst->>Clip: replace_selection(refined_text) (restores original clipboard)
    Asst-->>User: StatusSink notification + ActionResult
```

## Concurrency & Threading Model

- Hotkey callbacks invoke `ClipboardAssistant` methods guarded by a non-blocking `threading.Lock`. If another action is already running, the new call returns `ActionStatus.BUSY` immediately instead of racing on the clipboard or microphone.
- Popup sessions isolate pure transition logic in `PopupSessionState` (`voice` vs `typing` vs `submitted` vs `cancelled`) guarded by a lock, allowing background voice capture to stop immediately when the user starts typing.
- `SIGTERM`/`SIGINT` sets a shared `threading.Event` so the main loop unregisters hotkeys and stops the tray icon cleanly.

## Configuration Layering

1. **Static defaults:** `config/default_config.json` (`schema_version: 1`)
2. **Environment overrides:** `.env` (loaded via `python-dotenv` when present) and OS environment variables (`GEMINI_API_KEY`, `GOOGLE_APPLICATION_CREDENTIALS`, `CLIPBOARD_AI_GEMINI_MODEL`, `CLIPBOARD_AI_LOG_LEVEL`)
3. **Per-user settings & OS Keyring:** `%APPDATA%/ClipboardAIAssistant/settings.json` (or `XDG_CONFIG_HOME` on Linux/macOS) for non-secret overrides, with OS Keyring (`keyring`) taking precedence for `GEMINI_API_KEY`
4. **CLI flags:** `--config`, `--demo`, `--check-config`, `--refine-text`, `--command`, `--provider`, `--stt-provider`, `--settings`, `--mock`, `--no-tray`, `--no-hud`

## CI/CD Pipeline

- **`.github/workflows/test-suite.yml` (`contents: read`):** 4-cell OS/Python matrix (`ubuntu-latest`/`windows-latest` x `3.12`/`3.13`: `ruff`, `mypy src`, `pytest -v`, `--demo`) plus **`Windows WebView2 GUI E2E`** (`tests/e2e/test_windows_webview_e2e.py`).
- **`.github/workflows/release-windows.yml`:** **`Build & Test Windows Installer`** builds windowless `ClipboardAIAssistant.exe` + Inno Setup `ClipboardAIAssistant-Setup.exe` and runs `tools/packaging/verify_windows_bundle.ps1` end-to-end on every PR/push to `dev` and `main`. A separate tag-only `publish-release` job (`contents: write`) attaches assets to GitHub Releases on `v*` tags after owner sign-off.
