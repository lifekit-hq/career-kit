"""Blocked and allowed cases for the instruction-file gate (exercise 1 of #66).

The suite runs in CI through the tools/* discovery loop; the real CLAUDE.md is
the allowed case that runs on every PR, the fixtures are the blocked cases.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_instruction_file as gate

HERE = Path(__file__).resolve().parent
ROOT = gate.ROOT


def write(tmp, name, text):
    p = Path(tmp) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


class Blocked(unittest.TestCase):
    def test_file_at_the_limit_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "CLAUDE.md", "line\n" * 100)
            problems = gate.check(p)
            self.assertEqual(len(problems), 1)
            self.assertIn("100 lines", problems[0])

    def test_pointer_to_missing_file_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "CLAUDE.md", "See [engine](docs/ENGINE.md).\n")
            self.assertTrue(any("missing file" in x for x in gate.check(p)))

    def test_pointer_to_missing_heading_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "docs/ENGINE.md", "# Engine\n")
            p = write(tmp, "CLAUDE.md", "See [rules](docs/ENGINE.md#editing-rules).\n")
            self.assertTrue(any("missing heading" in x for x in gate.check(p)))

    def test_cli_exits_one_on_a_blocked_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "CLAUDE.md", "line\n" * 120)
            run = subprocess.run([sys.executable, str(HERE / "check_instruction_file.py"), str(p)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("instruction-file:", run.stderr)


class Allowed(unittest.TestCase):
    def test_file_under_the_limit_with_live_pointers_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "docs/ENGINE.md", "# Engine\n\n## Editing rules (important)\n")
            p = write(tmp, "CLAUDE.md",
                      "See [rules](docs/ENGINE.md#editing-rules-important) and "
                      "[web](https://example.com/x#y).\n```\n[not](a/pointer.md)\n```\n" + "line\n" * 90)
            self.assertEqual(gate.check(p), [])

    def test_the_real_instruction_file_passes(self):
        # The case CI runs on every PR: the shipped CLAUDE.md.
        self.assertEqual(gate.check(ROOT / "CLAUDE.md"), [])

    def test_cli_exits_zero_on_the_real_file(self):
        run = subprocess.run([sys.executable, str(HERE / "check_instruction_file.py")],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
