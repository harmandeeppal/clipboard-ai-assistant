"""System tray icon controller with lazy optional imports and null fallback."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

_STATE_COLORS = {
    "ready": "#27ae60",
    "listening": "#3498db",
    "processing": "#f39c12",
    "paused": "#7f8c8d",
    "error": "#e74c3c",
}


class NullTrayController:
    """No-op tray controller used in headless mode or when tray deps are absent."""

    def start(self) -> None:
        """No-op start."""

    def stop(self) -> None:
        """No-op stop."""

    def notify(self, state: str, message: str) -> None:
        """Log status transitions at debug level."""
        logger.debug("Tray status [%s]: %s", state, message)


class SystemTrayController:
    """System tray icon wrapper backed by ``pystray`` and ``Pillow``.

    Args:
        title: Tray icon title and tooltip prefix.
        on_toggle_pause: Callback toggling assistant pause state; returns new paused bool.
        on_open_popup: Optional callback opening the refinement popup.
        on_quit: Callback initiating graceful application shutdown.
        pystray_module: Optional replacement module for testing.
        pil_image_module: Optional replacement ``PIL.Image`` module for testing.
        pil_draw_module: Optional replacement ``PIL.ImageDraw`` module for testing.
    """

    def __init__(
        self,
        *,
        title: str = "Clipboard AI Assistant",
        on_toggle_pause: Callable[[], bool],
        on_quit: Callable[[], None],
        on_open_app: Callable[[], None] | None = None,
        on_open_popup: Callable[[], None] | None = None,
        on_undo: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        pystray_module: object | None = None,
        pil_image_module: object | None = None,
        pil_draw_module: object | None = None,
    ) -> None:
        self._title = title
        self._on_toggle_pause = on_toggle_pause
        self._on_open_app = on_open_app
        self._on_open_popup = on_open_popup
        self._on_undo = on_undo
        self._on_open_settings = on_open_settings
        self._on_quit = on_quit
        self._pystray: Any = pystray_module
        self._pil_image: Any = pil_image_module
        self._pil_draw: Any = pil_draw_module
        self._icon: Any | None = None
        self._paused = False

    def _load_modules(self) -> tuple[Any, Any, Any]:
        if self._pystray is None or self._pil_image is None or self._pil_draw is None:
            import pystray
            from PIL import Image, ImageDraw

            self._pystray = self._pystray or pystray
            self._pil_image = self._pil_image or Image
            self._pil_draw = self._pil_draw or ImageDraw
        return self._pystray, self._pil_image, self._pil_draw

    def _build_icon_image(self, color: str) -> object:
        _, pil_image, pil_draw = self._load_modules()
        image = pil_image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = pil_draw.Draw(image)
        draw.rounded_rectangle((4, 4, 60, 60), radius=15, fill="#181c28", outline="#525a6e", width=2)
        spark = [
            (32, 13),
            (37, 27),
            (51, 32),
            (37, 37),
            (32, 51),
            (27, 37),
            (13, 32),
            (27, 27),
        ]
        draw.polygon(spark, fill="#f7f8fc")
        draw.ellipse((43, 43, 60, 60), fill=color, outline="#181c28", width=2)
        return image

    def _handle_toggle_pause(self, _icon: object = None, _item: object = None) -> None:
        self._paused = self._on_toggle_pause()
        self.notify("paused" if self._paused else "ready", "Paused" if self._paused else "Ready")

    def _handle_open_popup(self, _icon: object = None, _item: object = None) -> None:
        if self._on_open_popup is not None:
            self._on_open_popup()

    def _handle_open_app(self, _icon: object = None, _item: object = None) -> None:
        if self._on_open_app is not None:
            self._on_open_app()

    def _handle_undo(self, _icon: object = None, _item: object = None) -> None:
        if self._on_undo is not None:
            self._on_undo()

    def _handle_open_settings(self, _icon: object = None, _item: object = None) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def _handle_quit(self, _icon: object = None, _item: object = None) -> None:
        self._on_quit()

    def start(self) -> bool:
        """Start the system tray icon in a detached background thread.

        Returns:
            ``True`` if the tray started, or ``False`` if optional dependencies
            are unavailable or the platform cannot create a tray icon.
        """
        try:
            pystray, _, _ = self._load_modules()
            items = []
            if self._on_open_app is not None:
                items.append(pystray.MenuItem("Open Clipboard AI", self._handle_open_app, default=True))
            items.append(
                pystray.MenuItem(
                    lambda _item: "Resume" if self._paused else "Pause",
                    self._handle_toggle_pause,
                )
            )
            if self._on_open_popup is not None:
                items.append(pystray.MenuItem("Open Command Bar", self._handle_open_popup))
            if self._on_undo is not None:
                items.append(pystray.MenuItem("Undo Last Refinement", self._handle_undo))
            if self._on_open_settings is not None:
                items.append(pystray.MenuItem("Settings...", self._handle_open_settings))
            items.append(pystray.MenuItem("Quit", self._handle_quit))
            menu = pystray.Menu(*items)
            self._icon = pystray.Icon(
                name="clipboard_ai_assistant",
                icon=self._build_icon_image(_STATE_COLORS["ready"]),
                title=f"{self._title} — Ready",
                menu=menu,
            )
            self._icon.run_detached()
            return True
        except Exception as exc:  # noqa: BLE001 - Tray backends vary widely across OS/headless environments.
            logger.warning("System tray disabled: %s", exc)
            self._icon = None
            return False

    def stop(self) -> None:
        """Stop and remove the system tray icon if running."""
        if self._icon is None:
            return
        try:
            self._icon.stop()
        except Exception:
            logger.debug("Ignoring error stopping system tray.", exc_info=True)
        finally:
            self._icon = None

    def notify(self, state: str, message: str) -> None:
        """Update icon colour and tooltip to reflect the latest assistant state."""
        if self._icon is None:
            return
        color = _STATE_COLORS.get(state, _STATE_COLORS["ready"])
        try:
            self._icon.icon = self._build_icon_image(color)
            self._icon.title = f"{self._title} — {message}"
        except Exception:
            logger.debug("Ignoring error updating tray icon.", exc_info=True)
