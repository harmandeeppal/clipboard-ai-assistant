# ADR-004: Native Gemini Audio, One-Hop Multimodal Refinement, and Local Whisper STT

## Status
Accepted (2026-12-27)

## Context
Previously, voice input required setting up a separate Google Cloud project, enabling Cloud Speech-to-Text, creating an IAM service account, and downloading a JSON key — in addition to a Gemini API key. Direct voice refinement also performed two sequential network round trips (audio -> Google STT -> text -> Gemini).

## Options Considered
1. **Keep Google Cloud STT as the sole default:** High onboarding friction for public users and unnecessary two-hop latency.
2. **Make Gemini native audio the zero-friction default (1 key, 1-hop multimodal refine), add optional local `faster-whisper` (0 keys, fully offline with Ollama), and retain Google Cloud STT as an opt-in backend:** Eliminates GCP IAM setup for new users while preserving enterprise/existing setups.

## Decision
Adopt Option 2. Encode PCM16 captures to in-memory WAV (`io.BytesIO`, zero temp files), add `GeminiSTTProvider` and `GeminiAudioCommandRefiner` (`AudioCommandRefiner` protocol), add lazy `FasterWhisperSTTProvider`, and route via `stt_provider: "gemini" | "google" | "whisper"`.

## Consequences
- New users need only **1 API key** (`GEMINI_API_KEY`) for both voice and text, or **0 keys** with `whisper` + `ollama`.
- Voice refinement drops from two sequential HTTP/gRPC calls to one multimodal Gemini call when both `llm_provider` and `stt_provider` are `gemini`.
- Existing Google Cloud STT users can opt back in with `CLIPBOARD_AI_STT_PROVIDER=google` or `--stt-provider google`.
