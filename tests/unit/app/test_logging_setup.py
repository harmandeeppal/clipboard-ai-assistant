import logging

from clipboard_ai.app.logging_setup import ContextFilter, SecretRedactingFilter, bind_action_context, set_session_id


def test_secret_redacting_filter_scrubs_message_and_args():
    sample_value = "super-sensitive-placeholder-99"
    filt = SecretRedactingFilter(secrets=(sample_value,))
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="url=https://example.com?key=%s hdr=x-goog-api-key: %s auth=Bearer %s key=%s",
        args=("AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ12345", "hdrval", "tok12345", sample_value),
        exc_info=None,
    )
    assert filt.filter(record) is True
    rendered = record.getMessage()
    assert "AIzaSy" not in rendered
    assert "hdrval" not in rendered
    assert "tok12345" not in rendered
    assert sample_value not in rendered
    assert rendered.count("[REDACTED]") >= 4


def test_context_filter_binds_session_and_action_ids():
    set_session_id("sess-42")
    filt = ContextFilter()
    with bind_action_context("act-99"):
        record = logging.LogRecord("t", logging.INFO, __file__, 1, "hi", (), None)
        filt.filter(record)
        assert record.session_id == "sess-42"
        assert record.action_id == "act-99"

    outside = logging.LogRecord("t", logging.INFO, __file__, 1, "hi", (), None)
    filt.filter(outside)
    assert outside.action_id == "-"


def test_bind_action_context_propagates_session_id_in_worker_thread():
    import threading

    seen: dict[str, str] = {}
    filt = ContextFilter()

    def worker() -> None:
        with bind_action_context("act-worker", session_id="worker-sess"):
            record = logging.LogRecord("t", logging.INFO, __file__, 1, "hi", (), None)
            filt.filter(record)
            seen["session_id"] = record.session_id
            seen["action_id"] = record.action_id

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=2.0)
    assert seen == {"session_id": "worker-sess", "action_id": "act-worker"}


def test_configure_logging_handles_none_stderr_in_windowless_mode(monkeypatch):
    import sys

    from clipboard_ai.app.logging_setup import configure_logging

    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level
    try:
        monkeypatch.setattr(sys, "stderr", None)
        configure_logging("INFO", secrets=("dummy-secret-val",))
        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0], logging.NullHandler)
        logging.getLogger(__name__).info("safe in windowless mode")
    finally:
        root.handlers[:] = previous_handlers
        root.setLevel(previous_level)


def test_configure_logging_redacts_secrets_in_rotating_file(tmp_path):
    from clipboard_ai.app.logging_setup import configure_logging

    log_file = tmp_path / "logs" / "app.log"
    placeholder_val = "super-private-token-42"
    root = logging.getLogger()
    previous_handlers = list(root.handlers)
    previous_level = root.level
    try:
        configure_logging("INFO", secrets=(placeholder_val,), log_file=log_file)
        logging.getLogger(__name__).info("loaded key=%s", placeholder_val)
        for handler in root.handlers:
            handler.flush()
            handler.close()
        text = log_file.read_text(encoding="utf-8")
        assert placeholder_val not in text
        assert "[REDACTED]" in text
    finally:
        root.handlers[:] = previous_handlers
        root.setLevel(previous_level)
