"""Command line interface: ``cc-insights analyze | dashboard | demo | migrate``."""

import argparse
import datetime as dt
import json
import sys
import webbrowser
from pathlib import Path

from cc_insights import analyze, dashboard, migrate, sample_data
from cc_insights.paths import DEFAULT_DATA_FILE, DEFAULT_OUTPUT, DEFAULT_SESSIONS_DIR


def _date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {text!r}") from None


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def _load(data_file: Path) -> dict:
    return json.loads(data_file.read_text(encoding="utf-8")) if data_file.exists() else {}


def cmd_analyze(args) -> int:
    weeks = analyze.run(args.sessions_dir, args.data_file)
    print(f"Stored {len(weeks)} weeks in {args.data_file}")
    return 0


def cmd_dashboard(args) -> int:
    out = dashboard.render(_load(args.data_file), args.out, n_weeks=args.weeks, today=args.today)
    print(f"Dashboard written to {out}")
    if not args.no_open:
        webbrowser.open(out.resolve().as_uri())
    return 0


def cmd_demo(args) -> int:
    weeks = sample_data.generate(args.today)
    out = dashboard.render(weeks, args.out, n_weeks=args.weeks, sample=True, today=args.today)
    print(f"Demo dashboard written to {out}")
    if args.open:
        webbrowser.open(out.resolve().as_uri())
    return 0


def cmd_migrate(args) -> int:
    if args.data_file.exists() and not args.force:
        print(f"{args.data_file} already exists; use --force to overwrite.", file=sys.stderr)
        return 1
    try:
        old = json.loads(args.old_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        print(f"Cannot read {args.old_file}: {err}", file=sys.stderr)
        return 1
    weeks = migrate.convert(old)
    args.data_file.parent.mkdir(parents=True, exist_ok=True)
    args.data_file.write_text(json.dumps(weeks, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Migrated {len(weeks)} weeks to {args.data_file}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cc-insights",
                                     description="A weekly dashboard of how you work with Claude Code.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="read session logs and update the data file")
    p.add_argument("--sessions-dir", type=Path, default=DEFAULT_SESSIONS_DIR,
                   help=f"Claude Code session logs (default: {DEFAULT_SESSIONS_DIR})")
    p.add_argument("--data-file", type=Path, default=DEFAULT_DATA_FILE,
                   help=f"weekly statistics (default: {DEFAULT_DATA_FILE})")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("dashboard", help="render the data file as an HTML dashboard")
    p.add_argument("--data-file", type=Path, default=DEFAULT_DATA_FILE,
                   help=f"weekly statistics (default: {DEFAULT_DATA_FILE})")
    p.add_argument("--out", type=Path, default=DEFAULT_OUTPUT, help=f"HTML file (default: {DEFAULT_OUTPUT})")
    p.add_argument("--weeks", type=_positive, default=8, help="weeks to show (default: 8)")
    p.add_argument("--today", type=_date, default=None, help="reference date YYYY-MM-DD (default: today)")
    p.add_argument("--no-open", action="store_true", help="do not open the dashboard in a browser")
    p.set_defaults(func=cmd_dashboard)

    p = sub.add_parser("demo", help="render a dashboard from made-up sample data")
    p.add_argument("--out", type=Path, default=Path("demo.html"), help="HTML file (default: demo.html)")
    p.add_argument("--weeks", type=_positive, default=8, help="weeks to show (default: 8)")
    p.add_argument("--today", type=_date, default=None, help="reference date YYYY-MM-DD (default: today)")
    p.add_argument("--open", action="store_true", help="open the dashboard in a browser")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("migrate", help="convert a data file from the older German-key format")
    p.add_argument("old_file", type=Path, metavar="OLD_FILE", help="data file in the older German-key format")
    p.add_argument("--data-file", type=Path, default=DEFAULT_DATA_FILE,
                   help=f"target file (default: {DEFAULT_DATA_FILE})")
    p.add_argument("--force", action="store_true", help="overwrite an existing target file")
    p.set_defaults(func=cmd_migrate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "today", False) is None:
        args.today = dt.date.today()
    return args.func(args)
