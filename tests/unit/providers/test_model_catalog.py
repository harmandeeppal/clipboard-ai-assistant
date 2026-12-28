from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from clipboard_ai.config.loader import load_config
from clipboard_ai.config.secrets import InMemorySecretStore
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.providers.model_catalog import (
    DEFAULT_GEMINI_MODELS,
    list_gemini_models,
    list_ollama_models,
    probe_voice_backend_status,
)

if TYPE_CHECKING:
    from pathlib import Path


class _FakeResponse:
    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> Any:
        return self._payload


class _FakeSession:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, dict[str, str] | None, dict[str, str] | None]] = []

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        timeout: float = 8.0,
    ) -> _FakeResponse:
        del timeout
        self.calls.append((url, headers, params))
        return self._responses.pop(0)


def test_list_gemini_models_uses_header_paginates_and_filters() -> None:
    session = _FakeSession(
        [
            _FakeResponse(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-3.5-flash-lite",
                            "displayName": "Gemini 3.5 Flash-Lite",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/text-embedding-004",
                            "supportedGenerationMethods": ["embedContent"],
                        },
                        {
                            "name": "models/gemini-2.5-flash-tts",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                    ],
                    "nextPageToken": "page-2",
                },
            ),
            _FakeResponse(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-4-hydrogen",
                            "displayName": "Gemini 4 Hydrogen",
                            "supportedGenerationMethods": ["generateContent", "countTokens"],
                        }
                    ]
                },
            ),
        ]
    )

    models, source = list_gemini_models(
        base_url="https://generativelanguage.googleapis.com",
        api_key="test-key-secret",
        session=session,
    )

    assert source == "live"
    assert [m.id for m in models] == ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]
    assert session.calls[0][1] == {"x-goog-api-key": "test-key-secret"}
    assert "key=" not in session.calls[0][0]
    assert session.calls[1][2] == {"pageSize": "100", "pageToken": "page-2"}


def test_list_gemini_models_falls_back_when_missing_key_or_http_error() -> None:
    models, source = list_gemini_models(
        base_url="https://generativelanguage.googleapis.com",
        api_key=None,
    )
    assert source == "fallback"
    assert models == list(DEFAULT_GEMINI_MODELS)

    err_session = _FakeSession([_FakeResponse(503, {"error": "down"})])
    models2, source2 = list_gemini_models(
        base_url="https://generativelanguage.googleapis.com",
        api_key="abc",
        session=err_session,
    )
    assert source2 == "fallback"
    assert models2 == list(DEFAULT_GEMINI_MODELS)


def test_list_ollama_models_parses_tags_and_rejects_remote_http() -> None:
    session = _FakeSession([_FakeResponse(200, {"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.2"}]})])
    models, source = list_ollama_models(base_url="http://127.0.0.1:11434", session=session)
    assert source == "live"
    assert [m.id for m in models] == ["llama3.2", "qwen2.5:7b"]

    with pytest.raises(ConfigError):
        list_ollama_models(base_url="http://example.com:11434", session=session)


def test_probe_voice_backend_status_reports_honest_readiness(tmp_path: Path) -> None:
    cred_file = tmp_path / "creds.json"
    cred_file.write_text("{}", encoding="utf-8")
    cfg = load_config(environ={"GOOGLE_APPLICATION_CREDENTIALS": str(cred_file)})
    store = InMemorySecretStore({"GEMINI_API_KEY": "present"})

    status = probe_voice_backend_status(cfg, store)
    assert status["gemini"]["ready"] is True
    assert status["google"]["ready"] is True
    assert isinstance(status["whisper"]["ready"], bool)
