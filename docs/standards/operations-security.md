# Operations, Security, and Privacy

## 1. Local Development and OneDrive

Source code and documentation may live in a synced folder such as OneDrive. Never commit `.venv/`, caches (`__pycache__/`, `.pytest_cache/`, `.ruff_cache/`), `.env`, or `config/credentials/`. Keep real API keys only in the local `.env` file or OS environment variables.

## 2. Threat Model

| Untrusted source | Risk | Control |
|---|---|---|
| Selected clipboard text | Prompt injection overriding instructions; oversized payload | Wrapped in `<selected_text>` with tag escaping and separate `systemInstruction`; capped by `clipboard.max_text_chars` |
| Voice transcript | Prompt injection or accidental speech | Wrapped in `<user_command>` with tag escaping; bounded recording duration (`audio.max_duration_s`) |
| LLM response | Unexpected format, empty output, or error payload | Strict response extraction, non-empty validation, never executed as code or shell command |
| Configured API URL | Cleartext credential leak or embedded userinfo | `require_safe_base_url()` permits `https://` or loopback `http://` only |
| Logs and tracebacks | Secret leakage (`AIza...`, `x-goog-api-key`, `Bearer ...`) | `SecretRedactingFilter` scrubs known secret values and token patterns from message and args |
| Privilege escalation | Unnecessary admin execution | Legacy `launch_admin.bat` removed; run as a normal user (least privilege) |

## 3. Secrets Handling

- `.env` is gitignored and untracked. Only `.env.example` (placeholders) is committed.
- Gemini API keys are transmitted exclusively in the `x-goog-api-key` HTTP header, never in URL query strings (`?key=...`).
- Google Cloud credentials are loaded from the path referenced by `GOOGLE_APPLICATION_CREDENTIALS` and validated before client creation.
- **Incident note:** An earlier commit on `main` tracked `.env`. Before publishing this repository publicly or sharing it widely, rotate the exposed `GEMINI_API_KEY` in Google AI Studio and rewrite remote history only with explicit owner approval.

## 4. Privacy Guarantees

- **Microphone off by default:** Recording starts only when the user explicitly presses a hotkey or clicks the popup Listen button.
- **Visible state:** The popup and system tray show clear listening/processing/paused status.
- **No persistent content storage:** Raw audio bytes, transcripts, and clipboard text are kept in memory only for the active request and are never written to disk or logged verbatim.
- **Clipboard preservation:** Both `capture_selection()` and `replace_selection()`/`insert_text()` save and restore the user's prior clipboard inside `try/finally` blocks.

## 5. Lifecycle and Bounded Resources

- Single active action at a time enforced by a non-blocking `threading.Lock` (overlapping hotkey presses return `ActionStatus.BUSY`).
- Pause/resume toggle available via the system tray menu.
- Bounded audio capture (`audio.max_duration_s`), bounded clipboard length (`clipboard.max_text_chars`), bounded HTTP timeout (`gemini.timeout_s`), and bounded exponential backoff retries with jitter (`gemini.max_retries`) on transient errors (`429`, `5xx`, timeout, connection error) only.
- Clean shutdown on `SIGINT`/`SIGTERM` unregisters hotkeys and stops the tray icon.
