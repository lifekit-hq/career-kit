"""The pre-commit wall run by a real `git commit` leaves its repo alone (#94).

A throwaway repo gets the real .githooks/pre-commit, installed the way CLAUDE.md
says (`git config core.hooksPath .githooks`), and the two suites that build their
own temp repos. A commit from a linked worktree exports GIT_DIR and
GIT_INDEX_FILE to the hook; afterwards the repo holds exactly the commit made,
and no extra commit, branch or worktree. ruff, mypy, the engine suite and the
two instruction checks are stubbed: they never touch git.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gitenv import git_free_env

REPO = Path(__file__).resolve().parents[2]
COPIED = (".githooks/pre-commit", ".claude/hooks", ".claude/settings.json", "generate.py", "data",
          "examples/profile.example.yml", "tools/harness/gitenv.py",
          "tools/harness/test_stop_hook.py", "tools/harness/test_hooks.py")
STUBS = {
    "test_generate.py": "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n",
    "tools/harness/check_instruction_file.py": "",
    "tools/harness/check_rules.py": "",
}


class PreCommitThroughGit(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.main, self.wt = tmp / "main", tmp / "wt"
        for rel in COPIED:
            src, dst = REPO / rel, self.main / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.jsonl"))
            else:
                shutil.copy2(src, dst)
        for rel, body in STUBS.items():
            (self.main / rel).write_text(body)
        (self.main / ".gitignore").write_text("__pycache__/\n")
        bindir = tmp / "bin"
        bindir.mkdir()
        for tool in ("ruff", "mypy"):
            (bindir / tool).write_text("#!/bin/sh\nexit 0\n")
            (bindir / tool).chmod(0o755)
        self.env = git_free_env(PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}")
        self.git(self.main, "init", "-q", "-b", "main")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-q", "--no-verify", "-m", "base")
        self.git(self.main, "config", "core.hooksPath", ".githooks")
        self.git(self.main, "worktree", "add", "-q", "-b", "work", str(self.wt))

    def git(self, cwd, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args],
                              cwd=cwd, env=self.env, capture_output=True, text=True, check=True)

    def lines(self, *args):
        return self.git(self.main, *args).stdout.split()

    def test_a_commit_through_the_hook_adds_only_itself(self):
        (self.wt / "README.md").write_text("change\n")
        self.git(self.wt, "add", "README.md")
        try:
            self.git(self.wt, "commit", "-q", "-m", "change")
        except subprocess.CalledProcessError as exc:
            self.fail(f"the hook refused the commit:\n{exc.stdout}{exc.stderr}")
        self.assertEqual(sorted(self.lines("log", "--format=%s", "--all")), ["base", "change"])
        self.assertEqual(self.lines("log", "--format=%s", "work"), ["change", "base"])
        self.assertEqual(self.lines("branch", "--format=%(refname:short)"), ["main", "work"])
        worktrees = [w for w in self.lines("worktree", "list", "--porcelain") if w.startswith("/")]
        self.assertEqual(worktrees, [str(self.main), str(self.wt)])


if __name__ == "__main__":
    unittest.main()
