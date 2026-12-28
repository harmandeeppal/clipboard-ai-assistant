"""Offline loader for bundled WebView2 HTML and CSS assets."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from clipboard_ai.domain.errors import ClipboardAIError

_SAFE_HTML_NAME = re.compile(r"^[a-z0-9_]+\.html$")
_TOKENS_PLACEHOLDER = "/*__INLINE_TOKENS_CSS__*/"


def web_assets_dir() -> Path:
    """Return the directory containing bundled HTML/CSS UI assets.

    Supports both editable/wheel installs and PyInstaller frozen bundles.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if isinstance(meipass, str) and meipass:
        bundled = Path(meipass) / "clipboard_ai" / "ui" / "web"
        if bundled.is_dir():
            return bundled
    return Path(__file__).resolve().parent / "web"


def app_icon_path() -> Path | None:
    """Return the bundled ``app_icon.ico`` path when present."""
    candidate = web_assets_dir() / "app_icon.ico"
    return candidate if candidate.is_file() else None


def load_web_document(name: str) -> str:
    """Load an HTML template with shared monochrome design tokens inlined.

    Inlining CSS keeps every WebView document completely self-contained with
    zero local HTTP server, zero external CDN requests, and strict offline CSP.

    Args:
        name: Safe basename such as ``command_bar.html``, ``settings.html``, or ``hud.html``.

    Returns:
        Self-contained HTML document text.

    Raises:
        ClipboardAIError: If ``name`` is invalid or an asset file is missing.
    """
    if not _SAFE_HTML_NAME.fullmatch(name):
        raise ClipboardAIError(f"Invalid web asset name: {name!r}")

    base = web_assets_dir().resolve()
    tokens_path = (base / "tokens.css").resolve()
    html_path = (base / name).resolve()

    if base not in html_path.parents or base not in tokens_path.parents:
        raise ClipboardAIError(f"Web asset path escapes bundle directory: {name!r}")
    if not tokens_path.is_file() or not html_path.is_file():
        raise ClipboardAIError(f"Missing bundled web UI asset: {name!r}")

    tokens_css = tokens_path.read_text(encoding="utf-8")
    template = html_path.read_text(encoding="utf-8")
    if _TOKENS_PLACEHOLDER not in template:
        raise ClipboardAIError(f"Web asset {name!r} is missing token stylesheet placeholder.")
    return template.replace(_TOKENS_PLACEHOLDER, tokens_css, 1)
