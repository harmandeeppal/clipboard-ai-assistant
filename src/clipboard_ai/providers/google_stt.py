"""Google Cloud Speech-to-Text adapter with lazy dependency imports."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Protocol, cast

from clipboard_ai.domain.errors import ProviderError

if TYPE_CHECKING:
    from pathlib import Path

    from clipboard_ai.domain.models import AudioCapture

logger = logging.getLogger(__name__)


class _SpeechClient(Protocol):
    """Minimal subset of ``google.cloud.speech.SpeechClient``."""

    def recognize(self, *, config: object, audio: object, timeout: float) -> object: ...


class _SpeechModule(Protocol):
    """Minimal subset of ``google.cloud.speech`` needed for lazy imports and tests."""

    RecognitionAudio: Any
    RecognitionConfig: Any
    SpeechClient: Any


class GoogleCloudSTTProvider:
    """Speech-to-text adapter backed by Google Cloud Speech API.

    Optional Google Cloud dependencies are imported lazily inside
    ``_get_client()`` so the core package stays importable without them.

    Args:
        credentials_path: Path to the service-account credentials JSON file.
        language_code: BCP-47 language code (e.g. ``en-US``).
        timeout_s: RPC timeout in seconds.
        client: Optional prebuilt Speech client injected for testing.
        speech_module: Optional ``google.cloud.speech`` module replacement for testing.
    """

    def __init__(
        self,
        *,
        credentials_path: Path | None,
        language_code: str = "en-US",
        timeout_s: float = 20.0,
        client: _SpeechClient | None = None,
        speech_module: _SpeechModule | None = None,
    ) -> None:
        self._credentials_path = credentials_path
        self._language_code = language_code
        self._timeout_s = timeout_s
        self._client = client
        self._speech_module = speech_module

    def _load_speech_module(self) -> _SpeechModule:
        if self._speech_module is not None:
            return self._speech_module
        try:
            from google.cloud import speech
        except ImportError as exc:
            raise ProviderError(
                "Missing optional dependency 'google-cloud-speech'. Install with: pip install '.[voice]'"
            ) from exc
        typed_speech = cast("_SpeechModule", speech)
        self._speech_module = typed_speech
        return typed_speech

    def _get_client(self) -> _SpeechClient:
        if self._client is not None:
            return self._client
        if self._credentials_path is None or not self._credentials_path.is_file():
            raise ProviderError("Google Cloud credentials file is missing or not configured.")
        try:
            from google.oauth2 import service_account
        except ImportError as exc:
            raise ProviderError(
                "Missing optional dependency 'google-cloud-speech'. Install with: pip install '.[voice]'"
            ) from exc

        speech = self._load_speech_module()
        try:
            credentials = cast("Any", service_account.Credentials).from_service_account_file(
                str(self._credentials_path),
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
            client = cast("_SpeechClient", speech.SpeechClient(credentials=credentials))
            self._client = client
        except (OSError, ValueError) as exc:
            raise ProviderError(f"Failed to initialize Google Cloud Speech client: {exc}") from exc
        return self._client

    def transcribe(self, capture: AudioCapture) -> str:
        """Transcribe captured LINEAR16 audio using Google Cloud Speech.

        Args:
            capture: Captured PCM audio payload.

        Returns:
            Recognized transcript text (empty string if no speech detected).

        Raises:
            ProviderError: When audio is empty, credentials are missing, or the API fails.
        """
        if not capture.pcm_bytes:
            raise ProviderError("Cannot transcribe empty audio capture.")

        speech = self._load_speech_module()
        client = self._get_client()
        audio = speech.RecognitionAudio(content=capture.pcm_bytes)
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=capture.sample_rate_hz,
            language_code=self._language_code,
        )
        try:
            response = client.recognize(config=config, audio=audio, timeout=self._timeout_s)
        except Exception as exc:
            logger.exception("Google Cloud Speech recognition failed.")
            raise ProviderError(f"Speech recognition failed: {exc}") from exc

        results = getattr(response, "results", None) or []
        if not results:
            return ""
        alternatives = getattr(results[0], "alternatives", None) or []
        if not alternatives:
            return ""
        return str(getattr(alternatives[0], "transcript", "")).strip()
