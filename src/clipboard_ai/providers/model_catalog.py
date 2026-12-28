"""Live model catalog lookup and honest voice backend readiness checks."""

from __future__ import annotations

import importlib.util
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

import requests

from clipboard_ai.providers.http_safety import require_safe_base_url

if TYPE_CHECKING:
    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.config.secrets import SecretStore

logger = logging.getLogger(__name__)

_EXCLUDED_MODEL_TOKENS = (
    "embedding",
    "tts",
    "image-generation",
    "-image",
    "robotics",
    "imagen",
    "veo",
    "aqa",
    "omni",
    "nano-banana",
    "transcribe",
    "live",
    "computer-use",
)


@dataclass(frozen=True)
class ModelOption:
    """Selectable LLM model entry shown inside the Settings Studio dropdown."""

    id: str
    label: str


DEFAULT_GEMINI_MODELS: tuple[ModelOption, ...] = (
    ModelOption(id="gemini-3.5-flash-lite", label="Gemini 3.5 Flash-Lite (gemini-3.5-flash-lite)"),
    ModelOption(id="gemini-4-hydrogen", label="Gemini 4 Hydrogen (gemini-4-hydrogen)"),
    ModelOption(id="gemini-4-argon", label="Gemini 4 Argon (gemini-4-argon)"),
    ModelOption(id="gemini-4-neon", label="Gemini 4 Neon (gemini-4-neon)"),
    ModelOption(id="gemini-4-carbon", label="Gemini 4 Carbon (gemini-4-carbon)"),
    ModelOption(id="gemini-3.1-flash-lite", label="Gemini 3.1 Flash-Lite (gemini-3.1-flash-lite)"),
    ModelOption(id="gemini-2.5-flash-lite", label="Gemini 2.5 Flash-Lite (gemini-2.5-flash-lite)"),
)


class _HttpResponse(Protocol):
    status_code: int

    def json(self) -> object: ...


class _HttpSession(Protocol):
    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        timeout: float = ...,
    ) -> _HttpResponse: ...


def _is_text_gemini_model(model_id: str, methods: list[object]) -> bool:
    lower = model_id.lower()
    if not lower.startswith("gemini-"):
        return False
    if "generateContent" not in methods:
        return False
    return not any(token in lower for token in _EXCLUDED_MODEL_TOKENS)


def list_gemini_models(
    *,
    base_url: str,
    api_key: str | None,
    timeout_s: float = 8.0,
    session: _HttpSession | None = None,
) -> tuple[list[ModelOption], str]:
    """Fetch available ``generateContent`` Gemini models using ``x-goog-api-key``.

    Returns ``(models, source)`` where ``source`` is ``"live"`` or ``"fallback"``.
    Never logs API keys and never sends keys in URL query strings.
    """
    safe_base = require_safe_base_url(base_url)
    if not api_key or api_key == "your-gemini-api-key-here":
        return list(DEFAULT_GEMINI_MODELS), "fallback"

    client: _HttpSession = session or requests.Session()
    url = f"{safe_base}/v1beta/models"
    headers = {"x-goog-api-key": api_key}
    seen: dict[str, ModelOption] = {}
    page_token: str | None = None

    try:
        for _ in range(3):
            params: dict[str, str] = {"pageSize": "100"}
            if page_token:
                params["pageToken"] = page_token
            response = client.get(url, headers=headers, params=params, timeout=timeout_s)
            if response.status_code != 200:
                logger.warning(
                    "Gemini model catalog request returned HTTP %s; using fallback list.",
                    response.status_code,
                )
                return list(DEFAULT_GEMINI_MODELS), "fallback"
            data = response.json()
            if not isinstance(data, dict):
                return list(DEFAULT_GEMINI_MODELS), "fallback"
            raw_models = data.get("models", [])
            if isinstance(raw_models, list):
                for entry in raw_models:
                    if not isinstance(entry, dict):
                        continue
                    raw_name = str(entry.get("name", "")).strip()
                    model_id = raw_name.removeprefix("models/")
                    methods = entry.get("supportedGenerationMethods", [])
                    if not isinstance(methods, list) or not _is_text_gemini_model(model_id, methods):
                        continue
                    display = str(entry.get("displayName", "")).strip()
                    label = f"{display} ({model_id})" if display and display.lower() != model_id.lower() else model_id
                    seen[model_id] = ModelOption(id=model_id, label=label)
            next_token = data.get("nextPageToken")
            if isinstance(next_token, str) and next_token.strip():
                page_token = next_token.strip()
            else:
                break
    except (requests.RequestException, ValueError, OSError) as exc:
        logger.warning("Unable to fetch live Gemini model list (%s); using fallback list.", type(exc).__name__)
        return list(DEFAULT_GEMINI_MODELS), "fallback"

    if not seen:
        return list(DEFAULT_GEMINI_MODELS), "fallback"

    ordered = sorted(seen.values(), key=lambda opt: opt.id, reverse=True)
    return ordered, "live"


def list_ollama_models(
    *,
    base_url: str,
    timeout_s: float = 4.0,
    session: _HttpSession | None = None,
) -> tuple[list[ModelOption], str]:
    """Fetch locally installed Ollama models from ``GET /api/tags``."""
    safe_base = require_safe_base_url(base_url)
    client: _HttpSession = session or requests.Session()
    try:
        response = client.get(f"{safe_base}/api/tags", timeout=timeout_s)
        if response.status_code != 200:
            return [], "fallback"
        data = response.json()
    except (requests.RequestException, ValueError, OSError):
        return [], "fallback"

    raw_models = data.get("models", []) if isinstance(data, dict) else []
    seen: dict[str, ModelOption] = {}
    if isinstance(raw_models, list):
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name", "")).strip()
            if name:
                seen[name] = ModelOption(id=name, label=name)
    return sorted(seen.values(), key=lambda opt: opt.id), "live"


def probe_voice_backend_status(config: AppConfig, secret_store: SecretStore) -> dict[str, dict[str, Any]]:
    """Return honest local readiness status for each supported speech-to-text backend."""
    keyring_key = secret_store.get_secret(config.gemini.api_key_env)
    gemini_ready = bool(keyring_key or (config.gemini.api_key and config.gemini.api_key != "your-gemini-api-key-here"))
    google_ready = bool(config.speech.credentials_path is not None and config.speech.credentials_path.is_file())
    whisper_ready = importlib.util.find_spec("faster_whisper") is not None

    return {
        "gemini": {
            "ready": gemini_ready,
            "message": (
                "Ready — uses your Gemini API key directly (1-step setup)."
                if gemini_ready
                else "Needs a Gemini API key above or in Windows Credential Manager."
            ),
        },
        "google": {
            "ready": google_ready,
            "message": (
                "Ready — Google Cloud credentials JSON file found locally."
                if google_ready
                else "Not configured — requires GOOGLE_APPLICATION_CREDENTIALS JSON file."
            ),
        },
        "whisper": {
            "ready": whisper_ready,
            "message": (
                "Ready — faster-whisper is installed for 100% offline transcription."
                if whisper_ready
                else 'Optional extra not installed. Run: pip install -e ".[whisper]"'
            ),
        },
    }
