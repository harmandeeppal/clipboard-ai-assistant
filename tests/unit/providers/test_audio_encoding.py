import io
import wave

import pytest

from clipboard_ai.domain.errors import ProviderError
from clipboard_ai.domain.models import AudioCapture
from clipboard_ai.providers.audio_encoding import encode_pcm16_to_wav


def test_encodes_pcm16_to_valid_wav_in_memory():
    capture = AudioCapture(pcm_bytes=b"\x00\x01" * 160, sample_rate_hz=16000, channels=1, duration_ms=10)
    wav_bytes = encode_pcm16_to_wav(capture)
    assert wav_bytes[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav_bytes), "rb") as reader:
        assert reader.getnchannels() == 1
        assert reader.getsampwidth() == 2
        assert reader.getframerate() == 16000
        assert reader.readframes(160) == capture.pcm_bytes


def test_rejects_empty_or_invalid_audio():
    with pytest.raises(ProviderError, match="empty audio"):
        encode_pcm16_to_wav(AudioCapture(pcm_bytes=b"", sample_rate_hz=16000, channels=1, duration_ms=0))
    with pytest.raises(ProviderError, match="sample rate"):
        encode_pcm16_to_wav(AudioCapture(pcm_bytes=b"\x00\x01", sample_rate_hz=4000, channels=1, duration_ms=1))
    with pytest.raises(ProviderError, match="channel count"):
        encode_pcm16_to_wav(AudioCapture(pcm_bytes=b"\x00\x01", sample_rate_hz=16000, channels=0, duration_ms=1))
