from clipboard_ai.ui.hud import CompositeStatusSink, NullStatusHUD


def test_null_hud_is_safe():
    hud = NullStatusHUD()
    assert hud.start() is True
    hud.notify("listening", "Listening...")
    hud.stop()


def test_composite_sink_fans_out_and_isolates_errors():
    seen: list[tuple[str, str]] = []

    class _BadSink:
        def notify(self, state: str, message: str) -> None:
            _ = (state, message)
            raise RuntimeError("boom")

    class _GoodSink:
        def notify(self, state: str, message: str) -> None:
            seen.append((state, message))

    composite = CompositeStatusSink((_BadSink(), _GoodSink()))
    composite.notify("processing", "Refining...")
    assert seen == [("processing", "Refining...")]
