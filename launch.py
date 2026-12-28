"""Thin launcher delegating to ``clipboard_ai.app.cli``."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    src_dir = Path(__file__).resolve().parent / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))


def _ensure_standard_streams() -> None:
    """Replace ``None`` stdio streams with ``os.devnull`` in windowless GUI builds."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - kept open for process lifetime
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - kept open for process lifetime


if __name__ == "__main__":
    _ensure_standard_streams()
    _ensure_src_on_path()
    try:
        from clipboard_ai.app.cli import main

        sys.exit(main())
    except ImportError as exc:
        print(f"Error importing clipboard_ai: {exc}", file=sys.stderr)
        print("Install the package into .venv with: pip install -e '.[all]'", file=sys.stderr)
        sys.exit(1)
