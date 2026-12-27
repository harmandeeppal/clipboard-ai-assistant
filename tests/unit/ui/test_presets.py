from clipboard_ai.ui.presets import DEFAULT_PRESETS


def test_default_presets_have_unique_ids_and_shortcuts():
    ids = [p.preset_id for p in DEFAULT_PRESETS]
    shortcuts = [p.shortcut_index for p in DEFAULT_PRESETS if p.shortcut_index is not None]
    assert len(DEFAULT_PRESETS) == 5
    assert len(set(ids)) == len(ids)
    assert len(set(shortcuts)) == len(shortcuts)
    assert all(p.label.strip() and p.command.strip() for p in DEFAULT_PRESETS)
