"""Unit tests for career_apply. Run: python3 -m unittest discover -s tools/career-apply"""
import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import career_apply

JOB = {"schema": "li-scrape-job/1", "jobId": "4437630034",
       "source": "https://www.linkedin.com/jobs/view/4437630034/",
       "title": "Social Media Manager", "company": "Pardgroup",
       "location": "Dublin, County Dublin, Ireland", "description": "..."}
TODAY = "2026-08-21"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = Path(self.tmp.name)
        self.snap = self.client / "captures" / "2026-08-19T14-50-08Z"
        self.snap.mkdir(parents=True)
        (self.snap / "job.json").write_text(json.dumps(JOB))
        self.addCleanup(self.tmp.cleanup)

    def run_cli(self, *argv):
        """Returns (exit_code, parsed-json-or-None)."""
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = career_apply.main([*argv, "--json"], today=TODAY)
        out = buf.getvalue().strip()
        return code, (json.loads(out) if code == 0 and out else None)

    def add(self, *extra):
        return self.run_cli("add", str(self.client), str(self.snap), *extra)

    def close(self, row_id, status="ghosted"):
        self.run_cli("set", str(self.client), row_id, "--status", status)

    def cut(self, version, application_id="4437630034"):
        """A frozen cut of this posting, where `career cv version` puts it."""
        d = (self.client / "applications" / "pardgroup"
             / f"{application_id}-social-media-manager" / version)
        d.mkdir(parents=True)
        return d


class Add(Base):
    def test_company_and_role_come_from_the_capture_not_by_hand(self):
        # The ledger must not be able to disagree with the evidence it cites.
        _, d = self.add("--variant", "pardgroup")
        self.assertEqual((d["added"]["company"], d["added"]["role"]),
                         ("Pardgroup", "Social Media Manager"))
        self.assertEqual(d["added"]["source"], JOB["source"])

    def test_jd_is_stored_relative_to_the_client_dir(self):
        _, d = self.add()
        self.assertEqual(d["added"]["jd"], "captures/2026-08-19T14-50-08Z")

    def test_applied_defaults_to_today_and_followup_to_a_week_out(self):
        _, d = self.add()
        self.assertEqual(d["added"]["applied"], TODAY)
        self.assertEqual(d["added"]["followup"], "2026-08-28")

    def test_the_row_id_is_the_postings_vacancy_id(self):
        # It is what the applicant sees on the posting and types when chasing,
        # and the one thing that tells two live postings of a role apart.
        _, d = self.add()
        self.assertEqual(d["added"]["id"], "4437630034")

    def test_recording_the_same_posting_twice_is_a_usage_error(self):
        self.add()
        code, _ = self.add()
        self.assertEqual(code, 2)
        self.assertEqual(self.run_cli("list", str(self.client))[1]["count"], 1)

    def test_reapply_records_a_second_row_with_a_suffixed_id(self):
        self.add()
        self.close("4437630034")
        _, d = self.add("--reapply")
        self.assertEqual(d["added"]["id"], "4437630034-2")
        self.close("4437630034-2", "rejected")
        _, d = self.add("--reapply")
        self.assertEqual(d["added"]["id"], "4437630034-3")
        self.assertEqual(d["count"], 3)

    def test_reapply_is_refused_while_the_first_application_is_open(self):
        # A cut taken now still lands in the open application's folder, so a
        # suffixed row would name a folder no cut is in.
        self.add()
        buf = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(buf):
            code = career_apply.main(["add", str(self.client), str(self.snap), "--reapply"],
                                     today=TODAY)
        self.assertEqual(code, 2)
        self.assertIn("career apply set 4437630034 --status ghosted|withdrawn|rejected",
                      buf.getvalue())
        self.assertEqual(self.run_cli("list", str(self.client))[1]["count"], 1)

    def test_a_capture_without_a_vacancy_id_requires_an_explicit_id(self):
        # A careers-page snapshot has no jobId; guessing one would be worse
        # than refusing.
        (self.snap / "job.json").write_text(json.dumps(
            {k: v for k, v in JOB.items() if k != "jobId"}))
        code, _ = self.add()
        self.assertEqual(code, 2)
        _, d = self.add("--id", "acme-2026-09")
        self.assertEqual(d["added"]["id"], "acme-2026-09")

    def test_the_frozen_version_that_was_sent_is_recorded_and_listed(self):
        self.cut("v2")
        _, d = self.add("--variant", "pardgroup", "--version", "v2")
        self.assertEqual(d["added"]["version"], "v2")
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual(d["applications"][0]["version"], "v2")

    def test_a_version_that_was_never_frozen_for_this_posting_is_refused(self):
        self.cut("v1")
        code, _ = self.add("--version", "v2")
        self.assertEqual(code, 2)
        code, _ = self.add("--version", "2")
        self.assertEqual(code, 2)
        self.assertFalse((self.client / "applications.yml").exists())

    def test_a_reapplication_s_version_is_looked_up_in_its_own_cut_folder(self):
        self.cut("v1")
        self.add("--version", "v1")
        self.close("4437630034", "rejected")
        code, _ = self.add("--reapply", "--version", "v1")
        self.assertEqual(code, 2)          # the first application's v1 is not this one's
        self.cut("v1", "4437630034-2")
        _, d = self.add("--reapply", "--version", "v1")
        self.assertEqual(d["added"]["id"], "4437630034-2")

    def test_an_explicit_id_wins_over_the_captures(self):
        _, d = self.add("--id", "custom")
        self.assertEqual(d["added"]["id"], "custom")

    def test_a_bare_capture_timestamp_resolves(self):
        _, d = self.run_cli("add", str(self.client), "2026-08-19T14-50-08Z")
        self.assertEqual(d["added"]["jd"], "captures/2026-08-19T14-50-08Z")

    def test_a_snapshot_without_job_json_is_a_usage_error(self):
        # A profile capture is not a job post; recording one would be nonsense.
        bare = self.client / "captures" / "profile-snap"
        bare.mkdir(parents=True)
        code, _ = self.run_cli("add", str(self.client), str(bare))
        self.assertEqual(code, 2)

    def test_a_job_json_with_no_posting_fields_is_a_usage_error(self):
        snap = self.client / "captures" / "not-a-posting"
        snap.mkdir(parents=True)
        (snap / "job.json").write_text(json.dumps({"unrelated": 1}))
        code, _ = self.run_cli("add", str(self.client), str(snap), "--id", "x")
        self.assertEqual(code, 2)
        self.assertFalse((self.client / "applications.yml").exists())

    def test_a_bad_date_is_a_usage_error(self):
        code, _ = self.add("--applied", "19-08-2026")
        self.assertEqual(code, 2)


class ListAndSet(Base):
    def test_list_is_empty_before_anything_is_recorded(self):
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual((d["count"], d["applications"]), (0, []))

    def test_status_filter(self):
        self.add()
        self.run_cli("set", str(self.client), "4437630034", "--status", "interview")
        _, d = self.run_cli("list", str(self.client), "--status", "interview")
        self.assertEqual(d["count"], 1)
        _, d = self.run_cli("list", str(self.client), "--status", "sent")
        self.assertEqual(d["count"], 0)

    def test_a_terminal_status_clears_the_followup_date(self):
        # Otherwise a rejected application keeps surfacing in the chase queue.
        self.add()
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "rejected")
        self.assertIsNone(d["updated"]["followup"])

    def test_unknown_status_and_unknown_id_are_usage_errors(self):
        self.add()
        self.assertEqual(self.run_cli("set", str(self.client), "4437630034",
                                      "--status", "vibing")[0], 2)
        self.assertEqual(self.run_cli("set", str(self.client), "a999",
                                      "--status", "replied")[0], 2)

    def test_the_ledger_survives_a_round_trip_as_readable_yaml(self):
        self.add("--notes", "referred by a friend")
        text = (self.client / "applications.yml").read_text()
        self.assertIn("referred by a friend", text)
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual(d["applications"][0]["notes"], "referred by a friend")


class Followup(Base):
    """What is due to chase. See #24."""

    def due(self, on):
        return self.run_cli("followup", str(self.client), "--on", on)[1]

    def test_nothing_is_due_before_the_followup_date(self):
        self.add("--applied", "2026-08-19")          # followup 2026-08-26
        self.assertEqual(self.due("2026-08-25")["count"], 0)

    def test_due_on_the_day_and_overdue_after(self):
        self.add("--applied", "2026-08-19")
        self.assertEqual(self.due("2026-08-26")["due"][0]["days_overdue"], 0)
        self.assertEqual(self.due("2026-08-30")["due"][0]["days_overdue"], 4)

    def test_a_rejected_application_drops_out_of_the_queue(self):
        # Its followup was cleared at set-time; this guards both halves.
        self.add("--applied", "2026-08-19")
        self.run_cli("set", str(self.client), "4437630034", "--status", "rejected")
        self.assertEqual(self.due("2026-09-30")["count"], 0)

    def test_a_replied_application_is_still_worth_chasing(self):
        self.add("--applied", "2026-08-19")
        self.run_cli("set", str(self.client), "4437630034", "--status", "replied")
        self.assertEqual(self.due("2026-08-30")["count"], 1)

    def test_most_overdue_first(self):
        self.add("--applied", "2026-08-10")           # followup 08-17
        self.add("--applied", "2026-08-19", "--id", "board-7")   # followup 08-26
        due = self.due("2026-08-30")["due"]
        self.assertEqual([a["id"] for a in due], ["4437630034", "board-7"])
        self.assertGreater(due[0]["days_overdue"], due[1]["days_overdue"])


class Chasing(Base):
    """days-quiet and the chase recorder (#45). Both derived from data the
    ledger already holds - nothing new is stored except the notes marker."""

    def test_days_quiet_counts_from_applied(self):
        self.add("--applied", "2026-08-10")           # TODAY is 2026-08-21
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual(d["applications"][0]["days_quiet"], 11)
        self.assertEqual(d["applications"][0]["chases"], 0)

    def test_a_chase_restarts_the_quiet_clock_and_the_followup(self):
        self.add("--applied", "2026-08-01")
        _, d = self.run_cli("set", str(self.client), "4437630034",
                            "--chased", "2026-08-15")
        self.assertIn("chased 2026-08-15", d["updated"]["notes"])
        self.assertEqual(d["updated"]["followup"], "2026-08-22")   # chase + 7
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual(d["applications"][0]["days_quiet"], 6)    # from chase
        self.assertEqual(d["applications"][0]["chases"], 1)

    def test_a_bare_chased_flag_means_today(self):
        self.add("--applied", "2026-08-01")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--chased")
        self.assertIn(f"chased {TODAY}", d["updated"]["notes"])

    def test_chasing_keeps_existing_notes(self):
        self.add("--notes", "referred by a friend")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--chased")
        self.assertEqual(d["updated"]["notes"],
                         f"referred by a friend; chased {TODAY}")

    def test_an_explicit_followup_beats_the_chase_bump(self):
        self.add()
        _, d = self.run_cli("set", str(self.client), "4437630034",
                            "--chased", "--followup", "2026-09-15")
        self.assertEqual(d["updated"]["followup"], "2026-09-15")

    def test_chasing_a_closed_application_is_a_usage_error(self):
        self.add()
        self.run_cli("set", str(self.client), "4437630034", "--status", "rejected")
        code, _ = self.run_cli("set", str(self.client), "4437630034", "--chased")
        self.assertEqual(code, 2)

    def test_a_terminal_application_has_no_quiet_to_measure(self):
        self.add("--applied", "2026-08-10")
        self.run_cli("set", str(self.client), "4437630034", "--status", "ghosted")
        _, d = self.run_cli("list", str(self.client))
        self.assertIsNone(d["applications"][0]["days_quiet"])

    def test_a_hand_written_chase_marker_counts_too(self):
        # The marker is the format, not the flag - hand edits stay first-class.
        self.add()
        self.run_cli("set", str(self.client), "4437630034",
                     "--notes", "pinged recruiter, chased 2026-08-25, no reply")
        _, d = self.run_cli("followup", str(self.client), "--on", "2026-09-30")
        self.assertEqual(d["due"][0]["chases"], 1)

    def test_derived_fields_never_reach_the_ledger_file(self):
        self.add()
        self.run_cli("list", str(self.client))
        text = (self.client / "applications.yml").read_text()
        self.assertNotIn("days_quiet", text)
        self.assertNotIn("chases", text)

    def test_a_garbage_hand_typed_date_degrades_to_no_value(self):
        (self.client / "applications.yml").write_text(
            "applications:\n- id: a001\n  status: sent\n  applied: soonish\n")
        code, d = self.run_cli("list", str(self.client))
        self.assertEqual(code, 0)
        self.assertIsNone(d["applications"][0]["days_quiet"])


class HandEditedLedger(Base):
    """The file header says "Hand-editable", so it has to tolerate what a hand
    writes - not only what save() wrote. Every case here crashed with a raw
    traceback before."""

    def write(self, text):
        (self.client / "applications.yml").write_text(text)

    def test_an_applications_key_with_nothing_under_it(self):
        # `applications:` alone parses as None, not as an empty list.
        self.write("schema: career-apply/1\napplications:\n")
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual((d["count"], d["applications"]), (0, []))

    def test_an_unquoted_date_is_a_date_object_not_a_string(self):
        # YAML parses 2026-08-01 as datetime.date; we compare these as ISO
        # strings, so followup raised TypeError on a hand-written entry.
        self.write("applications:\n- id: a001\n  status: sent\n"
                   "  applied: 2026-08-01\n  followup: 2026-08-01\n")
        _, d = self.run_cli("followup", str(self.client), "--on", "2026-08-21")
        self.assertEqual(d["count"], 1)
        self.assertEqual(d["due"][0]["days_overdue"], 20)

    def test_applications_that_is_not_a_list_is_a_usage_error(self):
        self.write("applications: nope\n")
        self.assertEqual(self.run_cli("list", str(self.client))[0], 2)

    def test_a_ledger_that_is_not_valid_yaml_is_a_usage_error(self):
        self.write("applications:\n- id: [unclosed\n")
        for verb in ("list", "followup"):
            self.assertEqual(self.run_cli(verb, str(self.client))[0], 2, msg=verb)
        self.assertEqual(self.add()[0], 2)

    def test_an_entry_that_is_not_a_mapping_is_a_usage_error(self):
        self.write("applications:\n- just a string\n")
        self.assertEqual(self.run_cli("list", str(self.client))[0], 2)

    def test_a_hand_written_or_legacy_id_is_still_addressable(self):
        # Rows from before vacancy ids (a001) and hand-typed ids are just ids.
        self.write("applications:\n- id: a001\n  status: sent\n"
                   "- id: pardgroup-aug\n  status: sent\n")
        _, d = self.run_cli("set", str(self.client), "a001", "--status", "replied")
        self.assertEqual(d["updated"]["status"], "replied")
        _, d = self.add()
        self.assertEqual(d["added"]["id"], "4437630034")
        self.assertEqual(d["count"], 3)


class Reopening(Base):
    def test_reopening_a_rejected_application_restores_its_followup_date(self):
        # Otherwise it reads as live while being invisible to `followup`
        # forever - the exact lost thread the ledger exists to prevent.
        self.add("--applied", "2026-08-10")
        self.run_cli("set", str(self.client), "4437630034", "--status", "rejected")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "sent")
        self.assertEqual(d["updated"]["followup"], "2026-08-28")   # today + 7

    def test_an_explicit_followup_still_wins_over_the_restored_one(self):
        self.add()
        self.run_cli("set", str(self.client), "4437630034", "--status", "ghosted")
        _, d = self.run_cli("set", str(self.client), "4437630034",
                            "--status", "sent", "--followup", "2026-09-01")
        self.assertEqual(d["updated"]["followup"], "2026-09-01")

    def test_reopening_does_not_disturb_a_followup_that_is_still_set(self):
        self.add("--applied", "2026-08-10")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "replied")
        self.assertEqual(d["updated"]["followup"], "2026-08-17")


class Drafted(Base):
    """CK-7: a row can be prepared-not-sent, and then it is not chased."""

    def test_a_draft_has_no_applied_or_followup_date(self):
        _, d = self.add("--status", "drafted")
        e = d["added"]
        self.assertEqual((e["status"], e["applied"], e["followup"]),
                         ("drafted", None, None))

    def test_a_draft_is_listed_and_filterable_but_never_due(self):
        self.add("--status", "drafted")
        _, d = self.run_cli("list", str(self.client))
        self.assertEqual(d["applications"][0]["status"], "drafted")
        self.assertIsNone(d["applications"][0]["days_quiet"])
        _, d = self.run_cli("list", str(self.client), "--status", "drafted")
        self.assertEqual(d["count"], 1)
        _, d = self.run_cli("followup", str(self.client), "--on", "2999-01-01")
        self.assertEqual(d["count"], 0)

    def test_the_text_list_survives_a_row_with_no_applied_date(self):
        self.add("--status", "drafted")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(career_apply.main(["list", str(self.client)], today=TODAY), 0)
        self.assertIn("drafted", out.getvalue())

    def test_a_date_on_a_draft_is_a_usage_error(self):
        for flag in ("--applied", "--followup"):
            code, _ = self.add("--status", "drafted", flag, "2026-08-20")
            self.assertEqual(code, 2, flag)

    def test_add_only_starts_a_row_as_drafted_or_sent(self):
        code, _ = self.add("--status", "rejected")
        self.assertEqual(code, 2)

    def test_sending_a_draft_dates_it_today_and_starts_the_clock(self):
        self.add("--status", "drafted")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "sent")
        self.assertEqual((d["updated"]["applied"], d["updated"]["followup"]),
                         (TODAY, "2026-08-28"))

    def test_a_sent_row_keeps_its_original_applied_date(self):
        self.add("--applied", "2026-08-10")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "replied")
        self.assertEqual(d["updated"]["applied"], "2026-08-10")

    def test_nothing_to_chase_on_a_draft(self):
        self.add("--status", "drafted")
        code, _ = self.run_cli("set", str(self.client), "4437630034", "--chased")
        self.assertEqual(code, 2)


class Withdrawn(Base):
    def test_withdrawn_is_a_terminal_status_with_nothing_to_chase(self):
        self.add("--applied", "2026-08-10")
        _, d = self.run_cli("set", str(self.client), "4437630034", "--status", "withdrawn")
        self.assertEqual((d["updated"]["status"], d["updated"]["followup"]),
                         ("withdrawn", None))
        _, d = self.run_cli("followup", str(self.client), "--on", "2999-01-01")
        self.assertEqual(d["count"], 0)
        _, d = self.run_cli("list", str(self.client), "--status", "withdrawn")
        self.assertEqual((d["count"], d["applications"][0]["days_quiet"]), (1, None))
        code, _ = self.run_cli("set", str(self.client), "4437630034", "--chased")
        self.assertEqual(code, 2)


class SameRoleUnderAnotherId(Base):
    """CK-8: company plus normalised title, whatever the vacancy id."""

    def other_posting(self, **over):
        """The same role on another board: a different capture and vacancy id."""
        snap = self.client / "captures" / "2026-08-20T09-00-00Z"
        snap.mkdir(parents=True)
        (snap / "job.json").write_text(json.dumps({**JOB, "jobId": "board-77", **over}))
        return snap

    def test_a_second_id_for_the_same_role_warns_and_names_the_first(self):
        self.add()
        snap = self.other_posting(company="PARDGROUP Ltd.",
                                  title="Social Media Manager (Dublin)")
        code, d = self.run_cli("add", str(self.client), str(snap))
        self.assertEqual(code, 0)                         # a warning, never a refusal
        self.assertEqual(len(d["warnings"]), 1)
        self.assertIn("4437630034", d["warnings"][0])
        self.assertEqual(d["count"], 2)

    def test_the_text_output_carries_the_warning(self):
        self.add()
        snap = self.other_posting()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            career_apply.main(["add", str(self.client), str(snap)], today=TODAY)
        self.assertIn("warning:", out.getvalue())
        self.assertIn("4437630034", out.getvalue())

    def test_a_different_role_or_company_does_not_warn(self):
        self.add()
        for over in ({"title": "Community Manager"}, {"company": "Other Co"}):
            with self.subTest(over=over):
                snap = self.other_posting(**over)
                _, d = self.run_cli("add", str(self.client), str(snap))
                self.assertEqual(d["warnings"], [])
                self.run_cli("set", str(self.client), "board-77", "--status", "withdrawn")
                shutil.rmtree(snap)
                doc = career_apply.load(self.client)
                doc["applications"] = [a for a in doc["applications"] if a["id"] != "board-77"]
                career_apply.save(self.client, doc)

    def test_a_deliberate_reapply_to_the_same_posting_does_not_warn(self):
        self.add()
        self.close("4437630034")
        _, d = self.add("--reapply")
        self.assertEqual(d["warnings"], [])

    def test_a_first_row_has_no_warnings(self):
        self.assertEqual(self.add()[1]["warnings"], [])


class Referrals(Base):
    """A referral asked of a person, kept in the same ledger (#72). Every name
    here is invented."""

    def refer(self, *extra):
        return self.run_cli("refer", str(self.client), *extra)

    def test_a_referral_starts_asked_today_with_a_minted_handle(self):
        code, d = self.refer("Example Corp", "--via", "Ada Example")
        self.assertEqual(code, 0)
        r = d["added"]
        self.assertEqual((r["id"], r["company"], r["via"], r["asked"], r["outcome"]),
                         ("ref-1", "Example Corp", "Ada Example", TODAY, "asked"))
        self.assertIsNone(r["answered"])
        _, d = self.refer("Other Corp", "--on", "2026-08-20")
        self.assertEqual((d["added"]["id"], d["added"]["asked"]), ("ref-2", "2026-08-20"))

    def test_the_target_posting_is_carried_as_its_vacancy_id(self):
        _, d = self.refer("Pardgroup", "--id", "4437630034")
        self.assertEqual(d["added"]["vacancy"], "4437630034")

    def test_the_outcome_is_updated_and_dated(self):
        self.refer("Example Corp", "--via", "Ada Example")
        _, d = self.run_cli("outcome", str(self.client), "ref-1", "referred",
                            "--on", "2026-08-25")
        self.assertEqual((d["updated"]["outcome"], d["updated"]["answered"]),
                         ("referred", "2026-08-25"))
        _, d = self.run_cli("outcome", str(self.client), "ref-1", "no-reply")
        self.assertEqual(d["updated"]["answered"], TODAY)
        _, d = self.run_cli("outcome", str(self.client), "ref-1", "asked")
        self.assertIsNone(d["updated"]["answered"])

    def test_an_unknown_outcome_or_referral_is_a_usage_error(self):
        self.refer("Example Corp")
        self.assertEqual(self.run_cli("outcome", str(self.client), "ref-1", "maybe")[0], 2)
        self.assertEqual(self.run_cli("outcome", str(self.client), "ref-9", "declined")[0], 2)
        self.assertEqual(self.refer("Example Corp", "--on", "soon")[0], 2)
        self.assertEqual(self.refer("  ")[0], 2)

    def test_referrals_lists_every_handle_with_its_outcome(self):
        self.refer("Example Corp")
        self.refer("Other Corp")
        self.run_cli("outcome", str(self.client), "ref-2", "declined")
        _, d = self.run_cli("referrals", str(self.client))
        self.assertEqual(d["count"], 2)
        self.assertEqual([(r["id"], r["outcome"]) for r in d["referrals"]],
                         [("ref-1", "asked"), ("ref-2", "declined")])

    def test_referrals_share_the_file_without_touching_applications(self):
        self.add()
        self.refer("Example Corp")
        text = (self.client / "applications.yml").read_text()
        self.assertIn("referrals:", text)
        self.assertEqual(self.run_cli("list", str(self.client))[1]["count"], 1)

    def test_a_ledger_without_referrals_keeps_its_shape(self):
        self.add()
        self.assertNotIn("referrals", (self.client / "applications.yml").read_text())

    def test_a_hand_written_referral_with_unquoted_dates_loads(self):
        (self.client / "applications.yml").write_text(
            "referrals:\n- id: ref-4\n  company: Example Corp\n  asked: 2026-08-18\n"
            "  outcome: asked\n")
        _, d = self.run_cli("week", str(self.client), "--on", "2026-08-21")
        self.assertEqual(d["count"]["referrals"], 1)
        _, d = self.refer("Other Corp")
        self.assertEqual(d["added"]["id"], "ref-5")

    def test_referrals_that_is_not_a_list_is_a_usage_error(self):
        (self.client / "applications.yml").write_text("referrals: nope\n")
        self.assertEqual(self.run_cli("referrals", str(self.client))[0], 2)

    def test_the_text_output_names_the_handle(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            career_apply.main(["refer", str(self.client), "Example Corp",
                               "--via", "Ada Example"], today=TODAY)
        self.assertIn("ref-1", buf.getvalue())
        self.assertIn("Ada Example", buf.getvalue())


class Week(Base):
    """The weekly number: applications sent plus referrals asked in one ISO
    week (#72). 2026-08-21 is a Friday in 2026-W34 (Mon 08-17 to Sun 08-23)."""

    def week(self, on=TODAY):
        return self.run_cli("week", str(self.client), "--on", on)[1]

    def test_an_empty_ledger_counts_zero_for_the_week_holding_the_date(self):
        d = self.week()
        self.assertEqual((d["week"], d["from"], d["to"]),
                         ("2026-W34", "2026-08-17", "2026-08-23"))
        self.assertEqual(d["count"], {"sent": 0, "referrals": 0, "total": 0})

    def test_sent_applications_and_asked_referrals_count_by_their_date(self):
        self.add("--applied", "2026-08-17")               # Monday: in
        self.add("--id", "board-7", "--applied", "2026-08-16")  # Sunday before: out
        self.run_cli("refer", str(self.client), "Example Corp", "--on", "2026-08-23")
        self.run_cli("refer", str(self.client), "Other Corp", "--on", "2026-08-24")
        d = self.week()
        self.assertEqual([a["id"] for a in d["sent"]], ["4437630034"])
        self.assertEqual([r["id"] for r in d["referrals"]], ["ref-1"])
        self.assertEqual(d["count"], {"sent": 1, "referrals": 1, "total": 2})

    def test_an_application_that_moved_on_still_counts_in_its_send_week(self):
        self.add("--applied", "2026-08-18")
        self.run_cli("set", str(self.client), "4437630034", "--status", "rejected")
        self.assertEqual(self.week()["count"]["sent"], 1)

    def test_a_draft_is_not_sent_until_it_goes_out(self):
        self.add("--status", "drafted")
        self.assertEqual(self.week()["count"]["sent"], 0)
        self.run_cli("set", str(self.client), "4437630034", "--status", "sent")
        self.assertEqual(self.week()["count"]["sent"], 1)    # sent TODAY

    def test_a_referral_counts_in_the_week_it_was_asked_whatever_came_back(self):
        self.run_cli("refer", str(self.client), "Example Corp", "--on", "2026-08-19")
        self.run_cli("outcome", str(self.client), "ref-1", "declined", "--on", "2026-08-26")
        self.assertEqual(self.week()["count"]["referrals"], 1)
        self.assertEqual(self.week("2026-08-26")["count"]["referrals"], 0)

    def test_the_iso_week_crosses_the_year(self):
        d = self.week("2027-01-01")
        self.assertEqual((d["week"], d["from"], d["to"]),
                         ("2026-W53", "2026-12-28", "2027-01-03"))

    def test_on_defaults_to_today_and_a_bad_date_is_a_usage_error(self):
        _, d = self.run_cli("week", str(self.client))
        self.assertEqual(d["week"], "2026-W34")
        self.assertEqual(self.run_cli("week", str(self.client), "--on", "Sunday")[0], 2)

    def test_the_text_output_carries_the_total(self):
        self.add()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            career_apply.main(["week", str(self.client)], today=TODAY)
        self.assertIn("2026-W34", buf.getvalue())
        self.assertIn("weekly number 1", buf.getvalue())


class Review(Base):
    """#28: response rate by variant and by the sent cut's keyword coverage, on
    a fabricated ledger written by hand the way a real one is read."""

    REVIEW_JOB = {"title": "Platform Engineer", "company": "Example Corp",
                  "location": "Riverton",
                  "description": ["Experience with PostgreSQL and Kubernetes.",
                                  "You will build audit trails."]}
    ALL_TERMS = "Platform engineer. PostgreSQL, Kubernetes; build audit trails.\n"

    def setUp(self):
        super().setUp()
        self.rows = []

    def row(self, i, status="sent", variant="backend", cv=ALL_TERMS,
            version="v1", job_id=True, row_id=None):
        """One ledger row, its job snapshot and (when cv is not None) its
        frozen cut, at the layout `cv version` writes."""
        vid = f"J{i}"
        rid = row_id or vid
        snap = self.client / "captures" / f"2027-01-{i:02d}T00-00-00Z"
        snap.mkdir(parents=True)
        job = dict(self.REVIEW_JOB, **({"jobId": vid} if job_id else {}))
        (snap / "job.json").write_text(json.dumps(job))
        if cv is not None and version:
            cut = (self.client / "applications" / "example-corp"
                   / f"{rid.lower()}-platform-engineer" / version)
            cut.mkdir(parents=True)
            (cut / "CV.md").write_text(cv)
        self.rows.append({"id": rid, "jd": f"captures/{snap.name}",
                          "company": "Example Corp", "role": "Platform Engineer",
                          "variant": variant, "version": version,
                          "applied": "2027-01-04", "status": status,
                          "followup": None, "notes": ""})

    def ledger(self):
        career_apply.save(self.client, {"schema": career_apply.SCHEMA,
                                        "applications": self.rows})

    def review(self):
        self.ledger()
        code, d = self.run_cli("review", str(self.client))
        self.assertEqual(code, 0)
        return d

    def test_under_the_threshold_it_gives_counts_and_says_the_sample_is_too_small(self):
        n = career_apply.MIN_ROWS_FOR_RATES - 1
        for i in range(1, n + 1):
            self.row(i, status="replied" if i <= 3 else "sent")
        d = self.review()
        self.assertEqual((d["sent"], d["responded"]), (n, 3))
        self.assertFalse(d["rates"])
        self.assertIsNone(d["response_rate"])
        self.assertIn("too small", d["note"])
        self.assertEqual(d["by_variant"], [{"name": "backend", "sent": n,
                                            "responded": 3, "response_rate": None}])
        self.assertTrue(all(g["response_rate"] is None for g in d["by_coverage"]))

    def test_at_the_threshold_it_reports_rates_by_variant_and_coverage_band(self):
        # 10 fully covered backend cuts (4 answered), 5 bare platform cuts (1).
        for i in range(1, 11):
            self.row(i, status="interview" if i <= 4 else "sent")
        for i in range(11, 16):
            self.row(i, variant="platform", cv="Nothing relevant here.\n",
                     status="replied" if i == 11 else "rejected")
        d = self.review()
        self.assertTrue(d["rates"])
        self.assertIsNone(d["note"])
        self.assertEqual((d["sent"], d["responded"], d["response_rate"]),
                         (15, 5, round(5 / 15, 3)))
        by_variant = {g["name"]: g for g in d["by_variant"]}
        self.assertEqual(by_variant["backend"]["response_rate"], 0.4)
        self.assertEqual(by_variant["platform"]["response_rate"], 0.2)
        by_band = {g["name"]: (g["sent"], g["response_rate"]) for g in d["by_coverage"]}
        self.assertEqual(by_band, {"75-100%": (10, 0.4), "0-24%": (5, 0.2)})

    def test_coverage_is_the_cuts_share_of_the_postings_requirement_terms(self):
        self.row(1)
        self.row(2, cv="Nothing relevant here.\n")
        full, bare = self.review()["rows"]
        self.assertEqual(full["covered"], full["terms"])
        self.assertEqual((full["coverage"], full["band"]), (1.0, "75-100%"))
        self.assertEqual(full["cut"], "applications/example-corp/j1-platform-engineer/v1")
        self.assertEqual((bare["covered"], bare["coverage"], bare["band"]),
                         (0, 0.0, "0-24%"))

    def test_a_row_whose_cut_cannot_be_read_says_why_and_lands_in_no_cut(self):
        self.row(1, version=None)               # sent without --version
        self.row(2, cv=None)                    # names a cut never frozen
        no_version, no_cut = self.review()["rows"]
        self.assertIn("--version", no_version["reason"])
        self.assertIn("v1 not found", no_cut["reason"])
        self.assertEqual({no_version["band"], no_cut["band"]}, {career_apply.NO_CUT})

    def test_a_capture_without_a_vacancy_id_finds_the_cut_by_the_rows_id(self):
        self.row(1, job_id=False)
        self.row(2, job_id=False, row_id="J2-2")   # a --reapply row
        rows = self.review()["rows"]
        self.assertEqual([r["coverage"] for r in rows], [1.0, 1.0])
        self.assertEqual(rows[1]["cut"],
                         "applications/example-corp/j2-2-platform-engineer/v1")

    def test_drafts_are_not_sent_and_a_rejection_is_not_a_response(self):
        self.row(1, status="drafted")
        self.row(2, status="rejected")
        self.row(3, status="ghosted")
        self.row(4, status="interview")
        d = self.review()
        self.assertEqual((d["sent"], d["responded"]), (3, 1))
        self.assertNotIn("J1", [r["id"] for r in d["rows"]])

    def test_it_only_reads(self):
        self.row(1)
        self.ledger()
        before = {p: p.read_bytes() for p in self.client.rglob("*") if p.is_file()}
        self.run_cli("review", str(self.client))
        after = {p: p.read_bytes() for p in self.client.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_an_empty_ledger_is_zero_sent_not_an_error(self):
        code, d = self.run_cli("review", str(self.client))
        self.assertEqual(code, 0)
        self.assertEqual((d["sent"], d["rows"], d["rates"]), (0, [], False))

    def test_the_text_output_says_the_sample_is_too_small(self):
        self.row(1, status="replied")
        self.ledger()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = career_apply.main(["review", str(self.client)], today=TODAY)
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("1 application(s) sent, 1 answered", out)
        self.assertIn("too small for rates", out)
        self.assertNotIn("response rate", out)
        variant_line = next(l for l in out.splitlines() if l.strip().startswith("backend"))
        self.assertTrue(variant_line.rstrip().endswith("answered"), variant_line)



class Pack(Base):
    """The confirm-then-submit step: the client confirms one drafted
    application, and only then is it submitted on the company's own site and
    marked sent. `pack` is what that one confirmation is shown and what the
    form is filled from; it must refuse anything that may not go out."""

    ROOT = Path(__file__).resolve().parents[2]
    # As `jd add` writes a Greenhouse posting: the source is the company's own
    # application page.
    GH_JOB = {"schema": "li-scrape-job/1", "jobId": "4012345",
              "source": "https://job-boards.greenhouse.io/examplecorp/jobs/4012345",
              "title": "Platform Engineer", "company": "Example Corp",
              "location": "Riverton",
              "description": ["Experience with PostgreSQL and Kubernetes."]}
    PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"
    LETTER = (ROOT / "examples" / "applications" / "acme-corp"
              / "123-software-engineer-privacy-engineering" / "letter-v1.md")

    def setUp(self):
        super().setUp()
        shutil.copy(self.ROOT / "examples" / "profile.example.yml",
                    self.client / "profile.yml")
        self.gh = self.client / "captures" / "2026-12-20T09-00-00Z"
        self.gh.mkdir(parents=True)
        (self.gh / "job.json").write_text(json.dumps(self.GH_JOB))
        self.app = career_apply.ca.Application.of(self.client, self.GH_JOB, "4012345")

    def freeze(self, variant="headline: Platform Engineer | Backend\n"):
        """A cut frozen the way `cv version` freezes one, REVIEW.md skeleton
        and pending VERSIONS.md row included."""
        src = self.client / "build-src"
        src.mkdir(exist_ok=True)
        (src / "variant.yml").write_text(variant)
        (src / "CV.pdf").write_bytes(self.PDF)
        (src / "CV.md").write_text("# Ada Lovelace\nPlatform Engineer\n")
        return self.app.freeze({n: src / n for n in ("variant.yml", "CV.pdf", "CV.md")},
                               TODAY, "platform", "captures/2026-12-20T09-00-00Z")

    def draft(self, verdict="submittable", note=None, status="drafted",
              with_letter=True, **row):
        """A drafted row naming a reviewed cut, with the letter written for it."""
        version = self.freeze()
        if verdict:
            self.app.record_verdict(version, verdict, note)
        if with_letter:
            shutil.copy(self.LETTER, self.app.path / f"letter-{version}.md")
        self.run_cli("add", str(self.client), str(self.gh), "--status", "drafted",
                     "--variant", "platform", "--version", version)
        if status != "drafted" or row:
            doc = career_apply.load(self.client)
            doc["applications"][0].update(status=status, **row)
            career_apply.save(self.client, doc)
        return version

    def pack(self, *extra):
        return self.run_cli("pack", str(self.client), "4012345", *extra)

    def pack_error(self, *extra):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = career_apply.main(["pack", str(self.client), "4012345", *extra],
                                     today=TODAY)
        return code, err.getvalue()

    def test_a_reviewed_draft_packs_the_site_the_cut_the_letter_and_the_details(self):
        self.draft()
        code, d = self.pack()
        self.assertEqual(code, 0)
        self.assertEqual((d["id"], d["status"]), ("4012345", "drafted"))
        self.assertEqual(d["url"], "https://job-boards.greenhouse.io/examplecorp/jobs/4012345")
        self.assertEqual(d["cut"]["verdict"], "submittable")
        self.assertEqual(Path(d["cv"]["path"]).read_bytes(), self.PDF)
        self.assertEqual(d["cv"]["sha256"], hashlib.sha256(self.PDF).hexdigest())
        self.assertEqual(Path(d["letter"]["path"]).name, "letter-v1.md")
        self.assertTrue(d["letter"]["text"].startswith("Dear Hiring Team,"))
        # examples/profile.example.yml, the client's facts the form asks for.
        self.assertEqual(d["fields"], {
            "name": "Ada Lovelace", "location": "London, UK",
            "email": "ada@example.com", "phone": None,
            "linkedin": "https://linkedin.com/in/example",
            "github": "https://github.com/example", "website": None})

    def test_the_letter_text_leaves_out_the_reviewers_comment(self):
        # Every letter opens with a note for the review; pasted into a form it
        # would reach the employer.
        self.draft()
        _, d = self.pack()
        self.assertNotIn("<!--", d["letter"]["text"])
        self.assertNotIn("read by the same reviews", d["letter"]["text"])
        self.assertTrue(d["letter"]["text"].endswith("Sample Person"))

    def test_a_cut_with_no_letter_packs_none(self):
        self.draft(with_letter=False)
        _, d = self.pack()
        self.assertIsNone(d["letter"])

    def test_the_cuts_own_contacts_are_what_the_form_gets(self):
        # The form has to agree with the CV the cut shows, and a variant may
        # replace the profile's contacts wholesale.
        self.freeze(variant="contacts:\n  - href: mailto:ada.platform@example.com\n"
                            "  - href: tel:+353-1-555-0100\n")
        self.app.record_verdict("v1", "submittable", None)
        self.run_cli("add", str(self.client), str(self.gh), "--status", "drafted",
                     "--version", "v1")
        _, d = self.pack()
        self.assertEqual((d["fields"]["email"], d["fields"]["phone"],
                          d["fields"]["linkedin"]),
                         ("ada.platform@example.com", "+353-1-555-0100", None))

    def test_submittable_with_confirmations_carries_what_the_client_confirms(self):
        self.draft(verdict="submittable with confirmations",
                   note="Confirm: led the audit-trail rollout (summary line).")
        _, d = self.pack()
        self.assertEqual(d["cut"]["confirmations"],
                         ["Confirm: led the audit-trail rollout (summary line)."])

    def test_only_a_drafted_row_is_packed(self):
        # A row already sent must not go out twice, and a closed one not at all.
        for status in ("sent", "interview", "withdrawn"):
            with self.subTest(status=status):
                self.reset_client()
                self.draft(status=status)
                code, err = self.pack_error()
                self.assertEqual(code, 2)
                self.assertIn(f"4012345 is {status}, not drafted", err)

    def test_a_draft_naming_no_cut_is_refused(self):
        self.draft(version=None)
        code, err = self.pack_error()
        self.assertEqual(code, 2)
        self.assertIn("names no cut", err)

    def test_a_cut_not_reviewed_submittable_is_refused(self):
        for verdict, said in ((None, "not reviewed yet"), ("rejected", "rejected")):
            with self.subTest(verdict=verdict):
                self.reset_client()
                self.draft(verdict=verdict)
                code, err = self.pack_error()
                self.assertEqual(code, 1)
                self.assertIn(f"cut v1 of 4012345 is {said}", err)

    def test_a_linkedin_address_is_refused_and_a_company_page_is_taken(self):
        # Applying through LinkedIn writes to the client's account; the
        # LinkedIn lane is read-only (docs/CONTRACT.md, hard rules).
        self.draft(source=JOB["source"])
        code, err = self.pack_error()
        self.assertEqual(code, 2)
        self.assertIn("is LinkedIn", err)
        code, _ = self.pack_error("--url", "https://www.linkedin.com/jobs/view/4012345/apply/")
        self.assertEqual(code, 2)
        _, d = self.pack("--url", "https://careers.example.com/jobs/4012345/apply")
        self.assertEqual(d["url"], "https://careers.example.com/jobs/4012345/apply")

    def test_a_row_with_no_address_to_submit_on_is_refused(self):
        self.draft(source=None)
        code, err = self.pack_error()
        self.assertEqual(code, 2)
        self.assertIn("--url", err)

    def test_the_digest_changes_with_what_the_client_confirms_and_only_that(self):
        self.draft()
        first = self.pack()[1]["digest"]
        self.assertEqual(self.pack()[1]["digest"], first)
        letter = self.app.path / "letter-v1.md"
        text = letter.read_text()
        # A reworded reviewer comment reaches no employer: same application.
        letter.write_text(text.replace("Fabricated.", "Fabricated, reread."))
        self.assertEqual(self.pack()[1]["digest"], first)
        letter.write_text(text.replace("Dear Hiring Team,", "Dear Example Corp team,"))
        self.assertNotEqual(self.pack()[1]["digest"], first)
        letter.write_text(text)
        self.assertNotEqual(
            self.pack("--url", "https://careers.example.com/jobs/4012345")[1]["digest"],
            first)
        profile = self.client / "profile.yml"
        profile.write_text(profile.read_text().replace("ada@example.com", "ada@example.org"))
        self.assertNotEqual(self.pack()[1]["digest"], first)

    def test_it_only_reads_and_the_row_stays_drafted(self):
        self.draft()
        before = {p: p.read_bytes() for p in self.client.rglob("*") if p.is_file()}
        self.assertEqual(self.pack()[0], 0)
        after = {p: p.read_bytes() for p in self.client.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(career_apply.load(self.client)["applications"][0]["status"],
                         "drafted")

    def test_the_text_output_names_the_site_the_cut_and_the_digest(self):
        self.draft()
        digest = self.pack()[1]["digest"]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(career_apply.main(["pack", str(self.client), "4012345"],
                                               today=TODAY), 0)
        out = buf.getvalue()
        self.assertIn("submit on  https://job-boards.greenhouse.io/examplecorp/jobs/4012345",
                      out)
        self.assertIn("phone      (not in the profile)", out)
        self.assertIn(f"digest     {digest}", out)

    def reset_client(self):
        """A fresh client for the next subTest: the ledger and the cut folder
        start empty again."""
        for p in ("applications.yml", "applications"):
            target = self.client / p
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()


if __name__ == "__main__":
    unittest.main()
