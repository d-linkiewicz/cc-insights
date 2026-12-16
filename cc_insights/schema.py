"""Shape of one week of statistics and helpers to key and serialize it."""

import collections
import datetime

FIELDS: tuple[str, ...] = (
    "tools",
    "heatmap",
    "tokens",
    "sessions",
    "days",
    "models",
    "errors",
    "rejected",
    "interrupts",
    "bash",
    "files",
    "extensions",
    "skills",
    "mcp",
    # Added later; older stored weeks may lack these fields.
    "chars",
    "messages_per_day",
    "response_time",
    "project_minutes",
    "longest_session",
    "lines",
    "commits",
    "subagent_tokens",
    "compactions",
    "tool_errors",
    "tool_rejections",
    "repeated_errors",
    "versions",
    "cost",
    "cost_per_project",
)


def empty_week() -> dict:
    """Return a fresh, empty week with every field in ``FIELDS``."""
    counter = collections.Counter
    return {
        "tools": counter(),
        "heatmap": counter(),
        # model -> [input, output, cache] tokens
        "tokens": collections.defaultdict(lambda: [0, 0, 0]),
        "sessions": {},
        "days": set(),
        "models": counter(),
        "errors": 0,
        "rejected": 0,
        "interrupts": 0,
        "bash": counter(),
        "files": counter(),
        "extensions": counter(),
        "skills": counter(),
        "mcp": counter(),
        "chars": 0,
        "messages_per_day": counter(),
        "response_time": None,
        "project_minutes": counter(),
        "longest_session": None,
        # extension -> [added, removed] lines
        "lines": collections.defaultdict(lambda: [0, 0]),
        "commits": 0,
        "subagent_tokens": 0,
        "compactions": 0,
        "tool_errors": counter(),
        "tool_rejections": counter(),
        "repeated_errors": counter(),
        "versions": counter(),
        "cost": 0.0,
        "cost_per_project": counter(),
    }


def week_key(d: datetime.date | datetime.datetime) -> str:
    """Return the ISO week key of a date, e.g. ``"2026-W50"``."""
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def to_json(week: dict) -> dict:
    """Convert a week into JSON-ready values: sets become sorted lists, dict subclasses plain dicts."""
    return {
        key: sorted(value) if isinstance(value, set) else (dict(value) if isinstance(value, dict) else value)
        for key, value in week.items()
    }
