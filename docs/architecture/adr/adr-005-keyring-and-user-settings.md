# ADR-005: OS Keyring Secret Storage and Per-User Settings

## Status
Accepted (2026-12-27)

## Context
End users downloading a packaged desktop app should not have to edit `.env` files or repository-tracked `config/default_config.json`. At the same time, API keys must never be persisted as plaintext inside JSON settings files.

## Options Considered
1. **Store API keys inside `%APPDATA%\settings.json`:** Simple, but leaves plaintext secrets on disk.
2. **Split non-secret preferences (`%APPDATA%\ClipboardAIAssistant\settings.json`) from secrets (`SecretStore` backed by OS `keyring`, with env override):** Keeps user state cleanly separated from static defaults and encrypts secrets via Windows Credential Manager / macOS Keychain / Linux Secret Service.

## Decision
Adopt Option 2. Reject forbidden secret keys (`api_key`, `password`, `secret`, `token`, etc.) in `save_user_overrides()` and `load_user_overrides()`. Perform atomic writes via temp file + `replace`. Keep unit tests deterministic by skipping host keyring and `%APPDATA%` lookups when `environ` is explicitly supplied.

## Consequences
- Users can configure providers, hotkeys, silence timeout, and API keys via the in-app **Settings...** dialog or `--settings`.
- Static defaults in `config/default_config.json` are never mutated at runtime.
- Existing `.env` workflows continue to work as the highest-priority override.
