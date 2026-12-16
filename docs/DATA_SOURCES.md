# Data sources

Where cc-insights reads data and which fields it uses.

## Overview

| Source | Read by | Used for |
|---|---|---|
| `~/.claude/projects/**/*.jsonl` | `cc_insights/analyze.py` | usage statistics per ISO week |
| `~/.local/share/cc-insights/weeks.json` | `cc_insights/dashboard.py`, `cc_insights/analyze.py` | history and charts |
| `cc_insights/template.html` | `cc_insights/dashboard.py` | page layout and chart code |

Every path can be changed with a flag: `--sessions-dir`, `--data-file`, `--out`.
Nothing is sent anywhere; cc-insights opens no network connections.

---

## 1. Session logs `~/.claude/projects/**/*.jsonl` → `analyze.py`

Read by `read_sessions()` in [analyze.py](../cc_insights/analyze.py). Every line is one JSON event.

- Lines that are not valid JSON (for example a line Claude Code is still writing) are skipped.
- Valid JSON with an unexpected shape is skipped, too.
- Events without `timestamp` are skipped, except `cost-state`.
- Timestamps are converted to local time before weeks, days and hours are derived.

### Fields per event

| Field | Used for |
|---|---|
| `timestamp` | ISO week, heatmap (weekday/hour), active minutes, response time |
| `sessionId` | counting sessions, session length, assigning cost |
| `type` | tells `user`, `assistant`, `system`, `cost-state` apart |
| `isSidechain` | detects subagents (they do not count as your messages or as session time) |
| `cwd` | project name (at most 3 levels below `~`, e.g. `~/code/webshop`) |
| `version` | Claude Code version per session |
| `toolUseResult` | present = tool result, not a message you typed |
| `subtype == "compact_boundary"` | compactions |
| `totalCostUSD` (on `cost-state`) | cost equivalent per session (maximum) |

Project names: a `cwd` outside the home folder is used as is; a missing `cwd` becomes `?`.

### `message` on `type: "user"`

- `content` (a string, or the `text` blocks of a list): your own message if it is not empty and does not start with `<` or `[Request interrupted` → heatmap, active days, messages per day, characters
- text starting with `[Request interrupted` (main session only) → interrupts
- `content[].type == "tool_result"` with `is_error` → error or rejection (rejection if the text contains "The user doesn't want to proceed" or "Permission for this action was denied")
- `tool_use_id` → links the result to the tool name and call (errors per tool, repeated errors)

### `message` on `type: "assistant"`

- `id`: several lines of the same reply are counted once
- `model`: models (values starting with `<` are skipped)
- `usage.input_tokens` + `cache_creation_input_tokens` → input tokens
- `usage.output_tokens` → output tokens
- `usage.cache_read_input_tokens` → cache tokens
- all four together when `isSidechain` → subagent tokens
- `content[].type == "tool_use"`: `id`, `name`, `input` → see next table

### Tool calls (`name` + `input`)

| Tool | Field used | Result |
|---|---|---|
| all | `name` | tool counter (`tools`) |
| `mcp__<server>__…` | server name from `name` | counted as `MCP` in `tools` and per server in `mcp` |
| `Bash` | `command` | first word of every sub-command (`bash`); `git … commit` → `commits` |
| `Edit` | `new_string`, `old_string` | lines added / removed per project (`lines`) |
| `Write` | `content` | lines added per project (`lines`) |
| `Read`, `Edit`, `Write`, `NotebookEdit` | `file_path`, `notebook_path` | most used files (`files`), file types (`extensions`) |
| `Skill` | `skill` | skill counter (`skills`) |
| `Agent`, `Task` | – | subagent counter (via `tools`) |
| `WebSearch`, `WebFetch` | – | web counter (via `tools`) |
| on errors | `command`, `file_path`, `notebook_path`, `url`, `pattern` | label for repeated errors |

**Written:** `weeks.json`, one entry per ISO week, keyed `YYYY-Www` (e.g. `2026-W50`).
A stored week is only replaced if the new number of tool calls is not smaller.
This keeps weeks intact after Claude Code deletes old session files (after about 30 days).

---

## 2. `weeks.json` → `dashboard.py`

Read by `build_data()` in [dashboard.py](../cc_insights/dashboard.py). It uses the week fields written by `analyze.py`
(see `FIELDS` in [schema.py](../cc_insights/schema.py)):

`tools`, `heatmap`, `tokens`, `sessions`, `days`, `models`, `errors`, `rejected`, `interrupts`, `bash`, `files`, `extensions`, `skills`, `mcp`,
and the later fields `chars`, `messages_per_day`, `response_time`, `project_minutes`, `longest_session`, `lines`, `commits`,
`subagent_tokens`, `compactions`, `tool_errors`, `tool_rejections`, `repeated_errors`, `versions`, `cost`, `cost_per_project`.

Older weeks may lack the later fields. A week counts as "extended" if it has `chars`; otherwise its later values are
empty (`None`, shown as "–") instead of raising an error.

Also read: `template.html`. The placeholder `__DATA__` is replaced by the data as JSON; every `<` in it is escaped,
so a file name cannot break the page.

**Written:** `~/.local/share/cc-insights/dashboard.html` (or `--out`), one self-contained file that loads nothing from the network.

---

## 3. Sample data → `sample_data.py`

`cc-insights demo` does not read any of the files above. [sample_data.py](../cc_insights/sample_data.py) generates
made-up weeks in the same schema (fixed random seed, dates relative to `--today`, projects like `~/code/webshop`),
and `dashboard.py` renders them with a "Sample data" banner.

---

## 4. Older German-key data → `migrate.py`

`cc-insights migrate OLD_FILE` reads a data file with German keys and week keys `YYYY-KWnn`,
renames keys to the English schema and week keys to `YYYY-Www`, and writes `weeks.json`.
It refuses to overwrite an existing file unless `--force` is given.
