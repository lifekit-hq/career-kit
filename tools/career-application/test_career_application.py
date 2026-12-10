"""Tests for the application folder module.
Run: python3 -m unittest discover -s tools/career-application"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import career_application as ca

JOB = {"jobId": "123", "title": "Platform Engineer", "company": "Acme Corp",
       "source": "https://example.com/jobs/123"}
STAMP = "2026-09-07T18-18-04Z"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client = Path(self.tmp.name) / "clients" / "sample"
        self.snap = self.client / "captures" / STAMP
        self.snap.mkdir(parents=True)
        (self.snap / "job.json").write_text(json.dumps(JOB))

    def files(self):
        src = Path(self.tmp.name) / "variant.yml"
        src.write_text("headline: Engineer\n")
        return {"variant.yml": src}


class Snapshot(Base):
    def test_the_three_forms_name_the_same_snapshot(self):
        for arg in (str(self.snap), f"captures/{STAMP}", STAMP):
            self.assertEqual(ca.resolve_snapshot(self.client, arg).resolve(),
                             self.snap.resolve(), arg)

    def test_a_miss_is_a_usage_error_naming_every_path_tried(self):
        with self.assertRaises(ca.Usage) as e:
            ca.resolve_snapshot(self.client, "nope")
        msg = str(e.exception)
        self.assertIn("no such job snapshot: nope", msg)
        for tried in ("nope", str(self.client / "nope"),
                      str(self.client / "captures" / "nope")):
            self.assertIn(tried, msg)

    def test_an_absolute_miss_is_not_listed_three_times(self):
        missing = str(self.client / "gone")
        with self.assertRaises(ca.Usage) as e:
            ca.resolve_snapshot(self.client, missing)
        self.assertEqual(str(e.exception).count(missing), 2)   # the arg, and one try

    def test_the_cli_prints_the_directory_or_exits_2(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ca.main(["snapshot", str(self.client), STAMP]), 0)
        self.assertEqual(Path(out.getvalue().strip()).resolve(), self.snap.resolve())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ca.main(["snapshot", str(self.client), "nope"]), 2)
            self.assertEqual(ca.main(["snapshot"]), 2)


class Job(Base):
    def test_a_job_capture_loads(self):
        self.assertEqual(ca.load_job(self.snap)["company"], "Acme Corp")

    def test_anything_else_is_a_usage_error_with_one_message(self):
        cases = {"missing": None, "corrupt": "{not json", "empty": "{}", "list": "[1]"}
        for name, body in cases.items():
            snap = self.client / "captures" / name
            snap.mkdir()
            if body is not None:
                (snap / "job.json").write_text(body)
            with self.assertRaises(ca.Usage, msg=name) as e:
                ca.load_job(snap)
            self.assertIn("has no readable job.json - is it a job capture?", str(e.exception))

    def test_the_vacancy_id_is_the_capture_s_or_the_explicit_one(self):
        self.assertEqual(ca.vacancy_id(JOB, None), "123")
        self.assertEqual(ca.vacancy_id({}, "x-9"), "x-9")
        self.assertEqual(ca.vacancy_id({"jobId": 42}, None), "42")
        with self.assertRaises(ca.Usage):
            ca.vacancy_id({"title": "t"}, None)


class ApplicationId(unittest.TestCase):
    def test_a_first_row_takes_the_vacancy_id(self):
        self.assertEqual(ca.ledger_id([], "123", False), "123")

    def test_a_second_row_is_refused_without_reapply(self):
        with self.assertRaises(ca.Usage) as e:
            ca.ledger_id([{"id": "123"}], "123", False)
        self.assertIn("--reapply", str(e.exception))

    def test_reapplications_count_up_from_2(self):
        rows = [{"id": "123", "status": "rejected"}]
        self.assertEqual(ca.ledger_id(rows, "123", True), "123-2")
        rows.append({"id": "123-2", "status": "ghosted"})
        self.assertEqual(ca.ledger_id(rows, "123", True), "123-3")

    def test_a_reapplication_is_refused_while_the_latest_row_is_live(self):
        for status in ("drafted", "sent", "replied", "interview"):
            for rows, live in (([{"id": "123", "status": status}], "123"),
                               ([{"id": "123", "status": "withdrawn"},
                                 {"id": "123-2", "status": status}], "123-2")):
                with self.assertRaises(ca.Usage, msg=status) as e:
                    ca.ledger_id(rows, "123", True)
                self.assertIn(f"career apply set {live} --status ghosted|withdrawn|rejected",
                              str(e.exception))

    def test_a_cut_belongs_to_the_live_application(self):
        self.assertEqual(ca.cut_application_id([], "123"), "123")
        for status in ("drafted", "sent", "replied", "interview"):
            self.assertEqual(ca.cut_application_id([{"id": "123", "status": status}], "123"),
                             "123", msg=status)
            rows = [{"id": "123", "status": "rejected"}, {"id": "123-2", "status": status}]
            self.assertEqual(ca.cut_application_id(rows, "123"), "123-2", msg=status)

    def test_a_cut_after_a_closed_application_prepares_the_reapplication(self):
        for status in ("rejected", "ghosted", "withdrawn"):
            rows = [{"id": "123", "status": status}]
            self.assertEqual(ca.cut_application_id(rows, "123"), "123-2", msg=status)
            self.assertEqual(ca.cut_application_id(rows, "123"),
                             ca.ledger_id(rows, "123", True))
        rows = [{"id": "123", "status": "rejected"}, {"id": "123-2", "status": "ghosted"}]
        self.assertEqual(ca.cut_application_id(rows, "123"), "123-3")

    def test_another_posting_s_rows_do_not_count(self):
        rows = [{"id": "1234", "status": "rejected"}, {"id": "123-x", "status": "rejected"}]
        self.assertEqual(ca.cut_application_id(rows, "123"), "123")

    def test_a_version_looks_like_v_and_a_positive_number(self):
        for good in ("v1", "v12"):
            self.assertEqual(ca.check_version(good), good)
        for bad in ("1", "v0", "V1", "v01", "v1a"):
            with self.assertRaises(ca.Usage, msg=bad):
                ca.check_version(bad)


class Folder(Base):
    def app(self, application_id="123"):
        return ca.Application.of(self.client, JOB, application_id)

    def test_the_folder_is_company_then_application_id_and_title(self):
        self.assertEqual(self.app().rel, "applications/acme-corp/123-platform-engineer")
        self.assertEqual(self.app("123-2").path.name, "123-2-platform-engineer")

    def test_freeze_writes_the_cut_its_review_and_a_pending_row(self):
        app = self.app()
        self.assertEqual(app.freeze(self.files(), "2026-09-07", "acme", "captures/x"), "v1")
        self.assertEqual(app.freeze(self.files(), "2026-09-08", "acme", "captures/x"), "v2")
        self.assertEqual(app.cuts(), [1, 2])
        versions = app.versions.read_text()
        self.assertIn("# Acme Corp, Platform Engineer, vacancy 123", versions)
        self.assertIn("| v2 | 2026-09-08 | acme | (pending review) |", versions)
        self.assertTrue((app.path / "v1" / ca.REVIEW).is_file())

    def test_a_cut_that_was_never_frozen_is_a_usage_error_naming_the_cuts(self):
        app = self.app()
        app.freeze(self.files(), "2026-09-07", "acme", "captures/x")
        self.assertEqual(app.cut("v1"), app.path / "v1")
        with self.assertRaises(ca.Usage) as e:
            app.cut("v2")
        self.assertIn("cuts: v1", str(e.exception))
        with self.assertRaises(ca.Usage) as e:
            self.app("999").cut("v1")
        self.assertIn("cuts: none", str(e.exception))

    def test_latest_prefers_the_newest_reapplication_folder(self):
        self.assertEqual(ca.Application.latest(self.client, JOB, None).path, self.app().path)
        for aid in ("123", "123-2", "123-10", "1234"):
            self.app(aid).path.mkdir(parents=True)
        self.assertEqual(ca.Application.latest(self.client, JOB, None).path.name,
                         "123-10-platform-engineer")

    def test_holding_and_at_find_folders_by_cut_and_by_path(self):
        self.app().freeze(self.files(), "2026-09-07", "acme", "captures/x")
        self.assertEqual([a.path for a in ca.Application.holding(self.client, "v1")],
                         [self.app().path])
        self.assertEqual(ca.Application.at(self.client, "acme-corp/123-platform-engineer").path,
                         self.app().path)
        with self.assertRaises(ca.Usage):
            ca.Application.at(self.client, "acme-corp/nope")

    def test_a_verdict_lands_in_both_records(self):
        app = self.app()
        app.freeze(self.files(), "2026-09-07", "acme", "captures/x")
        app.record_verdict("v1", "submittable", "Confirm the dates.")
        self.assertIn("| v1 | 2026-09-07 | acme | submittable |", app.versions.read_text())
        found = app.review()
        assert found is not None
        self.assertEqual(found[0], "v1")
        points = ca.review_points(found[1].read_text())
        self.assertEqual(points["verdict"], "submittable")
        self.assertEqual(points["points"], [{"section": "Verdict", "text": "Confirm the dates."}])

    def test_a_verdict_for_a_missing_cut_or_record_is_refused(self):
        app = self.app()
        with self.assertRaises(ca.Usage):
            app.record_verdict("v1", "rejected", None)
        (app.path / "v1").mkdir(parents=True)
        with self.assertRaises(ca.Failure):
            app.record_verdict("v1", "rejected", None)


class Record(unittest.TestCase):
    def test_the_review_verdict_line_is_replaced_not_duplicated(self):
        text = ca.review_skeleton(1, "d", "v", "s")
        once = ca.set_review_verdict(text, "rejected", None)
        twice = ca.set_review_verdict(once, "submittable", "note")
        self.assertEqual(twice.count("Verdict:"), 1)
        self.assertIn("Verdict: submittable", twice)
        self.assertEqual(ca.set_review_verdict(twice, "submittable", "note").count("note"), 1)

    def test_a_review_without_the_heading_gets_it(self):
        out = ca.set_review_verdict("# v1 review\n", "rejected", None)
        self.assertIn(f"{ca.VERDICT_HEADING}\n\nVerdict: rejected", out)

    def test_the_versions_row_is_rewritten_in_place(self):
        text = ca.versions_header(JOB, "s") + ca.versions_row("v1", "d", "x")
        out = ca.set_versions_verdict(text, "v1", "rejected")
        self.assertIn("| v1 | d | x | rejected |", out)
        with self.assertRaises(ca.Failure):
            ca.set_versions_verdict(text, "v2", "rejected")

    def test_the_skeleton_alone_has_no_review_points(self):
        self.assertEqual(ca.review_points(ca.review_skeleton(3, "d", "v", "s")),
                         {"points": [], "verdict": ""})


if __name__ == "__main__":
    unittest.main()
