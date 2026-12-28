# ADR-006: Native Edge WebView2 Desktop UI (Minimal Graphite Monochrome)

- **Status:** Accepted (`P2-08`, on `dev`)
- **Date:** 2026-12-28

## Context

Visual inspection of real Windows screenshots of the CustomTkinter UI (`ui_ux_preview.md`) revealed both layout bugs (clipped 5th preset pill, clipped provider badge, mid-word wrapping) and fundamental Tcl/Tk visual limitations: blocky borders, dated dropdowns, weak animation primitives, and no practical word-level diff or modern Spotlight feel.

## Decision

Adopt **native OS WebView** via `pywebview` (backed by Windows' pre-installed Microsoft Edge WebView2 runtime, ~900 KB pure wheels) for all three interactive surfaces:

1. **Spotlight Command Bar (`command_bar.html`):** frameless rounded dark monochrome window (`680×500`), all 5 presets with keycaps on one row, animated 5-bar voice waveform, streaming shimmer/cursor, and `Preview` / `Diff` / `Original` segmented tabs with word-level diff (`ui/diff.py`).
2. **Tabbed Settings Studio (`settings.html`):** frameless `720×540` window with sidebar navigation (`Providers`, `Voice & Audio`, `Hotkeys`), selectable provider cards, masked OS Keyring key input with reveal toggle, synced VAD range slider, and live hotkey keycap previews.
3. **Floating Pill HUD (`hud.html`):** frameless `296×44` rounded pill (`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`) with morphing status glyphs (waveform, spinner, emerald/rose dots).

## Security & Architecture Guardrails

- **Zero local HTTP server / zero CDN:** HTML documents inline `tokens.css` via `load_web_document()` and load via `html=...` under strict offline CSP (`default-src 'none'`).
- **XSS-free rendering:** Every dynamic string is assigned via `.textContent` / `.value` and `document.createElement` — never `innerHTML`.
- **Secret isolation:** `SettingsBridge.get_initial_state()` exposes only `has_gemini_api_key: bool`, never raw secrets.
- **Lazy optional dependency:** `pywebview` is imported lazily inside adapters; headless CI and users without `pywebview` run cleanly and fall back to CustomTkinter / Tkinter.
- **Resident main-thread host:** Live daemon mode keeps a single `WebViewDesktopHost` alive with hidden pre-created windows for instant show/hide without spawning WebView2 repeatedly.

## Consequences

- Delivers Raycast/Spotlight-grade aesthetics, 60 fps animations, and crisp DPI scaling with <1 MB added dependencies and zero Node.js build step.
- Keeps Clean Architecture intact: diffing, asset loading, `CommandBarBridge`, and `SettingsBridge` remain 100% unit-testable offline.

## Addendum (`P2-09` — Apple Liquid Glass)

Upgraded the initial matte graphite WebView2 theme to **Apple Liquid Glass**: transparent WebView2 surfaces backed by Windows 11 DWM Acrylic (`DWMWA_SYSTEMBACKDROP_TYPE = 3` + `DwmExtendFrameIntoClientArea`), luminous specular rim highlights, rounded capsule geometry (`22px` shells, `999px` pills), a gliding spring-physics segmented pill indicator (`Preview` / `Diff` / `Original`), subtle iridescent rim aura during active listening/streaming, and 1-click Gemini model selector chips (`gemini-3.5-flash-lite`, `gemini-4-hydrogen`, `gemini-4-argon`).
