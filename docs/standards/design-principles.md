# Design Principles

Mandatory for every contributor, human or agent, in every session. [engineering-standards.md](engineering-standards.md) turns these principles into concrete rules for code, Git, CI, and documentation; this document defines **which principles apply to `clipboard_ai_assistant`, how to check them, and which principles deliberately do not apply**.

This project is a single-user Python 3.12+ desktop assistant: global hotkeys trigger clipboard capture, voice or typed command input, and text refinement via an LLM provider (or deterministic offline mocks).

## How to Use This Document

1. Before designing a change, read sections 1 to 4 for the area you are touching.
2. When two principles conflict, resolve them using section 5.
3. Before every commit, run the self-review in section 6.
4. Do not apply items listed in section 4 ("Not applicable").
5. Record out-of-scope defects in [roadmap.md](../plan/roadmap.md#engineering-debt-register) rather than fixing them in passing.

## 1. Structure: SOLID and Modularity

| Principle | Rule here | How to check | Repository example |
|---|---|---|---|
| **Single responsibility** | Each module, class, and function has one purpose and one reason to change. Files stay under 450 lines. | Can you describe it without "and"? | `providers/gemini.py` separated from `providers/http_safety.py` and `platform/clipboard.py` |
| **Open/closed** | Add a new LLM, STT, audio, or UI backend by implementing its `Protocol` and wiring it in `app/factory.py`, not by editing core workflows. | Did the change edit core branching inside `ClipboardAssistant`? | `LLMProvider`, `SpeechToTextProvider`, `CommandPopup` |
| **Liskov substitution** | Every implementation of a protocol (including mocks) honours the same return types, errors, and state semantics. | Do unit and integration tests pass identically with mock adapters? | `MockLLMProvider` and `GeminiLLMProvider` |
| **Interface segregation** | Small protocols exposing only the methods callers use. | Does a caller depend on unused methods? | Separate `AudioRecorder`, `SpeechToTextProvider`, and `ClipboardBackend` |
| **Dependency inversion** | Workflows depend on protocols and frozen models, never on concrete HTTP, OS, or GUI libraries. Inject clocks, sleeps, and fakes. | Can `ClipboardAssistant` run in pytest with zero network, mic, or display? | `ClipboardAssistant` in `app/assistant.py` |
| **High cohesion, low coupling** | One subpackage per bounded context under `src/clipboard_ai/`. Contexts communicate via public APIs only. | Does code import another module's `_private` attribute? | `SLF001` enforced by `ruff` |
| **Encapsulation** | Keep internal state private (`_lock`, `_paused`, `_client`); expose narrow public methods. | Are callers touching private attributes across modules? | `ClipboardAssistant.set_paused()` |
| **Law of Demeter** | Talk to direct collaborators; avoid `a.b.c.method()` chains through our own objects. | Any 3+ hop chain on internal objects? | `factory.py` passes collaborators directly |
| **Composition over inheritance** | Build behaviour from injected collaborators and small state objects rather than deep class hierarchies. | Is inheritance deeper than one level below a standard/framework base? | `PopupSessionState` composed inside `TkinterCommandPopup` |

## 2. Simplicity and Correctness

| Principle | Rule here | How to check |
|---|---|---|
| **KISS** | Simplest design that satisfies the requirement. No plugin registries, reflection, or speculative frameworks. | Can a new reader understand the flow in one pass? |
| **YAGNI** | Build only what the current work item needs. | Is every config key and method used today? |
| **DRY (rule of three)** | One source of truth for config, errors, and shared logic. Extract a helper at the third copy. | Is recording or clipboard logic duplicated across handlers? |
| **Separation of concerns** | Pure workflow/state logic (`domain/`, `app/assistant.py`, `PopupSessionState`) kept separate from OS/GUI/network I/O (`providers/`, `platform/`, `ui/`). | Does domain logic import `requests`, `tkinter`, or `pyaudio`? |
| **Fail fast at boundaries, degrade gracefully at runtime** | Config loaders, URL guards, and public methods reject invalid input immediately with specific exceptions. Runtime hotkey handlers catch expected `ClipboardAIError` failures, log them, restore clipboard state, and never crash the background listener. | Does bad config raise `ConfigError`? Does a network timeout leave the app responsive? |
| **Least astonishment** | Clear names with explicit units (`_s`, `_ms`, `_hz`, `_px`, `_chars`). No hidden side effects. | Can you predict behaviour and units from the signature alone? |
| **No fake success** | Only report `ActionStatus.SUCCEEDED` when transcription, LLM refinement, and clipboard replacement actually completed. | Does any success status ignore an empty or failed step? |

## 3. Desktop Application and Operations

| Principle | Rule here | How to check |
|---|---|---|
| **Separate logic from presentation** | Popup interaction rules live in pure Python (`PopupSessionState`); `TkinterCommandPopup` handles widgets only. | Is popup state transition logic unit-tested without Tkinter? |
| **Separate static config from runtime state** | Static defaults live in `config/default_config.json` (`schema_version: 1`); secrets live in `.env`/environment; runtime state stays in memory only. | Does code write to `config/` or hard-code tunable limits? |
| **Deterministic offline tests** | Tests inject mocks, clocks, and sleeps with zero hardware, GUI, or network dependencies. | Does `pytest` pass in headless CI without secrets? |
| **Call down, signal up** | UI callbacks invoke assistant commands; assistant emits status updates upward via `StatusSink`. | Does a UI widget mutate assistant internals directly? |
| **Security in depth** | Treat clipboard text, transcripts, and LLM responses as untrusted data. Enforce HTTPS/loopback URLs, `x-goog-api-key` headers, prompt delimiter isolation, and secret log redaction. | Does any secret enter a URL or log line? |
| **Observability** | Structured logs carry `session_id` and `action_id` via `contextvars` with automatic secret scrubbing. | Can a failed action be traced from logs without leaking user text or keys? |
| **Continuous debt repayment** | Track known debt in [roadmap.md](../plan/roadmap.md#engineering-debt-register) and pay it down in focused commits. | Are deferred items recorded with IDs and rationale? |

## 4. Not Applicable: Do Not Apply Here

| Principle from larger systems | Why it does not apply here |
|---|---|
| **Unreal Engine / MetaHuman / C++ rules** (`clang-format`, `clang-tidy`, `UCLASS` redirects) | Pure Python desktop utility with no C++ or game-engine components. |
| **ECS / data-oriented design / object pooling** | Single-user event-driven text workflow, not a multi-entity simulation. |
| **60 FPS render budgets / frame-rate independence / GPU VRAM playbooks** | Short, user-triggered HTTP and audio operations; no continuous render loop or local GPU inference. |
| **Frozen binary wire codecs & cross-language parity harnesses** | Uses standard HTTPS JSON APIs and Python dataclasses, not custom binary protocols. |
| **Distributed tracing / microservice meshes / lockstep determinism** | Single local desktop process; structured `session_id`/`action_id` logs are sufficient. |

## 5. When Principles Conflict

Apply the highest-priority principle that settles the question:

1. **Safety, privacy, and secret hygiene** (no leaked keys, consent for mic, untrusted input isolation)
2. **Correctness and clipboard preservation** (always restore user clipboard, no fake success)
3. **Boundary separation** (protocols isolate OS/GUI/network adapters from workflows)
4. **Simplicity** (KISS, YAGNI) over flexibility
5. **Clarity** over DRY (prefer readable duplication over an obscure abstraction)
6. **Performance** only when measured

## 6. Pre-Commit Self-Review Checklist

- [ ] One responsibility per module, class, and function; files under 450 lines.
- [ ] New integrations implement a `Protocol` instead of modifying core workflows.
- [ ] Business logic is unit-tested offline with fakes and zero hardware/network calls.
- [ ] No private member access across modules; no `a.b.c()` chains on internal objects.
- [ ] Boundaries validate inputs and raise specific errors; runtime failures degrade safely and restore clipboard state.
- [ ] No secrets in code, config, URLs, logs, or tests.
- [ ] Untrusted clipboard/transcript text is isolated inside XML delimiters with `systemInstruction`.
- [ ] Optional heavy/OS imports are lazy.
- [ ] `Invoke-TestSuite.ps1` passes cleanly and changelog/docs match behaviour.
