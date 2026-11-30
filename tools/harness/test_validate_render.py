"""Blocked and allowed cases for the render gate (exercise 3 of #66)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import validate_render as gate

HERE = Path(__file__).resolve().parent


def build(tmp, pages=1, pdf=b"%PDF-1.7 fake", md="# Experience\n\n# Education\n"):
    d = Path(tmp)
    (d / "Ada_CV.pdf").write_bytes(pdf)
    (d / "Ada_CV.md").write_text(md, encoding="utf-8")
    for i in range(1, pages + 1):
        (d / f"Ada_CV_{i}.png").write_bytes(b"png")
    return {"ok": True, "data": {"pdf": str(d / "Ada_CV.pdf")}, "error": None}


class Blocked(unittest.TestCase):
    def test_failed_envelope(self):
        self.assertTrue(gate.check({"ok": False, "error": "boom"}))

    def test_missing_pdf(self):
        self.assertTrue(gate.check({"ok": True, "data": {"pdf": "/nonexistent/x.pdf"}}))

    def test_empty_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = build(tmp, pdf=b"")
            self.assertTrue(any("empty" in p for p in gate.check(env)))

    def test_two_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = build(tmp, pages=2)
            self.assertTrue(any("2 page" in p for p in gate.check(env)))

    def test_missing_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = build(tmp, md="# Experience\n")
            self.assertTrue(any("Education" in p for p in gate.check(env)))

    def test_warning_in_stderr_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = build(tmp)
            problems = gate.check(env, "UserWarning: font fallback\n")
            self.assertTrue(any("treated as error" in p for p in problems))

    def test_cli_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = build(tmp, pages=3)
            e = Path(tmp) / "env.json"
            e.write_text(json.dumps(env))
            run = subprocess.run([sys.executable, str(HERE / "validate_render.py"), str(e)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("validate-render:", run.stderr)


class Allowed(unittest.TestCase):
    def test_clean_build_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.check(build(tmp), "Installed 26 packages in 12ms\n"), [])

    def test_cli_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            e = Path(tmp) / "env.json"
            e.write_text(json.dumps(build(tmp)))
            run = subprocess.run([sys.executable, str(HERE / "validate_render.py"), str(e)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
