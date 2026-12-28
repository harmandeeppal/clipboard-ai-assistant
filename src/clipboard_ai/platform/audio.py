"""Microphone audio recorder adapter with RMS silence auto-stop and cleanup."""

from __future__ import annotations

import array
import logging
import math
import sys
import threading
import time
from typing import TYPE_CHECKING, Any

from clipboard_ai.domain.errors import RecordingError
from clipboard_ai.domain.models import AudioCapture

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

_AMBIENT_CALIBRATION_CHUNKS = 3
_MAX_AMBIENT_RMS = 2500.0
# PortAudio's global Pa_Initialize/Pa_Terminate is not thread-safe on Windows.
_PORTAUDIO_LOCK = threading.Lock()


def compute_pcm16_rms(pcm_bytes: bytes) -> float:
    """Compute root-mean-square energy of 16-bit signed little-endian PCM bytes.

    Uses Python stdlib (``array``, ``math``) so it remains fast and compatible
    with Python 3.13+ without the removed ``audioop`` module.

    Args:
        pcm_bytes: Raw PCM16 audio frame bytes.

    Returns:
        Non-negative RMS amplitude in [0.0, 32768.0].
    """
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable_len == 0:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[:usable_len])
    if sys.byteorder == "big":
        samples.byteswap()
    total_sq = sum(sample * sample for sample in samples)
    return math.sqrt(total_sq / len(samples))


class PyAudioRecorder:
    """Linear PCM microphone recorder satisfying ``AudioRecorder``.

    Lazily imports ``pyaudio`` inside ``record()``, stops early on trailing
    silence (end-of-speech VAD) or an optional stop key predicate, and always
    cleans up both the stream and PyAudio instance even when reading fails.

    Args:
        sample_rate_hz: Sampling rate in Hertz.
        channels: Number of input channels.
        chunk_size: Frames per buffer read.
        silence_timeout_s: Trailing silence duration after speech that stops capture (0 disables).
        no_speech_timeout_s: Max wait for speech onset before stopping capture (0 disables).
        silence_threshold_rms: Minimum RMS amplitude threshold distinguishing speech from silence.
        min_speech_ms: Minimum cumulative speech duration before silence auto-stop arms.
        should_stop: Optional polling predicate (e.g. Escape key check) stopping capture early.
        pyaudio_factory: Optional callable returning a PyAudio-compatible object.
        monotonic: Injectable monotonic clock in seconds.
    """

    def __init__(
        self,
        *,
        sample_rate_hz: int = 16000,
        channels: int = 1,
        chunk_size: int = 1024,
        silence_timeout_s: float = 0.8,
        no_speech_timeout_s: float = 4.0,
        silence_threshold_rms: float = 120.0,
        min_speech_ms: int = 250,
        input_device_index: int | None = None,
        should_stop: Callable[[], bool] | None = None,
        pyaudio_factory: Callable[[], Any] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if sample_rate_hz < 8000:
            raise ValueError("sample_rate_hz must be >= 8000.")
        if channels < 1:
            raise ValueError("channels must be >= 1.")
        if chunk_size < 64:
            raise ValueError("chunk_size must be >= 64.")
        if silence_timeout_s < 0.0:
            raise ValueError("silence_timeout_s must be >= 0.")
        if no_speech_timeout_s < 0.0:
            raise ValueError("no_speech_timeout_s must be >= 0.")
        if silence_threshold_rms < 0.0:
            raise ValueError("silence_threshold_rms must be >= 0.")
        if min_speech_ms < 0:
            raise ValueError("min_speech_ms must be >= 0.")
        if input_device_index is not None and input_device_index < 0:
            raise ValueError("input_device_index must be >= 0.")
        self._sample_rate_hz = sample_rate_hz
        self._channels = channels
        self._chunk_size = chunk_size
        self._silence_timeout_s = silence_timeout_s
        self._no_speech_timeout_s = no_speech_timeout_s
        self._silence_threshold_rms = silence_threshold_rms
        self._min_speech_ms = min_speech_ms
        self._input_device_index = input_device_index
        self._should_stop = should_stop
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

    def _should_abort(self, *, stop_event: threading.Event | None, started: float, max_duration_s: float) -> bool:
        if stop_event is not None and stop_event.is_set():
            return True
        if self._should_stop is not None and self._should_stop():
            return True
        return (self._monotonic() - started) >= max_duration_s

    def record(self, *, max_duration_s: float, stop_event: threading.Event | None = None) -> AudioCapture:
        """Record 16-bit PCM audio until silence auto-stop, stop signal, or ``max_duration_s``.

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

        with _PORTAUDIO_LOCK:
            audio, sample_format = self._create_audio_interface()
            stream: Any | None = None
            frames: list[bytes] = []
            started = self._monotonic()
            chunk_duration_s = self._chunk_size / self._sample_rate_hz
            max_chunks = max(1, int((self._sample_rate_hz / self._chunk_size) * max_duration_s))

            ambient_samples: list[float] = []
            threshold = self._silence_threshold_rms
            speech_s = 0.0
            trailing_silence_s = 0.0
            elapsed_chunks_s = 0.0
            speech_detected = False

            try:
                open_kwargs: dict[str, Any] = {
                    "format": sample_format,
                    "channels": self._channels,
                    "rate": self._sample_rate_hz,
                    "input": True,
                    "frames_per_buffer": self._chunk_size,
                }
                if self._input_device_index is not None:
                    open_kwargs["input_device_index"] = self._input_device_index
                stream = audio.open(**open_kwargs)
                for _ in range(max_chunks):
                    if self._should_abort(stop_event=stop_event, started=started, max_duration_s=max_duration_s):
                        break
                    data = stream.read(self._chunk_size, exception_on_overflow=False)
                    frames.append(data)
                    elapsed_chunks_s += chunk_duration_s

                    if self._silence_timeout_s <= 0.0:
                        continue

                    rms = compute_pcm16_rms(data)
                    if len(ambient_samples) < _AMBIENT_CALIBRATION_CHUNKS and not speech_detected:
                        if not ambient_samples and rms >= self._silence_threshold_rms * 2.5:
                            # Loud speech started immediately; do not treat it as ambient noise.
                            speech_s += chunk_duration_s
                            if speech_s * 1000.0 >= self._min_speech_ms:
                                speech_detected = True
                            continue
                        ambient_samples.append(rms)
                        ambient_mean = sum(ambient_samples) / len(ambient_samples)
                        if ambient_mean < _MAX_AMBIENT_RMS:
                            threshold = max(self._silence_threshold_rms, ambient_mean * 2.0)

                    if rms >= threshold:
                        speech_s += chunk_duration_s
                        trailing_silence_s = 0.0
                        if speech_s * 1000.0 >= self._min_speech_ms:
                            speech_detected = True
                    else:
                        trailing_silence_s += chunk_duration_s

                    if speech_detected and trailing_silence_s >= self._silence_timeout_s:
                        logger.debug("Stopping recording after %.2fs trailing silence.", trailing_silence_s)
                        break
                    if (
                        not speech_detected
                        and self._no_speech_timeout_s > 0.0
                        and elapsed_chunks_s >= self._no_speech_timeout_s
                    ):
                        logger.debug("Stopping recording after %.2fs with no speech detected.", elapsed_chunks_s)
                        break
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


def list_input_devices() -> list[dict[str, Any]]:
    """Return available microphone input devices without raising if PyAudio is absent."""
    try:
        import pyaudio
    except ImportError:
        return []
    with _PORTAUDIO_LOCK:
        audio = pyaudio.PyAudio()
        devices: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        try:
            default_idx: int | None = None
            try:
                default_info = audio.get_default_input_device_info()
                raw_default = default_info.get("index")
                if isinstance(raw_default, int):
                    default_idx = raw_default
            except OSError:
                default_idx = None

            count = int(audio.get_device_count())
            for idx in range(count):
                try:
                    info = audio.get_device_info_by_index(idx)
                except OSError:
                    continue
                max_ch = int(info.get("maxInputChannels", 0) or 0)
                name = str(info.get("name", "")).strip()
                if max_ch <= 0 or not name or name in seen_names:
                    continue
                seen_names.add(name)
                devices.append({"index": idx, "name": name, "is_default": idx == default_idx})
        except OSError:
            return []
        finally:
            try:
                audio.terminate()
            except Exception:
                logger.debug("Ignoring error terminating PyAudio during device scan.", exc_info=True)
        return devices


def probe_microphone(*, device_index: int | None = None, duration_s: float = 1.5) -> dict[str, Any]:
    """Capture a short in-memory mic sample and report RMS level diagnosis."""
    recorder = PyAudioRecorder(
        sample_rate_hz=16000,
        channels=1,
        chunk_size=1024,
        silence_timeout_s=0.0,
        input_device_index=device_index,
    )
    try:
        capture = recorder.record(max_duration_s=max(0.4, min(duration_s, 3.0)))
    except RecordingError as exc:
        return {"ok": False, "error": str(exc)}

    chunk_bytes = 2048
    chunk_levels = [
        compute_pcm16_rms(capture.pcm_bytes[i : i + chunk_bytes])
        for i in range(0, len(capture.pcm_bytes), chunk_bytes)
        if capture.pcm_bytes[i : i + chunk_bytes]
    ]
    avg_rms = sum(chunk_levels) / len(chunk_levels) if chunk_levels else 0.0
    peak_rms = max(chunk_levels) if chunk_levels else 0.0
    heard_speech = peak_rms >= 80.0
    message = (
        f"Microphone working — peak level {peak_rms:.0f} (avg {avg_rms:.0f})."
        if heard_speech
        else (
            f"Microphone appears very quiet/silent (peak level {peak_rms:.0f}). "
            "Check Windows mic mute/privacy or pick another device above."
        )
    )
    return {
        "ok": True,
        "rms": round(avg_rms, 1),
        "peak_rms": round(peak_rms, 1),
        "heard_speech": heard_speech,
        "message": message,
    }
