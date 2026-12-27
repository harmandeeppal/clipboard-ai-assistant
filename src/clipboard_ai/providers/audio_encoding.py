"""In-memory PCM16 to WAV encoding helpers for multimodal and local STT providers."""

from __future__ import annotations

import io
import wave
from typing import TYPE_CHECKING

from clipboard_ai.domain.errors import ProviderError

if TYPE_CHECKING:
    from clipboard_ai.domain.models import AudioCapture


def encode_pcm16_to_wav(capture: AudioCapture) -> bytes:
    """Encode raw 16-bit signed PCM audio into an in-memory WAV byte buffer.

    Never writes temporary audio files to disk.

    Args:
        capture: Recorded PCM16 audio payload.

    Returns:
        Complete RIFF/WAV bytes suitable for HTTP ``inlineData`` or ``BytesIO``.

    Raises:
        ProviderError: If audio bytes are empty or format metadata is invalid.
    """
    if not capture.pcm_bytes:
        raise ProviderError("Cannot encode empty audio capture to WAV.")
    if capture.sample_rate_hz < 8000:
        raise ProviderError(f"Unsupported sample rate for WAV encoding: {capture.sample_rate_hz} Hz.")
    if capture.channels < 1:
        raise ProviderError(f"Unsupported channel count for WAV encoding: {capture.channels}.")

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(capture.channels)
        wav_file.setsampwidth(2)  # 16-bit signed PCM
        wav_file.setframerate(capture.sample_rate_hz)
        wav_file.writeframes(capture.pcm_bytes)
    return buffer.getvalue()
