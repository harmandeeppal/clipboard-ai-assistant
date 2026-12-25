"""Microphone audio recorder adapter with deterministic cleanup."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

from clipboard_ai.domain.errors import RecordingError
from clipboard_ai.domain.models import AudioCapture

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

logger = logging.getLogger(__name__)


class PyAudioRecorder:
    """Linear PCM microphone recorder satisfying ``AudioRecorder``.

    Lazily imports ``pyaudio`` inside ``record()`` and guarantees that both the
    input stream and PyAudio instance are cleaned up even when reading fails.

    Args:
        sample_rate_hz: Sampling rate in Hertz.
        channels: Number of input channels.
        chunk_size: Frames per buffer read.
        pyaudio_factory: Optional callable returning a PyAudio-compatible object.
        monotonic: Injectable monotonic clock in seconds.
    """

    def __init__(
        self,
        *,
        sample_rate_hz: int = 16000,
        channels: int = 1,
        chunk_size: int = 1024,
        pyaudio_factory: Callable[[], Any] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if sample_rate_hz < 8000:
            raise ValueError("sample_rate_hz must be >= 8000.")
        if channels < 1:
            raise ValueError("channels must be >= 1.")
        if chunk_size < 64:
            raise ValueError("chunk_size must be >= 64.")
        self._sample_rate_hz = sample_rate_hz
        self._channels = channels
        self._chunk_size = chunk_size
        self._pyaudio_factory = pyaudio_factory
        self._monotonic = monotonic

    def _create_audio_interface(self) -> tuple[Any, int]:
        if self._pyaudio_factory is not None:
            return self._pyaudio_factory(), 8  # pyaudio.paInt16 == 8
        try:
            import pyaudio
        except ImportError as exc:
            raise RecordingError("Missing optional dependency 'PyAudio'. Install with: pip install '.[voice]'") from exc
        return pyaudio.PyAudio(), pyaudio.paInt16

    def record(self, *, max_duration_s: float, stop_event: threading.Event | None = None) -> AudioCapture:
        """Record 16-bit PCM audio up to ``max_duration_s`` or until stopped.

        Args:
            max_duration_s: Maximum capture duration in seconds (> 0).
            stop_event: Optional event to interrupt capture early.

        Returns:
            Recorded ``AudioCapture`` payload.

        Raises:
            ValueError: If ``max_duration_s`` is not positive.
            RecordingError: If microphone access or stream reading fails.
        """
        if max_duration_s <= 0.0:
            raise ValueError("max_duration_s must be > 0.")

        audio, sample_format = self._create_audio_interface()
        stream: Any | None = None
        frames: list[bytes] = []
        started = self._monotonic()
        max_chunks = max(1, int((self._sample_rate_hz / self._chunk_size) * max_duration_s))

        try:
            stream = audio.open(
                format=sample_format,
                channels=self._channels,
                rate=self._sample_rate_hz,
                input=True,
                frames_per_buffer=self._chunk_size,
            )
            for _ in range(max_chunks):
                if stop_event is not None and stop_event.is_set():
                    break
                if (self._monotonic() - started) >= max_duration_s:
                    break
                data = stream.read(self._chunk_size, exception_on_overflow=False)
                frames.append(data)
        except Exception as exc:
            logger.exception("Audio recording failed.")
            raise RecordingError(f"Microphone recording failed: {exc}") from exc
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                except Exception:
                    logger.debug("Ignoring error stopping audio stream.", exc_info=True)
                try:
                    stream.close()
                except Exception:
                    logger.debug("Ignoring error closing audio stream.", exc_info=True)
            try:
                audio.terminate()
            except Exception:
                logger.debug("Ignoring error terminating PyAudio.", exc_info=True)

        duration_ms = max(0, int((self._monotonic() - started) * 1000))
        return AudioCapture(
            pcm_bytes=b"".join(frames),
            sample_rate_hz=self._sample_rate_hz,
            channels=self._channels,
            duration_ms=duration_ms,
        )
