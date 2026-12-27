import threading

from clipboard_ai.app.assistant import ClipboardAssistant
from clipboard_ai.domain.errors import ProviderError
from clipboard_ai.domain.models import ActionStatus, AudioCapture, PopupSubmission
from clipboard_ai.providers.mocks import (
    InMemoryStatusSink,
    MockAudioRecorder,
    MockClipboardBackend,
    MockCommandPopup,
    MockLLMProvider,
    MockSTTProvider,
)


def _make_assistant(
    *,
    selected_text: str | None = "hello world",
    transcripts: list[str] | None = None,
    popup_submission: PopupSubmission | None = None,
    llm=None,
    recorder=None,
):
    clipboard = MockClipboardBackend(selected_text=selected_text)
    sink = InMemoryStatusSink()
    popup = MockCommandPopup(popup_submission) if popup_submission is not None else None
    assistant = ClipboardAssistant(
        llm=llm or MockLLMProvider(),
        stt=MockSTTProvider(transcripts=transcripts),
        recorder=recorder or MockAudioRecorder(),
        clipboard=clipboard,
        popup=popup,
        status_sink=sink,
        session_id="test-session",
        monotonic=lambda: 1.0,
    )
    return assistant, clipboard, sink


def test_dictate_success_and_empty_input():
    assistant, clipboard, _ = _make_assistant(transcripts=["hello dictation", ""])
    ok = assistant.dictate()
    assert ok.status is ActionStatus.SUCCEEDED
    assert clipboard.inserted_texts == ["hello dictation"]

    empty = assistant.dictate()
    assert empty.status is ActionStatus.EMPTY_INPUT


def test_voice_refine_success_no_selection_and_provider_error():
    assistant, clipboard, _ = _make_assistant(selected_text="make this upper", transcripts=["uppercase"])
    res = assistant.refine_selection_by_voice()
    assert res.status is ActionStatus.SUCCEEDED
    assert res.output_text == "MAKE THIS UPPER"
    assert clipboard.replaced_texts == ["MAKE THIS UPPER"]

    no_sel, _, _ = _make_assistant(selected_text="", transcripts=["uppercase"])
    assert no_sel.refine_selection_by_voice().status is ActionStatus.EMPTY_INPUT

    class _FailingLLM:
        def refine_text(self, *, text: str, command: str) -> str:
            _ = (text, command)
            raise ProviderError("boom")

    failing, _, sink = _make_assistant(selected_text="hello", transcripts=["fix"], llm=_FailingLLM())
    failed = failing.refine_selection_by_voice()
    assert failed.status is ActionStatus.FAILED
    assert "boom" in failed.message
    assert sink.events[-1][0] == "error"


def test_popup_refine_submit_and_cancel():
    assistant, clipboard, _ = _make_assistant(
        selected_text="First. Second.",
        popup_submission=PopupSubmission(command="summarize", cancelled=False),
    )
    res = assistant.refine_selection_with_popup()
    assert res.status is ActionStatus.SUCCEEDED
    assert clipboard.replaced_texts == ["First."]

    cancelled, clip2, _ = _make_assistant(
        selected_text="Keep me",
        popup_submission=PopupSubmission(command="", cancelled=True),
    )
    res2 = cancelled.refine_selection_with_popup()
    assert res2.status is ActionStatus.CANCELLED
    assert clip2.replaced_texts == []


def test_pause_toggle_and_busy_lock():
    assistant, _, _ = _make_assistant()
    assert assistant.toggle_paused() is True
    assert assistant.dictate().status is ActionStatus.PAUSED
    assert assistant.toggle_paused() is False

    entered = threading.Event()
    release = threading.Event()

    class _BlockingRecorder:
        def record(self, *, max_duration_s: float, stop_event: threading.Event | None = None) -> AudioCapture:
            _ = (max_duration_s, stop_event)
            entered.set()
            release.wait(timeout=2.0)
            return AudioCapture(pcm_bytes=b"\x01\x02", sample_rate_hz=16000, channels=1, duration_ms=50)

    busy_assistant, _, _ = _make_assistant(transcripts=["ok"], recorder=_BlockingRecorder())
    worker = threading.Thread(target=busy_assistant.dictate)
    worker.start()
    assert entered.wait(timeout=1.0)
    assert busy_assistant.dictate().status is ActionStatus.BUSY
    release.set()
    worker.join(timeout=2.0)


def test_voice_refine_uses_one_hop_multimodal_refiner_when_configured():
    clipboard = MockClipboardBackend(selected_text="hey team pls send update!")
    sink = InMemoryStatusSink()
    calls: list[tuple[str, int]] = []

    class _FakeAudioRefiner:
        def refine_with_audio(self, *, text: str, capture: AudioCapture) -> str:
            calls.append((text, len(capture.pcm_bytes)))
            return "Dear team, please send the update."

    class _ShouldNotRunSTT:
        def transcribe(self, capture: AudioCapture) -> str:
            _ = capture
            raise AssertionError("2-hop STT should not run when multimodal refiner is configured")

    assistant = ClipboardAssistant(
        llm=MockLLMProvider(),
        stt=_ShouldNotRunSTT(),
        recorder=MockAudioRecorder(),
        clipboard=clipboard,
        audio_refiner=_FakeAudioRefiner(),
        status_sink=sink,
        session_id="mm-session",
        monotonic=lambda: 1.0,
    )
    res = assistant.refine_selection_by_voice()
    assert res.status is ActionStatus.SUCCEEDED
    assert res.command == "<voice-multimodal>"
    assert res.output_text == "Dear team, please send the update."
    assert clipboard.replaced_texts == ["Dear team, please send the update."]
    assert len(calls) == 1


def test_popup_reuses_preview_supports_copy_only_and_undo():
    assistant, clipboard, _ = _make_assistant(
        selected_text="original text",
        popup_submission=PopupSubmission(
            command="polish",
            cancelled=False,
            preview_output="pre-streamed output",
        ),
    )
    res = assistant.refine_selection_with_popup()
    assert res.status is ActionStatus.SUCCEEDED
    assert res.output_text == "pre-streamed output"
    assert clipboard.replaced_texts == ["pre-streamed output"]

    undo_res = assistant.undo_last_refinement()
    assert undo_res.status is ActionStatus.SUCCEEDED
    assert clipboard.replaced_texts[-1] == "original text"

    copy_asst, copy_clip, _ = _make_assistant(
        selected_text="keep selection",
        popup_submission=PopupSubmission(
            command="polish",
            cancelled=False,
            preview_output="copied only",
            copy_only=True,
        ),
    )
    copy_res = copy_asst.refine_selection_with_popup()
    assert copy_res.status is ActionStatus.SUCCEEDED
    assert copy_clip.inserted_texts == ["copied only"]
    assert copy_clip.replaced_texts == []
