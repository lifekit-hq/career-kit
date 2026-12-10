"""Both directions of every Claude Code hook (#66 ex.4): each rule has a
blocked case (exit 2, reason on stderr) and an allowed case (exit 0).

Hooks run as real subprocesses, fed the event JSON Claude Code sends on stdin,
against a throwaway repo root with a fake client tree (CK_HOOK_ROOT).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gitenv import git_free_env

HOOKS = Path(__file__).resolve().parents[2] / ".claude" / "hooks"
CLIENT = "fakeperson-example"


class HookCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "repo"
        self.log = self.tmp / "hooks.log.jsonl"
        for d in ("docs", f"clients/{CLIENT}/variants", f"clients/{CLIENT}/captures/2026-01-01T00-00-00Z",
                  "build/x", f"clients/{CLIENT}/applications/co/1-role/v1"):
            (self.root / d).mkdir(parents=True)
        (self.root / "PRIVATE.md").write_text("# private\n")
        (self.root / ".gitignore").write_text("/clients\n/build\n__pycache__/\n")

    def env(self, **extra):
        env = {k: v for k, v in git_free_env().items() if k != "CAREER_KIT_HOME"}
        env.update(CK_HOOK_ROOT=str(self.root), CK_HOOK_LOG=str(self.log), **extra)
        return env

    def fire(self, hook, tool, env=None, **tool_input):
        event = {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.root)}
        return subprocess.run([sys.executable, str(HOOKS / hook)], input=json.dumps(event),
                              capture_output=True, text=True, env=env or self.env())

    def pre(self, tool, **ti):
        return self.fire("pre_tool_use.py", tool, **ti)

    def blocked(self, p, rule):
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(f"rule '{rule}'", p.stderr)

    def allowed(self, p):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class PreToolUseFiles(HookCase):
    def test_blocked_private_contract(self):
        self.blocked(self.pre("Edit", file_path=str(self.root / "PRIVATE.md"), old_string="a", new_string="b"),
                     "private-contract")

    def test_blocked_gitignore_losing_the_private_rule(self):
        self.blocked(self.pre("Edit", file_path=str(self.root / ".gitignore"), old_string="/clients\n", new_string=""),
                     "gitignore-private-rules")
        self.blocked(self.pre("Write", file_path=str(self.root / ".gitignore"), content="__pycache__/\n"),
                     "gitignore-private-rules")

    def test_allowed_gitignore_addition(self):
        self.allowed(self.pre("Edit", file_path=str(self.root / ".gitignore"), old_string="__pycache__/", new_string="__pycache__/\n*.pyc"))

    def test_blocked_generated_build_output(self):
        self.blocked(self.pre("Write", file_path=str(self.root / "build/x/a.rendercv.yaml"), content="x"),
                     "generated-output")

    def test_blocked_edit_of_an_existing_capture(self):
        cap = self.root / f"clients/{CLIENT}/captures/2026-01-01T00-00-00Z/profile.json"
        cap.write_text("{}")
        self.blocked(self.pre("Write", file_path=str(cap), content="{}"), "append-only-captures")

    def test_allowed_new_capture_file(self):
        cap = self.root / f"clients/{CLIENT}/captures/2026-01-01T00-00-00Z/new.json"
        self.allowed(self.pre("Write", file_path=str(cap), content="{}"))

    def test_blocked_edit_of_a_frozen_cut(self):
        cut = self.root / f"clients/{CLIENT}/applications/co/1-role/v1/CV.md"
        cut.write_text("cv")
        self.blocked(self.pre("Edit", file_path=str(cut), old_string="cv", new_string="x"), "frozen-cut")

    def test_allowed_edit_of_review_md_in_a_frozen_cut_folder(self):
        review = self.root / f"clients/{CLIENT}/applications/co/1-role/v1/REVIEW.md"
        review.write_text("skeleton")
        self.allowed(self.pre("Edit", file_path=str(review), old_string="skeleton", new_string="done"))

    def test_allowed_new_file_in_an_application_folder(self):
        f = self.root / f"clients/{CLIENT}/applications/co/1-role/letter.md"
        self.allowed(self.pre("Write", file_path=str(f), content="hi"))

    def test_blocked_private_data_through_notebook_edit(self):
        p = self.pre("NotebookEdit", notebook_path=str(self.root / "docs/n.ipynb"),
                     new_source=f"print('{CLIENT}')")
        self.blocked(p, "private-data-in-public-path")

    def test_allowed_clean_notebook_edit(self):
        self.allowed(self.pre("NotebookEdit", notebook_path=str(self.root / "docs/n.ipynb"),
                              new_source="print(1)"))

    def test_blocked_private_data_in_a_tracked_path(self):
        # A fresh session writing a client's name into a committed file is stopped.
        p = self.pre("Write", file_path=str(self.root / "docs/notes.md"),
                     content=f"Tailoring for {CLIENT.replace('-', ' ')} next week.\n")
        self.blocked(p, "private-data-in-public-path")

    def test_blocked_real_looking_linkedin_id_in_a_tracked_path(self):
        p = self.pre("Write", file_path=str(self.root / "docs/x.md"),
                     # Built at run time: a literal id would trip test_privacy's own grep.
                     content="see linkedin.com/in/some-person-" + "1234" + "56789\n")
        self.blocked(p, "private-data-in-public-path")

    def test_blocked_client_name_in_the_path_itself(self):
        self.blocked(self.pre("Write", file_path=str(self.root / f"docs/{CLIENT}.md"), content="x"),
                     "private-data-in-public-path")

    def test_blocked_through_multiedit(self):
        p = self.pre("MultiEdit", file_path=str(self.root / "docs/x.md"),
                     edits=[{"old_string": "a", "new_string": f"hello {CLIENT}"}])
        self.blocked(p, "private-data-in-public-path")

    def test_allowed_private_data_under_clients(self):
        v = self.root / f"clients/{CLIENT}/variants/backend.yml"
        self.allowed(self.pre("Write", file_path=str(v), content=f"name: {CLIENT}\n"))

    def test_allowed_private_data_under_an_external_data_root(self):
        home = self.tmp / "home"
        (home / f"clients/{CLIENT}").mkdir(parents=True)
        env = self.env(CAREER_KIT_HOME=str(home))
        p = self.fire("pre_tool_use.py", "Write", env=env,
                      file_path=str(home / f"clients/{CLIENT}/profile.yml"), content=f"name: {CLIENT}\n")
        self.allowed(p)

    def test_blocked_private_data_from_a_linked_worktree(self):
        main = self.tmp / "main"
        (main / f"clients/{CLIENT}").mkdir(parents=True)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], cwd=main, check=True, env=self.env())
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "init"], cwd=main, check=True, env=self.env())
        wt = self.tmp / "wt"
        subprocess.run(git + ["worktree", "add", "-q", str(wt)], cwd=main, check=True, env=self.env())
        (wt / "docs").mkdir(exist_ok=True)
        self.assertFalse((wt / "clients").exists())
        env = {**self.env(), "CK_HOOK_ROOT": str(wt)}
        p = self.fire("pre_tool_use.py", "Write", env=env,
                      file_path=str(wt / "docs/notes.md"), content=f"met {CLIENT} today\n")
        self.blocked(p, "private-data-in-public-path")

    def test_warns_when_no_client_names_exist_anywhere(self):
        shutil.rmtree(self.root / "clients")
        p = self.pre("Write", file_path=str(self.root / "docs/notes.md"), content="plain\n")
        self.allowed(p)
        self.assertIn("client-identity check is inactive", p.stderr)
        decisions = [json.loads(line)["decision"] for line in self.log.read_text().splitlines()]
        self.assertIn("warn:no-client-names", decisions)

    def test_allowed_public_text_without_identities(self):
        self.allowed(self.pre("Write", file_path=str(self.root / "docs/notes.md"),
                              content="Ada Lovelace is the fabricated example client.\n"))

    def test_allowed_path_outside_the_repo(self):
        self.allowed(self.pre("Write", file_path=str(self.tmp / "scratch.txt"), content=CLIENT))

    def test_decisions_are_logged(self):
        self.pre("Write", file_path=str(self.root / "docs/ok.md"), content="fine")
        self.pre("Write", file_path=str(self.root / "PRIVATE.md"), content="x")
        lines = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([x["decision"] for x in lines], ["allow", "block:private-contract"])


class PreToolUseGit(HookCase):
    def bash(self, command):
        return self.pre("Bash", command=command)

    def test_blocked_destructive_git(self):
        for cmd in ("git push --force origin feat", "git push -f", "git push origin main",
                    "git push origin HEAD:refs/heads/master", "git reset --hard HEAD~1",
                    "git clean -fd", "git branch -D old", "git checkout .", "git restore .",
                    "git -C /x reset --hard", "git push origin +feat", "git push origin +HEAD:refs/heads/main",
                    "git push origin +main", "echo hi && git push --force-with-lease",
                    "git clean --force", "git commit -m 'note' && git reset --hard"):
            with self.subTest(cmd=cmd):
                self.blocked(self.bash(cmd), "dangerous-git")

    def test_allowed_ordinary_git(self):
        for cmd in ("git push origin fm/feature", "git push -u origin HEAD", "git status",
                    "git reset --soft HEAD~1", "git branch -d merged", "git checkout -b x",
                    "git restore --staged file.py", "git clean -n", "git restore --staged .",
                    "git commit -m 'note; git reset --hard'", "echo 'a | git push --force' | cat",
                    'git commit -m "wip && git clean -fd"',
                    'git commit -m "docs: mention git reset --hard and git push --force"', "ls"):
            with self.subTest(cmd=cmd):
                self.allowed(self.bash(cmd))


class PostToolUse(HookCase):
    def post(self, path, env=None):
        return self.fire("post_tool_use.py", "Write", env=env, file_path=str(path), content="x")

    def test_python_violation_is_reported_back(self):
        f = self.root / "tool.py"
        f.write_text("import os\n")
        fake = self.tmp / "fakeruff.sh"
        fake.write_text("#!/bin/sh\necho 'tool.py:1:8: F401 unused import os'\nexit 1\n")
        fake.chmod(0o755)
        p = self.post(f, self.env(CK_HOOK_RUFF=str(fake)))
        self.assertEqual(p.returncode, 0)
        ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("F401", ctx)

    def test_clean_python_is_silent(self):
        f = self.root / "tool.py"
        f.write_text("x = 1\n")
        p = self.post(f, self.env(CK_HOOK_RUFF="true"))
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_missing_ruff_fails_open(self):
        f = self.root / "tool.py"
        f.write_text("x = 1\n")
        p = self.post(f, self.env(CK_HOOK_RUFF="/nonexistent/ruff"))
        self.assertEqual(p.returncode, 0)

    def test_non_python_file_is_skipped(self):
        f = self.root / "docs/a.md"
        f.write_text("x")
        p = self.post(f)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


class PostToolUseMissingDeps(HookCase):
    def test_import_error_in_generate_fails_open(self):
        (self.root / "generate.py").write_text("import module_that_does_not_exist_xyz\n")
        (self.root / f"clients/{CLIENT}/profile.yml").write_text("name: x\n")
        v = self.root / f"clients/{CLIENT}/variants/backend.yml"
        v.write_text("headline: x\n")
        p = self.fire("post_tool_use.py", "Write", file_path=str(v), content="x")
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIn("could not run", p.stderr)

    def test_uv_resolution_failure_fails_open(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        fake = bindir / "uv"
        fake.write_text("#!/bin/sh\necho 'error: Failed to fetch: pyyaml' >&2\nexit 2\n")
        fake.chmod(0o755)
        (self.root / "generate.py").write_text("")
        (self.root / f"clients/{CLIENT}/profile.yml").write_text("name: x\n")
        v = self.root / f"clients/{CLIENT}/variants/backend.yml"
        v.write_text("headline: x\n")
        env = self.env(PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}")
        p = self.fire("post_tool_use.py", "Write", env=env, file_path=str(v), content="x")
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIn("could not run", p.stderr)


@unittest.skipUnless(shutil.which("python3") and subprocess.run(
    [sys.executable, "-c", "import yaml"], capture_output=True).returncode == 0, "needs pyyaml")
class PostToolUseVariant(HookCase):
    """The merge catches a bullet hazard the moment a variant is written."""

    def setUp(self):
        super().setUp()
        shutil.copy(HOOKS.parents[1] / "generate.py", self.root / "generate.py")
        shutil.copytree(HOOKS.parents[1] / "data", self.root / "data")
        shutil.copy(HOOKS.parents[1] / "examples" / "profile.example.yml",
                    self.root / f"clients/{CLIENT}/profile.yml")

    def variant(self, body):
        v = self.root / f"clients/{CLIENT}/variants/backend.yml"
        v.write_text(body)
        return v

    def test_blocked_hazard_in_a_variant_is_reported(self):
        v = self.variant("experience_overrides:\n  acme:\n    bullets: [\"Cut build time - and cost\"]\n")
        p = self.fire("post_tool_use.py", "Write", file_path=str(v), content="x")
        self.assertEqual(p.returncode, 0)
        self.assertIn("generate.py rejected backend.yml",
                      json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_allowed_clean_variant_is_silent(self):
        v = self.variant("headline: Software Engineer\n")
        p = self.fire("post_tool_use.py", "Write", file_path=str(v), content="x")
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
