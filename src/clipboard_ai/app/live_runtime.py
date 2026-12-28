"""Live desktop runtime controller supporting graceful setup mode and hot-reload."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any, Protocol

from clipboard_ai.app.factory import build_live_assistant
from clipboard_ai.app.logging_setup import configure_logging
from clipboard_ai.config.loader import load_config
from clipboard_ai.domain.errors import ClipboardAIError
from clipboard_ai.domain.models import ActionStatus
from clipboard_ai.platform.hotkeys import create_hotkey_backend

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from clipboard_ai.app.assistant import ClipboardAssistant
    from clipboard_ai.config.models import AppConfig
    from clipboard_ai.domain.protocols import StatusSink

logger = logging.getLogger(__name__)


class HotkeyRegistrar(Protocol):
    """Minimal hotkey registration interface for live runtime and tests."""

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        """Bind ``combo`` to ``callback``."""

    def unregister_all(self) -> None:
        """Remove all registered hotkey bindings."""


class LiveAppController:
    """Owns active ``AppConfig``, ``ClipboardAssistant``, and global hotkeys.

    Allows the unified desktop window to start cleanly even when an API key is
    missing (routing users straight to the Providers tab instead of crashing)
    and hot-reload providers, models, and hotkeys immediately upon Save.
    """

    def __init__(
        self,
        *,
        config: AppConfig,
        status_sink: StatusSink,
        config_path: Path | None = None,
        provider_override: str | None = None,
        stt_provider_override: str | None = None,
        popup_factory: Callable[[AppConfig, str, str], Any] | None = None,
        on_needs_setup: Callable[[], None] | None = None,
        on_badge_changed: Callable[[str], None] | None = None,
        hotkey_backend: HotkeyRegistrar | None = None,
        config_loader: Callable[[Path | None], AppConfig] = load_config,
        assistant_builder: Callable[..., ClipboardAssistant] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._config = config
        self._config_path = config_path
        self._status_sink = status_sink
        self._provider_override = provider_override
        self._stt_provider_override = stt_provider_override
        self._popup_factory = popup_factory
        self._on_needs_setup = on_needs_setup
        self._on_badge_changed = on_badge_changed
        self._hotkeys: HotkeyRegistrar = hotkey_backend or create_hotkey_backend()
        self._config_loader = config_loader
        self._assistant_builder = assistant_builder
        self._assistant: ClipboardAssistant | None = None
        self._setup_error: str | None = None
        self._paused = False

    @property
    def config(self) -> AppConfig:
        """Return the currently active ``AppConfig``."""
        with self._lock:
            return self._config

    @property
    def setup_error(self) -> str | None:
        """Return the active setup error message, or ``None`` when ready."""
        with self._lock:
            return self._setup_error

    @property
    def needs_setup(self) -> bool:
        """Return ``True`` when credentials or provider setup are incomplete."""
        with self._lock:
            return self._assistant is None

    def _active_providers(self, cfg: AppConfig) -> tuple[str, str]:
        llm = (self._provider_override or cfg.llm_provider).strip().lower()
        stt = (self._stt_provider_override or cfg.stt_provider).strip().lower()
        return llm, stt

    def _build_assistant(self, cfg: AppConfig) -> ClipboardAssistant:
        llm_name, stt_name = self._active_providers(cfg)
        if self._assistant_builder is not None:
            return self._assistant_builder(
                cfg,
                self._status_sink,
                self._provider_override,
                self._stt_provider_override,
            )
        popup_override = self._popup_factory(cfg, llm_name, stt_name) if self._popup_factory is not None else None
        return build_live_assistant(
            cfg,
            status_sink=self._status_sink,
            require_stt=True,
            provider_override=self._provider_override,
            stt_provider_override=self._stt_provider_override,
            popup_override=popup_override,
        )

    def _register_hotkeys_locked(self, cfg: AppConfig) -> None:
        self._hotkeys.unregister_all()
        bindings = (
            (cfg.hotkeys.dictate, self.trigger_dictate),
            (cfg.hotkeys.refine_voice, self.trigger_voice_refine),
            (cfg.hotkeys.refine_popup, self.trigger_command_bar),
        )
        errors: list[str] = []
        for combo, handler in bindings:
            try:
                self._hotkeys.register(combo, handler)
            except ClipboardAIError as exc:
                logger.warning("Global hotkey registration failed for '%s': %s", combo, exc)
                errors.append(str(exc))
        if errors:
            combined = " ".join(errors)
            self._setup_error = f"{self._setup_error} {combined}".strip() if self._setup_error else combined

    def _sync_logging_secrets(self, cfg: AppConfig) -> None:
        secrets = (cfg.gemini.api_key,) if cfg.gemini.api_key else ()
        configure_logging(cfg.logging.level, secrets=secrets)

    def start(self) -> dict[str, Any]:
        """Build the initial assistant (if configured) and register global hotkeys."""
        with self._lock:
            self._apply_config_locked(self._config, reload_logging=False)
            return self.get_status_summary()

    def _apply_config_locked(self, cfg: AppConfig, *, reload_logging: bool) -> None:
        self._config = cfg
        if reload_logging:
            self._sync_logging_secrets(cfg)
        llm_name, stt_name = self._active_providers(cfg)
        if self._on_badge_changed is not None:
            self._on_badge_changed(f"{llm_name.title()} · {stt_name.title()}")

        try:
            assistant = self._build_assistant(cfg)
            if self._paused:
                assistant.toggle_paused()
            self._assistant = assistant
            self._setup_error = None
        except ClipboardAIError as exc:
            self._assistant = None
            self._setup_error = str(exc)
            logger.info("Setup required before live actions can run: %s", exc)

        self._register_hotkeys_locked(cfg)

    def reload_config(self) -> dict[str, Any]:
        """Reload configuration from disk/keyring, rebuild assistant, and rebind hotkeys."""
        with self._lock:
            updated = self._config_loader(self._config_path)
            self._apply_config_locked(updated, reload_logging=True)
            if self._assistant is not None:
                state = "paused" if self._paused else "ready"
                msg = "Paused" if self._paused else "Settings applied live"
                self._status_sink.notify(state, msg)
            else:
                self._status_sink.notify("error", self._setup_error or "Setup required")
            return self.get_status_summary()

    def get_status_summary(self) -> dict[str, Any]:
        """Return a non-sensitive snapshot of live runtime status for the UI."""
        with self._lock:
            cfg = self._config
            llm_name, stt_name = self._active_providers(cfg)
            active_model = cfg.gemini.model if llm_name == "gemini" else cfg.ollama.model
            return {
                "ready": self._assistant is not None,
                "paused": self._paused,
                "setup_error": self._setup_error,
                "llm_provider": llm_name,
                "stt_provider": stt_name,
                "model": active_model,
                "hotkeys": {
                    "dictate": cfg.hotkeys.dictate,
                    "refine_voice": cfg.hotkeys.refine_voice,
                    "refine_popup": cfg.hotkeys.refine_popup,
                    "stop_recording": cfg.hotkeys.stop_recording,
                },
            }

    def toggle_pause(self) -> bool:
        """Toggle paused state and return the updated boolean value."""
        with self._lock:
            if self._assistant is not None:
                self._paused = self._assistant.toggle_paused()
            else:
                self._paused = not self._paused
                self._status_sink.notify("paused" if self._paused else "ready", "Paused" if self._paused else "Ready")
            return self._paused

    def _run_action(self, name: str, action_fn: Callable[[ClipboardAssistant], object]) -> None:
        with self._lock:
            assistant = self._assistant
            err = self._setup_error
        if assistant is None:
            self._status_sink.notify("error", err or "Configure an AI provider in Settings.")
            if self._on_needs_setup is not None:
                self._on_needs_setup()
            return
        threading.Thread(target=lambda: action_fn(assistant), daemon=True, name=name).start()

    def trigger_dictate(self) -> None:
        """Launch hands-free voice dictation on a daemon thread."""
        self._run_action("hotkey-dictate", lambda a: a.dictate())

    def trigger_voice_refine(self) -> None:
        """Launch hands-free voice refinement on a daemon thread."""
        self._run_action("hotkey-refine-voice", lambda a: a.refine_selection_by_voice())

    def trigger_command_bar(self, sample_text: str | None = None) -> None:
        """Launch the floating Spotlight command bar on a daemon thread."""
        if sample_text is not None and sample_text.strip():
            text = sample_text.strip()
            self._run_action("hotkey-popup-worker", lambda a: a.refine_selection_with_popup(selected_override=text))
        else:
            self._run_action("hotkey-popup-worker", lambda a: a.refine_selection_with_popup())

    def trigger_undo(self) -> None:
        """Undo the most recent clipboard replacement on a daemon thread."""
        self._run_action("tray-undo-worker", lambda a: a.undo_last_refinement())

    def refine_scratchpad(self, text: str, command: str) -> dict[str, Any]:
        """Run an in-memory text refinement from the Home tab without touching clipboard/disk."""
        with self._lock:
            assistant = self._assistant
            err = self._setup_error
        if assistant is None:
            return {"ok": False, "error": err or "Save a valid AI provider configuration first."}
        if not text.strip():
            return {"ok": False, "error": "Enter some sample text to test."}
        if not command.strip():
            return {"ok": False, "error": "Enter an instruction (for example: make it more professional)."}
        result = assistant.refine_text(text=text, command=command)
        if result.status is ActionStatus.SUCCEEDED and result.output_text is not None:
            return {"ok": True, "output": result.output_text, "elapsed_ms": result.latency_ms}
        return {"ok": False, "error": result.message or "Refinement failed."}

    def shutdown(self) -> None:
        """Unregister all active global hotkeys and release backend resources."""
        with self._lock:
            self._hotkeys.unregister_all()
            close_fn = getattr(self._hotkeys, "close", None)
            if callable(close_fn):
                close_fn()
