# Testing Strategy

All automated tests are deterministic, fast, and offline. No test may require a microphone, display server, global keyboard hook, API key, or internet access.

## 1. Commands

```powershell
# Full verification suite (lint, format check, pytest, offline demo)
powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1

# Run pytest directly
.venv\Scripts\python.exe -m pytest -v

# Run a single module
.venv\Scripts\python.exe -m pytest tests/unit/providers/test_gemini.py -v

# Run the offline end-to-end demo
.venv\Scripts\python.exe -m clipboard_ai --demo
```

## 2. Test Layout

| Folder | Scope |
|---|---|
| `tests/unit/domain/` | Frozen models and enum contracts |
| `tests/unit/config/` | Schema validation, range checks, URL safety, env overrides |
| `tests/unit/providers/` | URL guard, backoff math, Gemini headers/framing/retries/errors, Google STT wrapper |
| `tests/unit/platform/` | Audio recorder resource cleanup, clipboard preservation/bounds, hotkey wrapper |
| `tests/unit/ui/` | `PopupSessionState` transitions, Tkinter graceful fallback, tray controllers |
| `tests/unit/app/` | Log redaction, context binding, `ClipboardAssistant` workflows and concurrency lock |
| `tests/integration/` | Full mock-wired workflows and CLI modes (`--demo`, `--check-config`, `--refine-text`) |

## 3. Rules

- Inject fakes, `sleep`, `monotonic`, and `uniform_fn` — never call `time.sleep` or depend on wall-clock timing.
- Never weaken, delete, or skip a failing test to get green.
- Hardware and live-cloud checks live exclusively in `tools/dev/smoke_live_audio.py` (never collected by `pytest`) and must be reported as `NOT RUN:` with the reason when hardware or credentials are absent.

## 4. Failure and Security Scenarios Covered

- Bad `schema_version`, invalid temperature/tokens/timeout, duplicate hotkeys, missing credentials.
- Remote `http://` URLs and embedded URL credentials rejected.
- API key placed in `x-goog-api-key` header and absent from URL and raised exceptions.
- Prompt-injection closing-tag breakout escaped inside `<user_command>` and `<selected_text>`.
- Retries occur on `429`, `5xx`, and timeouts; never on `400`/`401`/`403`/`404`.
- Audio streams always stop, close, and terminate even when reading raises.
- Original clipboard is always restored even when copying/pasting raises.
- Overlapping hotkey invocations return `ActionStatus.BUSY` instead of racing.
- Pause toggle prevents accidental processing (`ActionStatus.PAUSED`).
- Log filter scrubs `AIza...`, `?key=`, `x-goog-api-key`, and `Bearer` tokens across message and format args.

## 5. Release Checklist

- `Invoke-TestSuite.ps1` exits 0 with zero ruff warnings/format diffs.
- `README.md` matches actual CLI flags, hotkeys, and config schema.
- `.env` is untracked; `.env.example` contains placeholders only.
- Previously exposed API key rotated by the owner before pushing publicly.
- Manual live smoke test (`tools/dev/smoke_live_audio.py`) run by the owner or reported `NOT RUN:`.
