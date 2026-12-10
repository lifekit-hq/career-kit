"""Every verb bin/career dispatches is named in the docs an agent reads first.

The verb reference (docs/COMMANDS.md), README.md, docs/CONTRACT.md's lane
table and the header of bin/career itself each list the verbs. #75 found all
four behind the dispatcher (`cv verdict`, `cv prep`, `jd add`, `apply
followup`, `linkedin benchmark` missing from one or another), because nothing
failed when a verb landed in bin/career alone. This suite is that failure.

The dispatched set is read from bin/career's `case` arms, not from a list kept
here, so a new verb is checked the moment it is wired in; the test below that
pins it to test_envelope.VERBS guards the parser itself.

Parsing bin/career's source is a deliberate tradeoff. It proves what the
dispatcher's text names, not what it routes: a commented-out guard or a
refactor of the dispatch shape changes what the parser sees without changing
behaviour. Without the parse, though, a verb added to bin/career but to
neither the verb reference nor CONTRACT.md (nor VERBS) would go undetected,
which is exactly the drift #75 closes.

Run:  python3 -m unittest discover -s tools/career-cli
"""
import re
import unittest
from pathlib import Path

from test_envelope import VERBS, contract_verbs

ROOT = Path(__file__).resolve().parents[2]
CAREER = ROOT / "bin" / "career"

# `career <lane> <verb>`, where <verb> may be an alternation (`add|list|set`).
MENTION = re.compile(r"\bcareer (\w+) ([a-z]+(?:\|[a-z]+)*)\b")


def dispatched_verbs(src: str) -> set[tuple[str, str]]:
    """(lane, verb) for every verb bin/career routes, plus ("doctor", "").

    The top-level `case "$lane" in` has its arms at two spaces; inside a lane,
    a verb is either an `if [ "$verb" = X ]` guard or a `case "$verb" in` arm
    at six spaces (deeper arms are argument parsing, not verbs).
    """
    body = src[src.index('case "$lane" in'):]
    out: set[tuple[str, str]] = set()
    lane = None
    for line in body.splitlines():
        top = re.match(r"^  ([a-z]+)\)", line)
        if top:
            lane = top.group(1)
            if lane == "doctor":
                out.add(("doctor", ""))
            continue
        if lane is None:
            continue
        guard = re.search(r'\[ "\$verb" = (\w+) \]', line)
        if guard:
            out.add((lane, guard.group(1)))
        arm = re.match(r"^      ([a-z]+(?:\|[a-z]+)*)\)", line)
        if arm:
            out |= {(lane, v) for v in arm.group(1).split("|")}
    return out


def mentioned(text: str, lanes: set[str]) -> set[tuple[str, str]]:
    """(lane, verb) for every `career <lane> <verb>` in text, for known lanes."""
    out = set()
    for lane, verbs in MENTION.findall(text):
        if lane in lanes:
            out |= {(lane, v) for v in verbs.split("|")}
    if re.search(r"\bcareer doctor\b", text):
        out.add(("doctor", ""))
    return out


def header(src: str) -> str:
    """bin/career's leading comment block, the in-file verb summary."""
    lines = src.splitlines()[1:]
    return "\n".join(line for line in lines[:next(
        i for i, line in enumerate(lines) if not line.startswith("#"))])


class EveryDispatchedVerbIsDocumented(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.src = CAREER.read_text(encoding="utf-8")
        cls.verbs = dispatched_verbs(cls.src)
        cls.lanes = {lane for lane, _ in cls.verbs if lane != "doctor"}

    def test_the_parser_sees_every_verb_the_envelope_suite_runs(self):
        # If bin/career's layout changes so the parser misses a verb, every
        # check below would pass vacuously for it; the envelope suite's
        # hand-kept table is the independent witness.
        self.assertEqual(self.verbs,
                         {(lane, verb) for lane, verb, _ in VERBS} | {("doctor", "")})

    def assert_names_every_verb(self, name, text):
        missing = self.verbs - mentioned(text, self.lanes)
        self.assertFalse(missing, f"{name} does not name: " + ", ".join(
            sorted(f"career {lane} {verb}".strip() for lane, verb in missing)))

    def assert_names_no_other_verb(self, name, text):
        extra = mentioned(text, self.lanes) - self.verbs
        self.assertFalse(extra, f"{name} names verbs bin/career does not dispatch: "
                         + ", ".join(sorted(f"career {lane} {verb}" for lane, verb in extra)))

    def test_the_verb_reference_names_every_verb(self):
        text = (ROOT / "docs" / "COMMANDS.md").read_text(encoding="utf-8")
        self.assert_names_every_verb("docs/COMMANDS.md", text)
        self.assert_names_no_other_verb("docs/COMMANDS.md", text)

    def test_the_readme_names_every_verb(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assert_names_every_verb("README.md", text)
        self.assert_names_no_other_verb("README.md", text)

    def test_the_bin_career_header_names_every_verb(self):
        text = header(self.src)
        self.assert_names_every_verb("bin/career's header", text)
        self.assert_names_no_other_verb("bin/career's header", text)

    def test_the_contract_lane_table_is_exactly_the_dispatched_verbs(self):
        # The table's "implemented" column is the contract's claim; a verb
        # missing from it is undocumented, one extra is a promise not kept.
        self.assertEqual(contract_verbs(), self.verbs - {("doctor", "")})
        text = (ROOT / "docs" / "CONTRACT.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"`career doctor`")


class TheCheckersCatchDrift(unittest.TestCase):
    """The helpers above, on inputs where the answer is known."""

    def test_a_verb_only_in_bin_career_is_reported_missing(self):
        src = 'case "$lane" in\n  cv)\n    case "$verb" in\n      build) ;;\n      shiny) ;;\n    esac\n    ;;\nesac\n'
        verbs = dispatched_verbs(src)
        self.assertEqual(verbs, {("cv", "build"), ("cv", "shiny")})
        self.assertEqual(verbs - mentioned("bin/career cv build", {"cv"}),
                         {("cv", "shiny")})

    def test_an_alternation_names_each_verb(self):
        self.assertEqual(mentioned("career apply add|list|set|followup [...]", {"apply"}),
                         {("apply", v) for v in ("add", "list", "set", "followup")})

    def test_prose_about_a_career_is_not_a_verb(self):
        self.assertEqual(mentioned("a career platform: every career work is", {"cv"}), set())

    def test_argument_parsing_arms_are_not_verbs(self):
        src = ('case "$lane" in\n  linkedin)\n    case "$verb" in\n      keywords)\n'
               '        case "$1" in\n            --job) ;;\n        esac\n        ;;\n'
               '    esac\n    ;;\n  doctor)\n    ;;\nesac\n')
        self.assertEqual(dispatched_verbs(src), {("linkedin", "keywords"), ("doctor", "")})


if __name__ == "__main__":
    unittest.main()
