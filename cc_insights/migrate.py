"""Convert data files from the older German-key format into the cc-insights format."""

import re

KEY_MAP: dict[str, str] = {
    "tools": "tools",
    "heatmap": "heatmap",
    "tokens": "tokens",
    "sitzungen": "sessions",
    "tage": "days",
    "modelle": "models",
    "fehler": "errors",
    "abgelehnt": "rejected",
    "abbrueche": "interrupts",
    "bash": "bash",
    "dateien": "files",
    "endungen": "extensions",
    "skills": "skills",
    "mcp": "mcp",
    "zeichen": "chars",
    "tag_nachrichten": "messages_per_day",
    "antwortzeit": "response_time",
    "projekt_minuten": "project_minutes",
    "laengste": "longest_session",
    "zeilen": "lines",
    "commits": "commits",
    "subagent_tokens": "subagent_tokens",
    "komprimierungen": "compactions",
    "fehler_tools": "tool_errors",
    "ablehnung_tools": "tool_rejections",
    "wiederholt": "repeated_errors",
    "versionen": "versions",
    "kosten": "cost",
    "kosten_projekt": "cost_per_project",
}
"""Old (German) field name -> new field name. Values keep their shape."""

_OLD_WEEK = re.compile(r"^(\d{4})-KW(\d{2})$")


def week_key(old_key: str) -> str:
    """Turn ``"2026-KW50"`` into ``"2026-W50"``; other keys stay unchanged."""
    match = _OLD_WEEK.match(old_key)
    return f"{match[1]}-W{match[2]}" if match else old_key


def convert_week(week: dict) -> dict:
    """Rename the fields of one week. Unknown fields are kept as they are."""
    return {KEY_MAP.get(key, key): value for key, value in week.items()}


def convert(old: dict) -> dict:
    """Convert all weeks of an old data file, sorted by week key."""
    return dict(sorted((week_key(key), convert_week(week)) for key, week in old.items()))
