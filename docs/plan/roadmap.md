# Roadmap

## Milestones

| ID | Milestone | Status | Scope |
|---|---|---|---|
| `P0` | Security & Standards Foundation | Done | Untrack `.env`, fix `.gitignore`, add `.env.example`/`.gitattributes`, persist `AGENTS.md`, tailored `docs/standards/`, architecture docs, and ADRs |
| `P1` | Modular Core, Desktop UX & CI | In progress | `pyproject.toml`, `config/default_config.json`, `src/clipboard_ai/`, Tkinter popup + system tray, offline `--demo` & CLI, deterministic test suite, `Invoke-TestSuite.ps1`, pre-push hook, GitHub Actions CI |
| `P2` | Live Extensions | Planned | Local Whisper STT adapter (`SpeechToTextProvider`), configurable multi-provider LLM registry (e.g. Ollama local loopback, OpenAI) |
| `P3` | Packaging & Distribution | Planned | Windows executable packaging / installer, automated release workflow, user hotkey customization UI |

## Work Items

- `P0-01`: Untrack `.env`, fix `.gitignore`, add `.env.example` and `.gitattributes`, add `AGENTS.md`, standards, architecture docs, and ADRs.
- `P1-01`: Refactor monolithic script into `src/clipboard_ai/` bounded contexts with Tkinter voice+text popup, optional system tray, CLI, offline demo, test suite, git hooks, and CI.
- `P1-02`: Rewrite portfolio `README.md` and record verified test results in `changelog.md`.

## Engineering Debt Register

| ID | Item | Reason / Next action |
|---|---|---|
| `DEBT-01` | Rotate previously committed `GEMINI_API_KEY` | Owner action required in Google AI Studio; cannot be performed by an agent. |
| `DEBT-02` | Purge old `.env` blob from Git history | Optional post-rotation step requiring owner approval and force-push coordination. |
| `DEBT-03` | Hardware live-audio verification (`smoke_live_audio.py`) | Requires physical microphone and rotated cloud credentials (`NOT RUN:` in headless CI). |
| `DEBT-04` | Cross-platform global hotkey alternative to `keyboard` on Linux/macOS | `keyboard` works reliably on Windows; Linux Wayland/macOS accessibility permissions may warrant a `pynput` adapter in `P2`. |
