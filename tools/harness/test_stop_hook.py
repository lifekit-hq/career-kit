"""Both directions of the Stop hook (#66 ex.6): a red test in the diff keeps the
session open (exit 2, failure on stderr); a green diff, an empty diff, a second
pass and a harness that cannot run let it end (exit 0).

The hook runs as a real subprocess, fed the Stop event on stdin, against a
throwaway git repo (CK_HOOK_ROOT) holding one tiny tools/<dir> suite.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gitenv import git_free_env

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / ".claude" / "hooks" / "stop.py"
GREEN = "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"
RED = "import unittest\nclass T(unittest.TestCase):\n    def test_bad(self):\n        self.assertEqual(1, 2, 'invariant broken')\n"


def load_hook():
    sys.path.insert(0, str(HOOK.parent))
    spec = importlib.util.spec_from_file_location("stop_hook", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Selection(unittest.TestCase):
    """Which suites cover which changed files."""

    @classmethod
    def setUpClass(cls):
        cls.hook = load_hook()

    def labels(self, *paths):
        return [label for label, _ in self.hook.suites_for(set(paths))]

    def test_a_tool_file_selects_only_its_own_suite(self):
        self.assertEqual(self.labels("tools/jd-add/jd_add.py"), ["tools/jd-add"])

    def test_the_engine_and_its_inputs_select_the_engine_suite(self):
        for p in ("generate.py", "test_generate.py", "data/design.yaml", "examples/profile.example.yml"):
            self.assertEqual(self.labels(p), ["test_generate"], p)

    def test_a_hook_selects_the_harness_suite(self):
        self.assertEqual(self.labels(".claude/hooks/stop.py"), ["tools/harness"])

    def test_the_instruction_file_and_rules_select_their_gates(self):
        self.assertEqual(self.labels("CLAUDE.md"), ["check_instruction_file"])
        self.assertEqual(self.labels(".claude/rules/tools.md", "docs/ENGINE.md"), ["check_rules"])

    def test_a_diff_that_no_suite_covers_selects_nothing(self):
        self.assertEqual(self.labels("README.md", "clients/x/profile.yml", "tools/loose.txt"), [])

    def test_suites_are_deduplicated_and_ordered(self):
        self.assertEqual(self.labels("tools/b/x.py", "tools/a/y.py", "tools/a/z.py"), ["tools/a", "tools/b"])


    def test_a_suite_whose_directory_was_deleted_is_not_selected(self):
        gone = lambda path: path != "tools/gone"
        self.assertEqual([l for l, _ in self.hook.suites_for({"tools/gone/x.py", "tools/kept/y.py"}, gone)],
                         ["tools/kept"])


class StopHook(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "repo"
        (self.root / "tools" / "demo").mkdir(parents=True)
        (self.root / "tools" / "demo" / "test_demo.py").write_text(GREEN)
        self.log = self.tmp / "hooks.log.jsonl"
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                       cwd=self.root, check=True, capture_output=True, env=git_free_env())

    def stop(self, event=None, **env):
        e = {k: v for k, v in git_free_env().items() if k != "CAREER_KIT_HOME"}
        e.update(CK_HOOK_ROOT=str(self.root), CK_HOOK_LOG=str(self.log), **env)
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event or {"hook_event_name": "Stop"}),
                              capture_output=True, text=True, env=e)

    def edit_suite(self, body):
        (self.root / "tools" / "demo" / "test_demo.py").write_text(body)

    def last_decision(self):
        return json.loads(self.log.read_text().splitlines()[-1])["decision"]

    def test_blocked_red_test_in_the_diff(self):
        self.edit_suite(RED)
        p = self.stop()
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("rule 'red-tests' (tools/demo)", p.stderr)
        self.assertIn("invariant broken", p.stderr)
        self.assertEqual(self.last_decision(), "block:red-tests")

    def test_blocked_when_the_red_work_is_already_committed_on_a_branch(self):
        self.git("checkout", "-q", "-b", "feature")
        self.edit_suite(RED)
        self.git("commit", "-q", "-am", "break it")
        self.assertEqual(self.stop().returncode, 2)

    def test_blocked_red_test_in_an_untracked_file(self):
        (self.root / "tools" / "demo" / "test_new.py").write_text(RED)
        self.assertEqual(self.stop().returncode, 2)

    def test_allowed_green_test_in_the_diff(self):
        self.edit_suite(GREEN + "# touched\n")
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.last_decision(), "allow:green")

    def test_allowed_when_a_whole_tool_directory_was_deleted(self):
        shutil.rmtree(self.root / "tools" / "demo")
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.last_decision(), "allow:nothing-testable-changed")

    def test_allowed_when_a_deleted_tool_leaves_only_an_ignored_pycache(self):
        (self.root / ".gitignore").write_text("__pycache__/\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "ignore caches")
        self.git("rm", "-rq", "tools/demo")
        (self.root / "tools" / "demo" / "__pycache__").mkdir(parents=True)
        (self.root / "tools" / "demo" / "__pycache__" / "x.pyc").write_bytes(b"")
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.last_decision(), "allow:green")

    def test_allowed_when_nothing_changed(self):
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.last_decision(), "allow:nothing-testable-changed")

    def test_allowed_when_a_red_suite_is_outside_the_diff(self):
        other = self.root / "tools" / "other"
        other.mkdir()
        (other / "test_other.py").write_text(RED)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "red suite already on main")
        (self.root / "README.md").write_text("docs only\n")
        self.assertEqual(self.stop().returncode, 0)

    def test_allowed_on_the_second_pass_so_an_unfixable_red_cannot_loop(self):
        self.edit_suite(RED)
        p = self.stop({"hook_event_name": "Stop", "stop_hook_active": True})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.last_decision(), "allow:already-continued")

    def test_fails_open_when_a_suite_times_out(self):
        (self.root / "tools" / "demo" / "test_demo.py").write_text(
            "import time, unittest\nclass T(unittest.TestCase):\n    def test_slow(self):\n        time.sleep(30)\n")
        p = self.stop(CK_STOP_TIMEOUT="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("did not run to a verdict", p.stderr)

    def test_fails_open_outside_a_git_repo(self):
        shutil.rmtree(self.root / ".git")
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("could not read the diff", p.stderr)


class Registration(unittest.TestCase):
    def test_settings_register_the_stop_hook_at_a_file_that_exists(self):
        settings = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
        cmds = [h["command"] for g in settings["hooks"]["Stop"] for h in g["hooks"]]
        self.assertEqual(len(cmds), 1)
        self.assertIn(".claude/hooks/stop.py", cmds[0])
        self.assertTrue(HOOK.is_file())


if __name__ == "__main__":
    unittest.main()
