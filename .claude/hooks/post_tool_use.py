#!/usr/bin/env python3
"""PostToolUse: after an Edit/Write/MultiEdit/NotebookEdit, check the touched file and report what is left.

  *.py under the repo            -> `ruff check --fix` on that file (safe fixes only);
                                    remaining findings go back to the model
  clients/<c>/profile.yml or
  clients/<c>/variants/<v>.yml   -> `generate.py <variant> -c <c>`: the merge catches the
                                    build-failing text hazards (spaced hyphen in a bullet,
                                    unquoted ": ", non-ASCII lookalike) before the PDF build
There is no repo formatter by design (.ruff.toml is a correctness gate), so "format" here
means: apply the safe auto-fixes and surface the rest. A missing tool fails open, logged.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

import hooklib


def run(argv, cwd, env=None):
    """CompletedProcess, or None when the tool cannot start or times out (fail open)."""
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=240, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        hooklib.log("PostToolUse", argv[0], "warn:tool-failed", error=str(exc))
        print(f"harness warning: {argv[0]} did not run: {exc}", file=sys.stderr)
        return None


def report(path, context):
    hooklib.log("PostToolUse", path.name, "violations")
    json.dump({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}, sys.stdout)


def ruff_argv():
    override = os.environ.get("CK_HOOK_RUFF")
    if override:
        return shlex.split(override)
    if shutil.which("ruff"):
        return ["ruff"]
    return ["uvx", "ruff"] if shutil.which("uvx") else None


def handle_python(path):
    argv = ruff_argv()
    if argv is None:
        hooklib.log("PostToolUse", path.name, "warn:tool-missing:ruff")
        print(f"harness warning: ruff not found; skipped check of {path.name}", file=sys.stderr)
        return 0
    proc = run(argv + ["check", "--fix", str(path)], hooklib.ROOT)
    if proc is None:
        return 0
    out = (proc.stdout + proc.stderr).strip()
    if proc.returncode == 0:
        hooklib.log("PostToolUse", path.name, "fixed-clean")
    elif proc.returncode == 1:
        report(path, f"ruff --fix ran on {path.name} but findings remain; fix them:\n{out[-4000:]}")
    else:
        hooklib.log("PostToolUse", path.name, "warn:tool-failed")
        print(f"harness warning: ruff exited {proc.returncode} on {path.name}: {out[-300:]}", file=sys.stderr)
    return 0


def client_and_variant(path):
    """(data_root, client, variant) for a profile/variant file under clients/, else None."""
    for r in hooklib.data_roots():
        base = r / "clients"
        if path.is_relative_to(base):
            parts = path.relative_to(base).parts
            if len(parts) == 2 and parts[1] == "profile.yml":
                return r, parts[0], "baseline"
            if len(parts) == 3 and parts[1] == "variants" and parts[2].endswith((".yml", ".yaml")):
                return r, parts[0], parts[2].rsplit(".", 1)[0]
    return None


def handle_client_yaml(path, hit):
    root, client, variant = hit
    env = dict(os.environ)
    if root != hooklib.ROOT:
        env["CAREER_KIT_HOME"] = str(root)
    launcher = ["uv", "run"] if shutil.which("uv") else [sys.executable]
    proc = run(launcher + [str(hooklib.ROOT / "generate.py"), variant, "-c", client,
                           "-o", os.devnull], hooklib.ROOT, env)
    if proc is None:
        return 0
    out = (proc.stdout + proc.stderr).strip()
    launcher_failed = launcher[0] == "uv" and re.match(r"\s*(error:|\u00d7)", out)
    if proc.returncode != 0 and (launcher_failed or re.search(r"\b(ModuleNotFoundError|ImportError)\b", out)):
        hooklib.log("PostToolUse", path.name, "warn:tool-missing:generate-deps")
        print(f"harness warning: generate.py could not run (dependencies unavailable); skipped check of {path.name}", file=sys.stderr)
        return 0
    if proc.returncode == 0:
        hooklib.log("PostToolUse", path.name, "merge-clean")
    else:
        report(path, f"generate.py rejected {path.name} (variant '{variant}'); fix before building:\n{out[-4000:]}")
    return 0


def main():
    event = hooklib.read_event()
    if event.get("tool_name") not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return 0
    path = hooklib.target_path(event)
    if path is None or not path.is_file():
        return 0
    hit = client_and_variant(path)
    if hit:
        return handle_client_yaml(path, hit)
    if path.suffix == ".py" and path.is_relative_to(hooklib.ROOT):
        return handle_python(path)
    hooklib.log("PostToolUse", path.name, "skip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
