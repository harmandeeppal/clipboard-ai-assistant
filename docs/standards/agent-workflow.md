# Agent Workflow

How a coding agent or human contributor picks up, executes, verifies, and hands over work in `clipboard_ai_assistant`.

## 1. Module Ownership

| Area | Scope | Path |
|---|---|---|
| Domain & contracts | Errors, frozen models, `Protocol` interfaces | `src/clipboard_ai/domain/` |
| Configuration | Typed config schema, JSON loader, env validation | `src/clipboard_ai/config/`, `config/default_config.json` |
| Providers | URL safety, retry math, Gemini, Google STT, mocks | `src/clipboard_ai/providers/` |
| Platform adapters | Audio capture, clipboard, global hotkeys | `src/clipboard_ai/platform/` |
| Desktop UI | Popup state machine, Tkinter popup, system tray | `src/clipboard_ai/ui/` |
| Application & CLI | Logging/redaction, orchestrator, factory, CLI | `src/clipboard_ai/app/`, `launch.py` |
| QA & tooling | Unit/integration tests, runner, hooks, CI | `tests/`, `tools/dev/`, `.github/` |
| Governance & docs | Agent rules, standards, architecture, ADRs, roadmap | `AGENTS.md`, `docs/` |

## 2. Start of a Task

1. Read `AGENTS.md`, `docs/README.md`, relevant files in `docs/standards/`, `docs/architecture/architecture.md`, and `docs/plan/roadmap.md`.
2. Select one work-item ID from the roadmap (e.g. `P1-01`).
3. Ensure git hooks are installed (`git config --get core.hooksPath` returns `tools/dev/git-hooks`; otherwise run `tools/dev/Install-GitHooks.ps1`).
4. Branch from `dev` as `<type>/<work-item-id>-<short-description>`. Preserve any uncommitted work you did not create.

## 3. During the Task

- Make the smallest clean change that satisfies the work item; ship tests in the same commit.
- Run the self-review in [design-principles.md §6](design-principles.md#6-pre-commit-self-review-checklist).
- Run `Invoke-TestSuite.ps1` before committing.
- Never install large dependencies, record audio, commit secrets, or push to remote without owner approval.

## 4. Finishing a Task

1. Full suite passes; list manual hardware/live-API tests as `NOT RUN:` with reasons.
2. Update `docs/plan/changelog.md` and affected architecture/ADR docs.
3. Commit with Conventional Commit messages citing the work-item ID.
4. Provide the completion report below.

### Completion Report Template

```markdown
# <work-item-id>: <title>
- Branch / base commit / head commit:
- Summary:
- Files changed:
- Commands run and exact results:
- NOT RUN, and why:
- Security & privacy impact:
- Remaining defects or owner actions:
- Next recommended work item:
```

## 5. Agent Tool Setup

| Tool | Reads `AGENTS.md` automatically | Setup needed |
|---|---|---|
| Google Antigravity | Yes | None |
| Claude Code | Yes | None |
| OpenAI Codex / Copilot / Cursor | Yes | None |
| Gemini CLI | Defaults to `GEMINI.md` | Configure `"context": {"fileName": ["AGENTS.md"]}` in user settings |

Do not add duplicate rules files (`GEMINI.md`, `.cursorrules`) in the repository.

## 6. Review Checklist

- Scope matches the work item; Conventional Commits are green.
- `ruff check .` and `ruff format --check .` pass with justified ignores only.
- Protocol boundaries respected; no private cross-module imports.
- Secrets redacted; `x-goog-api-key` header used; untrusted text XML-isolated.
- Clipboard restored in `finally`; audio stream closed in `finally`.
- Offline tests pass; live checks clearly marked `NOT RUN:`.

## 7. Rollback

Revert with a new commit on your branch. Never force-push shared branches or discard another person's uncommitted work.
