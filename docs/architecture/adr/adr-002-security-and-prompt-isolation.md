# ADR-002: Security Hardening and Prompt-Injection Isolation

## Status
Accepted (2026-12-25)

## Context
The initial repository had several security issues:
- `.env` (containing a live `GEMINI_API_KEY`) was committed to Git.
- `GEMINI_API_KEY` was appended to URL query strings (`?key=...`), risking leaks in logs, proxies, and tracebacks.
- Untrusted clipboard text and voice transcripts were interpolated directly into a flat prompt string with no instruction/data separation.
- `launch_admin.bat` encouraged blind Administrator elevation.
- No URL scheme validation or log secret redaction existed.

## Options Considered
1. **Only remove `.env` and leave HTTP/prompt code unchanged:** Leaves injection and credential-leak vectors open.
2. **Defense-in-depth hardening across Git, transport, prompt framing, logging, and privilege:** Untrack `.env`, transmit key via `x-goog-api-key` header, validate base URLs (`https://` or loopback `http://`), separate `systemInstruction` from XML-delimited user input with closing-tag escaping, scrub secrets in logs, and remove `launch_admin.bat`.

## Decision
Adopt Option 2. Implement `require_safe_base_url()`, `SecretRedactingFilter`, `x-goog-api-key` headers, XML-delimited prompt framing with tag escaping, and least-privilege launching (`launch.py` / `launch.bat`).

## Consequences
- Eliminates URL-based key leakage and reduces prompt-injection risk from selected text/transcripts.
- Structured logs remain safe to inspect and attach to bug reports.
- The owner must still rotate the previously committed `GEMINI_API_KEY` in Google AI Studio.
- On Windows configurations where global hooks require elevation, the user can explicitly choose to elevate a terminal rather than running a blind wrapper script.
