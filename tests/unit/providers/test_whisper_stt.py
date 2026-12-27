import io
from types import SimpleNamespace

import pytest

from clipboard_ai.domain.errors import ProviderError
from clipboard_ai.domain.models import AudioCapture
from clipboard_ai.providers.whisper_stt import FasterWhisperSTTProvider


class _FakeWhisperModel:
    def __init__(self, texts: list[str], *, fail: bool = False):
        self._texts = texts
        self._fail = fail
        self.received_streams: list[io.BytesIO] = []

    def transcribe(self, audio: io.BytesIO, *, language: str | None = None, vad_filter: bool = True):
        _ = (language, vad_filter)
        self.received_streams.append(audio)
        if self._fail:
            raise RuntimeError("whisper boom")
        return [SimpleNamespace(text=t) for t in self._texts], SimpleNamespace(language="en")


def test_whisper_transcribes_from_in_memory_wav_stream():
    fake = _FakeWhisperModel(["  Hello", "world.  "])
    provider = FasterWhisperSTTProvider(model=fake)
    capture = AudioCapture(pcm_bytes=b"\x00\x01" * 160, sample_rate_hz=16000, channels=1, duration_ms=10)
    assert provider.transcribe(capture) == "Hello world."
    assert len(fake.received_streams) == 1
    assert isinstance(fake.received_streams[0], io.BytesIO)
    assert fake.received_streams[0].getvalue()[:4] == b"RIFF"


def test_whisper_rejects_empty_audio_and_wraps_errors():
    provider = FasterWhisperSTTProvider(model=_FakeWhisperModel([]))
    empty = AudioCapture(pcm_bytes=b"", sample_rate_hz=16000, channels=1, duration_ms=0)
    with pytest.raises(ProviderError, match="empty audio"):
        provider.transcribe(empty)

    failing = FasterWhisperSTTProvider(model=_FakeWhisperModel([], fail=True))
    capture = AudioCapture(pcm_bytes=b"\x00\x01" * 80, sample_rate_hz=16000, channels=1, duration_ms=5)
    with pytest.raises(ProviderError, match="whisper boom"):
        failing.transcribe(capture)
