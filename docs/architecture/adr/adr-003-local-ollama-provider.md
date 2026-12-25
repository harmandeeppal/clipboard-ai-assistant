# ADR-003: Local Ollama LLM Provider

## Status
Accepted (2026-12-25)

## Context
Users who want private, zero-cost text refinement without sending clipboard text to a cloud API should be able to swap out Google Gemini cleanly. Adding a heavy SDK or local inference runtime directly to core dependencies would bloat installs and hurt low-disk machines.

## Options Considered
1. **Add an Ollama Python SDK dependency:** Extra package overhead with no advantage over a single POST to `/api/chat`.
2. **Add `OllamaLLMProvider` over `requests` reusing `require_safe_base_url` and shared XML prompt framing:** Zero new dependencies, full protocol parity with `GeminiLLMProvider`, loopback-only HTTP safety, and deterministic offline tests.

## Decision
Adopt Option 2. Extract shared XML prompt framing into `src/clipboard_ai/providers/prompting.py`, implement `OllamaLLMProvider` in `src/clipboard_ai/providers/ollama.py`, add `llm_provider` and `ollama` config sections, and expose `--provider {gemini,ollama}` on the CLI.

## Consequences
- Demonstrates the Open/Closed `LLMProvider` protocol across both Cloud (Gemini) and Local (Ollama) backends.
- Zero extra runtime dependencies and zero forced model downloads.
- Remote cleartext `http://` Ollama URLs remain rejected by `require_safe_base_url`.
- `validate_live_credentials` skips the `GEMINI_API_KEY` requirement when `llm_provider == "ollama"`.
