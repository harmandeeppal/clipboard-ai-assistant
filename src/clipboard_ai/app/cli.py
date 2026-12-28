"""Command-line entry point for Clipboard AI Assistant."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from clipboard_ai.app.factory import build_live_assistant, build_offline_assistant
from clipboard_ai.app.live_runtime import LiveAppController
from clipboard_ai.app.logging_setup import configure_logging
from clipboard_ai.config.loader import load_config, validate_live_credentials
from clipboard_ai.config.secrets import KeyringSecretStore
from clipboard_ai.config.user_settings import default_user_settings_path
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import ActionStatus, PopupSubmission
from clipboard_ai.platform.hotkeys import KeyboardHotkeyBackend
from clipboard_ai.providers.mocks import InMemoryStatusSink
from clipboard_ai.ui.hud import CompositeStatusSink, FloatingStatusHUD, NullStatusHUD
from clipboard_ai.ui.settings_dialog import open_settings_dialog
from clipboard_ai.ui.tray import NullTrayController, SystemTrayController
from clipboard_ai.ui.webview_command_bar import WebViewCommandPopup
from clipboard_ai.ui.webview_host import WebViewDesktopHost, is_webview_available
from clipboard_ai.ui.webview_hud import WebViewStatusHUD
from clipboard_ai.ui.webview_settings import SettingsBridge

if TYPE_CHECKING:
    from collections.abc import Sequence

    from clipboard_ai.config.models import AppConfig

logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipboard-ai",
        description="Voice- and hotkey-driven desktop clipboard AI assistant.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to JSON configuration file.")
    parser.add_argument("--demo", action="store_true", help="Run an offline end-to-end demo using mocks.")
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Validate configuration schema and report credential readiness without API calls.",
    )
    parser.add_argument(
        "--refine-text",
        type=str,
        default=None,
        help="Refine text directly in headless mode (use '-' to read from stdin).",
    )
    parser.add_argument("--command", type=str, default=None, help="Instruction used with --refine-text.")
    parser.add_argument(
        "--provider",
        choices=("gemini", "ollama"),
        default=None,
        help="Override configured LLM provider for this run.",
    )
    parser.add_argument(
        "--stt-provider",
        choices=("gemini", "google", "whisper"),
        default=None,
        help="Override configured STT provider for this run.",
    )
    parser.add_argument("--mock", action="store_true", help="Use offline mock provider with --refine-text.")
    parser.add_argument("--no-tray", action="store_true", help="Disable system tray icon in live mode.")
    parser.add_argument("--no-hud", action="store_true", help="Disable floating status pill HUD in live mode.")
    parser.add_argument("--settings", action="store_true", help="Open the in-app Settings dialog and exit.")
    return parser


def _run_demo(config: AppConfig) -> int:
    sample_text = "hey team pls send the q3 report asap thanks!"
    assistant, clipboard, sink = build_offline_assistant(
        config,
        selected_text=sample_text,
        transcripts=["meeting notes captured offline", "make this more professional"],
        popup_submission=PopupSubmission(command="summarize in one sentence", cancelled=False, used_voice=False),
    )

    print("Clipboard AI Assistant — Offline Demo")
    print("=" * 42)
    dictation = assistant.dictate()
    print(f"1. Dictation       [{dictation.status.value}] -> {dictation.output_text!r}")

    clipboard.selected_text = sample_text
    voice_refine = assistant.refine_selection_by_voice()
    print(
        f"2. Voice Refine    [{voice_refine.status.value}] ({voice_refine.command!r}) -> {voice_refine.output_text!r}"
    )

    clipboard.selected_text = "First sentence is here. Second sentence adds detail."
    popup_refine = assistant.refine_selection_with_popup()
    print(
        f"3. Popup Refine    [{popup_refine.status.value}] ({popup_refine.command!r}) -> {popup_refine.output_text!r}"
    )

    assistant.toggle_paused()
    paused_attempt = assistant.dictate()
    assistant.toggle_paused()
    print(f"4. Pause Gate      [{paused_attempt.status.value}] -> {paused_attempt.message}")
    print(f"Status events recorded: {len(sink.events)}")
    print("=" * 42)

    all_ok = (
        dictation.status is ActionStatus.SUCCEEDED
        and voice_refine.status is ActionStatus.SUCCEEDED
        and popup_refine.status is ActionStatus.SUCCEEDED
        and paused_attempt.status is ActionStatus.PAUSED
    )
    return 0 if all_ok else 1


def _run_check_config(
    config: AppConfig,
    *,
    provider_override: str | None = None,
    stt_provider_override: str | None = None,
) -> int:
    active_provider = provider_override or config.llm_provider
    active_stt = stt_provider_override or config.stt_provider
    print(f"Config schema v{config.schema_version} valid.")
    print(f"Active LLM provider: {active_provider}")
    print(f"Active STT provider: {active_stt}")
    print(f"Gemini model: {config.gemini.model} ({config.gemini.base_url})")
    print(f"Ollama model: {config.ollama.model} ({config.ollama.base_url})")
    print(f"Whisper model: {config.whisper.model_size} ({config.whisper.device}/{config.whisper.compute_type})")
    print(
        f"Hotkeys: dictate={config.hotkeys.dictate}, "
        f"refine_voice={config.hotkeys.refine_voice}, "
        f"refine_popup={config.hotkeys.refine_popup}"
    )
    issues = validate_live_credentials(config)
    if issues:
        print("Live credential checks:")
        for issue in issues:
            print(f"  - {issue}")
        print("Offline --demo mode is ready with zero credentials.")
        return 0
    print("All live credentials appear configured.")
    return 0


def _run_headless_refine(
    config: AppConfig,
    *,
    text: str,
    command: str,
    use_mock: bool,
    provider_override: str | None = None,
) -> int:
    resolved_text = sys.stdin.read() if text == "-" else text
    if use_mock:
        assistant, _, _ = build_offline_assistant(config)
    else:
        assistant = build_live_assistant(
            config,
            status_sink=InMemoryStatusSink(),
            require_stt=False,
            provider_override=provider_override,
        )
    result = assistant.refine_text(text=resolved_text, command=command)
    if result.status is ActionStatus.SUCCEEDED and result.output_text is not None:
        print(result.output_text)
        return 0
    print(f"Error [{result.status.value}]: {result.message}", file=sys.stderr)
    return 1


def _run_live_daemon(
    config: AppConfig,
    *,
    config_path: Path | None = None,
    disable_tray: bool,
    disable_hud: bool = False,
    provider_override: str | None = None,
    stt_provider_override: str | None = None,
) -> int:
    stop_event = threading.Event()
    use_webview = is_webview_available()
    web_host = WebViewDesktopHost(stop_event=stop_event, title=config.ui.popup_title) if use_webview else None
    runtime_holder: list[LiveAppController] = []

    def request_shutdown() -> None:
        stop_event.set()

    def open_app(section: str = "home") -> None:
        if web_host is not None:
            threading.Thread(
                target=lambda: web_host.show_main_window(section),
                daemon=True,
                name="tray-open-app",
            ).start()

    def toggle_pause() -> bool:
        return runtime_holder[0].toggle_pause() if runtime_holder else False

    def open_popup() -> None:
        if runtime_holder:
            runtime_holder[0].trigger_command_bar()

    def undo_last() -> None:
        if runtime_holder:
            runtime_holder[0].trigger_undo()

    def open_settings() -> None:
        if web_host is not None:
            open_app("providers")
            return

        def _show() -> None:
            try:
                saved = open_settings_dialog(config=config, secret_store=KeyringSecretStore(), config_path=config_path)
                if saved and runtime_holder:
                    runtime_holder[0].reload_config()
            except ClipboardAIError as exc:
                logger.warning("Unable to open Settings dialog: %s", exc)

        threading.Thread(target=_show, daemon=True, name="tray-settings-worker").start()

    tray: SystemTrayController | NullTrayController
    if config.ui.tray_enabled and not disable_tray:
        tray = SystemTrayController(
            title=config.ui.popup_title,
            on_open_app=(lambda: open_app("home")) if web_host is not None else None,
            on_toggle_pause=toggle_pause,
            on_open_popup=open_popup,
            on_undo=undo_last,
            on_open_settings=open_settings,
            on_quit=request_shutdown,
        )
    else:
        tray = NullTrayController()

    hud: FloatingStatusHUD | WebViewStatusHUD | NullStatusHUD
    if disable_hud:
        hud = NullStatusHUD()
    elif web_host is not None:
        hud = WebViewStatusHUD(web_host)
    else:
        hud = FloatingStatusHUD()
    status_sink = CompositeStatusSink((tray, hud))

    def _popup_factory(cfg: AppConfig, llm_name: str, stt_name: str) -> WebViewCommandPopup | None:
        if web_host is None:
            return None
        return WebViewCommandPopup(
            title=cfg.ui.popup_title,
            width_px=max(cfg.ui.popup_width_px, 696),
            height_px=max(cfg.ui.popup_height_px, 516),
            auto_listen=cfg.ui.popup_auto_listen,
            provider_badge=f"{llm_name.title()} · {stt_name.title()}",
            host=web_host,
        )

    runtime = LiveAppController(
        config=config,
        status_sink=status_sink,
        config_path=config_path,
        provider_override=provider_override,
        stt_provider_override=stt_provider_override,
        popup_factory=_popup_factory,
        on_needs_setup=lambda: open_app("providers"),
    )
    runtime_holder.append(runtime)
    runtime.start()

    if web_host is not None:
        secret_store = KeyringSecretStore()
        main_bridge = SettingsBridge(
            config=runtime.config,
            secret_store=secret_store,
            settings_path=default_user_settings_path(),
            config_path=config_path,
            unified_mode=True,
            get_config=lambda: runtime.config,
            get_app_status=runtime.get_status_summary,
            on_saved=lambda _cfg: runtime.reload_config(),
            on_toggle_pause=runtime.toggle_pause,
            on_open_command_bar=runtime.trigger_command_bar,
            on_undo=runtime.trigger_undo,
            on_refine_scratchpad=runtime.refine_scratchpad,
            on_minimize=web_host.minimize_main_window,
            on_close=lambda _saved: web_host.hide_main_window(),
            on_quit=request_shutdown,
        )
        web_host.attach_main_bridge(main_bridge, initial_section="providers" if runtime.needs_setup else "home")

    def _signal_handler(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    if isinstance(tray, SystemTrayController):
        tray.start()
    hud.start()

    active_cfg = runtime.config
    print("Clipboard AI Assistant running.")
    print(f"  Dictate:       {active_cfg.hotkeys.dictate}")
    print(f"  Voice Refine:  {active_cfg.hotkeys.refine_voice}")
    print(f"  Popup Refine:  {active_cfg.hotkeys.refine_popup}")
    print("Closing the window minimizes to the system tray. Use Quit in the app or tray to exit.")

    try:
        if web_host is not None:
            web_host.run_forever()
        else:
            KeyboardHotkeyBackend().wait(stop_event)
    finally:
        runtime.shutdown()
        hud.stop()
        tray.stop()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and dispatch the requested assistant mode."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.refine_text is not None and not args.command:
        print("Error: --command is required when using --refine-text.", file=sys.stderr)
        return 2

    try:
        config = load_config(args.config)
        secrets = (config.gemini.api_key,) if config.gemini.api_key else ()
        configure_logging(config.logging.level, secrets=secrets)

        if args.demo:
            return _run_demo(config)
        if args.settings:
            open_settings_dialog(config=config, secret_store=KeyringSecretStore(), config_path=args.config)
            return 0
        if args.check_config:
            return _run_check_config(config, provider_override=args.provider, stt_provider_override=args.stt_provider)
        if args.refine_text is not None:
            return _run_headless_refine(
                config,
                text=args.refine_text,
                command=args.command,
                use_mock=args.mock,
                provider_override=args.provider,
            )
        return _run_live_daemon(
            config,
            config_path=args.config,
            disable_tray=args.no_tray,
            disable_hud=args.no_hud,
            provider_override=args.provider,
            stt_provider_override=args.stt_provider,
        )
    except ClipboardAIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
