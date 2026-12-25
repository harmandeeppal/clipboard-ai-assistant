"""Module entry point for ``python -m clipboard_ai``."""

from __future__ import annotations

import sys

from clipboard_ai.app.cli import main

if __name__ == "__main__":
    sys.exit(main())
