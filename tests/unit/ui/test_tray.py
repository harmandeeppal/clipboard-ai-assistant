from types import SimpleNamespace

from clipboard_ai.ui.tray import NullTrayController, SystemTrayController


def test_null_tray_controller_is_safe():
    tray = NullTrayController()
    tray.start()
    tray.notify("ready", "Ready")
    tray.stop()


def test_system_tray_lifecycle_and_callbacks():
    state = {"paused": False, "quit": False, "started": False, "stopped": False}

    class _FakeIcon:
        def __init__(self, **_kwargs):
            self.icon = _kwargs["icon"]
            self.title = _kwargs["title"]

        def run_detached(self):
            state["started"] = True

        def stop(self):
            state["stopped"] = True

    captured_items = []

    def make_item(label, action, **kwargs):
        item = (label, action, kwargs)
        captured_items.append(item)
        return item

    fake_pystray = SimpleNamespace(
        Icon=_FakeIcon,
        Menu=lambda *items: list(items),
        MenuItem=make_item,
    )
    fake_image = SimpleNamespace(new=lambda mode, size, color: (mode, size, color))
    fake_draw = SimpleNamespace(
        Draw=lambda _img: SimpleNamespace(
            ellipse=lambda *_a, **_k: None,
            rectangle=lambda *_a, **_k: None,
            rounded_rectangle=lambda *_a, **_k: None,
            polygon=lambda *_a, **_k: None,
        )
    )

    def toggle_pause() -> bool:
        state["paused"] = not state["paused"]
        return state["paused"]

    tray = SystemTrayController(
        title="Test Tray",
        on_open_app=lambda: state.__setitem__("opened", True),
        on_toggle_pause=toggle_pause,
        on_quit=lambda: state.__setitem__("quit", True),
        pystray_module=fake_pystray,
        pil_image_module=fake_image,
        pil_draw_module=fake_draw,
    )
    assert tray.start() is True
    assert state["started"] is True
    assert captured_items[0][0] == "Open Clipboard AI"
    assert captured_items[0][2].get("default") is True
    tray._handle_open_app()
    assert state["opened"] is True
    tray._handle_toggle_pause()
    assert state["paused"] is True
    tray._handle_quit()
    assert state["quit"] is True
    tray.notify("processing", "Refining")
    tray.stop()
    assert state["stopped"] is True
