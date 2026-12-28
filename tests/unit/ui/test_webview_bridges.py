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

    def fake_stream(cmd: str):
        yield f"preview:{cmd}"

    bridge = CommandBarBridge(
        selected_text="raw text",
        provider_badge="Gemini",
        auto_listen=True,
        presets=DEFAULT_PRESETS,
        transcribe_once=lambda _ev: "make concise",
        stream_preview=fake_stream,
        emit_js=lambda _s: None,
        on_finish=finished.append,
    )
    bridge.ready()
    deadline = time.monotonic() + 2.0
    while (
        bridge.build_state_payload()["is_listening"] or bridge.build_state_payload()["phase"] == "streaming"
    ) and time.monotonic() < deadline:
        time.sleep(0.01)

    state = bridge.build_state_payload()
    assert state["command"] == "make concise"
    assert state["phase"] == "preview"
    assert state["preview_text"] == "preview:make concise"
    bridge.cancel()
    assert len(finished) == 1
    assert finished[0].cancelled is True


def test_command_bar_bridge_empty_voice_surfaces_visible_error() -> None:
    bridge = CommandBarBridge(
        selected_text="raw text",
        provider_badge="Gemini",
        auto_listen=True,
        presets=DEFAULT_PRESETS,
        transcribe_once=lambda _ev: "",
        stream_preview=lambda _c: iter(["unused"]),
        emit_js=lambda _s: None,
        on_finish=lambda _s: None,
    )
    bridge.ready()
    deadline = time.monotonic() + 2.0
    while bridge.build_state_payload()["is_listening"] and time.monotonic() < deadline:
        time.sleep(0.01)

    state = bridge.build_state_payload()
    assert "No speech heard" in (state["error"] or "")


def test_settings_bridge_never_exposes_secret_and_validates_saves(tmp_path: Path) -> None:
    cfg = load_config(environ={})
    store = InMemorySecretStore({"GEMINI_API_KEY": "super-secret-value"})
    closed_with: list[bool] = []
    minimized: list[bool] = []
    settings_file = tmp_path / "settings.json"

    bridge = SettingsBridge(
        config=cfg,
        secret_store=store,
        settings_path=settings_file,
        config_path=None,
        on_close=closed_with.append,
        on_minimize=lambda: minimized.append(True),
    )

    initial = bridge.get_initial_state()
    assert initial["has_gemini_api_key"] is True
    assert initial["api_key_source"] == "keyring"
    assert "voice_status" in initial
    assert "gemini_models" in initial
    assert "super-secret-value" not in repr(initial)

    bridge.minimize()
    assert minimized == [True]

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
            "max_duration_s": "20",
            "new_gemini_api_key": "rotated-key-123",
        }
    )
    assert good == {"ok": True}
    assert closed_with == [True]
    assert store.get_secret("GEMINI_API_KEY") == "rotated-key-123"
    assert settings_file.is_file()
    saved_text = settings_file.read_text(encoding="utf-8")
    assert '"max_duration_s": 20.0' in saved_text
    assert "rotated-key-123" not in saved_text


def test_settings_bridge_fetch_models_falls_back_offline(monkeypatch, tmp_path: Path) -> None:
    from clipboard_ai.providers.model_catalog import ModelOption

    monkeypatch.setattr(
        "clipboard_ai.ui.webview_settings.list_gemini_models",
        lambda **_kw: ([ModelOption(id="gemini-4-hydrogen", label="Gemini 4 Hydrogen")], "live"),
    )
    monkeypatch.setattr(
        "clipboard_ai.ui.webview_settings.list_ollama_models",
        lambda **_kw: ([ModelOption(id="llama3.2", label="llama3.2")], "live"),
    )

    cfg = load_config(environ={})
    bridge = SettingsBridge(
        config=cfg,
        secret_store=InMemorySecretStore({}),
        settings_path=tmp_path / "settings.json",
        config_path=None,
        on_close=lambda _s: None,
    )
    gem = bridge.fetch_gemini_models()
    assert gem["source"] == "live"
    assert any(m["id"] == "gemini-4-hydrogen" for m in gem["models"])
    assert any(m["id"] == cfg.gemini.model for m in gem["models"])

    oll = bridge.fetch_ollama_models()
    assert oll == {"models": [{"id": "llama3.2", "label": "llama3.2"}], "source": "live"}


def test_command_bar_bridge_minimize_and_open_settings() -> None:
    events: list[str] = []
    finished: list[PopupSubmission] = []
    bridge = CommandBarBridge(
        selected_text="hello",
        provider_badge="Gemini",
        auto_listen=False,
        presets=DEFAULT_PRESETS,
        transcribe_once=None,
        stream_preview=None,
        emit_js=lambda _s: None,
        on_finish=finished.append,
        on_minimize=lambda: events.append("minimize"),
        on_open_settings=lambda: events.append("settings"),
    )
    bridge.minimize()
    assert events == ["minimize"]
    bridge.open_settings()
    assert events == ["minimize", "settings"]
    assert len(finished) == 1
    assert finished[0].cancelled is True


def test_settings_bridge_unified_mode_hot_reloads_and_actions(tmp_path: Path) -> None:
    cfg = load_config(environ={})
    store = InMemorySecretStore({"GEMINI_API_KEY": "super-secret"})
    events: list[str] = []
    paused = {"value": False}
    closed: list[bool] = []
    settings_file = tmp_path / "settings.json"

    bridge = SettingsBridge(
        config=cfg,
        secret_store=store,
        settings_path=settings_file,
        config_path=None,
        on_close=closed.append,
        unified_mode=True,
        get_app_status=lambda: {"ready": True, "paused": paused["value"], "llm_provider": "gemini"},
        on_saved=lambda _updated: (events.append("reloaded"), {"ready": True})[1],
        on_toggle_pause=lambda: (paused.__setitem__("value", not paused["value"]), paused["value"])[1],
        on_open_command_bar=lambda _sample=None: events.append("cmdbar"),
        on_undo=lambda: events.append("undo"),
        on_refine_scratchpad=lambda text, cmd: {"ok": True, "output": f"{cmd}:{text}"},
        on_quit=lambda: events.append("quit"),
    )

    state = bridge.get_initial_state()
    assert state["unified_mode"] is True
    assert state["app_status"]["ready"] is True

    res = bridge.save({"silence_timeout_s": "1.2", "input_device_index": "2"})
    assert res["ok"] is True
    assert res["reloaded"] is True
    assert closed == []
    assert "reloaded" in events
    assert '"input_device_index": 2' in settings_file.read_text(encoding="utf-8")
    assert bridge.test_microphone("not-a-number")["ok"] is False

    toggled = bridge.toggle_pause()
    assert toggled["paused"] is True
    assert bridge.refine_scratchpad("hi", "polish") == {"ok": True, "output": "polish:hi"}
    bridge.open_command_bar()
    bridge.undo_last()
    bridge.quit_app()
    assert events == ["reloaded", "cmdbar", "undo", "quit"]
