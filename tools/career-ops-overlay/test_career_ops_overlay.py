"""Guards the forbidden-claims converter, the weekly count, and that the
overlay templates hold no client data."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

import forbidden_to_cv_facts as conv
import weekly_count as wk

OVERLAY = Path(__file__).resolve().parents[2] / "overlay" / "career-ops"

# {tracker#}\t{date}\t{from}\t{to}\t{source}, the shape career-ops set-status writes.
STATUS_LOG = (
    "12\t2026-12-14\tEvaluated\tApplied\tset-status\n"      # previous week
    "13\t2026-12-21\tEvaluated\tApplied\tset-status\n"      # Monday of the week
    "14\t2026-12-27\tEvaluated\tApplied\tset-status\n"      # Sunday of the week
    "15\t2026-12-28\tEvaluated\tApplied\tset-status\n"      # next Monday
    "16\t2026-12-22\tEvaluated\tApplied\tset-status\n"
    "16\t2026-12-23\t-\t-\tset-status\n"                     # undo retracts it
    "17\t2026-12-22\tEvaluated\tInterview\tset-status\n"    # not Applied
    "18\t2026-12-15\tEvaluated\tApplied\tset-status\n"      # applied last week...
    "18\t2026-12-22\t-\tApplied\tcorrection\n"             # ...corrected into this one
    "19\t2026-12-22\tEvaluated\tApplied\tset-status\n"
    "19\t2026-12-14\t-\tApplied\tcorrection\n"             # corrected out of this week
    "torn row\n"
)
CONTACTS = (
    "# name\tcompany\ttype\ttitle\tphone\temail\tlinkedin\ttracker#\tnotes\n"
    "Ada Example\tExampleCo\tinternal-referral\t\t\t\t\t13\treferral asked 2026-12-22\n"
    "Bo Example\tSampleCo\trecruiter\t\t\t\t\t14\treferral asked 2026-12-22\n"     # wrong type
    "Cy Example\tDemoCo\tinternal-referral\t\t\t\t\t12\treferral asked 2026-12-15\n"  # last week
    "Di Example\tTrialCo\tinternal-referral\t\t\t\t\t-\treferral asked 2026-12-27\n"   # no application yet, Sunday
    "Ed Example\tOtherCo\tinternal-referral\t\t\t\t\t-\tmet at a meetup\n"            # no asked date
)


def run_count(log: str, contacts: str, day: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "status-log.tsv").write_text(log)
        (Path(tmp) / "contacts.tsv").write_text(contacts)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wk.main([tmp, day])
        return out.getvalue()


class WeeklyCount(unittest.TestCase):
    def test_counts_applied_and_referrals_for_the_week(self):
        out = run_count(STATUS_LOG, CONTACTS, "2026-12-24")
        self.assertIn("Week 2026-12-21 to 2026-12-27", out)
        self.assertIn("Applications marked Applied: 3", out)
        self.assertIn("Internal-referral contacts asked: 2", out)

    def test_missing_files_count_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                wk.main([tmp, "2026-12-24"])
        self.assertIn("Applications marked Applied: 0", out.getvalue())

    def test_stays_under_fifty_lines(self):
        self.assertLess(len(Path(wk.__file__).read_text().splitlines()), 50)


class Converter(unittest.TestCase):
    def convert(self, yml: str, existing=None) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "forbidden_claims.yml", Path(tmp) / "config" / "cv-facts.json"
            src.write_text(yml)
            if existing is not None:
                dst.parent.mkdir()
                dst.write_text(json.dumps(existing))
            with contextlib.redirect_stdout(io.StringIO()):
                conv.main([str(src), str(dst)])
            return json.loads(dst.read_text())

    def test_each_phrase_is_written_in_hyphen_and_space_spelling(self):
        got = self.convert("forbidden:\n  - least-privilege\n  - phrase: built the platform\n    reason: one of several\n")
        self.assertEqual(
            got["forbidden_phrases"],
            ["least-privilege", "least privilege", "built the platform", "built-the-platform"],
        )

    def test_other_keys_and_earlier_phrases_survive(self):
        got = self.convert("- Fortune 500\n", {"allow_metrics": ["10 users"], "forbidden_phrases": ["patented"]})
        self.assertEqual(got["allow_metrics"], ["10 users"])
        self.assertEqual(got["forbidden_phrases"][0], "patented")
        self.assertIn("fortune-500", [p.lower() for p in got["forbidden_phrases"]])

    def test_malformed_yml_exits_and_writes_nothing(self):
        for yml in ("claims:\n  - x\n", "forbidden: []\n", "- ' - '\n"):
            with tempfile.TemporaryDirectory() as tmp:
                src, dst = Path(tmp) / "f.yml", Path(tmp) / "cv-facts.json"
                src.write_text(yml)
                with self.assertRaises(SystemExit):
                    conv.main([str(src), str(dst)])
                self.assertFalse(dst.exists(), yml)


class Templates(unittest.TestCase):
    """PRIVATE.md: the repository holds no client data."""

    def test_overlay_holds_no_email_phone_or_linkedin_id(self):
        files = [p for p in OVERLAY.rglob("*") if p.is_file()]
        self.assertTrue(files)
        pattern = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|linkedin\.com/in/|\+\d[\d ()-]{8,}")
        for path in files:
            self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), path)


if __name__ == "__main__":
    unittest.main()
