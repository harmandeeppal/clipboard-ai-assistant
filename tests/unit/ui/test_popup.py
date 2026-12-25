from unittest.mock import patch

import pytest

from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.ui.popup import PopupSessionState, TkinterCommandPopup


def test_typing_stops_active_voice_capture():
    state = PopupSessionState(auto_listen=True)
    assert state.is_listening is True
    state.on_user_typed("make it")
    assert state.is_listening is False
    assert state.stop_voice_event.is_set() is True
    assert state.command == "make it"


def test_apply_voice_transcript_and_submit():
    state = PopupSessionState(auto_listen=True)
    updated = state.apply_voice_transcript("summarize briefly")
    assert updated == "summarize briefly"
    sub = state.submit()
    assert sub.cancelled is False
    assert sub.used_voice is True
    assert sub.command == "summarize briefly"


def test_cancel_ignores_late_transcript():
    state = PopupSessionState(auto_listen=True)
    sub = state.cancel()
    assert sub.cancelled is True
    assert state.stop_voice_event.is_set() is True
    assert state.apply_voice_transcript("too late") is None


def test_tkinter_popup_raises_clean_error_when_display_unavailable():
    import tkinter as tk

    popup = TkinterCommandPopup()
    with (
        patch.object(tk, "Tk", side_effect=tk.TclError("no display name")),
        pytest.raises(ClipboardAIError, match="no GUI display"),
    ):
        popup.prompt(selected_text="sample")
