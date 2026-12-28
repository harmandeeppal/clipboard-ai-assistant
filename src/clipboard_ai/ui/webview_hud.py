"""Floating pill status HUD adapter backed by the resident WebView2 host."""

from __future__ import annotations

import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class HudHost(Protocol):
    """Host capable of displaying transient status pill updates."""

    def notify_hud(self, state: str, message: str) -> None:
        """Display ``(state, message)`` on the floating pill HUD."""


class WebViewStatusHUD:
    """Thin ``StatusSink`` delegating updates to ``WebViewDesktopHost``."""

    def __init__(self, host: HudHost) -> None:
        self._host = host
        self._active = False

    def start(self) -> bool:
        """Mark the WebView status HUD ready."""
        self._active = True
        return True

    def stop(self) -> None:
        """Disable further status updates."""
        self._active = False

    def notify(self, state: str, message: str) -> None:
        """Forward non-blocking status notifications to the resident WebView host."""
        if not self._active:
            return
        try:
            self._host.notify_hud(state, message)
        except Exception:
            logger.debug("Ignoring WebView HUD notification error.", exc_info=True)
