from clipboard_ai.app.cli import main


def test_cli_demo_exits_zero(capsys):
    code = main(["--demo"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Offline Demo" in out
    assert "Dictation" in out
    assert "Popup Refine" in out


def test_cli_check_config_exits_zero(capsys):
    code = main(["--check-config", "--stt-provider", "whisper"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Config schema v1 valid." in out
    assert "Active LLM provider:" in out
    assert "Active STT provider: whisper" in out
    assert "Ollama model:" in out


def test_cli_refine_text_mock_mode(capsys):
    code = main(["--refine-text", "hello world", "--command", "uppercase", "--mock", "--provider", "ollama"])
    out = capsys.readouterr().out.strip()
    assert code == 0
    assert out == "HELLO WORLD"


def test_cli_refine_text_requires_command(capsys):
    code = main(["--refine-text", "hello"])
    err = capsys.readouterr().err
    assert code == 2
    assert "--command is required" in err


def test_launcher_replaces_none_stdio_streams(monkeypatch):
    import sys
    from importlib import util
    from pathlib import Path

    launch_path = Path(__file__).resolve().parents[2] / "launch.py"
    spec = util.spec_from_file_location("clipboard_ai_launch_test", launch_path)
    assert spec is not None
    assert spec.loader is not None
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    module._ensure_standard_streams()
    try:
        assert sys.stdout is not None
        assert sys.stderr is not None
        sys.stdout.write("ok")
        sys.stderr.write("ok")
    finally:
        if sys.stdout is not None:
            sys.stdout.close()
        if sys.stderr is not None:
            sys.stderr.close()
