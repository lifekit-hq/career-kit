#!/usr/bin/env python3
"""PreToolUse: refuse writes that leak or damage private data, and destructive git.

Edit|Write|MultiEdit|NotebookEdit (exit 2, one-line reason on stderr):
  - PRIVATE.md                       the privacy contract is not ours to edit
  - .gitignore losing /clients|/build the rules that keep the private tree out of git
  - build/**                         generated; edit the YAML and regenerate
  - clients/*/captures/** (existing) snapshots are append-only evidence
  - applications/*/*/v<N>/{CV.pdf,CV.md,variant.yml,cv.rendercv.yaml} (existing)
                                     a frozen cut is immutable; REVIEW.md stays editable
  - a tracked path (outside clients/ and build/) whose new text names a client
    or a real-looking LinkedIn id: client identity belongs in clients/ only
Bash: destructive git (force push, push to main/master, reset --hard, clean -f,
branch -D, checkout/restore of the whole tree).
Writing under clients/ (profiles, variants, docs) is the tool's job and stays allowed.

Known limitation: the hooks guard tool-level edits only (Edit, Write, MultiEdit,
NotebookEdit). A write made through a shell command (redirection, sed -i, rm) is not
parsed; it is covered by the .githooks pre-commit and the CI privacy test
(tools/career-cli/test_privacy.py).
"""
import re
import shlex
import sys

import hooklib

PUBLIC_GITIGNORE_LINES = ("/clients", "/build")


def block(name, target, why):
    hooklib.log("PreToolUse", target, "block:" + name)
    print(f"BLOCKED by rule '{name}' ({target}): {why}", file=sys.stderr)
    return 2


def check_file(event):
    path = hooklib.target_path(event)
    if path is None:
        return 0
    parts = path.parts
    rel = path.relative_to(hooklib.ROOT).as_posix() if path.is_relative_to(hooklib.ROOT) else None
    if rel == "PRIVATE.md":
        return block("private-contract", rel, "PRIVATE.md is the privacy contract; change it only through a reviewed PR by the owner.")
    if rel == ".gitignore":
        before, after = hooklib.old_text(event), hooklib.new_text(event)
        full_write = (event.get("tool_name") == "Write")
        for line in PUBLIC_GITIGNORE_LINES:
            lost = (line not in after) if full_write else (line in before and line not in after)
            if lost:
                return block("gitignore-private-rules", rel, f"the {line} rule keeps the private tree out of git; it stays.")
    if path.exists() and re.search(r"/applications/[^/]+/[^/]+/v\d+/(CV\.pdf|CV\.md|variant\.yml|cv\.rendercv\.yaml)$", path.as_posix()):
        return block("frozen-cut", path.name, "a frozen cut is immutable; run career cv version for a new one.")
    if hooklib.private_zone(path):
        if "build" in parts and any(path.is_relative_to(r / "build") for r in hooklib.data_roots()):
            return block("generated-output", path.name, "build/ is generated; edit the YAML source and run bin/cv build.")
        if path.exists() and "captures" in parts:
            return block("append-only-captures", path.name, "captures are append-only evidence; take a new snapshot instead.")
        hooklib.log("PreToolUse", path.name, "allow:private-zone")
        return 0
    if rel is not None:
        hit = hooklib.identity_hit(hooklib.new_text(event) + "\n" + rel)
        if hit:
            return block("private-data-in-public-path", rel, f"this text names a client or LinkedIn id ({hit!r}); real identities belong under clients/ only (PRIVATE.md).")
    hooklib.log("PreToolUse", path.name, "allow")
    return 0


def git_violation(argv):
    """Reason a single `git ...` argv is destructive, else None."""
    i = 1
    while i < len(argv) and argv[i].startswith("-"):  # git -C dir / -c k=v
        i += 2 if argv[i] in ("-C", "-c") else 1
    if i >= len(argv):
        return None
    sub, args = argv[i], argv[i + 1:]
    flags = [a for a in args if a.startswith("-")]
    if sub == "push":
        if any(f in ("-f", "--force", "--force-with-lease", "--force-if-includes") or f.startswith("--force") for f in flags):
            return "force push"
        refspecs = [a for a in args if not a.startswith("-")]
        if any(a.startswith("+") for a in refspecs):
            return "force push"
        if any(a.split(":")[-1].removeprefix("refs/heads/") in ("main", "master") for a in refspecs):
            return "push to main/master"
    if sub == "reset" and "--hard" in flags:
        return "reset --hard"
    if sub == "clean" and any(f == "--force" or (not f.startswith("--") and "f" in f) for f in flags):
        return "clean -f"
    if sub == "branch" and "-D" in flags:
        return "branch -D"
    unstage_only = sub == "restore" and bool({"--staged", "-S"} & set(flags)) and not {"--worktree", "-W"} & set(flags)
    if sub in ("checkout", "restore") and "." in args and not unstage_only:
        return f"{sub} of the whole tree"
    return None


def command_segments(command):
    """argv lists of the simple commands in `command`; separators inside quotes do not split."""
    lex = shlex.shlex(command, posix=True, punctuation_chars=";|&()<>\n")
    lex.whitespace = " \t\r"
    segments, current = [], []
    for tok in lex:
        if all(c in ";|&()<>\n" for c in tok):
            segments.append(current)
            current = []
        else:
            current.append(tok)
    segments.append(current)
    return [s for s in segments if s]


def check_bash(event):
    command = (event.get("tool_input") or {}).get("command") or ""
    try:
        segments = command_segments(command)
    except ValueError:
        return 0
    for argv in segments:
        while argv and "=" in argv[0] and not argv[0].startswith("-"):  # VAR=x git ...
            argv = argv[1:]
        if argv and argv[0] == "git":
            why = git_violation(argv)
            if why:
                return block("dangerous-git", why, "this needs the owner; ask instead of running it.")
    return 0


def main():
    event = hooklib.read_event()
    tool = event.get("tool_name")
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return check_file(event)
    if tool == "Bash":
        return check_bash(event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
