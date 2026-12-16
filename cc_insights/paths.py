"""Default locations. Every path can be overridden with a CLI flag."""

from pathlib import Path

DEFAULT_SESSIONS_DIR = Path.home() / ".claude" / "projects"
"""Where Claude Code stores its session logs (``*.jsonl``)."""

_DATA_DIR = Path.home() / ".local" / "share" / "cc-insights"

DEFAULT_DATA_FILE = _DATA_DIR / "weeks.json"
"""Accumulated weekly statistics."""

DEFAULT_OUTPUT = _DATA_DIR / "dashboard.html"
"""Rendered HTML dashboard."""
