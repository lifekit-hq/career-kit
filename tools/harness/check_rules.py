#!/usr/bin/env python3
"""Rules gate: `.claude/rules/*.md` stay path-scoped, justified and non-redundant (exercise 2 of #66).

Fails (exit 1) when a rule file
  - has no `paths:` frontmatter, or a glob that matches no file (a dead filter loads never);
    globs under the gitignored private trees (clients/, build/) cannot exist in CI and pass
  - lacks a `**Why it exists:**` or `**Retire when:**` line (a rule with no incident and no
    exit condition is sediment)
  - runs past MAX_LINES (split it by concern)
or when CLAUDE.md, a rule or a doc restates prose that a check already enforces
(ENFORCED_PROSE: the pattern, and the check that makes the prose redundant).

Usage: check_rules.py [repo-root]. Read-only; no model call, no network.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
MAX_LINES = 60
PRIVATE_TREES = ("clients/", "build/")

# (pattern, enforcing check). Prose that a failing check already carries is deleted,
# not kept as a second copy that can drift.
ENFORCED_PROSE = (
    (re.compile(r"never write\s+`?\"? - \"?`?", re.I), "generate.py fails the build on a spaced hyphen inside a bullet"),
    (re.compile(r"bullet holding\s+`\": \"`|must be quoted", re.I), "generate.py fails the build on an unquoted colon-space bullet"),
    (re.compile(r"keep cv text plain ascii", re.I), "generate.py folds invisible characters and rejects non-Latin lookalikes"),
)


def split_frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        return None, text
    return yaml.safe_load(m.group(1)) or {}, m.group(2)


def check_rule(path, root):
    problems = []
    text = path.read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    name = path.name
    paths = (meta or {}).get("paths")
    if not paths or not isinstance(paths, list):
        problems.append(f"{name}: no `paths:` frontmatter list (an unscoped rule loads on every turn)")
    else:
        for g in paths:
            if g.startswith(PRIVATE_TREES):
                continue
            if not any(root.glob(g)):
                problems.append(f"{name}: path filter {g!r} matches no file")
    for marker in ("**Why it exists:**", "**Retire when:**"):
        if marker not in body:
            problems.append(f"{name}: missing {marker}")
    n = len(text.splitlines())
    if n > MAX_LINES:
        problems.append(f"{name}: {n} lines, over {MAX_LINES}; split it by concern")
    return problems


def check(root=ROOT):
    root = Path(root)
    problems = []
    rules = sorted((root / ".claude" / "rules").glob("*.md"))
    for r in rules:
        problems += check_rule(r, root)
    prose = [root / "CLAUDE.md", *rules, *sorted((root / "docs").glob("*.md"))]
    for f in prose:
        if not f.is_file():
            continue
        for lineno, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for rx, enforced_by in ENFORCED_PROSE:
                if rx.search(line):
                    problems.append(f"{f.relative_to(root)}:{lineno}: prose already enforced ({enforced_by}); delete it")
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    problems = check(argv[0] if argv else ROOT)
    for p in problems:
        print(f"rules: {p}", file=sys.stderr)
    if not problems:
        print("rules: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
