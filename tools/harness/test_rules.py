"""Blocked and allowed cases for the rules gate (exercise 2 of #66)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_rules as gate

HERE = Path(__file__).resolve().parent
GOOD = """---
paths:
  - "src/*.py"
---

# Rule

**Why it exists:** an incident.
**Retire when:** a check replaces it.

- one line
"""


def repo(tmp, rule=GOOD, extra=None):
    root = Path(tmp)
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("x = 1\n")
    (root / ".claude" / "rules").mkdir(parents=True)
    (root / ".claude" / "rules" / "r.md").write_text(rule)
    (root / "docs").mkdir()
    for rel, text in (extra or {}).items():
        (root / rel).write_text(text)
    return root


class Blocked(unittest.TestCase):
    def problems(self, rule=GOOD, extra=None):
        with tempfile.TemporaryDirectory() as tmp:
            return gate.check(repo(tmp, rule, extra))

    def test_rule_without_paths(self):
        self.assertTrue(any("paths" in p for p in self.problems(GOOD.replace('paths:\n  - "src/*.py"\n', ""))))

    def test_dead_path_filter(self):
        self.assertTrue(any("matches no file" in p for p in self.problems(GOOD.replace("src/*.py", "nowhere/*.py"))))

    def test_missing_incident_and_exit_condition(self):
        out = self.problems(GOOD.replace("**Why it exists:** an incident.\n", "").replace("**Retire when:**", "Retire:"))
        self.assertTrue(any("Why it exists" in p for p in out))
        self.assertTrue(any("Retire when" in p for p in out))

    def test_rule_over_the_line_budget(self):
        self.assertTrue(any("split it" in p for p in self.problems(GOOD + "- filler\n" * 60)))

    def test_prose_a_check_already_enforces_is_blocked(self):
        out = self.problems(extra={"CLAUDE.md": '- **Never write `" - "` (space-hyphen-space) inside a bullet.**\n'})
        self.assertTrue(any("already enforced" in p for p in out))

    def test_cli_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, GOOD.replace("src/*.py", "nowhere/*.py"))
            run = subprocess.run([sys.executable, str(HERE / "check_rules.py"), str(root)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("rules:", run.stderr)


class Allowed(unittest.TestCase):
    def test_a_scoped_justified_rule_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.check(repo(tmp)), [])

    def test_a_private_tree_glob_passes_where_the_tree_is_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.check(repo(tmp, GOOD.replace("src/*.py", "clients/**"))), [])

    def test_the_real_rules_pass(self):
        # The case CI runs on every PR: the shipped .claude/rules/.
        self.assertEqual(gate.check(gate.ROOT), [])

    def test_cli_exits_zero_on_the_real_repo(self):
        run = subprocess.run([sys.executable, str(HERE / "check_rules.py")], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
