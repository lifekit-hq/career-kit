"""Domain invariants of a CV variant and of a JD capture (#66 exercise 5).

THE INVARIANT TESTS BELOW ARE NOT WRITTEN. They are Denys's to author: what
must never change between variants is a statement about his career facts and
his honest-framing rules, and an agent that writes it would be encoding its own
guess as the oracle. This file is the scaffold: working fixtures, the two empty
slots, and the list of invariants to decide. Run: python3 -m unittest discover -s tools/domain-invariants

Each slot is a skipped test, so the suite is green and the gap is visible in
the run output ("skipped 'AUTHOR ME ...'"). To fill one: delete its
@unittest.skip line, write the assertion, keep it a test of *behavior* (merge a
variant, assert what comes out), never of how the code is arranged.

Fixtures (tested at the bottom, so a broken fixture fails loudly rather than
making every invariant vacuous):
  merged(variant)  -> the profile (examples/profile.example.yml, fabricated) after
                      generate.merge() applied `variant`; the same call a real build makes
  capture(dir,...) -> a JD snapshot folder written by jd_add.write_snapshot(), as
                      `career jd add` writes it, returned as the parsed job.json

--- Invariants to author: variant (Truth must survive Framing) ----------------
merge() lets a variant replace whole sections and shallow-patch a role through
experience_overrides[<key>]. Decide, per field, which of these the engine must
refuse or preserve:
  V1  role identity: company, title, start, end and location of each experience
      key. Today an override can change all of them (role.update). Is any
      override of these a bug, or is a re-titled role a legitimate framing?
  V2  role set: a variant may reorder or omit roles via experience_order. May it
      omit the current role? May it list a key twice?
  V3  education: degree, institution, dates. variant["education"] replaces the
      list wholesale; may a variant drop or edit an entry?
  V4  contacts/name: variant["name"] and variant["contacts"] replace the
      profile's. Must the name and the email on every variant equal the profile's?
  V5  numbers in bullets: an experience override replaces bullets wholesale.
      Must every figure (%, counts, money) in a variant's bullets also appear in
      the profile's bullets for that role? (the honest-framing rule: framing
      reorders and rewords, it does not invent a number)
  V6  forbidden claims: a variant containing a phrase from the client's
      forbidden-claims list must fail the build (generate.load_forbidden exists;
      what is the exact contract for a hit?)
  V7  determinism: merging the same profile and variant twice gives the same cfg,
      and does not mutate the profile.

--- Invariants to author: JD capture (what job.json must carry) --------------
`career jd add` writes <captures>/<stamp>/{job.json,manifest.json,raw/job.txt}.
Decide which fields downstream verbs (jd-intel, verdict, apply) may rely on:
  J1  job.json always has: schema, jobId, source, title, company, description
      (non-empty list). Is `location` required, or optional as it is today?
  J2  manifest.json always has: target, captured_at, tool, kind == "job".
  J3  a capture with no title, no company or an empty description is refused,
      not written half-empty.
  J4  a snapshot folder is never reused (two captures in one second get two
      folders): captures are append-only evidence.
  J5  the description in job.json and raw/job.txt say the same thing.
"""
import datetime
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import generate  # noqa: E402  (the engine sits at the repo root)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


jd_add = _load("jd_add", ROOT / "tools" / "jd-add" / "jd_add.py")

PROFILE = yaml.safe_load((ROOT / "examples" / "profile.example.yml").read_text(encoding="utf-8"))
NOW = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)
JOB = {"jobId": "ex-1", "source": "example", "title": "Platform Engineer", "company": "Example Corp",
       "location": "Dublin, Ireland", "description": ["About the role", "You will build audit trails."], "raw": None}


def merged(variant=None):
    """The profile after a variant is overlaid, exactly as a real build merges it."""
    return generate.merge(PROFILE, variant or {})


def capture(captures, job=None, now=NOW):
    """Write a JD snapshot into the `captures` directory the way `career jd add` does; return (snapshot dir, parsed job.json)."""
    snap = jd_add.write_snapshot(Path(captures), dict(JOB, **(job or {})), "https://example.com/job/1", now)
    return snap, json.loads((snap / "job.json").read_text(encoding="utf-8"))


class VariantInvariants(unittest.TestCase):
    """Slot for V1..V7 above. Author Denys's invariants here."""

    @unittest.skip("AUTHOR ME (Denys): variant invariants V1-V7, see the module docstring")
    def test_variant_invariants_go_here(self):
        pass


class CaptureInvariants(unittest.TestCase):
    """Slot for J1..J5 above. Author Denys's invariants here."""

    @unittest.skip("AUTHOR ME (Denys): JD capture invariants J1-J5, see the module docstring")
    def test_capture_invariants_go_here(self):
        pass


class ScaffoldFixtures(unittest.TestCase):
    """Not invariants: proof the fixtures work, so an authored invariant is not vacuous."""

    def test_merged_returns_a_profile_with_its_roles(self):
        cfg = merged()
        self.assertEqual(cfg["name"], PROFILE["name"])
        self.assertEqual([r["key"] for r in cfg["experience"]], [r["key"] for r in PROFILE["experience"]])

    def test_merged_applies_a_variant_without_touching_the_profile(self):
        before = yaml.safe_dump(PROFILE)
        cfg = merged({"headline": "Other Headline"})
        self.assertEqual(cfg["headline"], "Other Headline")
        self.assertEqual(yaml.safe_dump(PROFILE), before)

    def test_capture_writes_the_files_a_real_capture_has(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        snap, data = capture(tmp.name)
        for name in ("job.json", "manifest.json", "raw/job.txt"):
            self.assertTrue((snap / name).is_file(), name)
        self.assertEqual(data["title"], JOB["title"])


if __name__ == "__main__":
    unittest.main()
