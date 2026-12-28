# Roadmap

## Milestones

| ID | Milestone | Status | Scope |
|---|---|---|---|
| `P0` | Security & Standards Foundation | Done | Untrack `.env`, fix `.gitignore`, add `.env.example`/`.gitattributes`, persist `AGENTS.md`, tailored `docs/standards/`, architecture docs, and ADRs |
| `P1` | Modular Core, Desktop UX & CI | Done | `pyproject.toml`, `config/default_config.json`, `src/clipboard_ai/`, Tkinter popup + system tray, offline `--demo` & CLI, deterministic test suite, `Invoke-TestSuite.ps1`, pre-push hook, GitHub Actions CI |
| `P2` | Live Extensions & Modern UX | Done | `P2-01` Ollama local LLM, `P2-02` lazy Whisper STT, `P2-03` strict `mypy` + badges, `P2-04` RMS VAD & debounced hotkeys, `P2-05` Gemini native audio + 1-hop multimodal, `P2-06` CustomTkinter streaming command bar + presets + HUD + Undo, `P2-07` OS keyring + `%APPDATA%` + Settings UI |
| `P3` | Packaging & Distribution | Done | `P3-01` PyInstaller spec + GitHub Actions Windows x64 `.exe` release workflow + `SHA256SUMS.txt`; `P3-02` windowless Inno Setup installer + automated install/launch/uninstall CI verification |

## Work Items

- `P0-01`: Untrack `.env`, fix `.gitignore`, add `.env.example` and `.gitattributes`, add `AGENTS.md`, standards, architecture docs, and ADRs.
- `P0-02`: Enforce hard `dev` → `main` Release & Promotion Gate in `AGENTS.md` and `docs/standards/agent-workflow.md`, documenting `dev` staging parity and `workflow_dispatch` `.exe` test builds.
- `P1-01`: Refactor monolithic script into `src/clipboard_ai/` bounded contexts with Tkinter voice+text popup, optional system tray, CLI, offline demo, test suite, git hooks, and CI.
- `P1-02`: Rewrite portfolio `README.md` and record verified test results in `changelog.md`.
- `P1-03`: Update default Gemini model to `gemini-3.5-flash-lite` after live API verification.
- `P2-01`: Add local Ollama LLM provider (`http://127.0.0.1:11434`), shared XML prompt framing, and `--provider {gemini,ollama}` routing.
- `P2-02`: Add lazy `faster-whisper` local STT adapter (`stt_provider: "whisper"`).
- `P2-03`: Enforce strict `mypy src` in `Invoke-TestSuite.ps1`, pre-push hook, and CI, and add status badges to `README.md`.
- `P2-04`: Add stdlib RMS silence auto-stop (VAD), release-triggered debounced hotkeys, worker `session_id` propagation, and clean `smoke_live_audio.py` latency output.
- `P2-05`: Add Gemini native audio STT and 1-hop multimodal voice refinement (`stt_provider: "gemini"` default).
- `P2-06`: Add streaming SSE/NDJSON, 1-click presets, ephemeral Undo history, `ModernCommandPopup` (CustomTkinter), and `FloatingStatusHUD` pill.
- `P2-07`: Add `SecretStore` (OS `keyring`), `%APPDATA%` atomic user settings, and in-app `SettingsDialog`.
- `P2-08`: Replace CustomTkinter primary surfaces with native Edge WebView2 (`pywebview`) Minimal Graphite Monochrome UI (Spotlight command bar with `Preview`/`Diff`/`Original` tabs & waveform, Tabbed Settings Studio, rounded non-activating HUD pill, resident host, CustomTkinter fallback).
- `P2-09`: Upgrade WebView2 surfaces to **Apple Liquid Glass** with Windows 11 DWM Acrylic translucency, specular rim highlights, gliding spring-physics segmented control, iridescent AI active aura, and 1-click Gemini model selector chips (`gemini-3.5-flash-lite`, `gemini-4-hydrogen`, `gemini-4-argon`).
- `P2-10`: Redesign Settings Studio as a plain-language conditional form (`Gemini` / `Ollama`, `Gemini` / `Google Cloud` / `Whisper`) with live Gemini model dropdown (`GET /v1beta/models`), honest backend readiness badges, working Minimize/Close window controls outside drag regions, non-always-on-top Settings window, `wait_for_window_hwnd` Acrylic reliability, and cohesive multi-size `app_icon.ico`.
- `P2-11`: Unify desktop app into one **Clipboard AI — Desktop Studio** window (`LiveAppController`, hot-reload on Save, graceful setup mode, OS Keyring precedence), fix `pywebview` hidden-overlay popup & COM deadlocks, switch default dictate hotkey to `ctrl+alt+d`, and add `Windows WebView2 GUI E2E` CI job.
- `P2-12`: Replace broken `keyboard` `trigger_on_release=True` hook on Windows with native Win32 `RegisterHotKey` (`MOD_NOREPEAT`), `SendInput`, focus capture/restore, and Win32 hotkey E2E test in CI.
- `P2-13`: Auto-preview voice commands in Command Bar, surface visible voice/empty-selection errors, add thread-safe `_PORTAUDIO_LOCK` + Input Microphone picker/1.5s RMS meter, lower default `silence_threshold_rms` to `120.0`, add rotating redacted log file, fix Win32 focus-restore ordering, add 3-hotkey real-editor E2E test in CI, and add ADR-007.
- `P3-01`: Add PyInstaller spec and automated GitHub Actions Windows x64 `.exe` release workflow with smoke tests and SHA-256 checksums.
- `P3-02`: Switch PyInstaller build to `console=False`, add single-file per-user Inno Setup 6 installer (`ClipboardAIAssistant-Setup.exe`), add `verify_windows_bundle.ps1` end-to-end installer verification, and run `Build & Test Windows Installer` on every PR/push to `dev`/`main`.

## Engineering Debt Register

| ID | Item | Reason / Next action |
|---|---|---|
| `DEBT-01` | Rotate previously committed `GEMINI_API_KEY` | **Resolved** (2026-12-25): owner rotated key and live Gemini API call verified. |
| `DEBT-02` | Purge old `.env` blob from Git history | **Resolved** (2026-12-25): purged via `git filter-branch` + `gc`; verified `0` commits reference `.env`. |
| `DEBT-03` | Hardware live-audio verification (`smoke_live_audio.py`) | **Partially resolved** (2026-12-28): live Gemini STT/audio-refiner + real Windows 11 Notepad 3-hotkey flows verified with synthesized speech WAV; physical human speech into owner's selected USB/headset microphone remains pending owner UAT via **Voice & Audio → Test Mic**. |
| `DEBT-04` | Cross-platform global hotkey alternative to `keyboard` on Linux/macOS | Windows now uses native Win32 `RegisterHotKey` (`P2-12`); Linux Wayland/macOS accessibility permissions may still warrant a `pynput` adapter. |
