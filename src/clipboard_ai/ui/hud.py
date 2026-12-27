"""Floating status pill HUD and composite status fan-out sink."""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

    from clipboard_ai.domain.protocols import StatusSink

logger = logging.getLogger(__name__)

_HUD_COLORS = {
    "ready": "#22c55e",
    "listening": "#3b82f6",
    "processing": "#f59e0b",
    "paused": "#6b7280",
    "error": "#ef4444",
}


class CompositeStatusSink:
    """Fan out status notifications to multiple sinks (e.g. tray + floating HUD)."""

    def __init__(self, sinks: Sequence[StatusSink]) -> None:
        self._sinks = tuple(sinks)

    def notify(self, state: str, message: str) -> None:
        """Forward ``(state, message)`` to every registered sink."""
        for sink in self._sinks:
            try:
                sink.notify(state, message)
            except Exception:
                logger.debug("Ignoring status sink notification error.", exc_info=True)


class NullStatusHUD:
    """No-op floating HUD used in headless mode or when disabled."""

    def start(self) -> bool:
        """No-op start returning ``True``."""
        return True

    def stop(self) -> None:
        """No-op stop."""

    def notify(self, state: str, message: str) -> None:
        """Log status transitions at debug level."""
        logger.debug("HUD [%s]: %s", state, message)


class FloatingStatusHUD:
    """Borderless floating status pill displaying live assistant state.

    Runs its GUI loop on a dedicated daemon thread consuming updates from a
    thread-safe queue so worker threads never touch UI widgets directly.
    Auto-hides briefly after returning to ``ready`` state.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[str, str] | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._started = threading.Event()
        self._available = False

    def start(self) -> bool:
        """Start the floating HUD thread if a GUI display is available."""
        if self._thread is not None:
            return self._available
        self._started.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="status-hud")
        self._thread.start()
        self._started.wait(timeout=2.0)
        return self._available

    def stop(self) -> None:
        """Request shutdown of the floating HUD window."""
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def notify(self, state: str, message: str) -> None:
        """Queue a non-blocking status update for the HUD pill."""
        if self._available:
            self._queue.put((state, message))

    def _run_loop(self) -> None:
        try:
            import tkinter as tk
        except ImportError:
            self._started.set()
            return

        try:
            root = tk.Tk()
        except tk.TclError:
            self._started.set()
            return

        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg="#111827")
        with contextlib.suppress(tk.TclError):
            root.attributes("-alpha", 0.92)

        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        pill_w, pill_h = 260, 38
        pos_x = max(0, (screen_w - pill_w) // 2)
        pos_y = max(0, screen_h - 92)
        root.geometry(f"{pill_w}x{pill_h}+{pos_x}+{pos_y}")

        dot_var = tk.StringVar(value="●")
        text_var = tk.StringVar(value="Ready")

        frame = tk.Frame(root, bg="#111827", highlightbackground="#374151", highlightthickness=1)
        frame.pack(fill="both", expand=True)

        dot_label = tk.Label(frame, textvariable=dot_var, bg="#111827", fg="#22c55e", font=("Segoe UI", 12))
        dot_label.pack(side="left", padx=(12, 6))

        msg_label = tk.Label(frame, textvariable=text_var, bg="#111827", fg="#f9fafb", font=("Segoe UI", 9, "bold"))
        msg_label.pack(side="left", padx=(0, 12))

        root.withdraw()
        hide_after_id: list[Any] = [None]
        self._available = True
        self._started.set()

        def cancel_hide() -> None:
            if hide_after_id[0] is not None:
                root.after_cancel(hide_after_id[0])
                hide_after_id[0] = None

        def poll() -> None:
            try:
                while True:
                    item = self._queue.get_nowait()
                    if item is None:
                        root.destroy()
                        return
                    state, message = item
                    cancel_hide()
                    color = _HUD_COLORS.get(state, "#22c55e")
                    dot_label.configure(fg=color)
                    truncated = message if len(message) <= 30 else f"{message[:27]}..."
                    text_var.set(truncated)
                    root.deiconify()
                    if state in {"ready", "error", "paused"}:
                        delay_ms = 1400 if state == "ready" else 2200
                        hide_after_id[0] = root.after(delay_ms, root.withdraw)
            except queue.Empty:
                pass
            root.after(80, poll)

        root.after(80, poll)
        root.mainloop()
