from __future__ import annotations

import time
from typing import TYPE_CHECKING

from clipboard_ai.config.loader import load_config
from clipboard_ai.config.secrets import InMemorySecretStore
from clipboard_ai.ui.presets import DEFAULT_PRESETS
from clipboard_ai.ui.webview_command_bar import CommandBarBridge
from clipboard_ai.ui.webview_settings import SettingsBridge

if TYPE_CHECKING:
    from pathlib import Path

    from clipboard_ai.domain.models import PopupSubmission


def test_command_bar_bridge_streams_preset_computes_diff_and_accepts() -> None:
    js_calls: list[str] = []
    finished: list[PopupSubmission] = []

    def fake_stream(_cmd: str):
        yield "Hi team, "
        yield "please send the report."

    bridge = CommandBarBridge(
        selected_text="hey team pls send report",
        provider_badge="Gemini · 1-Hop",
        auto_listen=False,
        presets=DEFAULT_PRESETS,
        transcribe_once=None,
        stream_preview=fake_stream,
        emit_js=js_calls.append,
        on_finish=finished.append,
    )

    bridge.ready()
    initial = bridge.build_state_payload()
    assert initial["selected_chars"] == len("hey team pls send report")
    assert len(initial["presets"]) == 5

    bridge.select_preset("professional")
    deadline = time.monotonic() + 2.0
    while bridge.build_state_payload()["phase"] == "streaming" and time.monotonic() < deadline:
        time.sleep(0.01)

    state = bridge.build_state_payload()
    assert state["phase"] == "preview"
    assert state["preview_text"] == "Hi team, please send the report."
    assert state["active_preset_id"] == "professional"
    assert state["diff_stats"] is not None
    assert state["diff_stats"]["added_words"] >= 1
    assert any(seg["kind"] == "insert" for seg in state["diff_segments"])

    bridge.accept(state["command"], copy_only=True)
    assert len(finished) == 1
    assert finished[0].copy_only is True
    assert finished[0].preview_output == "Hi team, please send the report."
    assert js_calls


def test_command_bar_bridge_voice_toggle_and_cancel() -> None:
    finished: list[PopupSubmission] = []

    bridge = CommandBarBridge(
        selected_text="raw text",
        provider_badge="Gemini",
        auto_listen=True,
        presets=DEFAULT_PRESETS,
        transcribe_once=lambda _ev: "make concise",
        stream_preview=None,
        emit_js=lambda _s: None,
        on_finish=finished.append,
    )
    bridge.ready()
    deadline = time.monotonic() + 2.0
    while bridge.build_state_payload()["is_listening"] and time.monotonic() < deadline:
        time.sleep(0.01)

    assert bridge.build_state_payload()["command"] == "make concise"
    bridge.cancel()
    assert len(finished) == 1
    assert finished[0].cancelled is True


def test_settings_bridge_never_exposes_secret_and_validates_saves(tmp_path: Path) -> None:
    cfg = load_config(environ={})
    store = InMemorySecretStore({"GEMINI_API_KEY": "super-secret-value"})
    closed_with: list[bool] = []
    settings_file = tmp_path / "settings.json"

    bridge = SettingsBridge(
        config=cfg,
        secret_store=store,
        settings_path=settings_file,
        config_path=None,
        on_close=closed_with.append,
    )

    initial = bridge.get_initial_state()
    assert initial["has_gemini_api_key"] is True
    assert "super-secret-value" not in repr(initial)

    bad = bridge.save({"silence_timeout_s": "not-a-number"})
    assert bad["ok"] is False
    assert closed_with == []

    good = bridge.save(
        {
            "llm_provider": "ollama",
            "stt_provider": "whisper",
            "ollama_base_url": "http://127.0.0.1:11434",
            "ollama_model": "llama3.2",
            "silence_timeout_s": "1.1",
            "new_gemini_api_key": "rotated-key-123",
        }
    )
    assert good == {"ok": True}
    assert closed_with == [True]
    assert store.get_secret("GEMINI_API_KEY") == "rotated-key-123"
    assert settings_file.is_file()
