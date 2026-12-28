from __future__ import annotations

from typing import TYPE_CHECKING

from clipboard_ai.app.factory import build_offline_assistant
from clipboard_ai.app.live_runtime import LiveAppController
from clipboard_ai.config.loader import load_config
from clipboard_ai.domain.errors import ConfigError
from clipboard_ai.providers.mocks import InMemoryStatusSink

if TYPE_CHECKING:
    from collections.abc import Callable


class _FakeHotkeys:
    def __init__(self) -> None:
        self.bindings: dict[str, Callable[[], None]] = {}
        self.unregistered = 0

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        self.bindings[combo] = callback

    def unregister_all(self) -> None:
        self.bindings.clear()
        self.unregistered += 1


def test_live_runtime_graceful_setup_mode_and_hot_reload() -> None:
    cfg_missing = load_config(environ={})
    cfg_ready = load_config(
        environ={"GEMINI_API_KEY": "fake-key-value", "CLIPBOARD_AI_GEMINI_MODEL": "gemini-3.5-flash-lite"}
    )
    sink = InMemoryStatusSink()
    hotkeys = _FakeHotkeys()
    setup_calls: list[bool] = []
    badges: list[str] = []
    attempts = {"count": 0}

    def builder(cfg, status_sink, _llm_ov, _stt_ov):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise ConfigError("Missing GEMINI_API_KEY")
        assistant, _, _ = build_offline_assistant(cfg, status_sink=status_sink)
        return assistant

    controller = LiveAppController(
        config=cfg_missing,
        status_sink=sink,
        hotkey_backend=hotkeys,
        on_needs_setup=lambda: setup_calls.append(True),
        on_badge_changed=badges.append,
        config_loader=lambda _path: cfg_ready,
        assistant_builder=builder,
    )

    initial = controller.start()
    assert initial["ready"] is False
    assert controller.needs_setup is True
    assert "Missing GEMINI_API_KEY" in (initial["setup_error"] or "")
    assert set(hotkeys.bindings) == {"ctrl+alt+d", "ctrl+alt+right", "ctrl+alt+p"}

    controller.trigger_command_bar()
    assert setup_calls == [True]
    bad_scratch = controller.refine_scratchpad("hello", "make formal")
    assert bad_scratch["ok"] is False

    # Hot-reload succeeds and preserves pause state
    assert controller.toggle_pause() is True
    reloaded = controller.reload_config()
    assert reloaded["ready"] is True
    assert reloaded["paused"] is True
    assert reloaded["setup_error"] is None
    assert controller.needs_setup is False
    assert len(badges) >= 2

    # Unpause and test in-memory scratchpad
    assert controller.toggle_pause() is False
    res = controller.refine_scratchpad("hello world", "uppercase")
    assert res["ok"] is True
    assert res["output"] == "HELLO WORLD"

    controller.shutdown()
    assert hotkeys.bindings == {}
