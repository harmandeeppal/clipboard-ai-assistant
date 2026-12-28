# Changelog

All notable changes to `clipboard_ai_assistant` are recorded here in reverse chronological order.

## Unreleased

## [2.1.0] - 2026-12-28

### Fixed & Added (`P2-13`)
- Auto-triggered `run_preview()` immediately after voice transcription inside `CommandBarBridge` so spoken commands stream a live preview automatically before clicking Replace, and surfaced visible `"Action needed"` / HUD error feedback on empty selection or empty speech.
- Added Input Microphone picker + live 1.5s `Test Mic` RMS meter in **Voice & Audio**, persisted `audio.input_device_index`, lowered default `silence_threshold_rms` from `300.0` to `120.0`, and serialized all `PyAudio()` init/terminate calls with `_PORTAUDIO_LOCK` to prevent native Windows access violations.
- Added rotating, secret-redacted log file (`%APPDATA%\ClipboardAIAssistant\logs\app.log`, 1 MB, 2 backups) for frozen `console=False` builds (`app/logging_setup.py`).
- Fixed Win32 focus handoff in `WebViewDesktopHost` by restoring `prev_hwnd` before hiding the Command Bar overlay so `Ctrl+V` pastes reliably into the target editor.
- Added real user-oriented 3-hotkey E2E test (`test_all_three_hotkeys_end_to_end_in_real_editor`) to `tests/e2e/test_windows_webview_e2e.py`, added `adr-007-native-win32-hotkeys-and-windows-installer.md`, and updated `architecture.md`, `roadmap.md`, and `changelog.md`.

### Fixed (`P2-12`)
- Replaced the broken `keyboard` library `trigger_on_release=True` hook on Windows with native Win32 `Win32HotkeyBackend` (`src/clipboard_ai/platform/win32_hotkeys.py`) using `RegisterHotKey` (`MOD_NOREPEAT`), `WM_HOTKEY` message loop, conflict detection (`ERROR_HOTKEY_ALREADY_REGISTERED = 1409`), modifier-release polling, and typed `_User32Lib`/`_Kernel32Lib` Protocols.
- Added native Win32 `SendInput` (`send_ctrl_key`) in `ui/win32_window.py` and `platform/clipboard.py`, `GetAsyncKeyState(0x1B)` fast-path for `Esc` in `app/factory.py`, foreground focus capture/restore in `ui/webview_host.py`, and `test_win32_hotkey_backend_registers_fires_and_detects_conflicts` in CI.

### Added (`P3-02`)
- Switched PyInstaller (`tools/packaging/clipboard_ai.spec`) to `console=False` (windowless GUI `.exe`), hardened `None` stdio handling in `launch.py` and `logging_setup.py`.
- Added per-user non-admin Inno Setup 6 installer (`tools/packaging/installer.iss` → `ClipboardAIAssistant-Setup.exe`) and automated end-to-end verification (`tools/packaging/verify_windows_bundle.ps1`).
- Upgraded `.github/workflows/release-windows.yml` to run **`Build & Test Windows Installer`** on every PR/push to `dev` and `main` (least-privilege `contents: read`), keeping tag-only `publish-release` (`contents: write`) gated on `v*` tags, uploading non-nested `ClipboardAIAssistant-Setup-x64` and `ClipboardAIAssistant-Portable-x64` artifacts.

### Changed (`P2-11`)
- Unified desktop app into ONE **Clipboard AI — Desktop Studio** window (`Home`, `Providers`, `Voice & Audio`, `Hotkeys`, `Quit App`) backed by `LiveAppController` (`app/live_runtime.py`) with live hot-reload on Save, graceful setup mode without crashing on missing keys, and OS Keyring precedence before `.env`.
- Fixed `pywebview` `edgechromium.py` hidden `transparent=True` overlay popup bug, async `_schedule_ui` window dispatch (preventing COM deadlocks), fallback close/minimize handlers, and `closing` hide-to-tray guards.
- Changed default dictate hotkey from `ctrl+alt+space` to `ctrl+alt+d` (avoiding Claude Desktop conflict) and added **`Windows WebView2 GUI E2E`** CI job in `.github/workflows/test-suite.yml`.

### Improved (`P2-10`)
- Redesigned Settings Studio as a clean top-to-bottom conditional form with plain labels (`Gemini` / `Ollama`, `Gemini` / `Google Cloud` / `Whisper`) so selecting a provider shows only its relevant fields.
- Added `src/clipboard_ai/providers/model_catalog.py` fetching all available `generateContent` Gemini models live via `GET /v1beta/models` (`x-goog-api-key` header), local Ollama `/api/tags` detection, and honest readiness badges for `Gemini`, `Google Cloud`, `Whisper`, and `PyAudio`.
- Fixed dead Close (`×`) button by moving window controls outside `.pywebview-drag-region` in both `settings.html` and `command_bar.html`, added Minimize (`—`) button, scheduled `destroy()`/`hide()` via `threading.Timer` to avoid JS-bridge races, set `on_top=False` on Settings Studio so background apps come cleanly to front, and added `wait_for_window_hwnd()` so DWM Acrylic and window icon always apply reliably.
- Added cohesive multi-resolution `src/clipboard_ai/ui/web/app_icon.ico` wired into WebView2, Win32 `WM_SETICON`, System Tray, and PyInstaller `clipboard_ai.spec`.
- Added `max_duration_s` slider and `PyAudio` readiness/privacy card to the **Voice & Audio** tab.

### Improved (`P2-09`)
- Upgraded WebView2 desktop UI to **Apple Liquid Glass** with real Windows 11 DWM Acrylic translucency (`DWMWA_SYSTEMBACKDROP_TYPE = 3`, `transparent=True` WebView2), luminous specular rim highlights, fully rounded capsule geometry (`22px` shells, `999px` pills), a gliding spring-physics segmented control (`Preview` / `Diff` / `Original`), and subtle Apple-Intelligence-style iridescent rim aura when listening or streaming.
- Added 1-click **Gemini model selector chips** in Settings Studio (`gemini-3.5-flash-lite`, `gemini-4-hydrogen`, `gemini-4-argon`) while keeping verified `gemini-3.5-flash-lite` as the default.

### Added (`P2-08`)
- Added native Edge WebView2 desktop UI (`pywebview>=6.0`, <1 MB pure wheels) in a Minimal Graphite Monochrome aesthetic with automatic CustomTkinter/Tkinter fallback:
  - Pure word-level diff engine (`src/clipboard_ai/ui/diff.py`) and offline CSS-inlining asset loader (`src/clipboard_ai/ui/web_assets.py`) with strict CSP and zero `innerHTML`.
  - Win32/DWM styling helper (`src/clipboard_ai/ui/win32_window.py`) for rounded dark frames and non-activating `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW` pill HUD.
  - Frameless Spotlight Command Bar (`command_bar.html`, `webview_command_bar.py`) with all 5 preset chips + keycaps, animated 5-bar voice waveform, streaming shimmer/cursor, and `Preview` / `Diff` / `Original` segmented tabs.
  - Frameless Tabbed Settings Studio (`settings.html`, `webview_settings.py`) with sidebar navigation (`Providers`, `Voice & Audio`, `Hotkeys`), provider cards, masked OS Keyring key toggle, synced VAD range slider, and live keycap previews.
  - Frameless Floating Pill HUD (`hud.html`, `webview_hud.py`) and resident main-thread `WebViewDesktopHost` (`webview_host.py`) for instant show/hide in live daemon mode.
  - Updated `pyproject.toml`, `tools/packaging/clipboard_ai.spec`, unit tests (`test_diff.py`, `test_web_assets.py`, `test_webview_bridges.py`), and `adr-006-webview2-monochrome-ui.md`.

### Changed (`P0-02`)
- Added an explicit **Release & Promotion Gate** to `AGENTS.md` and `docs/standards/agent-workflow.md` requiring all work to stop on `dev` until manual owner UAT, documenting full `dev` → `main` preview parity and `workflow_dispatch` `.exe` preview builds from `dev`.

## [2.0.0] - 2026-12-27

### Added (`P3-01`, `v2.0.0`)
- Added PyInstaller frozen bundle path resolution in `default_config_path()` (`sys._MEIPASS`) with unit test.
- Added `tools/packaging/clipboard_ai.spec` and `.github/workflows/release-windows.yml` to build, smoke-test, zip, checksum (`SHA256SUMS.txt`), and attach Windows x64 executables on `v*` tag releases.
- Bumped package version to `2.0.0` and updated `README.md` and `roadmap.md`.

### Added (`P2-07`)
- Added `SecretStore` protocol (`src/clipboard_ai/config/secrets.py`) with lazy `KeyringSecretStore` (Windows Credential Manager / OS Keychain), `EnvSecretStore`, `ChainedSecretStore`, and `InMemorySecretStore`.
- Added per-user atomic JSON overrides (`src/clipboard_ai/config/user_settings.py`) in `%APPDATA%/ClipboardAIAssistant/settings.json` (or `$XDG_CONFIG_HOME`) with forbidden-secret-key rejection.
- Added `SettingsFormController` and CustomTkinter `SettingsDialog` (`src/clipboard_ai/ui/settings_dialog.py`) wired into the System Tray **Settings...** menu item and `--settings` CLI flag, plus ADR-005.

### Added (`P2-06`)
- Added streaming refinement (`StreamingLLMProvider.stream_refine_text`) via Gemini SSE (`alt=sse`), Ollama NDJSON, and deterministic `MockLLMProvider`.
- Added 1-click prompt presets (`src/clipboard_ai/ui/presets.py`), ephemeral in-memory `RefinementHistory` + `undo_last_refinement()` (`src/clipboard_ai/ui/history.py`), and pure `CommandBarState` (`src/clipboard_ai/ui/command_bar_state.py`).
- Added `ModernCommandPopup` (CustomTkinter rounded dark floating command bar with live Before -> After streaming preview, Accept/Copy/Retry/Cancel, and Tkinter fallback).
- Added `FloatingStatusHUD` borderless status pill + `CompositeStatusSink` and `--no-hud` CLI flag, plus **Undo Last Refinement** tray menu item.

### Added (`P2-05`, `P2-02`)
- Added in-memory PCM16-to-WAV encoder (`src/clipboard_ai/providers/audio_encoding.py`, zero temp files).
- Added `GeminiSTTProvider` and one-hop `GeminiAudioCommandRefiner` (`AudioCommandRefiner` protocol) with `x-goog-api-key` auth, XML delimiter escaping, and retry/backoff.
- Added lazy optional `FasterWhisperSTTProvider` (`src/clipboard_ai/providers/whisper_stt.py`, `.[whisper]` extra) for 100% offline speech-to-text.
- Switched default `stt_provider` to `"gemini"` (1-key setup); retained `"google"` and `"whisper"` options plus `--stt-provider` CLI flag and ADR-004.

### Improved (`P2-04`)
- Registered global hotkeys with `trigger_on_release=True` and per-combo debouncing (`0.35s`) in `KeyboardHotkeyBackend` to eliminate OS key-repeat floods and modifier collisions.
- Propagated `session_id` into hotkey worker threads via `bind_action_context(action_id, session_id=...)`, downgraded busy-lock skips to `DEBUG`, and added concise non-sensitive `INFO` start/completion logs.
- Added stdlib RMS energy silence auto-stop (end-of-speech VAD with ambient noise calibration, `silence_timeout_s`, `no_speech_timeout_s`, `min_speech_ms`) and `Esc` early-stop polling to `PyAudioRecorder`.
- Updated `tools/dev/smoke_live_audio.py` to print per-stage timings (record, STT, Gemini) and transcripts without pasting into the terminal.
- Added unit tests for `compute_pcm16_rms`, trailing-silence auto-stop, no-speech timeout, `should_stop`, and VAD config validation.

### Verified (`P2-04`)
- `powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1`:
  - `ruff check .` — All checks passed.
  - `ruff format --check .` — 60 files already formatted.
  - `mypy src` — Success: no issues found in 28 source files.
  - `pytest -v` — 65 passed in 1.42s.
  - `python -m clipboard_ai --demo` — exited 0.
- Live `tools/dev/smoke_live_audio.py` measurements (Windows, Google Cloud STT + `gemini-3.5-flash-lite`):
  - Before VAD (fixed `15.0s` capture): `19,236 - 20,297 ms` (record + STT only).
  - Run 1 (cold gRPC): `3,705 ms` record (`90,112 bytes`) + `3,579 ms` STT + `782 ms` Gemini = `8,533 ms` total.
  - Run 2 (warm gRPC): `3,859 ms` record (`118,784 bytes`) + `1,819 ms` STT + `671 ms` Gemini = `6,649 ms` total.
- `NOT RUN (pending owner return to laptop)`: final `.\launch.bat` live re-test of release-triggered debounced hotkeys.

### Added (`P2-01`, `P2-03`)
- Extracted shared XML delimiter prompt framing into `src/clipboard_ai/providers/prompting.py`.
- Added local `OllamaLLMProvider` (`src/clipboard_ai/providers/ollama.py`) over `requests` reusing `require_safe_base_url()` and bounded retry/backoff with zero extra dependencies.
- Added `llm_provider` (`gemini` | `ollama`) and `ollama` config section in `config/default_config.json`, `CLIPBOARD_AI_LLM_PROVIDER` / `CLIPBOARD_AI_OLLAMA_*` env overrides, and `--provider {gemini,ollama}` CLI flag.
- Added strict `mypy` configuration (`pyproject.toml`, `types-requests`) and enforced `mypy src` in `Invoke-TestSuite.ps1`, `pre-push`, and GitHub Actions CI.
- Added CI, Python, `ruff`, and `mypy strict` badges to `README.md`, added ADR-003, updated `architecture.md`, and marked `DEBT-01` and `DEBT-02` resolved in `roadmap.md`.

### Verified (`P2-01`, `P2-03`)
- `powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1`:
  - `ruff check .` — All checks passed.
  - `ruff format --check .` — 59 files already formatted.
  - `mypy src` — Success: no issues found in 28 source files.
  - `pytest -v` — 59 passed in 2.81s.
  - `python -m clipboard_ai --demo` — exited 0.

### Fixed (`P1-03`)
- Updated default Gemini model in `config/default_config.json`, `.env.example`, and `README.md` from `gemini-2.5-flash` (deprecated for new keys with HTTP 404) to `gemini-3.5-flash-lite` after live API verification.

### Added (`P1-01`, `P1-02`)
- Replaced monolithic `src/ai_assistant.py` and duplicate `config/config.py` with protocol-driven bounded contexts under `src/clipboard_ai/` (`domain`, `config`, `providers`, `platform`, `ui`, `app`).
- Added `pyproject.toml` with optional dependency extras (`voice`, `desktop`, `all`, `dev`), `ruff` lint/format config, and `pytest` config.
- Added validated `config/default_config.json` (`schema_version: 1`) with range checks, hotkey uniqueness validation, and `require_safe_base_url()` enforcement.
- Added `GeminiLLMProvider` with `x-goog-api-key` header auth, `systemInstruction` + XML delimiter framing with closing-tag escaping, and bounded exponential backoff retries with jitter.
- Added `GoogleCloudSTTProvider`, `PyAudioRecorder`, `SystemClipboardBackend` (restores original clipboard in `finally`), and `KeyboardHotkeyBackend` with lazy optional imports.
- Added `PopupSessionState` + `TkinterCommandPopup` (voice, text, and hybrid modes) and `SystemTrayController` / `NullTrayController`.
- Added `SecretRedactingFilter` (formats log message before scrubbing secrets) and `session_id`/`action_id` context binding.
- Added CLI (`--demo`, `--check-config`, `--refine-text`, `--mock`, `--no-tray`) and updated `launch.py` / `launch.bat`.
- Added 52 deterministic offline tests under `tests/unit/` and `tests/integration/`.
- Added `tools/dev/Invoke-TestSuite.ps1`, `tools/dev/Install-GitHooks.ps1`, `tools/dev/git-hooks/pre-push`, `tools/dev/smoke_live_audio.py`, `.github/workflows/test-suite.yml`, and `.github/pull_request_template.md`.
- Rewrote `README.md` for portfolio presentation with accurate features, Mermaid architecture diagram, and quickstart instructions.

### Security & CI (`P0-01`, `P1-02`)
- Purged legacy `.env` from all Git history (`git filter-branch` + `git reflog expire` + `git gc --prune=now --aggressive`); verified `0` commits reference `.env` while keeping local `.env` intact.
- Added uploadable GitHub Repository Rulesets in `.github/rulesets/development.json` and `.github/rulesets/main.json` referencing the 4 verified `Test Suite` check-run contexts (`ubuntu-latest`/`windows-latest` x Python `3.12`/`3.13`, `integration_id: 15368`).

### Verified (`P1-01`, `P1-02`)
- `powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1`:
  - `ruff check .` — All checks passed.
  - `ruff format --check .` — 55 files already formatted.
  - `pytest -v` — 52 passed in 0.81s.
  - `python -m clipboard_ai --demo` — exited 0.
- `NOT RUN: tools/dev/smoke_live_audio.py` (requires physical microphone and rotated cloud credentials).

### Removed (`P1-01`)
- Removed legacy `src/ai_assistant.py`, `src/__init__.py`, `config/config.py`, `config/__init__.py`, `launch_admin.bat`, `requirements.txt`, and broken interactive scripts in `tests/`.

### Added (`P0-01`)
- Added root `AGENTS.md` as single-source project memory for coding agents.
- Added tailored standards under `docs/standards/`: `design-principles.md`, `engineering-standards.md`, `operations-security.md`, `testing.md`, and `agent-workflow.md`.
- Added `docs/README.md`, `docs/architecture/architecture.md`, `docs/architecture/adr/adr-001-modular-protocol-architecture.md`, `docs/architecture/adr/adr-002-security-and-prompt-isolation.md`, and `docs/plan/roadmap.md`.
- Added `.env.example` (placeholders only) and `.gitattributes` line-ending policy.

### Security (`P0-01`)
- Untracked `.env` from Git index (`git rm --cached .env`) while preserving the local file on disk.
- Removed accidental `*` wildcard and blanket `*.json` ignore from `.gitignore` while keeping `.env` and `config/credentials/` ignored.
