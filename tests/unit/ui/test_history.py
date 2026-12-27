import pytest

from clipboard_ai.ui.history import RefinementHistory


def test_history_records_bounds_and_clears():
    history = RefinementHistory(max_entries=2)
    assert history.latest() is None
    assert len(history) == 0

    history.record(action_id="a1", command="cmd1", original_text="orig1", refined_text="ref1")
    history.record(action_id="a2", command="cmd2", original_text="orig2", refined_text="ref2")
    history.record(action_id="a3", command="cmd3", original_text="orig3", refined_text="ref3")

    assert len(history) == 2
    latest = history.latest()
    assert latest is not None
    assert latest.action_id == "a3"
    assert [e.action_id for e in history.recent(limit=5)] == ["a3", "a2"]
    assert history.recent(limit=0) == ()

    history.clear()
    assert history.latest() is None


def test_history_rejects_invalid_capacity():
    with pytest.raises(ValueError, match="max_entries"):
        RefinementHistory(max_entries=0)
