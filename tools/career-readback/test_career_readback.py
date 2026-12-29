"""career-readback: the tests follow docs/READBACK.md and the ask in CAK-50
(read a LinkedIn profile back and compare it with the CV, a chore seen in five
tasks). Every name, number and date below is invented; the shapes (cv.md's
header lines, numbers.md's table, a LinkedIn PDF's role blocks) are the real ones.

Run:  python3 -m unittest discover -s tools/career-readback
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "bin" / "career-readback"

CV = """# Alex Example -- Backend Engineer

**Location:** Dublin, Ireland
**Email:** alex@example.org
**Phone:** +353 85 000 0001

## Work Experience

### Acme Systems -- Dublin, Ireland (Remote)

**Senior Engineer**
Jan 2020 - Aug 2022

- Built an MCP server with over 100 tools.

### Northwind & Co -- Dublin, Ireland

**Engineer**
Sep 2022 - Present

- Integrated seven providers.
"""

NUMBERS = """# Numbers

| Number as written | Floor | Surfaces showing it | Source | Recount command |
|---|---|---|---|---|
| over 100 tools (MCP surface) | 100 | CV, LI | repo | `grep` |
| seven bank providers | 7 | CV, LI, GH | repo | `grep` |
| 12 agents | 12 | CV | repo | `grep` |
"""

LINKEDIN_OK = """Contact
alex@example.org
+353 85 000 0001 (Mobile)

Experience
Acme Systems
Senior Engineer
January 2020 - August 2022 (2 years 8 months)
Built an MCP server with over 100 tools.

Northwind & Co
Engineer
September 2022 - Present
Integrated seven providers.
"""

# Differs from the CV in the phone, one role's end date, and two numbers.
LINKEDIN_OFF = (LINKEDIN_OK.replace("+353 85 000 0001", "+380 50 000 0002")
                .replace("August 2022", "October 2022")
                .replace("over 100 tools", "87 tools")
                .replace("seven providers", "six providers"))


def make_root(linkedin: str | None, numbers: str | None = NUMBERS) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "cv.md").write_text(CV, encoding="utf-8")
    if numbers is not None:
        (root / "numbers.md").write_text(numbers, encoding="utf-8")
    if linkedin is not None:
        (root / "documents" / "linkedin").mkdir(parents=True)
        (root / "documents" / "linkedin" / "Profile.txt").write_text(linkedin, encoding="utf-8")
    return root


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(BIN), *args], capture_output=True, text=True, timeout=60)


def diff(root: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return run("diff", "--data", str(root), "--file", str(root / "documents/linkedin/Profile.txt"), *extra)


class Readback(unittest.TestCase):
    def test_matching_profile_has_a_definitive_empty_state(self):
        out = diff(make_root(LINKEDIN_OK))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("differences: 0 of 6 checked fields differ", out.stdout)

    def test_each_difference_is_named_with_both_sides(self):
        out = diff(make_root(LINKEDIN_OFF))
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = out.stdout.splitlines()
        self.assertIn("by_kind: differs 4", lines)
        self.assertIn("differences[4]{field,cv,seen,kind}:", lines)
        self.assertIn("  phone,+353 85 000 0001,+380 50 000 0002,differs", lines)
        self.assertIn("  role Acme Systems,Jan 2020 - Aug 2022,January 2020 - October 2022,differs", lines)
        self.assertIn("  number tools,over 100 tools,87 tools,differs", lines)
        self.assertIn("  number providers,seven bank providers,six providers,differs", lines)

    def test_a_missing_company_is_absent_not_differs(self):
        out = diff(make_root(LINKEDIN_OK.replace("Northwind & Co", "Elsewhere")))
        self.assertIn("  role Northwind & Co,Sep 2022 - Present,-,absent", out.stdout.splitlines())

    def test_numbers_not_listing_the_surface_are_not_checked(self):
        out = diff(make_root(LINKEDIN_OK))
        self.assertNotIn("agents", out.stdout)

    def test_rows_sharing_a_noun_do_not_report_each_others_number(self):
        two = NUMBERS + "| eight write tools (reserved) | 8 | CV, LI | repo | `grep` |\n"
        out = diff(make_root(LINKEDIN_OK, numbers=two))
        self.assertIn("  number tools,eight write tools,-,absent", out.stdout.splitlines())
        self.assertNotIn("differs", out.stdout)

    def test_long_values_are_cut_and_full_restores_them(self):
        long_row = "| 12 workflows that run every night across the whole stack of the platform and report back | 12 | LI | repo | `grep` |\n"
        root = make_root(LINKEDIN_OK + "9 workflows\n", numbers=NUMBERS + long_row)
        cut, whole = diff(root).stdout, diff(root, "--full").stdout
        self.assertIn("1 long values were cut: add --full to read them", cut)
        self.assertNotIn("across the whole stack of the platform and report back", cut)
        self.assertIn("12 workflows that run every night across the whole stack of the platform and report back", whole)

    def test_missing_numbers_file_warns_and_still_reads(self):
        out = diff(make_root(LINKEDIN_OK, numbers=None))
        self.assertEqual(out.returncode, 0)
        self.assertIn("warning: numbers.md is missing", out.stdout)

    def test_json_wraps_the_same_data_in_the_envelope(self):
        out = diff(make_root(LINKEDIN_OFF), "--json")
        body = json.loads(out.stdout)
        self.assertEqual((body["ok"], body["lane"], body["verb"], body["error"]), (True, "readback", "diff", None))
        self.assertEqual(len(body["data"]["differences"]), 4)

    def test_no_argument_home_view_lists_surfaces_and_commands(self):
        out = run("--data", str(make_root(LINKEDIN_OK)))
        self.assertEqual(out.returncode, 0)
        self.assertIn("surfaces[3]{surface,file,saved}:", out.stdout)
        self.assertIn("  linkedin,documents/linkedin/Profile.pdf,none", out.stdout)
        self.assertIn("commands[1]{command,usage,description}:", out.stdout)

    def test_missing_surface_text_is_a_structured_error(self):
        root = make_root(None)
        out = run("diff", "--data", str(root))
        self.assertEqual(out.returncode, 1)
        self.assertIn("error: no_surface_text:", out.stdout)
        self.assertIn("help: save the surface first", out.stdout)

    def test_missing_data_root_is_a_structured_error(self):
        out = run("diff", "--data", tempfile.mkdtemp())
        self.assertEqual(out.returncode, 1)
        self.assertIn("error: no_cv:", out.stdout)

    def test_usage_errors_exit_2_with_the_envelope_under_json(self):
        for args in (["bogus"], ["diff", "--surface", "myspace"], ["diff", "--file"]):
            out = run(*args, "--json")
            self.assertEqual(out.returncode, 2, args)
            body = json.loads(out.stdout)
            self.assertFalse(body["ok"])
            self.assertEqual(body["error"]["code"], "usage")


if __name__ == "__main__":
    unittest.main()
