from clipboard_ai.app.factory import build_offline_assistant
from clipboard_ai.config.loader import load_config
from clipboard_ai.domain.models import ActionStatus, PopupSubmission


def test_full_offline_pipeline_workflows():
    config = load_config(environ={})
    assistant, clipboard, sink = build_offline_assistant(
        config,
        selected_text="please send update!",
        transcripts=["dictated line", "make this professional"],
        popup_submission=PopupSubmission(command="uppercase", cancelled=False, used_voice=False),
    )

    r1 = assistant.dictate()
    assert r1.status is ActionStatus.SUCCEEDED
    assert clipboard.inserted_texts == ["dictated line"]

    r2 = assistant.refine_selection_by_voice()
    assert r2.status is ActionStatus.SUCCEEDED
    assert r2.output_text == "Please send update."

    r3 = assistant.refine_selection_with_popup()
    assert r3.status is ActionStatus.SUCCEEDED
    assert r3.output_text == "PLEASE SEND UPDATE."

    assert len(sink.events) >= 6
