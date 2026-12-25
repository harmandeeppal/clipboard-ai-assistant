import threading

import pytest

from clipboard_ai.domain.errors import RecordingError
from clipboard_ai.platform.audio import PyAudioRecorder


class _FakeStream:
    def __init__(self, *, chunks: list[bytes], fail_on_read: bool = False):
        self._chunks = list(chunks)
        self._fail_on_read = fail_on_read
        self.stopped = False
        self.closed = False

    def read(self, _size: int, *, exception_on_overflow: bool = False) -> bytes:
        _ = exception_on_overflow
        if self._fail_on_read:
            raise OSError("device disconnected")
        if self._chunks:
            return self._chunks.pop(0)
        return b"\x00\x00"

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


def test_records_audio_and_cleans_up_stream():
    stream = _FakeStream(chunks=[b"aa", b"bb"])
    fake_audio = _FakePyAudio(stream)
    times = iter([0.0, 0.1, 0.2, 2.0])
    recorder = PyAudioRecorder(
        sample_rate_hz=16000,
        chunk_size=1024,
        pyaudio_factory=lambda: fake_audio,
        monotonic=lambda: next(times, 2.0),
    )
    capture = recorder.record(max_duration_s=1.0)
    assert capture.pcm_bytes == b"aabb"
    assert stream.stopped is True
    assert stream.closed is True
    assert fake_audio.terminated is True


def test_respects_stop_event():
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


def test_cleans_up_even_when_read_raises():
    stream = _FakeStream(chunks=[], fail_on_read=True)
    fake_audio = _FakePyAudio(stream)
    recorder = PyAudioRecorder(pyaudio_factory=lambda: fake_audio, monotonic=lambda: 0.0)
    with pytest.raises(RecordingError, match="device disconnected"):
        recorder.record(max_duration_s=1.0)
    assert stream.stopped
    assert stream.closed
    assert fake_audio.terminated
