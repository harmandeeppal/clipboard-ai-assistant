# Engineering Standards

Binding standards for all code, configuration, scripts, tests, and documentation in `clipboard_ai_assistant`. Where a rule is machine-checkable, `ruff`, `pytest`, and CI enforce it.

## 1. Design Principles

Follow [design-principles.md](design-principles.md): SOLID with small `Protocol` boundaries, KISS/YAGNI, encapsulation, separation of workflow logic from OS/GUI/network adapters, deterministic offline tests, and security in depth.

## 2. Correctness and Safety

- **Fail fast at boundaries:** Validate config schemas, URLs, timeouts, limits, and public arguments immediately. Raise specific subclasses of `ClipboardAIError`.
- **Never swallow errors:** Handle expected errors explicitly and log them with context. Bare `except:` is forbidden. Broad `except Exception` is allowed only at top-level runtime boundaries (hotkey handler, launcher, UI callback) with `# noqa: BLE001 - <reason>`.
- **No `assert` for runtime validation:** Use `if ...: raise <SpecificError>(...)`. Reserve `assert` for `tests/`.
- **Outbound HTTP safety:** Validate base URLs through `clipboard_ai.providers.http_safety.require_safe_base_url` (`https://`, or `http://` to loopback hosts only).
- **Secrets in headers and env only:** Read API keys from environment variables named in config (`api_key_env`). Pass Gemini keys via `x-goog-api-key`, never in `?key=` query strings. Never commit `.env` or credential JSON files.
- **Immutability by default:** Prefer frozen `@dataclass(frozen=True)` and `StrEnum` for models, configs, and results. Do not mutate caller arguments.
- **No fake success:** Report `ActionStatus.SUCCEEDED` only after every required step succeeds.

## 3. Language Conventions

### Python (3.12+)

- `from __future__ import annotations` at the top of every module under `src/` and `tools/`.
- Type annotations on every function/method parameter and return value outside `tests/` (`ANN`).
- Google-style docstrings (`D100`-`D105`, `convention = "google"`, `D107` off) on every public module, class, function, and method outside `tests/`.
- Naming: `snake_case` modules/functions/variables, `PascalCase` classes, `UPPER_SNAKE` constants, leading `_` for module/class internals.
- Imports sorted in three groups (stdlib, third-party, local) using absolute imports (`from clipboard_ai.domain.models import ActionResult`).
- Lazy imports for optional/platform dependencies (`pyaudio`, `keyboard`, `pyperclip`, `pystray`, `PIL`, `tkinter`, `google.cloud.speech`).
- Logging via `logging.getLogger(__name__)`; `print` is restricted to CLI entry points (`cli.py`, `launch.py`, and manual smoke scripts).
- Formatting and linting via `ruff format` (line length 120) and `ruff check` using the rules in `pyproject.toml`. Any `noqa` or per-file ignore requires a written reason.
- Target <= 450 lines per module.

### PowerShell

- Approved `Verb-Noun` file names (`Invoke-TestSuite.ps1`, `Install-GitHooks.ps1`) with `.SYNOPSIS` and `.EXAMPLE` comment-based help.
- `$ErrorActionPreference = 'Stop'`. Resolve paths from `$PSScriptRoot`, never the caller's working directory.

### JSON Configuration

- `snake_case` keys and a required integer `schema_version` field.
- Validate schema version, types, and numeric bounds on load.
- Never store secrets — store environment variable names (`api_key_env`, `credentials_env`).

## 4. Repository Layout

```text
clipboard_ai_assistant/
├── AGENTS.md, README.md            Agent rules; portfolio overview
├── pyproject.toml                  Package metadata, optional extras, ruff & pytest config
├── .env.example                    Placeholder environment template (never real secrets)
├── .gitignore, .gitattributes      Ignore rules and line-ending policy
├── launch.py, launch.bat           User launchers delegating to clipboard_ai.app.cli
├── .github/                        CI workflow and PR template
├── config/
│   └── default_config.json         Validated static runtime defaults (schema_version: 1)
├── src/clipboard_ai/
│   ├── domain/                     Errors, frozen models, Protocol interfaces
│   ├── config/                     Typed config dataclasses and JSON/env loader
│   ├── providers/                  URL safety, retry backoff, Gemini, Google STT, offline mocks
│   ├── platform/                   Lazy OS adapters: audio, clipboard, global hotkeys
│   ├── ui/                         PopupSessionState, TkinterCommandPopup, tray controllers
│   └── app/                        Logging/redaction, ClipboardAssistant, factory, CLI
├── tests/
│   ├── unit/<package>/             Mirrored unit tests
│   └── integration/                End-to-end offline workflow and CLI tests
├── tools/dev/                      Test runner, git hooks installer, live audio smoke script
└── docs/                           All documentation (standards, architecture, ADRs, plan)
```

**Root lockdown:** Keep scripts, notes, and scratch files out of the repository root. Names describe purpose, never history (`v2`, `final`, dates).

## 5. Git Workflow

- **Branches:** Never commit directly to `main` or `dev`. Branch from `dev` as `<type>/<work-item-id>-<short-description>`.
- **Commits:** Conventional Commits (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `build`), summary <= 72 characters, citing the work-item ID in the body.
- **One logical change per commit:** Keep formatting/mechanical commits separate when they touch unrelated files.
- **Pull requests:** Open PRs into `dev` using `.github/pull_request_template.md`; merge only after CI passes and the owner approves.
- **Pre-push hook:** Install with `tools/dev/Install-GitHooks.ps1`. It blocks direct pushes to `dev`/`main`, blocks dirty working trees, and runs `Invoke-TestSuite.ps1`.

## 6. Dependencies and CI

- Define core dependencies (`requests`, `python-dotenv`) and optional extras (`voice`, `desktop`, `all`, `dev`) in `pyproject.toml`.
- Install into a project-local `.venv` (never global `pip install`).
- Ask the owner before installing heavy packages, adding paid services, or pushing to remote.
- GitHub Actions (`.github/workflows/test-suite.yml`) runs `ruff check .`, `ruff format --check .`, `pytest -v`, and `python -m clipboard_ai --demo` on `ubuntu-latest` and `windows-latest` for Python 3.12 and 3.13.

## 7. Definition of Done

1. Change placed in the proper bounded context and compliant with this document.
2. Offline deterministic tests cover success, failure, and boundary cases.
3. `Invoke-TestSuite.ps1` passes completely; hardware/live checks listed as `NOT RUN:` with reasons.
4. Docs (`README.md`, architecture/ADRs if design changed, `docs/plan/changelog.md`) updated.
5. Committed cleanly on a feature branch with Conventional Commit messages.
