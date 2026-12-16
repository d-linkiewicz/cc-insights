"""Render the stored weekly statistics into a single, self-contained HTML dashboard.

The page loads nothing from the network; all data is embedded in the file.
"""

import collections
import datetime as dt
import json
from pathlib import Path

from .schema import week_key

TEMPLATE = Path(__file__).parent / "template.html"
TOOL_SERIES = 5  # the 5 most used tools on their own, the rest as "Other"
SAMPLE_BANNER = "<div class='banner'>Sample data – generated, not real usage.</div>"

# Per-week values that only exist in weeks stored after the analysis was extended
NEW_METRICS = ("cost", "lines_added", "lines_removed", "commits", "agents", "agent_tokens", "web",
               "compactions", "cache", "response", "msg_length", "per_day", "avg_session")


def label(key: str) -> str:
    """Short display label of a week key: ``"2026-W51"`` -> ``"W51"``."""
    return key.rsplit("-", 1)[-1]


def total(weeks: dict, field: str) -> collections.Counter:
    """Sum a counter field over several weeks; missing fields count as empty."""
    counter = collections.Counter()
    for week in weeks.values():
        counter.update(week.get(field) or {})
    return counter


def group_mcp(counter: collections.Counter) -> collections.Counter:
    """Group errors of ``mcp__server__tool`` under "MCP" – calls are only counted that way, too."""
    grouped = collections.Counter()
    for name, n in counter.items():
        grouped["MCP" if name.startswith("mcp__") else name] += n
    return grouped


def top(counter: collections.Counter, n: int) -> list[dict]:
    return [{"name": k, "value": v} for k, v in counter.most_common(n)]


def metrics(week: dict) -> dict:
    """Key figures of one week; values that cannot be computed are ``None``."""
    sessions = week.get("sessions") or {}
    tokens = week.get("tokens") or {}
    return {
        "sessions": len(sessions) if sessions else None,
        "hours": round(sum(sessions.values()) / 60, 1) if sessions else None,
        "longest": max(sessions.values()) if sessions else None,
        "messages": sum((week.get("heatmap") or {}).values()),
        "tools": sum((week.get("tools") or {}).values()),
        "tokens": round(sum(sum(t) for t in tokens.values()) / 1e6, 1),
        "errors": week.get("errors"),
        "rejected": week.get("rejected"),
        "interrupts": week.get("interrupts"),
        **new_metrics(week),
    }


def new_metrics(week: dict) -> dict:
    """Values stored only by the extended analysis – older weeks get ``None``."""
    if "chars" not in week:
        return dict.fromkeys(NEW_METRICS)
    tools = week.get("tools") or {}
    tokens = week.get("tokens") or {}
    lines = week.get("lines") or {}
    sessions = week.get("sessions") or {}
    per_day = week.get("messages_per_day") or {}
    messages = sum((week.get("heatmap") or {}).values())
    fresh = sum(t[0] for t in tokens.values())
    cached = sum(t[2] for t in tokens.values())
    return {
        "cost": round(week.get("cost") or 0),
        "lines_added": sum(n[0] for n in lines.values()),
        "lines_removed": sum(n[1] for n in lines.values()),
        "commits": week.get("commits", 0),
        "agents": tools.get("Agent", 0) + tools.get("Task", 0),
        "agent_tokens": round((week.get("subagent_tokens") or 0) / 1e6, 1),
        "web": tools.get("WebSearch", 0) + tools.get("WebFetch", 0),
        "compactions": week.get("compactions", 0),
        "cache": round(cached / (fresh + cached) * 100) if fresh + cached else None,
        "response": week.get("response_time"),
        "msg_length": (week.get("chars") or 0) // messages if messages else 0,
        "per_day": round(messages / len(per_day)) if per_day else 0,
        "avg_session": sum(sessions.values()) // len(sessions) if sessions else 0,
    }


def streak(weeks: dict, today: dt.date) -> tuple[int, int]:
    """Return (current, record) run of consecutive active days."""
    days = sorted({dt.date.fromisoformat(d) for w in weeks.values() for d in w.get("days") or []})
    if not days:
        return 0, 0
    record = run = 1
    for a, b in zip(days, days[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        record = max(record, run)
    active = set(days)
    current, day = 0, today if today in active else today - dt.timedelta(days=1)
    while day in active:
        current += 1
        day -= dt.timedelta(days=1)
    return current, record


def build_data(weeks: dict[str, dict], n_weeks: int = 8, today: dt.date | None = None) -> dict:
    """Build the JSON object the template reads."""
    today = today or dt.date.today()
    current_key = week_key(today)
    keys_all = sorted(weeks)
    keys = keys_all[-n_weeks:] if n_weeks > 0 else []
    chosen = {k: weeks[k] for k in keys}

    finished = [k for k in keys_all if k != current_key]
    comparison = None
    if len(finished) >= 2:
        comparison = {"previous": label(finished[-2]), "last": label(finished[-1]),
                      "a": metrics(weeks[finished[-2]]), "b": metrics(weeks[finished[-1]])}

    tools = total(chosen, "tools")
    names = [n for n, _ in tools.most_common(TOOL_SERIES)]
    stack = {n: [(chosen[k].get("tools") or {}).get(n, 0) for k in keys] for n in names}
    stack["Other"] = [sum((chosen[k].get("tools") or {}).values()) - sum(stack[n][i] for n in names)
                      for i, k in enumerate(keys)]

    heat = total(chosen, "heatmap")
    projects = collections.Counter()
    for week in chosen.values():
        for project, t in (week.get("tokens") or {}).items():
            projects[project] += sum(t)

    def per_week(field: str, n: int = 8) -> list[dict]:
        counter = total(chosen, field)
        return [{"name": name, "values": [(chosen[k].get(field) or {}).get(name, 0) for k in keys], "sum": v}
                for name, v in counter.most_common(n)]

    new = {k: w for k, w in chosen.items() if "chars" in w}
    day_counts = total(weeks, "messages_per_day")
    last_days = [today - dt.timedelta(days=i) for i in range(27, -1, -1)]

    lines = collections.Counter()
    for week in new.values():
        for project, (added, removed) in (week.get("lines") or {}).items():
            lines[project] += added + removed
    errors, calls = group_mcp(total(new, "tool_errors")), total(new, "tools")
    rates = []
    for name, n in errors.most_common(8):
        base = calls.get(name) or n
        rates.append({"name": f"{name} ({n} of {base})", "value": round(n / base * 100, 1)})
    longest = max((w["longest_session"] for w in new.values() if w.get("longest_session")), default=None)

    current, record = streak(weeks, today)
    return {
        "generated": f"{dt.datetime.now():%Y-%m-%d %H:%M}",
        "weeks": [label(k) for k in keys],
        "current_week": label(current_key),
        "per_week": [metrics(chosen[k]) for k in keys],
        "comparison": comparison,
        "streak": {"current": current, "record": record,
                   "days": len({d for w in weeks.values() for d in w.get("days") or []})},
        "tool_stack": [{"name": n, "values": v} for n, v in stack.items()],
        "heatmap": [[heat.get(f"{d}-{h}", 0) for h in range(24)] for d in range(7)],
        "bash": top(total(chosen, "bash"), 10),
        "extensions": top(total(chosen, "extensions"), 8),
        "files": top(total(chosen, "files"), 10),
        "models": top(total(chosen, "models"), 6),
        "projects": [{"name": k, "value": round(v / 1e6, 1)} for k, v in projects.most_common(8)],
        "skills": per_week("skills"),
        "mcp": per_week("mcp"),
        # stored only by the extended analysis
        "days": [{"name": f"{d:%m-%d}", "value": day_counts.get(d.isoformat(), 0)} for d in last_days],
        "longest_session": longest,
        "project_hours": [{"name": k, "value": round(v / 60, 1)}
                          for k, v in total(new, "project_minutes").most_common(8)],
        "lines_per_project": top(lines, 8),
        "error_rate": rates,
        "rejected_tools": top(total(new, "tool_rejections"), 5),
        "repeated_errors": [{"name": k, "value": v + 1} for k, v in total(new, "repeated_errors").most_common(5)],
        "cost_per_project": [{"name": k, "value": round(v, 2)}
                             for k, v in total(new, "cost_per_project").most_common(8)],
        "versions": per_week("versions", 6),
    }


def render(weeks: dict, out: Path, *, n_weeks: int = 8, sample: bool = False,
           today: dt.date | None = None) -> Path:
    """Write the dashboard HTML to ``out`` and return the path."""
    data = build_data(weeks, n_weeks, today)
    template = TEMPLATE.read_text(encoding="utf-8")
    if not data["weeks"]:
        # Without data only a notice instead of empty charts (the template head provides colors and fonts)
        page = template.split("<body>")[0] + (
            "<body><main><header><h1>Claude Code insights</h1>"
            f"<div class='sub'>Generated {data['generated']}</div></header>"
            "<section class='card' style='margin-top:16px'><h2>No data yet</h2>"
            "<p class='sub'>There are no session logs and no stored weeks yet. "
            "Use Claude Code for a while, run <code>cc-insights analyze</code>, and the charts appear here.</p>"
            "</section></main></body></html>")
    else:
        # Escape every "<" so file names cannot end the <script> element or open "<!--"
        page = template.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    if sample:
        page = page.replace("<main>", "<main>" + SAMPLE_BANNER, 1)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
