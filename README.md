# cc-insights – a weekly dashboard of how you work with Claude Code

[![CI](https://github.com/d-linkiewicz/cc-insights/actions/workflows/ci.yml/badge.svg)](https://github.com/d-linkiewicz/cc-insights/actions/workflows/ci.yml)

**[Live demo](https://d-linkiewicz.github.io/cc-insights/)** (made-up sample data)

cc-insights reads the session logs Claude Code keeps on your machine, counts them per ISO week,
and renders one self-contained HTML dashboard. Python standard library only.

![Dashboard with sample data](docs/screenshot.png)

## What it shows

Key figures at the top compare the last two finished weeks (↑ ↓ →), plus your daily streak. Below, five sections:

| Section | Charts |
|---|---|
| **Usage** | tool calls per week, active hours, errors / rejections / interrupts, weekday × hour heatmap, tokens per project, models |
| **Conversations & time** | your messages per day (28 days), rhythm (messages, length, median response time, session length), hours per project |
| **Code & tools** | lines added / removed, lines per project, commits, subagents, web calls, cache rate, top Bash commands, files, file types, skills, MCP servers |
| **Quality** | error rate per tool, repeated errors (same call failing again in one session), rejections per tool |
| **Cost & versions** | cost equivalent at API prices per week and per project, Claude Code versions |

Every chart can be shown as a table. How each number is computed: [docs/CALCULATIONS.md](docs/CALCULATIONS.md).

## Quick start

```bash
pipx install git+https://github.com/d-linkiewicz/cc-insights
cc-insights analyze      # read ~/.claude/projects, update ~/.local/share/cc-insights/weeks.json
cc-insights dashboard    # write ~/.local/share/cc-insights/dashboard.html and open it
```

Claude Code deletes old session logs after about 30 days. Run `cc-insights analyze` regularly
(e.g. weekly) and the weeks stay in `weeks.json`.

Run from a clone instead:

```bash
git clone https://github.com/d-linkiewicz/cc-insights && cd cc-insights
python -m cc_insights analyze
python -m cc_insights dashboard
```

More commands and flags:

| Command | What it does |
|---|---|
| `cc-insights analyze [--sessions-dir DIR] [--data-file FILE]` | count session logs per week and merge them into the data file |
| `cc-insights dashboard [--data-file FILE] [--out FILE] [--weeks N] [--today YYYY-MM-DD] [--no-open]` | render the dashboard (default: last 8 weeks) |
| `cc-insights demo [--out FILE] [--weeks N] [--today YYYY-MM-DD] [--open]` | render a dashboard from generated sample data |
| `cc-insights migrate OLD_FILE [--data-file FILE] [--force]` | convert a data file from the older German-key format |

## Requirements

- Python >= 3.11 (CI tests 3.11 to 3.15)
- No dependencies
- macOS and Linux; Windows is untested

**Security:** Use the latest patch release of your Python version and pip >= 26.2.2.

## Privacy

- Everything stays local. cc-insights opens no network connections.
- The HTML dashboard is a single file and loads nothing external (no CDN, no fonts, no tracking).
- The live demo uses generated sample data only; projects like `~/code/webshop` are made up.

## How it works

```
~/.claude/projects/**/*.jsonl ──analyze──▶ weeks.json ──dashboard──▶ dashboard.html
        (session logs)                   (one entry per        (self-contained page,
                                          week, "2026-W50")      data embedded)
```

- `analyze` skips broken or half-written lines and only replaces a stored week if the new count is not smaller,
  so weeks survive after Claude Code deletes old logs.
- `dashboard` embeds the data as escaped JSON into [template.html](cc_insights/template.html); charts are plain SVG and JavaScript.
- `demo` builds the same page from [sample_data.py](cc_insights/sample_data.py) (fixed seed, dates relative to today).
  GitHub Actions runs the tests on every push to `main` and every pull request, and deploys this demo to GitHub Pages.

Which fields are read from the logs: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## Development

```bash
python -m unittest discover -v
python scripts/privacy_scan.py .
```

The privacy scan fails on absolute home paths. Add your own private strings (username, real project names)
via an environment variable, so they never end up in the repo:

```bash
CC_INSIGHTS_PRIVATE_PATTERNS="myname,secret-project" python scripts/privacy_scan.py .
```

## License

MIT – see [LICENSE](LICENSE).
