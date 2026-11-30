"""The lint and typing gates are configured as failures, not advice (#66 ex.3).

Parses the real config files into their semantic model (tomllib / configparser)
and asserts what the gate enforces; the blocked/allowed runs of ruff and mypy
themselves are CI's lint job.
"""
import configparser
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class GateConfig(unittest.TestCase):
    def test_ruff_covers_correctness_and_bug_patterns(self):
        cfg = tomllib.loads((ROOT / ".ruff.toml").read_text(encoding="utf-8"))
        self.assertTrue({"F", "E9", "B", "PLE"} <= set(cfg["lint"]["select"]))

    def test_mypy_is_strict_and_covers_the_engine(self):
        cp = configparser.ConfigParser()
        cp.read(ROOT / ".mypy.ini")
        self.assertTrue(cp["mypy"].getboolean("strict"))
        files = [f.strip() for f in cp["mypy"]["files"].split(",")]
        self.assertIn("generate.py", files)
        for f in files:
            self.assertTrue((ROOT / f).is_file(), f"{f} listed in .mypy.ini does not exist")


if __name__ == "__main__":
    unittest.main()
