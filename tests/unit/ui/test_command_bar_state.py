from clipboard_ai.ui.command_bar_state import CommandBarPhase, CommandBarState
from clipboard_ai.ui.presets import DEFAULT_PRESETS


def test_command_bar_preset_streaming_preview_and_accept():
    state = CommandBarState(selected_text="raw text", auto_listen=True)
    assert state.phase is CommandBarPhase.INPUT
    assert state.is_listening is True

    cmd = state.apply_preset(DEFAULT_PRESETS[0])
    assert state.is_listening is False
    assert state.stop_voice_event.is_set() is True
    assert state.begin_streaming(cmd) is True
    assert state.phase is CommandBarPhase.STREAMING

    state.append_chunk("Hello")
    state.append_chunk(" world.")
    assert state.finish_streaming() == "Hello world."
    assert state.phase is CommandBarPhase.PREVIEW

    submission = state.accept(copy_only=False)
    assert submission.cancelled is False
    assert submission.preview_output == "Hello world."
    assert submission.copy_only is False
    assert state.phase is CommandBarPhase.DONE


def test_command_bar_retry_copy_only_and_cancel():
    state = CommandBarState(selected_text="raw", auto_listen=False)
    assert state.begin_streaming("   ") is False
    assert state.begin_streaming("shorten") is True
    state.append_chunk("short")
    state.fail_streaming("network error")
    assert state.phase is CommandBarPhase.INPUT
    assert state.error_message == "network error"

    state.retry()
    assert state.preview_text == ""
    assert state.error_message is None

    copy_sub = state.accept(command_override="shorten", copy_only=True)
    assert copy_sub.copy_only is True

    cancel_state = CommandBarState(selected_text="x", auto_listen=True)
    cancelled = cancel_state.cancel()
    assert cancelled.cancelled is True
    assert cancel_state.apply_voice_transcript("too late") is None
