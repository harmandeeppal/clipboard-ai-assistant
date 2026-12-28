# AGENTS.md — Clipboard AI Assistant

Canonical instructions for every coding agent and human contributor working in this repository. Do not create tool-specific copies (`GEMINI.md`, `.cursorrules`, etc.); configure tools to read this file directly.

## Project Summary

Voice- and hotkey-driven desktop clipboard AI assistant written in Python 3.12+. It captures selected text or microphone input on explicit user trigger, sends text refinement requests to Google Gemini (or deterministic offline mocks), and replaces or inserts text while preserving the original clipboard.

## Start Here (Reading Order)

1. `AGENTS.md` (this file)
2. [`docs/README.md`](docs/README.md)
3. [`docs/standards/design-principles.md`](docs/standards/design-principles.md)
4. [`docs/standards/engineering-standards.md`](docs/standards/engineering-standards.md)
5. [`docs/standards/operations-security.md`](docs/standards/operations-security.md)
6. [`docs/standards/testing.md`](docs/standards/testing.md)
7. [`docs/standards/agent-workflow.md`](docs/standards/agent-workflow.md)
8. [`docs/architecture/architecture.md`](docs/architecture/architecture.md)
9. [`docs/plan/roadmap.md`](docs/plan/roadmap.md)

## Non-Negotiable Rules

- **SOLID & protocols:** Business workflows in `src/clipboard_ai/app/` depend only on `typing.Protocol` interfaces in `src/clipboard_ai/domain/protocols.py` and frozen dataclasses in `domain/models.py`, never on concrete OS, GUI, or HTTP libraries.
- **Simplicity & size:** KISS and YAGNI. Keep modules cohesive and under 450 lines. Extract shared helpers at the third copy.
- **Lazy optional imports:** Heavy or platform-specific packages (`pyaudio`, `keyboard`, `pyperclip`, `pystray`, `PIL`, `tkinter`, `google.cloud.speech`) are imported lazily inside adapter methods so core logic and tests run cleanly anywhere.
- **Python 3.12+ style:** Start every module with `from __future__ import annotations`, add full type annotations and Google-style docstrings on public classes/functions/methods, use `logging.getLogger(__name__)` (never `print` outside CLI/launchers), and pass `ruff check .` and `ruff format --check .` (line length 120).
- **Boundary validation & graceful degradation:** Validate JSON config (`schema_version == 1`), URLs, limits, and public arguments immediately with specific exceptions. Runtime failures return structured `ActionResult` values and restore the user's clipboard in `finally` blocks.
- **Security & privacy:**
  - Never commit `.env`, API keys, or service-account JSON credentials.
  - Send Gemini API keys via the `x-goog-api-key` HTTP header, never in `?key=` query strings.
  - Route outbound base URLs through `require_safe_base_url` (`https://`, or `http://` to loopback only).
  - Treat clipboard text, voice transcripts, and LLM output as untrusted data: separate `systemInstruction` from XML-delimited user payloads and escape closing tags.
  - Scrub secrets in logs via `SecretRedactingFilter`.
  - Keep the microphone off until an explicit user trigger. Do not persist raw audio or clipboard text to disk.
- **Offline deterministic tests:** Unit and integration tests use injected fakes, clocks, and sleeps — zero microphone, hotkey, display, or live network calls. Report manual hardware/live-API checks explicitly as `NOT RUN:`.
- **Git hygiene:** Branch from `dev` as `<type>/<work-item-id>-<short-description>`. Use Conventional Commits citing the work-item ID. Never push directly to `dev`/`main`, skip hooks (`--no-verify`), or push/install large packages without owner approval. Stop on `dev` (see Release & Promotion Gate below).

## Release & Promotion Gate

- All feature, bugfix, refactor, and docs PRs branch from `dev`, merge into `dev`, and **stop on `dev`**.
- Never open or merge a `dev` → `main` PR, push a `v*` tag, or publish a GitHub Release without explicit owner sign-off after manual UAT on `dev` (especially for UI, audio, hotkey, keyring, or packaging changes).
- To test a cloud-built Windows `.exe` before touching `main`, trigger `.github/workflows/release-windows.yml` via `workflow_dispatch` on `dev` (`gh workflow run release-windows.yml --ref dev`) and download the `ClipboardAIAssistant-windows-x64` Actions artifact.
- Always inspect the full promotion diff (`compare/main...dev` or a **Draft** `dev` → `main` PR) before promoting to `main`.

## Verification Command

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1
```

Runs `ruff check .`, `ruff format --check .`, `pytest -v`, and `python -m clipboard_ai --demo`.
