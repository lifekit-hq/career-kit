"""Unit tests for the CV engine. Run:  python3 -m unittest test_generate

(The engine sits at the repo root, not under tools/, so it is not part of the
`discover -s tools/<dir>` sweep - run it by name.)
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

import generate

ROLE = {"key": "acme", "title": "Social Media & Recruiting", "company": "Acme",
        "start": "Jan. 2026", "end": "Present", "location": "Remote - Dublin",
        "bullets": ["Ran the channels day to day, writing every caption."]}

CFG = {"name": "Jane Doe", "headline": "Social Media Manager", "summary": "A - B",
       "sections": ["profile", "experience"], "experience": [ROLE]}


def cfg_with_bullets(*bullets):
    return dict(CFG, experience=[dict(ROLE, bullets=list(bullets))])


class CheckHighlights(unittest.TestCase):
    """RenderCV parses " - " inside a highlight as a new list item, silently
    splitting one bullet into two in the PDF and the ATS Markdown. See #15."""

    def test_clean_bullets_render(self):
        out = generate.to_rendercv(CFG, {})
        self.assertEqual(out["cv"]["sections"]["Experience"][0]["highlights"],
                         ROLE["bullets"])

    def test_dash_clause_in_a_bullet_is_rejected(self):
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(cfg_with_bullets("Ran the channels - daily."), {})
        self.assertIn(" - ", str(ctx.exception))
        self.assertIn("Ran the channels - daily.", str(ctx.exception))

    def test_every_offending_bullet_is_listed(self):
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(
                cfg_with_bullets("one - split", "fine, a comma", "two - split"), {})
        self.assertIn("2 bullet(s)", str(ctx.exception))

    def test_summary_and_location_may_contain_the_separator(self):
        # Neither is a Markdown list item, so neither splits.
        out = generate.to_rendercv(CFG, {})
        self.assertEqual(out["cv"]["sections"]["Profile"], ["A - B"])
        self.assertEqual(out["cv"]["sections"]["Experience"][0]["location"],
                         "Remote - Dublin")

    def test_hyphenated_words_and_ranges_are_not_flagged(self):
        generate.to_rendercv(cfg_with_bullets("End-to-end ownership, 2024-2026."), {})

    def test_project_and_education_bullets_are_checked_too(self):
        cfg = dict(CFG, sections=["projects"],
                   projects=[{"name": "p", "url": "https://e.com",
                              "bullets": ["a - b"]}])
        with self.assertRaises(SystemExit):
            generate.to_rendercv(cfg, {})


class CheckBulletTypes(unittest.TestCase):
    """A plain YAML scalar holding ": " parses as a one-key mapping. Passed
    through, RenderCV dies with an opaque KeyError and the build prints
    nothing. See #50."""

    def test_mapping_bullet_is_rejected_naming_the_bullet(self):
        cfg = cfg_with_bullets({"Built the service for its frontend": "one API surface."})
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(cfg, {})
        msg = str(ctx.exception)
        self.assertIn("Built the service for its frontend: one API surface.", msg)
        self.assertIn('": "', msg)
        self.assertIn("1 bullet(s)", msg)

    def test_quoted_colon_bullet_is_fine(self):
        # The same text as a real string (what quoting it in YAML yields).
        generate.to_rendercv(
            cfg_with_bullets("Built the service for its frontend: one API surface."), {})

    def test_project_and_education_bullets_are_checked_too(self):
        cfg = dict(CFG, sections=["projects"],
                   projects=[{"name": "p", "url": "https://e.com",
                              "bullets": [{"a": "b"}]}])
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(cfg, {})
        self.assertIn("[Projects] a: b", str(ctx.exception))


class CheckVoice(unittest.TestCase):
    """The CV voice is implied first person with no "so that" explanation and
    no hedging; a stray HTML entity is paste residue. The build fails naming
    the line. See #71."""

    MUST_FAIL = {
        "I": "I rebuilt the billing service.",
        "I'm": "I'm the owner of the billing service.",
        "me": "Ran the rollout, which taught me Kafka.",
        "my": "My team cut latency 40%.",
        "mine": "Owned the design, which was mine end to end.",
        "myself": "Wrote the migration myself.",
        "so that": "Added caching so that pages load faster.",
        ", so": "Cut p99 latency 40%, so pages load faster.",
        "prototype only": "Built a search service (prototype only).",
        "not used in production": "Shipped a Rust parser, not used in production.",
        "tried": "Tried event sourcing for the ledger.",
        "experimented": "Experimented with LLM ranking.",
    }

    MUST_PASS = (
        "Modelled the token economy for the in-game store.",
        "Wrote the weekly incident summary for leadership.",
        "Cut I/O wait 30% by batching disk writes.",
        "Led D&I programs across 3 offices.",
        "Automated I-9 checks for 400 hires.",
        "Added a retried, idempotent payment webhook.",
        "Ran an A/B experiment on onboarding, lifting activation 12%.",
        "Shipped the prototype to production in two weeks.",
        "Promoted to lead the ME region rollout.",
        "Owned CI/CD for six services; data mining over 2 TB.",
        "Cut costs so far by 20%.",
    )

    def test_each_case_fails_naming_the_line(self):
        for case, line in self.MUST_FAIL.items():
            with self.subTest(case=case), self.assertRaises(SystemExit) as ctx:
                generate.to_rendercv(cfg_with_bullets(line), {})
            self.assertIn(f"[Experience] {line}", str(ctx.exception))

    def test_lines_that_only_contain_a_pronoun_or_hedge_pass(self):
        for line in self.MUST_PASS:
            with self.subTest(line=line):
                generate.to_rendercv(cfg_with_bullets(line), {})

    def test_summary_is_checked(self):
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(dict(CFG, summary="I build backend systems."), {})
        self.assertIn("[Profile] I build backend systems.", str(ctx.exception))

    def test_every_offending_line_is_listed_with_its_reason(self):
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(cfg_with_bullets(
                "My rollout.", "Clean bullet.", "Tried Go so that it scales."), {})
        msg = str(ctx.exception)
        self.assertIn("2 line(s)", msg)
        self.assertIn("first-person pronoun 'My'", msg)
        self.assertIn("hedge phrase 'Tried'", msg)
        self.assertIn("\"so\" explanation clause 'so that'", msg)

    def test_project_and_education_bullets_are_checked_too(self):
        cfg = dict(CFG, sections=["projects"],
                   projects=[{"name": "p", "url": "https://e.com",
                              "bullets": ["Built it for my portfolio."]}])
        with self.assertRaises(SystemExit):
            generate.to_rendercv(cfg, {})


class CheckEntities(unittest.TestCase):
    """HTML escaping pasted from a web page reaches the PDF verbatim."""

    def fails(self, cfg, *expect):
        with self.assertRaises(SystemExit) as ctx:
            generate.to_rendercv(cfg, {})
        for e in expect:
            self.assertIn(e, str(ctx.exception))

    def test_named_entity_in_a_bullet_fails(self):
        self.fails(cfg_with_bullets("Built R&amp;D tooling."),
                   "R&amp;D", "HTML entity &amp;")

    def test_numeric_entity_fails(self):
        self.fails(cfg_with_bullets("Owned the &#8220;core&#8221; API."), "&#8220;")
        self.fails(cfg_with_bullets("Owned the &#x201C;core API."), "&#x201C;")

    def test_entity_in_a_company_name_fails(self):
        self.fails(dict(CFG, experience=[dict(ROLE, company="AT&amp;T")]),
                   "cv.sections.Experience[0].company")

    def test_company_name_with_a_stray_semicolon_fails(self):
        self.fails(dict(CFG, experience=[dict(ROLE, company="Acme Corp;")]),
                   "Acme Corp;", 'stray ";"')

    def test_project_name_with_a_stray_semicolon_fails(self):
        cfg = dict(CFG, sections=["projects"],
                   projects=[{"name": "ledger;", "url": "https://e.com",
                              "tech": "Go", "bullets": ["Built it."]}])
        self.fails(cfg, 'stray ";"')

    def test_plain_ampersand_and_inner_semicolon_pass(self):
        generate.to_rendercv(dict(
            CFG, experience=[dict(ROLE, company="Procter & Gamble",
                                  bullets=["Owned R&D tooling; cut build time 30%.",
                                           "Owned the P&L; grew revenue 20%.",
                                           "Led R&D; shipped 3 products."])]),
            {})


class Merge(unittest.TestCase):
    def test_variant_headline_replaces_the_profile_headline(self):
        merged = generate.merge(CFG, {"headline": "Social Media Manager | Reels"})
        self.assertEqual(merged["headline"], "Social Media Manager | Reels")

    def test_unknown_experience_key_is_a_hard_error(self):
        with self.assertRaises(SystemExit):
            generate.merge(CFG, {"experience_order": ["nope"]})


class UnicodeHygiene(unittest.TestCase):
    """Invisible controls and exotic spaces reach the PDF and the ATS Markdown
    unseen; a non-Latin lookalike makes a keyword unmatchable. See #18."""

    def render(self, cfg):
        return generate.to_rendercv(cfg, {})["cv"]

    def test_zero_width_and_soft_hyphen_are_stripped(self):
        cv = self.render(cfg_with_bullets("Grew\u200b the chan\u00adnels."))
        self.assertEqual(cv["sections"]["Experience"][0]["highlights"],
                         ["Grew the channels."])

    def test_bom_and_bidi_controls_are_stripped_from_any_field(self):
        cv = self.render(dict(CFG, headline="\ufeffSocial\u202e Media Manager"))
        self.assertEqual(cv["headline"], "Social Media Manager")

    def test_exotic_spaces_fold_to_u0020(self):
        cv = self.render(cfg_with_bullets("Ran\u00a0the\u2009channels\u202fdaily."))
        self.assertEqual(cv["sections"]["Experience"][0]["highlights"],
                         ["Ran the channels daily."])

    def test_nbsp_wrapped_separator_still_trips_the_bullet_check(self):
        # The fold has to run first, or #15's check never sees a plain " - ".
        with self.assertRaises(SystemExit) as ctx:
            self.render(cfg_with_bullets("Ran the channels\u00a0-\u00a0daily."))
        # Reported with the NBSPs already folded, i.e. as the text RenderCV sees.
        self.assertIn("Ran the channels - daily.", str(ctx.exception))

    def test_cyrillic_lookalike_is_a_hard_error_naming_the_codepoint(self):
        with self.assertRaises(SystemExit) as ctx:
            self.render(dict(CFG, headline="Social Media M\u0430nager"))
        msg = str(ctx.exception)
        self.assertIn("U+0430", msg)
        self.assertIn("cv.headline", msg)

    def test_fullwidth_latin_is_rejected_too(self):
        with self.assertRaises(SystemExit) as ctx:
            self.render(cfg_with_bullets("Owned \uff34ikTok end to end."))
        self.assertIn("U+FF34", str(ctx.exception))

    def test_every_offending_field_is_listed(self):
        with self.assertRaises(SystemExit) as ctx:
            self.render(dict(CFG, headline="M\u0430nager", summary="\u0435ditor"))
        self.assertIn("2 field(s)", str(ctx.exception))

    def test_plain_ascii_and_en_dash_are_left_alone(self):
        cv = self.render(cfg_with_bullets("Owned 2024\u20132026 end to end."))
        self.assertEqual(cv["sections"]["Experience"][0]["highlights"],
                         ["Owned 2024\u20132026 end to end."])


class ExampleProfileIsTheSchemaAnchor(unittest.TestCase):
    """CLAUDE.md calls examples/profile.example.yml the committed schema and
    fidelity anchor. It is the only profile CI can see - the clients/ tree is
    private (PRIVATE.md) - so if it drifts, nothing notices. See #26."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parent
        cls.path = root / "examples" / "profile.example.yml"
        cls.raw = cls.path.read_text(encoding="utf-8")
        cls.cfg = yaml.safe_load(cls.raw)
        cls.design = yaml.safe_load((root / "data" / "design.yaml").read_text())

    def test_it_still_builds(self):
        # Also exercises every guard: a " - " bullet or a confusable in here
        # raises, which is what makes CI's render job meaningful.
        doc = generate.to_rendercv(generate.merge(self.cfg, {}), self.design)
        self.assertTrue(doc["cv"]["sections"])

    def test_every_variant_key_is_documented(self):
        # A key a variant may override but the example never shows is a key
        # nobody knows exists.
        for key in generate.VARIANT_KEYS:
            with self.subTest(key=key):
                self.assertRegex(self.raw, rf"(?m)^#?\s*{key}:", msg=f"{key} undocumented")

    def test_every_section_builder_is_demonstrated(self):
        self.assertEqual(set(self.cfg["sections"]), set(generate.BUILDERS))

    def test_every_experience_field_the_builder_reads_is_present(self):
        for role in self.cfg["experience"]:
            for field in generate.EXPERIENCE_FIELDS:
                with self.subTest(role=role.get("key"), field=field):
                    self.assertIn(field, role)

    def test_it_is_still_fabricated(self):
        # Committed file, public repo: a real profile pasted in here leaks an
        # identity, which PRIVATE.md treats as the one unrecoverable mistake.
        self.assertIn("Ada Lovelace", self.raw)
        self.assertIn("example.com", self.raw)


# RenderCV's Markdown header template renders email, phone, location, website and
# social networks only, so a labelled link (custom_connection) never reaches the
# text an ATS parser reads. See CK-6.
RENDERED_MD = """# Jane Doe's CV

- Email: [jane@example.com](mailto:jane@example.com)
- Location: Dublin, Ireland
- GitHub: [example](https://github.com/example)


# Profile
Text.
"""

LINKED_DOC = {"cv": {"custom_connections": [
    {"placeholder": "LinkedIn", "url": "https://linkedin.com/in/example",
     "fontawesome_icon": "linkedin"}]}}


class AtsMarkdownCarriesTheCustomConnections(unittest.TestCase):
    def test_the_linkedin_link_is_added_to_the_header(self):
        out = generate.patch_ats_markdown(RENDERED_MD, LINKED_DOC)
        self.assertIn("- LinkedIn: [LinkedIn](https://linkedin.com/in/example)", out)

    def test_it_lands_inside_the_header_before_the_first_section(self):
        out = generate.patch_ats_markdown(RENDERED_MD, LINKED_DOC)
        self.assertLess(out.index("linkedin.com/in/example"), out.index("# Profile"))
        self.assertGreater(out.index("linkedin.com/in/example"),
                           out.index("- GitHub:"))

    def test_patching_twice_changes_nothing(self):
        once = generate.patch_ats_markdown(RENDERED_MD, LINKED_DOC)
        self.assertEqual(generate.patch_ats_markdown(once, LINKED_DOC), once)

    def test_no_custom_connection_means_no_change(self):
        self.assertEqual(generate.patch_ats_markdown(RENDERED_MD, {"cv": {}}),
                         RENDERED_MD)

    def test_an_unknown_icon_is_a_plain_link(self):
        doc = {"cv": {"custom_connections": [
            {"placeholder": "Portfolio", "url": "https://example.com/p",
             "fontawesome_icon": "link"}]}}
        self.assertIn("- Link: [Portfolio](https://example.com/p)",
                      generate.patch_ats_markdown(RENDERED_MD, doc))

    def test_a_profile_with_a_labelled_linkedin_contact_yields_the_connection(self):
        cfg = dict(CFG, contacts=[
            {"href": "https://linkedin.com/in/example", "label": "LinkedIn"}])
        doc = generate.to_rendercv(cfg, {})
        self.assertIn("- LinkedIn: [LinkedIn](https://linkedin.com/in/example)",
                      generate.ats_connection_lines(doc))

    def test_the_file_form_rewrites_the_markdown_in_place(self):
        with tempfile.TemporaryDirectory() as d:
            gen, md = Path(d) / "v.rendercv.yaml", Path(d) / "Jane_Doe_CV.md"
            gen.write_text(yaml.safe_dump(LINKED_DOC))
            md.write_text(RENDERED_MD)
            self.assertTrue(generate.patch_ats_file(gen, md))
            self.assertIn("linkedin.com/in/example", md.read_text())
            self.assertFalse(generate.patch_ats_file(gen, md))


# RenderCV 2.8's own Markdown for a fabricated profile with every contact kind,
# before patch_ats_markdown ran, and the generated doc it was rendered from. Its
# PDF prints the headline under the name and the LinkedIn label in the contact
# line; this Markdown has neither.
FULL_DOC = {"cv": {
    "name": "Ada Lovelace",
    "headline": "Senior Software Engineer | Backend & Platform",
    "location": "London, UK", "email": "ada@example.com",
    "phone": "+442079460958", "website": "https://example.com/ada",
    "social_networks": [{"network": "GitHub", "username": "example"}],
    "custom_connections": [{"placeholder": "LinkedIn",
                            "url": "https://linkedin.com/in/ada-lovelace-0123",
                            "fontawesome_icon": "linkedin"}]}}

FULL_MD = """# Ada Lovelace's CV

- Phone: +44 20 7946 0958
- Email: [ada@example.com](mailto:ada@example.com)
- Location: London, UK
- Website: [example.comada](https://example.com/ada)
- GitHub: [example](https://github.com/example)


# Profile
Engineer with N years building reliable services.
"""

HEADLINE = "Senior Software Engineer | Backend & Platform"


class AtsMarkdownCarriesTheHeadline(unittest.TestCase):
    """The PDF prints the headline under the name, so the ATS text that
    `cv ats` prints and `cv match` reads carries it there too."""

    def test_the_headline_is_its_own_line_right_under_the_name(self):
        lines = generate.patch_ats_markdown(FULL_MD, FULL_DOC).split("\n")
        self.assertEqual(lines[:4], ["# Ada Lovelace's CV", "", HEADLINE, ""])
        self.assertEqual(lines[4], "- Phone: +44 20 7946 0958")

    def test_patching_twice_keeps_one_headline(self):
        once = generate.patch_ats_markdown(FULL_MD, FULL_DOC)
        self.assertEqual(generate.patch_ats_markdown(once, FULL_DOC), once)
        self.assertEqual(once.count(HEADLINE), 1)

    def test_a_headline_the_template_already_prints_is_not_repeated(self):
        md = FULL_MD.replace("# Ada Lovelace's CV\n",
                             f"# Ada Lovelace's CV\n\n*{HEADLINE}*\n")
        doc = {"cv": dict(FULL_DOC["cv"], custom_connections=[])}
        self.assertEqual(generate.patch_ats_markdown(md, doc), md)


class AtsHeaderGaps(unittest.TestCase):
    """A build fails while any header text the PDF prints is missing from the
    ATS text: the template dropped a labelled link first and the headline
    second, so the check names a third drop instead of letting it pass."""

    def test_the_template_alone_drops_the_headline_and_the_link(self):
        self.assertEqual(generate.ats_header_gaps(FULL_MD, FULL_DOC),
                         [f"headline: {HEADLINE}", "link: LinkedIn"])

    def test_the_patched_markdown_has_every_header_text(self):
        patched = generate.patch_ats_markdown(FULL_MD, FULL_DOC)
        self.assertEqual(generate.ats_header_gaps(patched, FULL_DOC), [])

    def test_a_phone_line_the_markdown_lacks_is_named(self):
        patched = generate.patch_ats_markdown(FULL_MD, FULL_DOC)
        no_phone = patched.replace("- Phone: +44 20 7946 0958\n", "")
        self.assertEqual(generate.ats_header_gaps(no_phone, FULL_DOC),
                         ["phone: +442079460958"])

    def test_every_header_key_to_rendercv_writes_is_one_the_check_reads(self):
        cfg = dict(CFG, location="London, UK", contacts=[
            {"href": "mailto:ada@example.com"}, {"href": "tel:+442079460958"},
            {"href": "https://example.com/ada"},
            {"href": "https://github.com/example"},
            {"href": "https://linkedin.com/in/ada-lovelace-0123",
             "label": "LinkedIn"}])
        keys = set(generate.to_rendercv(cfg, {})["cv"]) - {"sections"}
        self.assertEqual(keys, set(generate.HEADER_FIELDS))

    def test_the_file_form_fails_when_the_title_changes_shape(self):
        # A template that titles the CV "## Ada Lovelace" leaves the patch no
        # title to anchor to: the build must say so, not ship the shorter text.
        with tempfile.TemporaryDirectory() as d:
            gen, md = Path(d) / "v.rendercv.yaml", Path(d) / "Ada_Lovelace_CV.md"
            gen.write_text(yaml.safe_dump(FULL_DOC))
            md.write_text(FULL_MD.replace("# Ada Lovelace's CV", "## Ada Lovelace"))
            with self.assertRaises(SystemExit) as ctx:
                generate.patch_ats_file(gen, md)
            self.assertIn(f"headline: {HEADLINE}", str(ctx.exception))
            self.assertIn("link: LinkedIn", str(ctx.exception))

    def test_the_file_form_writes_the_headline_and_passes(self):
        with tempfile.TemporaryDirectory() as d:
            gen, md = Path(d) / "v.rendercv.yaml", Path(d) / "Ada_Lovelace_CV.md"
            gen.write_text(yaml.safe_dump(FULL_DOC))
            md.write_text(FULL_MD)
            self.assertTrue(generate.patch_ats_file(gen, md))
            self.assertEqual(md.read_text().split("\n")[2], HEADLINE)


class DataRoot(unittest.TestCase):
    """$CAREER_KIT_HOME moves clients/ and build/ out of the checkout. CK-2."""

    def test_unset_means_the_checkout(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CAREER_KIT_HOME", None)
            self.assertEqual(generate.data_root(), generate.ROOT)

    def test_set_means_that_directory(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"CAREER_KIT_HOME": d}):
            self.assertEqual(generate.data_root(), Path(d).resolve())

    def test_a_missing_directory_is_refused_not_created(self):
        with tempfile.TemporaryDirectory() as d:
            gone = str(Path(d) / "nope")
            with mock.patch.dict(os.environ, {"CAREER_KIT_HOME": gone}):
                with self.assertRaises(SystemExit) as ctx:
                    generate.data_root()
            self.assertIn("CAREER_KIT_HOME", str(ctx.exception))
            self.assertFalse(Path(gone).exists())


def forbid(*phrases):
    return [{"phrase": p, "key": generate._phrase_key(p), "reason": ""} for p in phrases]


class ForbiddenClaims(unittest.TestCase):
    """CK-12: a claim the client cannot back is written down once, and every
    later build is checked against it."""

    def build(self, forbidden, *bullets):
        return generate.to_rendercv(cfg_with_bullets(*bullets), {}, forbidden)

    def test_a_forbidden_phrase_fails_the_build_and_names_phrase_and_text(self):
        with self.assertRaises(SystemExit) as ctx:
            self.build(forbid("least-privilege"), "Designed least-privilege access.")
        msg = str(ctx.exception)
        self.assertIn("'least-privilege'", msg)
        self.assertIn("Designed least-privilege access.", msg)

    def test_the_match_is_on_the_words_not_the_spelling(self):
        for text in ("Enforced LEAST PRIVILEGE on every role.",
                     "Enforced least  privilege   on every role.",
                     "Enforced least-privileged roles."):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                self.build(forbid("least-privilege"), text)

    def test_a_clean_cv_builds(self):
        out = self.build(forbid("every operation is audited", "least-privilege"),
                         "Built an audit log for admin actions.")
        self.assertEqual(out["cv"]["sections"]["Experience"][0]["highlights"],
                         ["Built an audit log for admin actions."])

    def test_every_hit_is_listed_with_its_reason(self):
        forbidden = [{"phrase": "every operation is audited", "reason": "a log, not a guarantee",
                      "key": generate._phrase_key("every operation is audited")}]
        with self.assertRaises(SystemExit) as ctx:
            self.build(forbidden + forbid("least-privilege"),
                       "Every operation is audited.", "Used least-privilege roles.")
        msg = str(ctx.exception)
        self.assertIn("2 forbidden claim(s)", msg)
        self.assertIn("a log, not a guarantee", msg)

    def test_the_headline_summary_and_skills_are_checked_not_only_bullets(self):
        for field, value in (("headline", "Least-Privilege Specialist"),
                             ("summary", "Known for least privilege design.")):
            with self.subTest(field=field), self.assertRaises(SystemExit):
                generate.to_rendercv(dict(CFG, **{field: value}), {}, forbid("least privilege"))

    def test_a_hidden_character_inside_the_phrase_does_not_dodge_the_check(self):
        with self.assertRaises(SystemExit):
            self.build(forbid("least privilege"), "Used least\u200b privilege roles.")

    def test_no_list_means_no_check(self):
        generate.to_rendercv(cfg_with_bullets("Used least-privilege roles."), {})


class LoadForbidden(unittest.TestCase):
    def load(self, text=None):
        with tempfile.TemporaryDirectory() as d:
            if text is not None:
                (Path(d) / generate.FORBIDDEN_FILE).write_text(text)
            return generate.load_forbidden(Path(d))

    def test_no_file_is_no_list(self):
        self.assertEqual(self.load(), [])

    def test_a_bare_list_of_phrases_and_reasoned_entries(self):
        got = self.load("- least-privilege\n- phrase: every operation is audited\n"
                        "  reason: it is a log\n")
        self.assertEqual([(c["phrase"], c["reason"]) for c in got],
                         [("least-privilege", ""), ("every operation is audited", "it is a log")])

    def test_a_forbidden_key_holding_the_list(self):
        self.assertEqual(len(self.load("forbidden:\n  - a claim\n")), 1)

    def test_an_empty_list_is_no_list(self):
        self.assertEqual(self.load("forbidden: []\n"), [])

    def test_a_file_that_lists_nothing_or_mis_keys_it_is_refused(self):
        for text in ("", "# only a comment\n", "forbidden:\n", "forbiden:\n  - a claim\n",
                     "claims:\n  - a claim\n"):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                self.load(text)

    def test_an_entry_that_would_match_everything_is_refused(self):
        for text in ("- ''\n", "- '--'\n", "- {reason: x}\n", "- 5\n"):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                self.load(text)

    def test_a_non_list_is_refused(self):
        with self.assertRaises(SystemExit):
            self.load("forbidden: nope\n")


if __name__ == "__main__":
    unittest.main()
