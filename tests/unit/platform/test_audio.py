import struct
import threading

import pytest

from clipboard_ai.domain.errors import RecordingError
from clipboard_ai.platform.audio import PyAudioRecorder, compute_pcm16_rms


def _pcm_chunk(amplitude: int, samples: int = 1024) -> bytes:
    return struct.pack(f"<{samples}h", *([amplitude] * samples))


class _FakeStream:
    def __init__(self, *, chunks: list[bytes], fail_on_read: bool = False):
        self._chunks = list(chunks)
        self._fail_on_read = fail_on_read
        self.reads = 0
        self.stopped = False
        self.closed = False

    def read(self, _size: int, *, exception_on_overflow: bool = False) -> bytes:
        _ = exception_on_overflow
        self.reads += 1
        if self._fail_on_read:
            raise OSError("device disconnected")
        if self._chunks:
            return self._chunks.pop(0)
        return b"\x00\x00" * 1024

    def stop_stream(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


class _FakePyAudio:
    def __init__(self, stream: _FakeStream):
        self._stream = stream
        self.terminated = False

    def open(self, **_kwargs):
        return self._stream

    def terminate(self) -> None:
        self.terminated = True


def test_compute_pcm16_rms():
    assert compute_pcm16_rms(b"") == 0.0
    assert compute_pcm16_rms(b"\x01") == 0.0
    assert compute_pcm16_rms(_pcm_chunk(0, samples=16)) == 0.0
    assert compute_pcm16_rms(_pcm_chunk(1000, samples=16)) == pytest.approx(1000.0)


def test_recorder_passes_configured_input_device_index():
    captured_kwargs: dict[str, object] = {}
    stream = _FakeStream(chunks=[b"\x00\x00" * 64])

    class _CapturingAudio:
        def open(self, **kwargs):
            captured_kwargs.update(kwargs)
            return stream

        def terminate(self) -> None:
            pass

    ticks = [0.0, 0.1, 2.0, 2.1]
    rec = PyAudioRecorder(
        input_device_index=7,
        silence_timeout_s=0.0,
        pyaudio_factory=_CapturingAudio,
        monotonic=lambda: ticks.pop(0) if ticks else 2.1,
    )
    rec.record(max_duration_s=1.0)
    assert captured_kwargs["input_device_index"] == 7


def test_records_audio_and_cleans_up_stream():
    stream = _FakeStream(chunks=[b"aa", b"bb"])
    fake_audio = _FakePyAudio(stream)
    times = iter([0.0, 0.1, 0.2, 2.0])
    recorder = PyAudioRecorder(
        sample_rate_hz=16000,
        chunk_size=1024,
        silence_timeout_s=0.0,
        pyaudio_factory=lambda: fake_audio,
        monotonic=lambda: next(times, 2.0),
    )
    capture = recorder.record(max_duration_s=1.0)
    assert capture.pcm_bytes == b"aabb"
    assert stream.stopped is True
    assert stream.closed is True
    assert fake_audio.terminated is True


def test_auto_stops_after_speech_and_trailing_silence():
    # 1024 / 16000 = 0.064s per chunk. 6 loud chunks (~0.38s speech) + 40 silent chunks.
    speech = [_pcm_chunk(2000)] * 6
    silence = [_pcm_chunk(50)] * 40
    stream = _FakeStream(chunks=speech + silence)
    fake_audio = _FakePyAudio(stream)
    recorder = PyAudioRecorder(
        sample_rate_hz=16000,
        chunk_size=1024,
        silence_timeout_s=0.3,
        no_speech_timeout_s=4.0,
        silence_threshold_rms=300.0,
        min_speech_ms=200,
        pyaudio_factory=lambda: fake_audio,
        monotonic=lambda: 0.0,
    )
    recorder.record(max_duration_s=15.0)
    # Must stop right after speech (6) + ~5 silent chunks (~0.32s), far below max_duration_s (234 chunks).
    assert 9 <= stream.reads <= 15
    assert stream.stopped
    assert stream.closed
    assert fake_audio.terminated


def test_auto_stops_on_no_speech_timeout():
    stream = _FakeStream(chunks=[_pcm_chunk(40)] * 200)
    fake_audio = _FakePyAudio(stream)
    recorder = PyAudioRecorder(
        sample_rate_hz=16000,
        chunk_size=1024,
        silence_timeout_s=0.8,
        no_speech_timeout_s=0.5,
        silence_threshold_rms=300.0,
        pyaudio_factory=lambda: fake_audio,
        monotonic=lambda: 0.0,
    )
    recorder.record(max_duration_s=15.0)
    # 0.5 / 0.064 = ~8 chunks.
    assert 7 <= stream.reads <= 10


def test_respects_stop_event_and_should_stop():
    stop_event = threading.Event()
    stop_event.set()
    stream = _FakeStream(chunks=[b"aa"])
    fake_audio = _FakePyAudio(stream)
    recorder = PyAudioRecorder(pyaudio_factory=lambda: fake_audio, monotonic=lambda: 0.0)
    capture = recorder.record(max_duration_s=1.0, stop_event=stop_event)
    assert capture.pcm_bytes == b""
    assert stream.stopped
    assert stream.closed
    assert fake_audio.terminated

    checks = iter([False, True])
    stream2 = _FakeStream(chunks=[_pcm_chunk(1000)] * 10)
    fake_audio2 = _FakePyAudio(stream2)
    recorder2 = PyAudioRecorder(
        silence_timeout_s=0.0,
        should_stop=lambda: next(checks, True),
        pyaudio_factory=lambda: fake_audio2,
        monotonic=lambda: 0.0,
    )
    recorder2.record(max_duration_s=5.0)
    assert stream2.reads == 1


def test_cleans_up_even_when_read_raises():
    stream = _FakeStream(chunks=[], fail_on_read=True)
    fake_audio = _FakePyAudio(stream)
    recorder = PyAudioRecorder(pyaudio_factory=lambda: fake_audio, monotonic=lambda: 0.0)
    with pytest.raises(RecordingError, match="device disconnected"):
        recorder.record(max_duration_s=1.0)
    assert stream.stopped
    assert stream.closed
    assert fake_audio.terminated
