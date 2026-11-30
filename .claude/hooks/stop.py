#!/usr/bin/env python3
"""Stop: do not let a session end on a red, diff-scoped test run (#66 ex.6).

Takes the files this branch changed (committed since it left main, staged,
unstaged and untracked), maps them to the suites and gates that cover them, and
runs only those. Red -> exit 2 with the tail of the output on stderr, which
keeps the turn open and hands the failure back to the model. Green, or nothing
testable changed -> exit 0.

  generate.py, test_generate.py, data/, examples/   python3 -W error -m unittest test_generate
  tools/<dir>/**                                   unittest discover -s tools/<dir>
  .claude/hooks/**, tools/harness/**               unittest discover -s tools/harness
  CLAUDE.md                                        tools/harness/check_instruction_file.py
  .claude/rules/**, docs/*.md                      tools/harness/check_rules.py

The same commands CI and .githooks/pre-commit run, narrowed to the diff. Fails
open (logged, warned on stderr) when git or a suite cannot start, runs past
the timeout or collects no tests: a broken harness is not a red test. A
session that was already kept open once by this hook (`stop_hook_active`) is
let go, so a failure the model cannot fix cannot loop forever.

Test overrides: CK_HOOK_ROOT, CK_HOOK_LOG (see hooklib), CK_STOP_TIMEOUT (seconds per suite).
"""
import os
import subprocess
import sys

import hooklib

TAIL = 4000
NO_TESTS_RAN = 5  # unittest's exit status for "collected zero tests"


def suites_for(changed, exists=lambda path: True):
    """Ordered, de-duplicated [(label, argv-after-python)] covering the changed repo-relative paths.

    A suite whose start directory or script no longer exists (a deleted tool) is dropped: nothing is left to run.
    """
    picked = {}

    def add(label, *argv, needs):
        if exists(needs):
            picked.setdefault(label, list(argv))

    for rel in sorted(changed):
        parts = rel.split("/")
        if rel in ("generate.py", "test_generate.py") or parts[0] in ("data", "examples"):
            add("test_generate", "-W", "error", "-m", "unittest", "test_generate", needs="test_generate.py")
        if parts[0] == "tools" and len(parts) > 2:
            d = f"tools/{parts[1]}"
            add(d, "-W", "error", "-m", "unittest", "discover", "-s", d, needs=d)
        if rel.startswith(".claude/hooks/"):
            add("tools/harness", "-W", "error", "-m", "unittest", "discover", "-s", "tools/harness", needs="tools/harness")
        if rel == "CLAUDE.md":
            add("check_instruction_file", "tools/harness/check_instruction_file.py",
                needs="tools/harness/check_instruction_file.py")
        if rel.startswith(".claude/rules/") or (parts[0] == "docs" and rel.endswith(".md")):
            add("check_rules", "tools/harness/check_rules.py", needs="tools/harness/check_rules.py")
    return list(picked.items())


def git_lines(*args):
    out = subprocess.run(["git", *args], cwd=hooklib.ROOT, capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise OSError(out.stderr.strip() or f"git {args[0]} exited {out.returncode}")
    return [ln for ln in out.stdout.splitlines() if ln]


def diff_base():
    """Where this branch left main, else HEAD (so a run on main sees only uncommitted work)."""
    for ref in ("origin/main", "main"):
        try:
            return git_lines("merge-base", "HEAD", ref)[0]
        except (OSError, IndexError):
            continue
    return "HEAD"


def changed_files():
    base = diff_base()
    tracked = git_lines("diff", "--name-only", "--no-renames", base)
    untracked = git_lines("ls-files", "--others", "--exclude-standard")
    return set(tracked) | set(untracked)


def run_suite(label, argv, timeout):
    """(ok, output); ok is None when the suite could not run to a verdict (fail open).

    unittest exits 5 when it collected no tests (a deleted tool leaves only an ignored __pycache__): nothing
    ran, so there is no verdict, and that is not red.
    """
    try:
        proc = subprocess.run([sys.executable, *argv], cwd=hooklib.ROOT, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    out = (proc.stdout + proc.stderr).strip()
    if proc.returncode == NO_TESTS_RAN:
        return None, out
    return proc.returncode == 0, out


def main():
    event = hooklib.read_event()
    if event.get("stop_hook_active"):
        hooklib.log("Stop", "-", "allow:already-continued")
        return 0
    try:
        suites = suites_for(changed_files(), lambda path: (hooklib.ROOT / path).exists())
    except (OSError, subprocess.SubprocessError) as exc:
        hooklib.log("Stop", "-", "warn:git-failed", error=str(exc))
        print(f"harness warning: could not read the diff, no tests run: {exc}", file=sys.stderr)
        return 0
    if not suites:
        hooklib.log("Stop", "-", "allow:nothing-testable-changed")
        return 0
    timeout = int(os.environ.get("CK_STOP_TIMEOUT") or 240)
    red = []
    for label, argv in suites:
        ok, out = run_suite(label, argv, timeout)
        if ok is None:
            hooklib.log("Stop", label, "warn:suite-did-not-run", error=out)
            print(f"harness warning: {label} did not run to a verdict: {out}", file=sys.stderr)
        elif not ok:
            red.append((label, out))
    if not red:
        hooklib.log("Stop", ",".join(label for label, _ in suites), "allow:green")
        return 0
    hooklib.log("Stop", ",".join(label for label, _ in red), "block:red-tests")
    for label, out in red:
        print(f"BLOCKED by rule 'red-tests' ({label}): the tests covering your diff fail; fix them before stopping.\n{out[-TAIL:]}",
              file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
