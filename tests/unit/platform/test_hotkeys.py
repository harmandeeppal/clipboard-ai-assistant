from clipboard_ai.platform.hotkeys import KeyboardHotkeyBackend


class _FakeKeyboard:
    def __init__(self):
        self.registered: dict[str, tuple[object, bool]] = {}
        self.removed: list[object] = []

    def add_hotkey(self, hotkey: str, callback, *, trigger_on_release: bool = False):
        self.registered[hotkey] = (callback, trigger_on_release)
        return f"handle:{hotkey}"

    def remove_hotkey(self, handle) -> None:
        self.removed.append(handle)


def test_registers_on_release_and_debounces_repeat_triggers():
    fake_kb = _FakeKeyboard()
    now = [10.0]
    calls = 0

    def action() -> None:
        nonlocal calls
        calls += 1

    backend = KeyboardHotkeyBackend(
        keyboard_module=fake_kb,
        debounce_s=0.35,
        monotonic=lambda: now[0],
    )
    backend.register("ctrl+alt+p", action)

    callback, trigger_on_release = fake_kb.registered["ctrl+alt+p"]
    assert trigger_on_release is True

    callback()  # t=10.0 -> accepted
    now[0] = 10.1
    callback()  # t=10.1 -> suppressed (< 0.35s)
    now[0] = 10.34
    callback()  # t=10.34 -> suppressed (< 0.35s)
    now[0] = 10.36
    callback()  # t=10.36 -> accepted (>= 0.35s)
    assert calls == 2

    backend.unregister_all()
    assert fake_kb.removed == ["handle:ctrl+alt+p"]
