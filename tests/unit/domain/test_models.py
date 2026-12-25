import dataclasses

import pytest

from clipboard_ai.domain.models import ActionKind, ActionResult, ActionStatus, AudioCapture, PopupSubmission


def test_audio_capture_is_frozen():
    capture = AudioCapture(pcm_bytes=b"\x00\x01", sample_rate_hz=16000, channels=1, duration_ms=100)
    with pytest.raises(dataclasses.FrozenInstanceError):
        capture.sample_rate_hz = 8000  # type: ignore[misc]


def test_popup_submission_defaults():
    sub = PopupSubmission(command="summarize", cancelled=False)
    assert sub.used_voice is False
    with pytest.raises(dataclasses.FrozenInstanceError):
        sub.cancelled = True  # type: ignore[misc]


def test_action_result_enums():
    result = ActionResult(
        action_id="abc12345",
        kind=ActionKind.REFINE_TEXT,
        status=ActionStatus.SUCCEEDED,
        input_chars=12,
        output_text="DONE",
        command="uppercase",
        latency_ms=5,
        message="ok",
    )
    assert result.kind.value == "refine_text"
    assert result.status.value == "succeeded"
