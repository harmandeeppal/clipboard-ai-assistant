from types import SimpleNamespace

import pytest

from clipboard_ai.domain.errors import ProviderError
from clipboard_ai.domain.models import AudioCapture
from clipboard_ai.providers.google_stt import GoogleCloudSTTProvider


def _fake_speech_module():
    return SimpleNamespace(
        RecognitionAudio=lambda content: SimpleNamespace(content=content),
        RecognitionConfig=SimpleNamespace(
            AudioEncoding=SimpleNamespace(LINEAR16=1),
            __call__=None,
        ),
    )


class _FakeSpeechModule:
    class _AudioEncoding:
        LINEAR16 = 1

    class RecognitionConfig:
        AudioEncoding = None

        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class RecognitionAudio:
        def __init__(self, content: bytes):
            self.content = content


_FakeSpeechModule.RecognitionConfig.AudioEncoding = _FakeSpeechModule._AudioEncoding


def test_google_stt_transcribes_with_injected_client():
    fake_client = SimpleNamespace(
        recognize=lambda config, audio, timeout: SimpleNamespace(
            results=[SimpleNamespace(alternatives=[SimpleNamespace(transcript="  hello world  ")])]
        )
    )
    provider = GoogleCloudSTTProvider(
        credentials_path=None,
        client=fake_client,
        speech_module=_FakeSpeechModule,
    )
    capture = AudioCapture(pcm_bytes=b"\x01\x02", sample_rate_hz=16000, channels=1, duration_ms=100)
    assert provider.transcribe(capture) == "hello world"


def test_google_stt_rejects_empty_audio_and_missing_credentials():
    provider = GoogleCloudSTTProvider(credentials_path=None, speech_module=_FakeSpeechModule)
    empty = AudioCapture(pcm_bytes=b"", sample_rate_hz=16000, channels=1, duration_ms=0)
    with pytest.raises(ProviderError, match="empty audio"):
        provider.transcribe(empty)

    capture = AudioCapture(pcm_bytes=b"\x01\x02", sample_rate_hz=16000, channels=1, duration_ms=50)
    with pytest.raises(ProviderError, match="credentials"):
        provider.transcribe(capture)


def test_google_stt_wraps_client_exception():
    def fail_recognize(**_kwargs):
        raise RuntimeError("grpc boom")

    provider = GoogleCloudSTTProvider(
        credentials_path=None,
        client=SimpleNamespace(recognize=fail_recognize),
        speech_module=_FakeSpeechModule,
    )
    capture = AudioCapture(pcm_bytes=b"\x01\x02", sample_rate_hz=16000, channels=1, duration_ms=50)
    with pytest.raises(ProviderError, match="grpc boom"):
        provider.transcribe(capture)
