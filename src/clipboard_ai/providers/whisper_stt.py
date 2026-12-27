"""Local speech-to-text adapter backed lazily by ``faster-whisper``."""

from __future__ import annotations

import io
import logging
from typing import TYPE_CHECKING, Any, Protocol, cast

from clipboard_ai.domain.errors import ProviderError
from clipboard_ai.providers.audio_encoding import encode_pcm16_to_wav

if TYPE_CHECKING:
    from collections.abc import Iterable

    from clipboard_ai.domain.models import AudioCapture

logger = logging.getLogger(__name__)


class _WhisperSegment(Protocol):
    text: str


class _WhisperModel(Protocol):
    def transcribe(
        self,
        audio: io.BytesIO,
        *,
        language: str | None = None,
        vad_filter: bool = True,
    ) -> tuple[Iterable[_WhisperSegment], Any]: ...


class FasterWhisperSTTProvider:
    """Offline local speech-to-text adapter using ``faster-whisper``.

    Imports ``faster_whisper`` lazily inside ``_get_model()`` and feeds audio
    via an in-memory ``io.BytesIO`` WAV buffer so no audio touches disk.

    Args:
        model_size: Whisper model size (e.g. ``base.en``, ``small.en``).
        device: Inference device (``cpu`` or ``cuda``).
        compute_type: Quantization type (e.g. ``int8``, ``float16``).
        language: Optional BCP-47/ISO-639 language hint (e.g. ``en``).
        model: Optional pre-initialized model injected for deterministic testing.
    """

    def __init__(
        self,
        *,
        model_size: str = "base.en",
        device: str = "cpu",
        compute_type: str = "int8",
        language: str | None = "en",
        model: _WhisperModel | None = None,
    ) -> None:
        if not model_size.strip():
            raise ValueError("Whisper model_size must be non-empty.")
        self._model_size = model_size.strip()
        self._device = device
        self._compute_type = compute_type
        self._language = language
        self._model = model

    def _get_model(self) -> _WhisperModel:
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ProviderError(
                "Missing optional dependency 'faster-whisper'. Install with: pip install '.[whisper]'"
            ) from exc
        try:
            loaded = WhisperModel(self._model_size, device=self._device, compute_type=self._compute_type)
        except Exception as exc:
            logger.exception("Failed to initialize faster-whisper model '%s'.", self._model_size)
            raise ProviderError(f"Failed to load Whisper model '{self._model_size}': {exc}") from exc
        typed_model = cast("_WhisperModel", loaded)
        self._model = typed_model
        return typed_model

    def transcribe(self, capture: AudioCapture) -> str:
        """Transcribe ``capture`` locally from an in-memory WAV buffer."""
        wav_bytes = encode_pcm16_to_wav(capture)
        model = self._get_model()
        try:
            segments, _info = model.transcribe(io.BytesIO(wav_bytes), language=self._language, vad_filter=True)
            return " ".join(segment.text.strip() for segment in segments if segment.text.strip()).strip()
        except Exception as exc:
            logger.exception("Local Whisper transcription failed.")
            raise ProviderError(f"Local Whisper transcription failed: {exc}") from exc
