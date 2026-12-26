"""The --json envelope is a contract, not a per-verb courtesy.

docs/CONTRACT.md states it without qualification: "With --json, a command prints
exactly one JSON object to stdout." Before #23, `career cv ats --json` printed
Markdown and `career cv match --json` printed a plain list, because bin/career
gated the envelope on `verb = build`; missing-argument errors bypassed it too.
This suite exists so the next verb added cannot regress it silently.

Run:  python3 -m unittest discover -s tools/career-cli
"""
import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import clihome

ROOT = Path(__file__).resolve().parents[2]
CAREER = ROOT / "bin" / "career"
CV = ROOT / "bin" / "cv"
ENVELOPE_KEYS = {"ok", "lane", "verb", "client", "data", "error"}

# Every implemented verb in CONTRACT.md's lane table, with arguments chosen to
# fail fast: an unknown client trips require_client_dir before anything touches
# the network, a browser or RenderCV. `doctor` sits outside the lane grammar
# and gets its own test below. test_the_table_is_every_verb keeps this list
# and the contract the same set.
NOPE = ["-c", "__no_such_client__"]
VERBS = [
    ("cv", "build", []),
    ("cv", "ats", []),
    ("cv", "match", ["baseline", "/nonexistent.txt"]),
    ("cv", "lint", []),
    ("cv", "letter", ["captures/nope"]),
    ("cv", "version", ["baseline", "captures/nope"]),
    ("cv", "verdict", ["v1", "rejected"]),
    ("cv", "prep", ["captures/nope"]),
    ("linkedin", "capture", []),
    ("linkedin", "diff", []),
    ("linkedin", "audit", []),
    ("linkedin", "jd", []),
    ("linkedin", "keywords", []),
    ("linkedin", "benchmark", []),
    ("apply", "list", []),
    ("apply", "add", ["captures/nope"]),
    ("apply", "set", ["EX-1", "--status", "sent"]),
    ("apply", "followup", []),
    ("apply", "refer", ["Example Corp"]),
    ("apply", "outcome", ["ref-1", "referred"]),
    ("apply", "referrals", []),
    ("apply", "week", []),
    ("apply", "review", []),
    ("apply", "pack", ["EX-1"]),
    ("jd", "add", ["captures/nope"]),
]


def contract_verbs():
    """(lane, verb) for every implemented verb in CONTRACT.md's lane table."""
    text = (ROOT / "docs" / "CONTRACT.md").read_text(encoding="utf-8")
    out = set()
    for lane, implemented in re.findall(r"^\s*\| `(\w+)` \| ([^|]*)\|", text, re.M):
        out |= {(lane, v) for v in re.findall(r"`(\w+)`", implemented)}
    return out


def run(*args):
    return subprocess.run([str(CAREER), *args], capture_output=True, text=True,
                          timeout=60, cwd=ROOT)


class EveryVerbAnswersWithAnEnvelope(unittest.TestCase):
    """Failure is the path most likely to skip the envelope, so test it for all
    of them - a verb that dies via bash `${n:?...}` never reaches emit()."""

    # A throwaway client, so the missing-argument tests reach the argument check
    # instead of stopping at require_client_dir. Without one the suite passes
    # locally (a real clients/ tree exists) and fails in CI, where it does not.
    TMP_CLIENT = "__envelope_test__"

    @classmethod
    def setUpClass(cls):
        cls.cdir = ROOT / "clients" / cls.TMP_CLIENT
        cls.cdir.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "examples" / "profile.example.yml",
                    cls.cdir / "profile.yml")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.cdir, ignore_errors=True)

    def test_the_table_is_every_verb(self):
        # A verb added to bin/career and the contract but not here would
        # escape every check in this class.
        self.assertEqual({(lane, verb) for lane, verb, _ in VERBS}, contract_verbs())

    def test_error_paths_are_parseable_envelopes(self):
        for lane, verb, extra in VERBS:
            with self.subTest(verb=f"{lane} {verb}"):
                p = run(lane, verb, *extra, *NOPE, "--json")
                try:
                    env = json.loads(p.stdout)
                except json.JSONDecodeError:
                    self.fail(f"{lane} {verb} --json wrote non-JSON to stdout: "
                              f"{p.stdout[:200]!r}")
                self.assertEqual(set(env), ENVELOPE_KEYS)
                self.assertIs(env["ok"], False)
                self.assertEqual((env["lane"], env["verb"]), (lane, verb))
                self.assertIsNotNone(env["error"], "a failure must carry error")
                # An unknown client is a usage error: CONTRACT.md reserves 2
                # for those and 1 for operational failure.
                self.assertEqual(p.returncode, 2, p.stdout)
                # Exactly one object, always: `emit` does not exit on success,
                # so a verb that forgets to can print a second envelope after
                # falling through to usage(). That is invisible until a caller
                # does json.loads(stdout) and gets "Extra data".
                self.assertEqual(len(p.stdout.strip().splitlines()), 1, p.stdout)

    def test_stdout_holds_exactly_one_json_object(self):
        # Diagnostics belong on stderr; a second line would break every caller
        # that does json.loads(stdout).
        p = run("linkedin", "jd", *NOPE, "--json")
        self.assertEqual(len(p.stdout.strip().splitlines()), 1)

    def test_a_missing_argument_still_emits_the_envelope(self):
        # capture/jd used bash `${3:?usage}`, which exits without reaching emit.
        for verb in ("capture", "jd"):
            with self.subTest(verb=verb):
                p = run("linkedin", verb, "-c", self.TMP_CLIENT, "--json")
                self.assertIn("usage", json.loads(p.stdout)["error"]["message"])
                self.assertEqual(p.returncode, 2)

    def test_an_unknown_lane_or_verb_is_a_usage_error_in_the_envelope(self):
        p = run("bogus", "verb", "--json")
        self.assertFalse(json.loads(p.stdout)["ok"])
        self.assertEqual(p.returncode, 2)


def envelope(test, p, lane, verb):
    """The one JSON object on stdout, checked for shape; returns it."""
    try:
        env = json.loads(p.stdout)
    except json.JSONDecodeError:
        test.fail(f"{lane} {verb} --json wrote non-JSON to stdout: {p.stdout[:200]!r}")
    test.assertEqual(set(env), ENVELOPE_KEYS)
    test.assertEqual((env["lane"], env["verb"]), (lane, verb))
    return env


class HomeCase(unittest.TestCase):
    def setUp(self):
        self.home = clihome.Home()
        self.addCleanup(self.home.cleanup)

    def fake_profile_snapshot(self):
        snap = self.home.client_dir / "captures" / "2999-01-01T00-00-00Z"
        (snap / "raw").mkdir(parents=True)
        (snap / "raw" / "profile.txt").write_text("Ada Lovelace\nSenior Software Engineer\n")
        (snap / "manifest.json").write_text(json.dumps(
            {"target": "example", "captured_at": "2999-01-01T00:00:00+00:00",
             "tool": "li-scrape", "kind": "profile", "pages": ["profile.txt"]}))
        return snap


class CvLaneFailuresCarryTheToolsOwnMessage(HomeCase):
    """#74: a generic "cv <verb> failed" inside a valid envelope looks like an
    answer. Usage errors exit 2, operational failures 1, and error.message says
    what actually went wrong."""

    def test_ats_before_a_build_names_the_missing_build(self):
        p = self.home.run("cv", "ats", "baseline", "--json")
        env = envelope(self, p, "cv", "ats")
        self.assertEqual(p.returncode, 1)
        self.assertIn(f"build/{clihome.CLIENT}/baseline", env["error"]["message"])

    def test_match_without_a_jd_is_a_usage_error(self):
        p = self.home.run("cv", "match", "baseline", "--json")
        env = envelope(self, p, "cv", "match")
        self.assertEqual(p.returncode, 2)
        self.assertIn("usage: career cv match", env["error"]["message"])

    def test_match_with_an_unreadable_jd_says_which_file(self):
        self.home.fake_build()
        p = self.home.run("cv", "match", "baseline", "/nonexistent-jd.txt", "--json")
        env = envelope(self, p, "cv", "match")
        self.assertEqual(p.returncode, 1)
        self.assertIn("/nonexistent-jd.txt", env["error"]["message"])

    def test_an_unknown_cv_verb_is_a_usage_error(self):
        p = self.home.run("cv", "bogus", "--json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("usage", envelope(self, p, "cv", "bogus")["error"]["message"])

    def test_building_a_variant_with_no_file_is_a_usage_error(self):
        p = self.home.run("cv", "build", "nope-variant", "--json")
        env = envelope(self, p, "cv", "build")
        self.assertEqual(p.returncode, 2)
        self.assertIn("variants/nope-variant.yml", env["error"]["message"])

    def test_bin_cv_is_the_cv_lane(self):
        # The alias resolves nothing itself: same exit codes, same envelope.
        env = {**os.environ, "CAREER_KIT_HOME": str(self.home.path)}
        p = subprocess.run([str(CV), "bogus", "-c", clihome.CLIENT], capture_output=True,
                           text=True, timeout=60, cwd=ROOT, env=env)
        self.assertEqual(p.returncode, 2, p.stderr)
        self.home.fake_build()
        p = subprocess.run([str(CV), "-c", clihome.CLIENT, "ats", "--json"],
                           capture_output=True, text=True, timeout=60, cwd=ROOT, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(envelope(self, p, "cv", "ats")["ok"])


class CvLaneSuccessPayloads(HomeCase):
    """The happy paths, on a fabricated home: a built CV is a file on disk, so
    none of these needs RenderCV."""

    def test_ats_returns_the_markdown_an_ats_parser_sees(self):
        out = self.home.fake_build()
        p = self.home.run("cv", "ats", "--json")
        env = envelope(self, p, "cv", "ats")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(env["ok"])
        self.assertEqual(env["data"]["markdown"], (out / "Ada_Lovelace_CV.md").read_text())

    def test_lint_emits_exactly_one_envelope_on_its_success_path(self):
        # The bad-client row in the table above short-circuits before the
        # fallthrough, so only a real client reaches the branch that broke.
        self.fake_profile_snapshot()
        p = self.home.run("cv", "lint", "--json")
        self.assertEqual(len(p.stdout.strip().splitlines()), 1, p.stdout)
        self.assertTrue(envelope(self, p, "cv", "lint")["ok"])
        self.assertIn(p.returncode, (0, 1), p.stderr)     # 1 = found problems

    def test_match_returns_missing_keywords_as_a_list(self):
        self.home.fake_build()
        jd = self.home.path / "jd-words.txt"
        jd.write_text("kubernetes zzzznotaword\n")
        p = self.home.run("cv", "match", "baseline", str(jd), "--json")
        env = envelope(self, p, "cv", "match")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(env["ok"])
        self.assertIsInstance(env["data"]["missing"], list)
        self.assertIn("zzzznotaword", env["data"]["missing"])


class ApplyLaneReferralsAndWeek(HomeCase):
    """#72: a referral is recorded and answered through the apply lane, and
    `apply week` gives the weekly number in the envelope's data."""

    def test_refer_then_outcome_answer_with_the_envelope(self):
        p = self.home.run("apply", "refer", "Example Corp", "--via", "Ada Example",
                          "--on", "2026-12-07", "--json")
        env = envelope(self, p, "apply", "refer")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(env["data"]["added"]["id"], "ref-1")
        p = self.home.run("apply", "outcome", "ref-1", "referred", "--json")
        env = envelope(self, p, "apply", "outcome")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(env["data"]["updated"]["outcome"], "referred")

    def test_week_counts_sent_applications_and_referrals_asked(self):
        snap = self.home.snapshot()
        self.home.run("apply", "add", str(snap), "--applied", "2026-12-08", "--json")
        self.home.run("apply", "refer", "Example Corp", "--on", "2026-12-13", "--json")
        p = self.home.run("apply", "week", "--on", "2026-12-10", "--json")
        env = envelope(self, p, "apply", "week")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(env["data"]["week"], "2026-W50")
        self.assertEqual(env["data"]["count"], {"sent": 1, "referrals": 1, "total": 2})

    def test_review_gives_counts_only_under_the_threshold(self):
        # #28: one sent row is far below the threshold, so the envelope
        # carries the counts and a null rate, never a rate over one row.
        snap = self.home.snapshot()
        self.home.run("apply", "add", str(snap), "--json")
        p = self.home.run("apply", "review", "--json")
        env = envelope(self, p, "apply", "review")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual((env["data"]["sent"], env["data"]["rates"]), (1, False))
        self.assertIsNone(env["data"]["response_rate"])
        self.assertIn("too small", env["data"]["note"])

    def test_pack_refuses_a_row_already_sent_with_the_tools_message(self):
        # The confirm-then-submit step: only a drafted row is submitted, so a
        # sent one never goes out twice.
        snap = self.home.snapshot()
        self.home.run("apply", "add", str(snap), "--json")
        p = self.home.run("apply", "pack", "EX-1", "--url",
                          "https://careers.example.com/ex-1", "--json")
        env = envelope(self, p, "apply", "pack")
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertIn("EX-1 is sent, not drafted", env["error"]["message"])

    def test_bad_arguments_are_usage_errors_with_the_tools_message(self):
        for args, needle in ((("outcome", "ref-9", "referred"), "ref-9"),
                             (("week", "--on", "Sunday"), "ISO date")):
            with self.subTest(verb=args[0]):
                p = self.home.run("apply", *args, "--json")
                env = envelope(self, p, "apply", args[0])
                self.assertEqual(p.returncode, 2, p.stdout)
                self.assertIn(needle, env["error"]["message"])


class DoctorAnswersWithTheEnvelope(HomeCase):
    def test_doctor_is_lane_doctor_verb_check(self):
        p = self.home.run("doctor", "--json")
        env = envelope(self, p, "doctor", "check")
        self.assertTrue(env["ok"])
        self.assertIn(p.returncode, (0, 1), p.stderr)     # 1 = a check failed


class CvBuildRefusal(HomeCase):
    """generate.py refuses before RenderCV runs, so this needs uv (a repo
    requirement) but never the render."""

    def test_a_refused_build_carries_the_refusal(self):
        # generate.py refuses a forbidden claim; the envelope must say which.
        (self.home.client_dir / "forbidden_claims.yml").write_text(
            "- phrase: Senior Software Engineer\n  reason: test only\n")
        p = self.home.run("cv", "build", "--json")
        env = envelope(self, p, "cv", "build")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("Senior Software Engineer", env["error"]["message"])
        self.assertNotEqual(env["error"]["message"], "cv build failed")


@unittest.skipUnless(os.environ.get("CAREER_KIT_RENDER") == "1",
                     "needs RenderCV over the network (uvx fetches it on a cold "
                     "cache); set CAREER_KIT_RENDER=1 - CI's render job does")
class CvBuildThroughRenderCV(HomeCase):
    """The only test here allowed to skip: it renders through RenderCV."""

    def test_build_names_the_pdf_it_wrote(self):
        p = self.home.run("cv", "build", "--json")
        env = envelope(self, p, "cv", "build")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pdf = Path(env["data"]["pdf"])
        self.assertTrue(pdf.is_file(), pdf)
        self.assertEqual(pdf.parent, self.home.path / "build" / clihome.CLIENT / "baseline")

    def test_cv_ats_prints_the_headline_under_the_name(self):
        # The PDF prints the headline under the name; the ATS text cv match
        # reads has to carry it there too, which RenderCV's own Markdown omits.
        built = self.home.run("cv", "build", "--json")
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        p = self.home.run("cv", "ats", "--json")
        lines = envelope(self, p, "cv", "ats")["data"]["markdown"].split("\n")
        # Read with a pattern, not PyYAML: CI's render job installs uv only.
        example = (ROOT / "examples" / "profile.example.yml").read_text(encoding="utf-8")
        name, headline = (re.search(rf"(?m)^{key}: (.+)$", example).group(1)
                          for key in ("name", "headline"))
        self.assertEqual(lines[0], f"# {name}'s CV")
        self.assertEqual([l for l in lines[1:4] if l], [headline])

if __name__ == "__main__":
    unittest.main()
