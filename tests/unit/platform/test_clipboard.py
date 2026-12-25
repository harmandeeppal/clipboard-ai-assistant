import pytest

from clipboard_ai.domain.errors import ClipboardError
from clipboard_ai.platform.clipboard import SystemClipboardBackend


class _FakeClipboard:
    def __init__(self, initial: str = "original", selection: str | None = "selected text"):
        self.value = initial
        self.selection = selection
        self.hotkeys: list[str] = []

    def get(self) -> str:
        return self.value

    def set(self, text: str) -> None:
        self.value = text

    def send_hotkey(self, combo: str) -> None:
        self.hotkeys.append(combo)
        if combo == "ctrl+c" and self.selection is not None:
            self.value = self.selection


def test_capture_selection_returns_text_and_restores_clipboard():
    fake = _FakeClipboard(initial="keep-me", selection="  hello world  ")
    backend = SystemClipboardBackend(
        copy_delay_ms=0,
        paste_delay_ms=0,
        get_clipboard=fake.get,
        set_clipboard=fake.set,
        send_hotkey=fake.send_hotkey,
        sleep=lambda _s: None,
    )
    assert backend.capture_selection() == "hello world"
    assert fake.value == "keep-me"


def test_capture_selection_empty_returns_none_and_restores():
    fake = _FakeClipboard(initial="keep-me", selection="")
    backend = SystemClipboardBackend(
        copy_retries=2,
        copy_delay_ms=0,
        paste_delay_ms=0,
        get_clipboard=fake.get,
        set_clipboard=fake.set,
        send_hotkey=fake.send_hotkey,
        sleep=lambda _s: None,
    )
    assert backend.capture_selection() is None
    assert fake.value == "keep-me"
    assert fake.hotkeys == ["ctrl+c", "ctrl+c"]


def test_capture_and_paste_restore_clipboard_on_error():
    fake = _FakeClipboard(initial="safe-original")

    def boom(_combo: str) -> None:
        raise RuntimeError("keyboard hook error")

    backend = SystemClipboardBackend(
        copy_delay_ms=0,
        paste_delay_ms=0,
        get_clipboard=fake.get,
        set_clipboard=fake.set,
        send_hotkey=boom,
        sleep=lambda _s: None,
    )
    with pytest.raises(ClipboardError):
        backend.capture_selection()
    assert fake.value == "safe-original"

    with pytest.raises(ClipboardError):
        backend.replace_selection("new text")
    assert fake.value == "safe-original"


def test_enforces_max_text_chars_limit():
    fake = _FakeClipboard(selection="abcdef")
    backend = SystemClipboardBackend(
        max_text_chars=4,
        copy_delay_ms=0,
        paste_delay_ms=0,
        get_clipboard=fake.get,
        set_clipboard=fake.set,
        send_hotkey=fake.send_hotkey,
        sleep=lambda _s: None,
    )
    with pytest.raises(ClipboardError, match="limit"):
        backend.capture_selection()
    with pytest.raises(ClipboardError, match="limit"):
        backend.insert_text("12345")
