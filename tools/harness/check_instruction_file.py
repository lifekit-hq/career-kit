#!/usr/bin/env python3
"""Instruction-file gate: CLAUDE.md stays a pointer (exercise 1 of #66).

Fails (exit 1) when the file is at or over the line limit, or when a relative
markdown link in it points at a file or heading that does not exist. A pointer
to nowhere is a silent load that never fires, so it counts as a build failure.

Usage: check_instruction_file.py [path] [--max-lines N]
Defaults: CLAUDE.md at the repo root, limit 100 (the file must stay *under* it).
No model call, no network; read-only.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_LINES = 100
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")


def slug(heading):
    """GitHub's heading anchor: lowercase, drop punctuation, spaces to hyphens."""
    text = re.sub(r"`", "", heading).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(path):
    out = set()
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        m = None if in_fence else HEADING_RE.match(line)
        if m:
            out.add(slug(m.group(1)))
    return out


def check(path, max_lines=MAX_LINES):
    """Return the list of problems (empty = pass)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    problems = []
    n = len(text.splitlines())
    if n >= max_lines:
        problems.append(f"{path.name} is {n} lines; it must stay under {max_lines}. "
                        "Move reference behind a pointer into docs/.")
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        for target in LINK_RE.findall(line):
            if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):  # http:, mailto:
                continue
            file_part, _, frag = target.partition("#")
            dest = path.parent / file_part if file_part else path
            if not dest.exists():
                problems.append(f"{path.name}:{lineno}: pointer to missing file {file_part}")
            elif frag and dest.suffix == ".md" and frag not in anchors(dest):
                problems.append(f"{path.name}:{lineno}: pointer to missing heading #{frag} in {dest.name}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", nargs="?", default=str(ROOT / "CLAUDE.md"))
    ap.add_argument("--max-lines", type=int, default=MAX_LINES)
    args = ap.parse_args(argv)
    problems = check(args.path, args.max_lines)
    for p in problems:
        print(f"instruction-file: {p}", file=sys.stderr)
    if not problems:
        print(f"instruction-file: ok ({args.path})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
