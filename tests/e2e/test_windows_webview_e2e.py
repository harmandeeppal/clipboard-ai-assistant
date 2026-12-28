from __future__ import annotations

import os
import sys
import threading
import time
from typing import TYPE_CHECKING, Any

import pytest

from clipboard_ai.app.factory import build_offline_assistant
from clipboard_ai.app.live_runtime import LiveAppController
from clipboard_ai.config.loader import load_config
from clipboard_ai.config.secrets import InMemorySecretStore
from clipboard_ai.providers.mocks import InMemoryStatusSink
from clipboard_ai.providers.model_catalog import ModelOption
from clipboard_ai.ui.presets import DEFAULT_PRESETS
from clipboard_ai.ui.webview_command_bar import WebViewCommandPopup
from clipboard_ai.ui.webview_host import WebViewDesktopHost
from clipboard_ai.ui.webview_settings import SettingsBridge
from clipboard_ai.ui.win32_window import get_window_hwnd

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


class _NoopHotkeys:
    def register(self, _combo: str, _callback: Callable[[], None]) -> None:
        return None

    def unregister_all(self) -> None:
        return None


def _wait_until(predicate: Callable[[], bool], *, timeout_s: float = 8.0, interval_s: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return bool(predicate())


def _is_visible(window: Any) -> bool:
    return bool(window.native.Visible)


def _is_minimized(window: Any) -> bool:
    return str(window.native.WindowState) == "Minimized"


def _win_pos(window: Any) -> tuple[int, int]:
    loc = window.native.Location
    return (int(loc.X), int(loc.Y))


@pytest.mark.gui_e2e
@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("CLIPBOARD_AI_RUN_GUI_E2E") != "1",
    reason="Set CLIPBOARD_AI_RUN_GUI_E2E=1 on Windows to run real WebView2 GUI E2E tests.",
)
def test_unified_windows_webview_app_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_models = [
        ModelOption(id="gemini-3.5-flash-lite", label="Gemini 3.5 Flash Lite"),
        ModelOption(id="gemini-3.8-flash", label="Gemini 3.8 Flash"),
        ModelOption(id="gemini-4-hydrogen", label="Gemini 4 Hydrogen"),
    ]
    monkeypatch.setattr(
        "clipboard_ai.ui.webview_settings.list_gemini_models",
        lambda **_kw: (fake_models, "live"),
    )
    monkeypatch.setattr(
        "clipboard_ai.ui.webview_settings.list_ollama_models",
        lambda **_kw: ([], "fallback"),
    )

    test_key = "e2e-placeholder-api-key"
    settings_file = tmp_path / "settings.json"
    store = InMemorySecretStore({"GEMINI_API_KEY": test_key})

    def load_isolated(_path: Path | None = None):
        return load_config(
            environ={"GEMINI_API_KEY": test_key},
            user_settings_path=settings_file,
            secret_store=store,
        )

    stop_event = threading.Event()
    host = WebViewDesktopHost(stop_event=stop_event, title="Clipboard AI Assistant E2E")
    sink = InMemoryStatusSink()

    def build_offline(cfg, status_sink, _llm_ov, _stt_ov):
        assistant, _, _ = build_offline_assistant(cfg, status_sink=status_sink)
        return assistant

    runtime = LiveAppController(
        config=load_isolated(),
        status_sink=sink,
        hotkey_backend=_NoopHotkeys(),
        config_loader=load_isolated,
        assistant_builder=build_offline,
        popup_factory=lambda c, llm_n, stt_n: WebViewCommandPopup(
            title=c.ui.popup_title,
            width_px=696,
            height_px=516,
            auto_listen=False,
            provider_badge=f"{llm_n.title()} · {stt_n.title()}",
            host=host,
        ),
        on_needs_setup=lambda: host.show_main_window("providers"),
    )
    runtime.start()

    bridge = SettingsBridge(
        config=runtime.config,
        secret_store=store,
        settings_path=settings_file,
        config_path=None,
        unified_mode=True,
        get_config=lambda: runtime.config,
        get_app_status=runtime.get_status_summary,
        on_saved=lambda _cfg: runtime.reload_config(),
        on_toggle_pause=runtime.toggle_pause,
        on_open_command_bar=runtime.trigger_command_bar,
        on_undo=runtime.trigger_undo,
        on_refine_scratchpad=runtime.refine_scratchpad,
        on_minimize=host.minimize_main_window,
        on_close=lambda _saved: host.hide_main_window(),
        on_quit=stop_event.set,
    )
    host.attach_main_bridge(bridge, initial_section="home")

    failures: list[str] = []

    def runner() -> None:
        try:
            assert host._ready.wait(timeout=20.0), "WebView host did not become ready."
            main_win = host._main_window
            cmd_win = host._cmd_window
            hud_win = host._hud_window
            assert main_win is not None
            assert cmd_win is not None
            assert hud_win is not None

            # 1. Only main window visible on startup; overlays stay hidden once initial navigation settles.
            assert _wait_until(lambda: _is_visible(main_win), timeout_s=20.0), "Main window was not visible on startup."
            assert _wait_until(lambda: not _is_visible(cmd_win)), "Command Bar should start hidden."
            assert _wait_until(lambda: not _is_visible(hud_win)), "HUD should start hidden."

            # 2. Chrome, keyring status, home tab, and mocked model dropdown.
            assert (get_window_hwnd(main_win) or 0) > 0, "Main window HWND invalid."
            assert not bool(main_win.native.TopMost), "Main window must not stay always-on-top."

            init_state = bridge.get_initial_state()
            assert init_state["has_gemini_api_key"] is True
            assert init_state["api_key_source"] == "keyring"
            assert test_key not in repr(init_state)

            assert _wait_until(
                lambda: (
                    main_win.evaluate_js("document.querySelector('.nav-item.active')?.getAttribute('data-section')")
                    == "home"
                )
            ), "Main window did not open on Home tab."

            assert _wait_until(
                lambda: (
                    int(main_win.evaluate_js("document.getElementById('gemini-model-select').options.length") or 0) >= 3
                )
            ), "Gemini model dropdown did not populate."

            # 3. Quick AI Test scratchpad runs end-to-end via JS click.
            main_win.evaluate_js("document.getElementById('btn-scratch-run').click()")
            assert _wait_until(
                lambda: (
                    "error" not in str(main_win.evaluate_js("document.getElementById('scratch-out').className") or "")
                    and str(main_win.evaluate_js("document.getElementById('scratch-out').textContent") or "").strip()
                    not in ("", "Thinking…", "Click Refine to verify your live AI connection.")
                )
            ), "Scratchpad refinement did not populate output."

            # 4. Save on Providers tab persists to tmp_path and hot-reloads without closing.
            main_win.evaluate_js("window.__clipboardSettings.switchSection('providers')")
            assert _wait_until(
                lambda: (
                    main_win.evaluate_js("document.querySelector('.nav-item.active')?.getAttribute('data-section')")
                    == "providers"
                )
            )
            main_win.evaluate_js("document.getElementById('btn-save').click()")
            assert _wait_until(
                lambda: (
                    "Saved & applied live!"
                    in str(main_win.evaluate_js("document.getElementById('footer-note').textContent") or "")
                )
            ), "Save did not hot-reload live."
            assert settings_file.is_file(), "Settings JSON was not persisted."
            assert test_key not in settings_file.read_text(encoding="utf-8")
            assert _is_visible(main_win), "Main window must stay open after live save."

            # 5. Minimize & restore main window.
            main_win.evaluate_js("document.getElementById('btn-minimize').click()")
            assert _wait_until(lambda: _is_minimized(main_win)), "Main window did not minimize."
            host.show_main_window("home")
            assert _wait_until(lambda: _is_visible(main_win) and not _is_minimized(main_win)), (
                "Main window did not restore."
            )

            # 6. Close (x) hides main window to tray; reopen brings it back.
            main_win.evaluate_js("document.getElementById('btn-close').click()")
            assert _wait_until(lambda: not _is_visible(main_win)), "Main window Close did not hide to tray."
            host.show_main_window("providers")
            assert _wait_until(lambda: _is_visible(main_win)), "Main window did not reopen."

            # 7. Command Bar opens on-screen, exposes 3 controls outside drag region, minimizes & closes cleanly.
            cmd_results: list[Any] = []
            cmd_thread = threading.Thread(
                target=lambda: cmd_results.append(
                    host.prompt_command_bar(
                        selected_text="hey pls send report asap",
                        provider_badge="Gemini · Gemini",
                        auto_listen=False,
                        presets=DEFAULT_PRESETS,
                        transcribe_once=None,
                        stream_preview=None,
                    )
                ),
                daemon=True,
            )
            cmd_thread.start()
            assert _wait_until(
                lambda: _is_visible(cmd_win) and _win_pos(cmd_win)[0] >= 0 and _win_pos(cmd_win)[1] >= 0
            ), "Command Bar did not appear on-screen."
            has_controls_js = (
                "Boolean(document.getElementById('btn-settings') && "
                "document.getElementById('btn-minimize') && "
                "document.getElementById('btn-close'))"
            )
            assert bool(cmd_win.evaluate_js(has_controls_js))
            assert not bool(
                cmd_win.evaluate_js("Boolean(document.getElementById('btn-close').closest('.pywebview-drag-region'))")
            )
            assert not bool(
                cmd_win.evaluate_js(
                    "Boolean(document.getElementById('btn-minimize').closest('.pywebview-drag-region'))"
                )
            )

            cmd_win.evaluate_js("document.getElementById('btn-minimize').click()")
            assert _wait_until(lambda: _is_minimized(cmd_win)), "Command Bar did not minimize."
            cmd_win.restore()
            assert _wait_until(lambda: not _is_minimized(cmd_win)), "Command Bar did not restore."

            cmd_win.evaluate_js("document.getElementById('btn-close').click()")
            cmd_thread.join(timeout=5.0)
            assert not cmd_thread.is_alive(), "prompt_command_bar did not unblock on close."
            assert _wait_until(lambda: not _is_visible(cmd_win)), "Command Bar did not hide on close."
            assert len(cmd_results) == 1
            assert cmd_results[0].cancelled is True

            # 8. Quit button cleanly exits entire app.
            main_win.evaluate_js("document.getElementById('btn-quit').click()")
            assert _wait_until(stop_event.is_set), "Quit button did not signal stop_event."
        except BaseException as exc:  # noqa: BLE001
            failures.append(repr(exc))
            stop_event.set()

    thread = threading.Thread(target=runner, daemon=True, name="gui-e2e-runner")
    thread.start()
    host.run_forever()
    runtime.shutdown()
    thread.join(timeout=5.0)
    assert not failures, f"Windows WebView2 GUI E2E failed: {failures}"


@pytest.mark.gui_e2e
@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("CLIPBOARD_AI_RUN_GUI_E2E") != "1",
    reason="Set CLIPBOARD_AI_RUN_GUI_E2E=1 on Windows to run real Win32 hotkey E2E tests.",
)
def test_win32_hotkey_backend_registers_fires_and_detects_conflicts() -> None:
    import ctypes
    from ctypes import wintypes

    from clipboard_ai.domain.errors import ClipboardAIError
    from clipboard_ai.platform.win32_hotkeys import Win32HotkeyBackend

    class _KeybdInput(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _InputUnion(ctypes.Union):
        _fields_ = [("ki", _KeybdInput), ("_pad", ctypes.c_byte * 32)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]

    user32 = getattr(ctypes, "windll").user32  # noqa: B009

    def _send_vk(vk: int, *, key_up: bool = False) -> None:
        inp = _Input(type=1)
        inp.u.ki = _KeybdInput(wVk=vk, wScan=0, dwFlags=(0x0002 if key_up else 0), time=0, dwExtraInfo=0)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_Input))

    primary = Win32HotkeyBackend(modifier_release_timeout_s=0.1)
    secondary = Win32HotkeyBackend(modifier_release_timeout_s=0.1)
    fired = threading.Event()
    try:
        # 1. Default app hotkeys register cleanly (unless another local app already owns one).
        primary.register("ctrl+alt+f9", fired.set)

        # 2. Conflict detection surfaces a clear ClipboardAIError.
        with pytest.raises(ClipboardAIError, match="already in use"):
            secondary.register("ctrl+alt+f9", lambda: None)

        # 3. Synthesized real Windows keystroke actually delivers WM_HOTKEY to the callback.
        _send_vk(0x11)  # Ctrl down
        _send_vk(0x12)  # Alt down
        _send_vk(0x78)  # F9 down
        time.sleep(0.03)
        _send_vk(0x78, key_up=True)
        _send_vk(0x12, key_up=True)
        _send_vk(0x11, key_up=True)
        assert fired.wait(timeout=3.0), "Real Win32 WM_HOTKEY callback did not fire."

        # 4. Unregistering releases the combo so a second backend can bind it cleanly.
        primary.unregister_all()
        secondary.register("ctrl+alt+f9", lambda: None)
        secondary.unregister_all()

        # 5. Confirm all 3 default app shortcuts parse cleanly and 3 test chords register/unregister.
        from clipboard_ai.platform.win32_hotkeys import parse_win32_hotkey

        for default_combo in ("ctrl+alt+p", "ctrl+alt+d", "ctrl+alt+right"):
            parse_win32_hotkey(default_combo)
        for test_combo in ("ctrl+alt+f7", "ctrl+alt+f8", "ctrl+alt+f9"):
            primary.register(test_combo, lambda: None)
        primary.unregister_all()
    finally:
        primary.close()
        secondary.close()


_EDITOR_SCRIPT = """
import json, queue, sys, threading, tkinter as tk
cmds = queue.Queue()
def _reader():
    for raw in sys.stdin:
        cmds.put(raw)
    cmds.put("")
threading.Thread(target=_reader, daemon=True).start()

root = tk.Tk()
root.title("Clipboard AI E2E Editor")
root.geometry("460x200+80+80")
root.attributes("-topmost", True)
box = tk.Text(root, font=("Consolas", 12), exportselection=True)
box.pack(fill="both", expand=True)
box.bind("<Control-a>", lambda _e: (box.tag_add("sel", "1.0", "end-1c"), "break")[1])
box.bind("<Control-A>", lambda _e: (box.tag_add("sel", "1.0", "end-1c"), "break")[1])
box.focus_force()

def poll():
    try:
        while True:
            line = cmds.get_nowait()
            if not line:
                root.destroy()
                return
            cmd = json.loads(line)
            op = cmd.get("op")
            if op == "set":
                box.delete("1.0", "end")
                box.insert("1.0", cmd["text"])
                root.lift()
                box.focus_force()
                if cmd.get("select_all"):
                    box.tag_add("sel", "1.0", "end-1c")
                else:
                    box.mark_set("insert", "end-1c")
                root.update_idletasks()
                print(json.dumps({"ok": True, "hwnd": root.winfo_id()}), flush=True)
            elif op == "get":
                print(json.dumps({"text": box.get("1.0", "end-1c")}), flush=True)
            elif op == "quit":
                root.destroy()
                return
    except queue.Empty:
        pass
    root.after(15, poll)

print(json.dumps({"ready": True, "hwnd": root.winfo_id()}), flush=True)
root.after(15, poll)
root.mainloop()
"""


@pytest.mark.gui_e2e
@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("CLIPBOARD_AI_RUN_GUI_E2E") != "1",
    reason="Set CLIPBOARD_AI_RUN_GUI_E2E=1 on Windows to run real 3-hotkey editor E2E tests.",
)
def test_all_three_hotkeys_end_to_end_in_real_editor() -> None:
    import ctypes
    import json
    import subprocess
    from ctypes import wintypes

    from clipboard_ai.app.assistant import ClipboardAssistant
    from clipboard_ai.platform.clipboard import SystemClipboardBackend
    from clipboard_ai.platform.win32_hotkeys import Win32HotkeyBackend
    from clipboard_ai.providers.mocks import MockAudioRecorder, MockLLMProvider, MockSTTProvider

    class _KeybdInput(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _InputUnion(ctypes.Union):
        _fields_ = [("ki", _KeybdInput), ("_pad", ctypes.c_byte * 32)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]

    user32 = getattr(ctypes, "windll").user32  # noqa: B009

    def _send_combo(*vks: int) -> None:
        for vk in vks:
            inp = _Input(type=1)
            inp.u.ki = _KeybdInput(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_Input))
        time.sleep(0.04)
        for vk in reversed(vks):
            inp = _Input(type=1)
            inp.u.ki = _KeybdInput(wVk=vk, wScan=0, dwFlags=2, time=0, dwExtraInfo=0)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_Input))

    editor = subprocess.Popen(  # noqa: S603 - launches current interpreter with inline test script
        [sys.executable, "-c", _EDITOR_SCRIPT],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert editor.stdin is not None
    assert editor.stdout is not None
    assert json.loads(editor.stdout.readline())["ready"] is True

    def _editor_cmd(payload: dict[str, Any]) -> dict[str, Any]:
        assert editor.stdin is not None
        assert editor.stdout is not None
        editor.stdin.write(json.dumps(payload) + "\n")
        editor.stdin.flush()
        return json.loads(editor.stdout.readline())

    stop_event = threading.Event()
    host = WebViewDesktopHost(stop_event=stop_event, title="Clipboard AI E2E")
    sink = InMemoryStatusSink()
    popup = WebViewCommandPopup(title="Clipboard AI E2E", auto_listen=True, provider_badge="Mock", host=host)
    assistant = ClipboardAssistant(
        llm=MockLLMProvider(),
        stt=MockSTTProvider(transcripts=["uppercase", "uppercase", "dictated text"]),
        recorder=MockAudioRecorder(),
        clipboard=SystemClipboardBackend(copy_retries=3, copy_delay_ms=100, paste_delay_ms=120),
        popup=popup,
        status_sink=sink,
        session_id="e2e-editor",
    )
    hotkeys = Win32HotkeyBackend(modifier_release_timeout_s=0.1)
    failures: list[str] = []

    def runner() -> None:
        try:
            assert host._ready.wait(timeout=20.0), "WebView host did not become ready."
            cmd_win = host._cmd_window
            assert cmd_win is not None
            assert _wait_until(lambda: not _is_visible(cmd_win), timeout_s=10.0), "Command Bar should start hidden."

            hotkeys.register(
                "ctrl+alt+f7",
                lambda: threading.Thread(target=assistant.refine_selection_with_popup, daemon=True).start(),
            )
            hotkeys.register(
                "ctrl+alt+f8",
                lambda: threading.Thread(target=assistant.refine_selection_by_voice, daemon=True).start(),
            )
            hotkeys.register(
                "ctrl+alt+f9",
                lambda: threading.Thread(target=assistant.dictate, daemon=True).start(),
            )

            # Use Win32 mouse click inside the editor window to guarantee real OS foreground focus.
            def _focus_editor(select_all: bool) -> None:
                hwnd = user32.FindWindowW(None, "Clipboard AI E2E Editor")
                if hwnd:
                    user32.SetForegroundWindow(hwnd)
                rect = wintypes.RECT()
                if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    cx = (rect.left + rect.right) // 2
                    cy = (rect.top + rect.bottom) // 2
                    user32.SetCursorPos(cx, cy)
                    user32.mouse_event(0x0002, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTDOWN
                    user32.mouse_event(0x0004, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTUP
                time.sleep(0.15)
                if select_all:
                    _send_combo(0x11, ord("A"))  # Ctrl+A
                else:
                    _send_combo(0x11, 0x23)  # Ctrl+End
                time.sleep(0.15)

            # 1. Command Bar hotkey: captures selection, voice auto-previews, Replace updates real editor!
            _editor_cmd({"op": "set", "text": "hey team pls send report", "select_all": False})
            _focus_editor(select_all=True)
            _send_combo(0x11, 0x12, 0x76)  # Ctrl+Alt+F7
            assert _wait_until(lambda: _is_visible(cmd_win), timeout_s=10.0), "Command Bar did not open."
            assert _wait_until(
                lambda: (
                    "HEY TEAM PLS SEND REPORT"
                    in str(cmd_win.evaluate_js("document.getElementById('card-body').textContent") or "")
                ),
                timeout_s=8.0,
            ), "Voice command did not auto-stream preview in Command Bar."
            cmd_win.evaluate_js("document.getElementById('btn-replace').click()")
            assert _wait_until(
                lambda: _editor_cmd({"op": "get"})["text"] == "HEY TEAM PLS SEND REPORT",
                timeout_s=8.0,
            ), f"Command Bar Replace did not update editor: {_editor_cmd({'op': 'get'})}"

            # 2. Voice Refine hotkey: transforms highlighted text directly in real editor!
            _editor_cmd({"op": "set", "text": "make me upper", "select_all": False})
            _focus_editor(select_all=True)
            _send_combo(0x11, 0x12, 0x77)  # Ctrl+Alt+F8
            assert _wait_until(
                lambda: _editor_cmd({"op": "get"})["text"] == "MAKE ME UPPER",
                timeout_s=8.0,
            ), f"Voice Refine did not update editor: {_editor_cmd({'op': 'get'})}"

            # 3. Voice Dictate hotkey: inserts dictated speech at cursor in real editor!
            _editor_cmd({"op": "set", "text": "Notes: ", "select_all": False})
            _focus_editor(select_all=False)
            _send_combo(0x11, 0x12, 0x78)  # Ctrl+Alt+F9
            assert _wait_until(
                lambda: _editor_cmd({"op": "get"})["text"] == "Notes: dictated text",
                timeout_s=8.0,
            ), f"Voice Dictate did not insert text into editor: {_editor_cmd({'op': 'get'})}"
        except BaseException as exc:  # noqa: BLE001
            failures.append(repr(exc))
        finally:
            stop_event.set()

    thread = threading.Thread(target=runner, daemon=True, name="e2e-editor-runner")
    thread.start()
    try:
        host.run_forever(start_hidden=True)
    finally:
        hotkeys.close()
        thread.join(timeout=5.0)
        try:
            if editor.stdin is not None:
                editor.stdin.write(json.dumps({"op": "quit"}) + "\n")
                editor.stdin.flush()
            editor.wait(timeout=3.0)
        except Exception:  # noqa: BLE001
            editor.kill()
    assert not failures, f"3-hotkey real editor E2E failed: {failures}"
