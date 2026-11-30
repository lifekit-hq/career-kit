"""Shared helpers for the Claude Code hooks (#66 ex.4). Plain Python, no model call.

Test overrides: CK_HOOK_ROOT (repo root), CAREER_KIT_HOME (external data root),
CK_HOOK_LOG (decision log path), CK_HOOK_RUFF (ruff command for PostToolUse).
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CK_HOOK_ROOT")
            or Path(__file__).resolve().parents[2]).resolve()

# A LinkedIn public id ends in the member's real numeric suffix; fixtures zero it.
# Same pattern as tools/career-cli/test_privacy.py.
REAL_LOOKING_ID = re.compile(r"/in/[a-z0-9-]+-(?!0+\b)\d{6,}", re.I)


def read_event():
    try:
        return json.load(sys.stdin)
    except (ValueError, OSError):
        return {}


def target_path(event):
    """Resolved absolute Path the Edit/Write/NotebookEdit touched, or None."""
    ti = event.get("tool_input") or {}
    raw = ti.get("file_path") or ti.get("notebook_path")
    if not isinstance(raw, str) or not raw:
        return None
    base = Path(event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)
    p = Path(raw)
    return (p if p.is_absolute() else base / p).resolve()


def new_text(event):
    """All text the call would write: Write content, Edit new_string, MultiEdit edits, NotebookEdit new_source."""
    ti = event.get("tool_input") or {}
    parts = [ti.get("content"), ti.get("new_string"), ti.get("new_source")]
    parts += [e.get("new_string") for e in ti.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def old_text(event):
    ti = event.get("tool_input") or {}
    parts = [ti.get("old_string")]
    parts += [e.get("old_string") for e in ti.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def main_checkout():
    """The checkout that owns this worktree's git dir (clients/ is gitignored, so only it has one), or None."""
    try:
        out = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True,
                             text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return (ROOT / out.stdout.strip()).resolve().parent


def data_roots():
    """Directories whose clients/ and build/ trees are private: the checkout, the
    main checkout when this is a linked worktree, and $CAREER_KIT_HOME when set."""
    roots = [ROOT]
    main = main_checkout()
    if main is not None and main not in roots:
        roots.append(main)
    home = os.environ.get("CAREER_KIT_HOME", "")
    if home:
        roots.append(Path(home).expanduser().resolve())
    return roots


def private_zone(path):
    """True when `path` is under a clients/ or build/ tree of a data root."""
    return any(path.is_relative_to(r / sub) for r in data_roots() for sub in ("clients", "build"))


def private_names():
    """Client identities, read at run time from the tree that is never committed."""
    names = set()
    for r in data_roots():
        cdir = r / "clients"
        if not cdir.is_dir():
            continue
        names.update(p.name for p in cdir.iterdir() if p.is_dir() and not p.name.startswith("_"))
        default = cdir / ".default"
        if default.is_file():
            names.add(default.read_text(encoding="utf-8").strip())
    return sorted(n for n in names if len(n) >= 3)


def identity_hit(text):
    """First client identity or real-looking LinkedIn id found in `text`, else None."""
    low = text.lower()
    names = private_names()
    if not names:
        log("hooklib", ROOT, "warn:no-client-names")
        print("hook warning: no client names found (no clients/ in the checkout, the main checkout or "
              "$CAREER_KIT_HOME); the client-identity check is inactive.", file=sys.stderr)
    for name in names:
        for form in {name.lower(), name.lower().replace("-", " "), name.lower().replace("-", "_")}:
            if form in low:
                return name
    m = REAL_LOOKING_ID.search(text)
    return m.group(0) if m else None


def log(hook, target, decision, **extra):
    """Append one JSON line {ts, hook, file, decision, ...}; never raises."""
    path = os.environ.get("CK_HOOK_LOG") or str(ROOT / ".claude" / "hooks.log.jsonl")
    line = {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hook": hook, "file": str(target), "decision": decision}
    line.update(extra)
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
    except OSError:
        pass
