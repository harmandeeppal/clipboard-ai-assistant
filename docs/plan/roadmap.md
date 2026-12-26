# Roadmap

## Milestones

| ID | Milestone | Status | Scope |
|---|---|---|---|
| `P0` | Security & Standards Foundation | Done | Untrack `.env`, fix `.gitignore`, add `.env.example`/`.gitattributes`, persist `AGENTS.md`, tailored `docs/standards/`, architecture docs, and ADRs |
| `P1` | Modular Core, Desktop UX & CI | Done | `pyproject.toml`, `config/default_config.json`, `src/clipboard_ai/`, Tkinter popup + system tray, offline `--demo` & CLI, deterministic test suite, `Invoke-TestSuite.ps1`, pre-push hook, GitHub Actions CI |
| `P2` | Live Extensions & Quality Gates | In progress | `P2-01` Ollama local LLM provider (Done), `P2-03` strict `mypy` + CI badges (Done), `P2-04` RMS VAD & debounced hotkeys (Done), `P2-02` local Whisper STT adapter (Planned) |
| `P3` | Packaging & Distribution | Planned | Windows executable packaging / installer, automated release workflow, user hotkey customization UI |

## Work Items

- `P0-01`: Untrack `.env`, fix `.gitignore`, add `.env.example` and `.gitattributes`, add `AGENTS.md`, standards, architecture docs, and ADRs.
- `P1-01`: Refactor monolithic script into `src/clipboard_ai/` bounded contexts with Tkinter voice+text popup, optional system tray, CLI, offline demo, test suite, git hooks, and CI.
- `P1-02`: Rewrite portfolio `README.md` and record verified test results in `changelog.md`.
- `P1-03`: Update default Gemini model to `gemini-3.5-flash-lite` after live API verification.
- `P2-01`: Add local Ollama LLM provider (`http://127.0.0.1:11434`), shared XML prompt framing, and `--provider {gemini,ollama}` routing.
- `P2-03`: Enforce strict `mypy src` in `Invoke-TestSuite.ps1`, pre-push hook, and CI, and add status badges to `README.md`.
- `P2-04`: Add stdlib RMS silence auto-stop (VAD), release-triggered debounced hotkeys, worker `session_id` propagation, and clean `smoke_live_audio.py` latency output.

## Engineering Debt Register

| ID | Item | Reason / Next action |
|---|---|---|
| `DEBT-01` | Rotate previously committed `GEMINI_API_KEY` | **Resolved** (2026-12-25): owner rotated key and live Gemini API call verified. |
| `DEBT-02` | Purge old `.env` blob from Git history | **Resolved** (2026-12-25): purged via `git filter-branch` + `gc`; verified `0` commits reference `.env`. |
| `DEBT-03` | Hardware live-audio verification (`smoke_live_audio.py`) | **Partially resolved** (2026-12-25): live mic -> Google STT (`1,819 ms` warm) -> Gemini (`671-782 ms`) verified end-to-end; final `launch.bat` release-hotkey desktop re-test pending owner's return to laptop. |
| `DEBT-04` | Cross-platform global hotkey alternative to `keyboard` on Linux/macOS | `keyboard` works reliably on Windows; Linux Wayland/macOS accessibility permissions may warrant a `pynput` adapter in `P2`. |
