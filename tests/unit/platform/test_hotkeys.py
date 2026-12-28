from __future__ import annotations

import pytest

from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.platform.hotkeys import KeyboardHotkeyBackend, create_hotkey_backend
from clipboard_ai.platform.win32_hotkeys import Win32HotkeyBackend, parse_win32_hotkey


class _FakeKeyboard:
    def __init__(self) -> None:
        self.registered: dict[str, tuple[object, bool]] = {}
        self.removed: list[object] = []

    def add_hotkey(self, hotkey: str, callback, *, trigger_on_release: bool = False):
        self.registered[hotkey] = (callback, trigger_on_release)
        return f"handle:{hotkey}"

    def remove_hotkey(self, handle) -> None:
        self.removed.append(handle)


def test_registers_on_keydown_and_debounces_repeat_triggers() -> None:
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
    # trigger_on_release=False avoids keyboard library's nonblocking KEY_UP bug.
    assert trigger_on_release is False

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


@pytest.mark.parametrize(
    ("combo", "expected"),
    [
        ("ctrl+alt+p", (0x4003, ord("P"))),
        ("CTRL + ALT + d", (0x4003, ord("D"))),
        ("ctrl+alt+right", (0x4003, 0x27)),
        ("ctrl+shift+space", (0x4006, 0x20)),
        ("alt+f9", (0x4001, 0x78)),
        ("win+shift+1", (0x400C, ord("1"))),
    ],
)
def test_parse_win32_hotkey_valid_combos(combo: str, expected: tuple[int, int]) -> None:
    assert parse_win32_hotkey(combo) == expected


@pytest.mark.parametrize("combo", ["", "   ", "ctrl+alt", "ctrl+alt+p+d", "ctrl+unknownkey", "ctrl+f13"])
def test_parse_win32_hotkey_rejects_invalid_combos(combo: str) -> None:
    with pytest.raises(ConfigError):
        parse_win32_hotkey(combo)


def test_create_hotkey_backend_matches_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("clipboard_ai.platform.hotkeys.platform.system", lambda: "Windows")
    assert isinstance(create_hotkey_backend(), Win32HotkeyBackend)
    monkeypatch.setattr("clipboard_ai.platform.hotkeys.platform.system", lambda: "Linux")
    assert isinstance(create_hotkey_backend(), KeyboardHotkeyBackend)
