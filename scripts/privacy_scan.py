"""Scan a directory tree for private paths before publishing.

Fixed patterns catch absolute home paths. Extra private patterns (your own
username, real project names, ...) come only from the environment variable
CC_INSIGHTS_PRIVATE_PATTERNS (comma-separated) and are never stored in the repo.

Usage: python scripts/privacy_scan.py [ROOT]   (exit code 1 if anything is found)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

FIXED_PATTERNS = ("/Users/", "/home/", "~/Desktop/", "~/Library/")
ENV_VAR = "CC_INSIGHTS_PRIVATE_PATTERNS"
SKIP_DIRS = {".git", "__pycache__"}  # __pycache__ is gitignored
SKIP_FILES = {"scripts/privacy_scan.py", "tests/test_privacy_scan.py"}


def patterns() -> list[str]:
    """Return fixed patterns plus extra ones from the environment."""
    extra = [p.strip() for p in os.environ.get(ENV_VAR, "").split(",")]
    return list(FIXED_PATTERNS) + [p for p in extra if p]


def scan(root: Path) -> list[str]:
    """Return hits as "path:line: pattern" for every matching line under root."""
    root = Path(root)
    pats = patterns()
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if rel in SKIP_FILES:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                for pat in pats:
                    if pat in line:
                        hits.append(f"{rel}:{lineno}: {pat}")
    return hits


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path(".")
    hits = scan(root)
    for hit in hits:
        print(hit)
    if hits:
        print(f"privacy scan: {len(hits)} hit(s)", file=sys.stderr)
        return 1
    print("privacy scan: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
