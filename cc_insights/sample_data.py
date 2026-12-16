"""Generate plausible, deterministic sample weeks for the demo dashboard.

Nothing here comes from real usage: all projects, files and numbers are made up.
The output has exactly the shape that ``analyze.read_sessions`` stores.
"""

import collections
import datetime as dt
import random

from .schema import empty_week, to_json, week_key

PROJECTS = {  # project -> (share of the work, typical files)
    "~/code/webshop": (0.40, ["src/cart.ts", "src/checkout.tsx", "src/api/orders.ts", "package.json",
                              "README.md"]),
    "~/code/api-server": (0.30, ["app/main.py", "app/config.py", "app/routes/users.py", "tests/test_users.py",
                                 "pyproject.toml"]),
    "~/code/data-notebooks": (0.18, ["sales.ipynb", "clean.py", "data/schema.sql"]),
    "~/code/portfolio": (0.12, ["index.html", "styles.css", "projects.md"]),
}
TOOL_MIX = {"Read": 30, "Bash": 24, "Edit": 18, "Grep": 9, "Write": 6, "Glob": 4, "TodoWrite": 3,
            "Agent": 2, "WebSearch": 1.2, "WebFetch": 0.8, "Skill": 0.8, "MCP": 1.2}
BASH_MIX = {"git": 30, "npm": 14, "pytest": 12, "ls": 10, "grep": 7, "python": 7, "cat": 5, "uv": 4,
            "head": 4, "docker": 2}
SKILLS = {"brainstorming": 3, "code-review": 2, "writing-plans": 1}
MCP_SERVERS = {"github": 3, "playwright": 2}
MODELS = {"claude-opus-5-5": 6, "claude-sonnet-5-5": 3, "claude-haiku-4-5": 1}
REPEATED = ["Bash: npm test", "Bash: pytest -q", "Edit: ~/code/webshop/src/cart.ts",
            "Read: ~/code/api-server/app/config.py"]
# Messages per hour of a working day (index = hour)
HOURS = [0, 0, 0, 0, 0, 0, 0, 1, 2, 6, 9, 10, 6, 7, 10, 10, 9, 8, 6, 3, 2, 3, 2, 1]


def pick(rng: random.Random, weights: dict, n: int) -> collections.Counter:
    """Draw ``n`` items according to ``weights``."""
    return collections.Counter(rng.choices(list(weights), list(weights.values()), k=n))


def _day_messages(rng: random.Random, day: dt.date, today: dt.date, trend: float) -> int:
    """Own messages typed on one day; the last week before ``today`` is always active."""
    weekend = day.weekday() >= 5
    if (today - day).days > 8 and rng.random() < (0.55 if weekend else 0.08):
        return 0
    base = rng.randint(4, 14) if weekend else rng.randint(22, 48)
    return max(1, round(base * trend))


def _week(rng: random.Random, monday: dt.date, today: dt.date, trend: float, index: int) -> dict:
    w = empty_week()
    projects = {p: share for p, (share, _) in PROJECTS.items()}

    for offset in range(7):
        day = monday + dt.timedelta(days=offset)
        if day > today:
            break
        n = _day_messages(rng, day, today, trend)
        if not n:
            continue
        w["days"].add(day.isoformat())
        w["messages_per_day"][day.isoformat()] = n
        hours = HOURS if day.weekday() < 5 else [h // 3 + (1 if 10 <= i <= 17 else 0) for i, h in enumerate(HOURS)]
        for hour in rng.choices(range(24), hours, k=n):
            w["heatmap"][f"{day.weekday()}-{hour}"] += 1
    messages = sum(w["heatmap"].values()) or 1
    w["chars"] = messages * rng.randint(140, 260)

    # Tools, files and shell commands scale with the number of messages
    w["tools"] = pick(rng, TOOL_MIX, messages * rng.randint(5, 7))
    w["bash"] = pick(rng, BASH_MIX, round(w["tools"]["Bash"] * 1.2))
    w["skills"] = pick(rng, SKILLS, w["tools"]["Skill"])
    w["mcp"] = pick(rng, MCP_SERVERS, w["tools"]["MCP"])
    for project in pick(rng, projects, w["tools"]["Read"] + w["tools"]["Edit"] + w["tools"]["Write"]).elements():
        name = rng.choice(PROJECTS[project][1])
        w["files"][f"{project}/{name}"] += 1
        w["extensions"]["." + name.rsplit(".", 1)[1]] += 1
    w["commits"] = max(1, w["bash"]["git"] // 4)

    # Sessions start in this week; ids are synthetic
    for n in range(max(2, messages // 18)):
        project = rng.choices(list(projects), list(projects.values()))[0]
        minutes = rng.randint(8, 95) if rng.random() < 0.85 else rng.randint(100, 210)
        w["sessions"][f"sample-{index:02d}-{n:02d}"] = minutes
        w["project_minutes"][project] += minutes
        w["versions"][f"2.1.{300 + index * 4 + rng.randint(0, 3)}"] += 1
        if not w["longest_session"] or minutes > w["longest_session"][0]:
            day = rng.choice(sorted(w["days"])) if w["days"] else monday.isoformat()
            w["longest_session"] = [minutes, project, day]

    # Tokens, lines and cost split over projects
    cost = max(5.0, min(40.0, messages * rng.uniform(0.09, 0.13)))
    for project, share in projects.items():
        share *= rng.uniform(0.7, 1.3)
        w["tokens"][project] = [round(messages * share * rng.randint(4000, 9000)),
                                round(messages * share * rng.randint(1000, 2500)),
                                round(messages * share * rng.randint(60000, 120000))]
        edits = w["tools"]["Edit"] * share
        w["lines"][project] = [round(edits * rng.randint(8, 16) + w["tools"]["Write"] * share * 40),
                               round(edits * rng.randint(3, 8))]
        w["cost_per_project"][project] = round(cost * share, 2)
    w["cost"] = round(sum(w["cost_per_project"].values()), 2)
    # Every tool call needs an API reply, plus replies that only contain text
    w["models"] = pick(rng, MODELS, round(sum(w["tools"].values()) * rng.uniform(1.1, 1.4)))
    w["subagent_tokens"] = w["tools"]["Agent"] * rng.randint(30000, 90000)
    w["response_time"] = rng.randint(18, 75)
    w["compactions"] = rng.randint(0, 4)

    # Quality: errors, rejections, interrupts
    w["tool_errors"] = collections.Counter({"Bash": rng.randint(4, 12), "Edit": rng.randint(1, 5),
                                            "Read": rng.randint(0, 3)})
    if w["mcp"]["playwright"]:
        w["tool_errors"]["mcp__playwright__browser_click"] = rng.randint(0, 2)
    w["tool_errors"] = +w["tool_errors"]
    w["errors"] = sum(w["tool_errors"].values())
    w["tool_rejections"] = pick(rng, {"Bash": 5, "Edit": 2, "Write": 1}, rng.randint(1, 5))
    w["rejected"] = sum(w["tool_rejections"].values())
    w["interrupts"] = rng.randint(1, 6)
    w["repeated_errors"] = collections.Counter({label: rng.randint(1, 3)
                                                for label in rng.sample(REPEATED, rng.randint(1, 2))})
    return to_json(w)


def generate(today: dt.date, n_weeks: int = 10, seed: int = 42) -> dict[str, dict]:
    """Return ``n_weeks`` sample weeks ending with the week of ``today``, keys sorted."""
    rng = random.Random(seed)
    this_monday = today - dt.timedelta(days=today.weekday())
    weeks = {}
    for i in range(n_weeks):
        monday = this_monday - dt.timedelta(weeks=n_weeks - 1 - i)
        trend = 0.75 + 0.5 * i / max(1, n_weeks - 1)  # mild growth over the weeks
        weeks[week_key(monday)] = _week(rng, monday, today, trend * rng.uniform(0.9, 1.1), i)
    return dict(sorted(weeks.items()))
