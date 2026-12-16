"""Read local Claude Code session logs and count statistics per ISO week.

The weekly numbers are merged into a JSON data file. This keeps the history
even after Claude Code deletes old session files (after about 30 days).
"""

import collections
import datetime as dt
import json
import re
from pathlib import Path

from .schema import empty_week, to_json, week_key

HOME = Path.home()
BREAK = dt.timedelta(minutes=30)  # longer gaps do not count as active time
REJECTED = ("The user doesn't want to proceed", "Permission for this action was denied")
FILE_TOOLS = {"Read", "Edit", "Write", "NotebookEdit"}
GIT_COMMIT = re.compile(r"\bgit\b[^|;&\n]*\bcommit\b")
SHELL_WORDS = {"cd", "env", "for", "while", "until", "if", "then", "else", "elif", "fi", "do", "done",
               "case", "esac", "in", "function", "return", "true", "false", "set", "export", "local", "sleep"}
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\s*\1\b", re.S)


# ---------- Reading ----------

def project_name(cwd):
    """Shorten a folder path to at most three levels below the home folder."""
    if not cwd:
        return "?"
    if "scratch-workspaces" in cwd:
        return "Claude app (scratch)"
    try:
        parts = Path(cwd).relative_to(HOME).parts
    except ValueError:
        return cwd
    return "~/" + "/".join(parts[:3]) if parts else "~"


def text_of(e):
    content = (e.get("message") or {}).get("content")
    if isinstance(content, list):
        content = "".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    return content if isinstance(content, str) else ""


def is_own_message(e):
    """True for messages you typed yourself (no tool results, subagents or system texts)."""
    if e.get("type") != "user" or e.get("isSidechain") or "toolUseResult" in e:
        return False
    content = text_of(e)
    return content.strip() != "" and not content.startswith("<") and not content.startswith("[Request interrupted")


def bash_commands(command):
    """First word of every sub-command, e.g. 'cd x && git status | head' -> ['git', 'head']."""
    commands = []
    command = HEREDOC.sub("", command or "")  # heredoc text is not a command
    for part in re.split(r"&&|\|\||;|\||\n|\$\(|`", command):
        words = [w for w in part.strip().lstrip("({!").split() if "=" not in w]  # skip leading VAR=value
        if words and words[0] not in SHELL_WORDS and re.match(r"^[\w./~-]+$", words[0]):
            commands.append(Path(words[0]).name)
    return commands


def short_path(path):
    try:
        return "~/" + str(Path(path).relative_to(HOME))
    except ValueError:
        return path


def active_minutes(times):
    times.sort()
    gaps = ((b - a) for a, b in zip(times, times[1:]) if b - a <= BREAK)
    return round(sum(gaps, dt.timedelta()).total_seconds() / 60)


def line_count(text):
    return len(text.splitlines()) if isinstance(text, str) and text else 0


def error_label(name, tool_input):
    """Short description of a tool call, used to detect repeated errors."""
    if name == "Bash":
        return "Bash: " + " ".join((tool_input.get("command") or "").replace(str(HOME), "~").split())[:70]
    path = (tool_input.get("file_path") or tool_input.get("notebook_path")
            or tool_input.get("url") or tool_input.get("pattern"))
    return f"{name}: {short_path(path)}" if path else name


def count_tool(w, part, project):
    name = part.get("name", "?")
    tool_input = part.get("input") or {}
    if name == "Edit":
        lines = w["lines"][project]
        lines[0] += line_count(tool_input.get("new_string"))
        lines[1] += line_count(tool_input.get("old_string"))
    elif name == "Write":
        w["lines"][project][0] += line_count(tool_input.get("content"))
    elif name == "Bash":
        w["commits"] += len(GIT_COMMIT.findall(tool_input.get("command") or ""))
    if name.startswith("mcp__"):
        w["tools"]["MCP"] += 1
        w["mcp"][name.split("__")[1]] += 1
        return
    w["tools"][name] += 1
    if name == "Bash":
        w["bash"].update(bash_commands(tool_input.get("command")))
    elif name == "Skill":
        w["skills"][tool_input.get("skill", "?")] += 1
    elif name in FILE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if path:
            w["files"][short_path(path)] += 1
            w["extensions"][Path(path).suffix or "(none)"] += 1


def _events(sessions_dir):
    """Yield every JSON object from all session files; skip broken or truncated lines."""
    for file in sorted(sessions_dir.glob("**/*.jsonl")):
        with open(file, encoding="utf-8", errors="ignore") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(e, dict):
                    yield e


def read_sessions(sessions_dir: Path) -> dict[str, dict]:
    """Read all session files below ``sessions_dir`` and count per ISO week."""
    weeks = collections.defaultdict(empty_week)
    seen = set()  # one reply often spans several lines with the same token counts
    session_times = collections.defaultdict(list)
    turns = collections.defaultdict(list)          # session -> [(time, "u" own message | "a" reply)]
    session_project, session_version, cost = {}, {}, {}
    tool_names = {}                                # tool_use_id -> (name, input)
    error_runs = collections.defaultdict(list)     # (session, call) -> [week, ...]

    def count_event(e):
        """Count one event; raises on unexpected shapes, the caller skips those."""
        if e.get("type") == "cost-state" and e.get("sessionId"):
            cost[e["sessionId"]] = max(cost.get(e["sessionId"], 0), float(e.get("totalCostUSD") or 0))
            return
        if not e.get("timestamp"):
            return
        try:
            time = dt.datetime.fromisoformat(str(e["timestamp"]).replace("Z", "+00:00")).astimezone()
        except ValueError:
            return
        w = weeks[week_key(time)]
        sid = e.get("sessionId")
        if sid and not e.get("isSidechain"):
            session_times[sid].append(time)
            if e.get("cwd"):
                session_project.setdefault(sid, project_name(e["cwd"]))
            if e.get("version"):
                session_version[sid] = e["version"]
        if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
            w["compactions"] += 1

        msg = e.get("message") or {}
        if e.get("type") == "user":
            if is_own_message(e):
                w["heatmap"][f"{time.weekday()}-{time.hour}"] += 1
                w["days"].add(time.date().isoformat())
                w["messages_per_day"][time.date().isoformat()] += 1
                w["chars"] += len(text_of(e))
                turns[sid].append((time, "u"))
            elif not e.get("isSidechain") and text_of(e).startswith("[Request interrupted"):
                w["interrupts"] += 1
            for part in msg.get("content") if isinstance(msg.get("content"), list) else []:
                if isinstance(part, dict) and part.get("type") == "tool_result" and part.get("is_error"):
                    content = json.dumps(part.get("content"), ensure_ascii=False)
                    name, tool_input = tool_names.get(part.get("tool_use_id"), ("?", {}))
                    if any(r in content for r in REJECTED):
                        w["rejected"] += 1
                        w["tool_rejections"][name] += 1
                    else:
                        w["errors"] += 1
                        w["tool_errors"][name] += 1
                        error_runs[(sid, error_label(name, tool_input))].append(week_key(time))
            return

        if e.get("type") != "assistant":
            return
        if not e.get("isSidechain"):
            turns[sid].append((time, "a"))
        for part in msg.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                tool_names[part.get("id")] = (part.get("name", "?"), part.get("input") or {})
                count_tool(w, part, project_name(e.get("cwd")))
        usage, mid = msg.get("usage"), msg.get("id")
        if usage and mid and mid not in seen:
            seen.add(mid)
            if msg.get("model") and not msg["model"].startswith("<"):
                w["models"][msg["model"]] += 1
            t = w["tokens"][project_name(e.get("cwd"))]
            t[0] += usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
            t[1] += usage.get("output_tokens", 0)
            t[2] += usage.get("cache_read_input_tokens", 0)
            if e.get("isSidechain"):
                w["subagent_tokens"] += sum(usage.get(k, 0) for k in (
                    "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))

    for e in _events(Path(sessions_dir)):
        try:
            count_event(e)
        except (AttributeError, TypeError, ValueError, KeyError):
            continue  # valid JSON with an unexpected shape: skip this event

    # Every session counts in the week it started
    for sid, times in session_times.items():
        start = min(times)
        w = weeks[week_key(start)]
        minutes = w["sessions"][sid] = active_minutes(times)
        project = session_project.get(sid, "?")
        w["project_minutes"][project] += minutes
        if not w["longest_session"] or minutes > w["longest_session"][0]:
            w["longest_session"] = [minutes, project, start.date().isoformat()]
        if sid in session_version:
            w["versions"][session_version[sid]] += 1
        if sid in cost:
            w["cost"] = round(w["cost"] + cost[sid], 2)
            w["cost_per_project"][project] = round(w["cost_per_project"][project] + cost[sid], 2)

    # Response time: from your message to the last reply before your next message
    durations = collections.defaultdict(list)
    for events in turns.values():
        events.sort()
        question = last = None
        for time, kind in events + [(None, "u")]:
            if kind == "u":
                if question and last:
                    durations[week_key(question)].append((last - question).total_seconds())
                question, last = time, None
            elif question:
                last = time
    for key, values in durations.items():
        values.sort()
        weeks[key]["response_time"] = round(values[len(values) // 2])  # median in seconds

    # Repeated errors: the same call fails more than once within one session
    for (_, label), keys in error_runs.items():
        if len(keys) > 1:
            weeks[keys[0]]["repeated_errors"][label] += len(keys) - 1
    return dict(weeks)


# ---------- Saving ----------

def total_tool_calls(week):
    return sum((week.get("tools") or {}).values())


def merge(new: dict[str, dict], data_file: Path) -> dict[str, dict]:
    """Store new numbers, but only where they are not smaller than the stored ones.

    Reason: for the oldest week, some session files may already be deleted.
    """
    data_file = Path(data_file)
    stored = json.loads(data_file.read_text(encoding="utf-8")) if data_file.exists() else {}
    for key, week in new.items():
        data = to_json(week)
        if key not in stored or total_tool_calls(data) >= total_tool_calls(stored[key]):
            stored[key] = data
    stored = dict(sorted(stored.items()))
    data_file.parent.mkdir(parents=True, exist_ok=True)
    data_file.write_text(json.dumps(stored, indent=1, ensure_ascii=False), encoding="utf-8")
    return stored


def run(sessions_dir: Path, data_file: Path) -> dict[str, dict]:
    """Read the session logs, merge them into ``data_file`` and return all stored weeks."""
    new = read_sessions(sessions_dir)
    if not new:
        print(f"No session logs found in {sessions_dir}.")
        if not Path(data_file).exists():
            return {}
    return merge(new, data_file)
