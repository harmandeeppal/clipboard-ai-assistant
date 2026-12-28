# ADR-007: Unified Desktop Studio, Native Win32 Hotkeys, Windows Installer & Full CI/CD Pipeline

- **Status:** Accepted (`P2-11`, `P2-12`, `P2-13`, `P3-02`, on `dev`)
- **Date:** 2026-12-28

## Context

Owner UAT and end-to-end testing after `P2-10` surfaced five real-world Windows desktop issues:

1. **Two disconnected windows (`P2-11`):** Launching Settings vs. the live assistant created separate windows, triggering duplicate API-key prompts, `pywebview` `edgechromium.py` popups on hidden `transparent=True` overlays, and COM deadlocks when window actions ran inside JS bridge callbacks.
2. **Broken global hotkeys (`P2-12`):** The third-party `keyboard` library deletes `scan_code` from `_pressed_events` on `KEY_UP` before queuing `pre_process_event`, preventing `trigger_on_release=True` hotkeys with `suppress=False` from firing reliably on Windows. In addition, `ctrl+alt+space` conflicted with Claude Desktop search.
3. **Silent voice command bar & hardware mic issues (`P2-13`):** Speaking into the Command Bar populated the transcript without auto-streaming a preview, empty-selection / empty-speech failures were silent, concurrent `PyAudio()` initialization across threads caused a native Windows access violation (`0xC0000005`), and the default Windows laptop microphone array measured very low energy (`RMS ~0.5`) compared with alternate USB/headset devices.
4. **Windows packaging UX (`P3-02`):** Double-clicking `ClipboardAIAssistant.exe` inside a nested GitHub artifact zip without extracting `_internal\` exited silently, and frozen `console=False` builds lacked a persistent diagnostic log file.
5. **Focus handoff (`P2-13`):** Calling `SetForegroundWindow(prev_hwnd)` after hiding the Command Bar failed because Windows drops foreground permission when the active window hides first.

## Decision

1. **Unified Desktop Studio (`P2-11`):**
   - Consolidate Home dashboard, Providers, Voice & Audio, and Hotkeys into one resident **Clipboard AI — Desktop Studio** window (`LiveAppController` in `src/clipboard_ai/app/live_runtime.py` + `WebViewDesktopHost` in `src/clipboard_ai/ui/webview_host.py`).
   - Support graceful setup mode when an API key is missing, live hot-reload on Save, OS Keyring precedence over `.env`, async `_schedule_ui` window dispatch, `closing` hide-to-tray guards, and change the default Dictate shortcut from `ctrl+alt+space` to `ctrl+alt+d`.
2. **Native Win32 Hotkeys, `SendInput`, and Focus Restore (`P2-12`, `P2-13`):**
   - Replace the `keyboard` hook on Windows with `Win32HotkeyBackend` (`src/clipboard_ai/platform/win32_hotkeys.py`) using `user32.RegisterHotKey` (`MOD_NOREPEAT`), a dedicated `WM_HOTKEY` message-loop thread, conflict detection (`ERROR_HOTKEY_ALREADY_REGISTERED = 1409`), modifier-release polling via `GetAsyncKeyState`, and typed `_User32Lib`/`_Kernel32Lib` `Protocol` interfaces.
   - Use native Win32 `SendInput` (`send_ctrl_key`) in `ui/win32_window.py` and `platform/clipboard.py`, and call `restore_foreground_hwnd(prev_hwnd)` **before** hiding the Command Bar overlay so Windows honors `SetForegroundWindow` before `Ctrl+V` pastes.
3. **Voice Auto-Preview, Thread-Safe Mic Picker & Diagnostic Logging (`P2-13`):**
   - Auto-invoke `run_preview()` immediately after voice transcription in `webview_command_bar.py` and surface visible `"Action needed"` / HUD errors on empty selection or empty speech.
   - Serialize all `PyAudio()` init/terminate calls with module-level `_PORTAUDIO_LOCK`, expose `list_input_devices()` and 1.5s `probe_microphone()` RMS level metering in **Voice & Audio**, persist `audio.input_device_index`, and lower default `silence_threshold_rms` from `300.0` to `120.0`.
   - Write rotating, secret-redacted diagnostic logs (`1 MB`, 2 backups) to `%APPDATA%\ClipboardAIAssistant\logs\app.log` for frozen `console=False` builds (`src/clipboard_ai/app/logging_setup.py`).
4. **Windowless Single-File Windows Installer (`P3-02`):**
   - Build PyInstaller with `console=False` (`tools/packaging/clipboard_ai.spec`), harden `None` stdio streams in `launch.py` and `logging_setup.py`, and compile a per-user non-admin Inno Setup 6 installer (`tools/packaging/installer.iss` → `ClipboardAIAssistant-Setup.exe`) with Start Menu, Desktop, optional Startup shortcuts, and Uninstall support.
   - Verify every packaged build automatically via `tools/packaging/verify_windows_bundle.ps1` (bundled files check, `--demo`/`--check-config`, portable GUI launch HWND check under isolated temp `APPDATA`, silent install, installed GUI launch HWND check, silent uninstall).
5. **6-Job Automated CI/CD Pipeline:**
   - `.github/workflows/test-suite.yml` (least-privilege `contents: read`): 4-cell OS/Python matrix (`ubuntu-latest`/`windows-latest` × Python `3.12`/`3.13` running `ruff check`, `ruff format --check`, `mypy src`, `pytest -v`, `--demo`) plus **`Windows WebView2 GUI E2E`** (`test_unified_windows_webview_app_end_to_end`, `test_win32_hotkey_backend_registers_fires_and_detects_conflicts`, and `test_all_three_hotkeys_end_to_end_in_real_editor`).
   - `.github/workflows/release-windows.yml`: **`Build & Test Windows Installer`** runs on every PR/push to `dev` and `main` (and `workflow_dispatch`), uploading non-nested `ClipboardAIAssistant-Setup-x64` and `ClipboardAIAssistant-Portable-x64` artifacts with `SHA256SUMS.txt`. A separate tag-only `publish-release` job (`contents: write`) attaches assets to GitHub Releases only after explicit owner sign-off and `v*` tagging.

## Consequences

- Eliminates global `WH_KEYBOARD_LL` keylogger hooks on Windows while delivering deterministic hotkey firing and clear conflict reporting.
- Ensures end-to-end user flows — UI rendering, real Win32 hotkeys, real editor copy/preview/replace/dictate, and full installer install/launch/uninstall — are verified automatically on every PR into `dev`.
- Unsigned Windows executables still trigger Microsoft Defender SmartScreen until Authenticode code signing is adopted (e.g., SignPath Foundation, Microsoft Store, or Microsoft Artifact Signing).
- Linux/macOS continue using `KeyboardHotkeyBackend` (`trigger_on_release=False`); Wayland/macOS accessibility permissions remain tracked under `DEBT-04`.
