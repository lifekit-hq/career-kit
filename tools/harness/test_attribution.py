"""The outer-loop attribution script (#66 ex.7): a fixture of three fake runs
asserts the counts (allowed case); a corrupt log line is reported, not fatal
(blocked case); inputs are never written.

Everything is invented: a throwaway state dir with a state.sqlite shaped like
no-mistakes', per-run logs, and a hooks log. Nothing touches ~/.no-mistakes.
"""
import contextlib
import hashlib
import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import attribution

SCHEMA = """
CREATE TABLE repos (id INTEGER PRIMARY KEY, upstream_url TEXT, working_path TEXT);
CREATE TABLE runs (id TEXT PRIMARY KEY, repo_id INTEGER, branch TEXT, status TEXT, created_at INTEGER,
                   updated_at INTEGER);
CREATE TABLE step_results (id INTEGER PRIMARY KEY, run_id TEXT, step_name TEXT);
CREATE TABLE step_rounds (id INTEGER PRIMARY KEY, step_result_id INTEGER, round INTEGER,
                          findings_json TEXT, selected_finding_ids TEXT);
"""


def ts(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def findings(*items):
    return json.dumps({"findings": [dict(zip(("id", "file", "action", "description"), i, strict=True)) for i in items]})


R1_UNUSED = ("review-1", "a.py", "auto-fix", "An unused import was left behind.")
R1_README = ("review-2", "b.py", "auto-fix", "The readme is stale after this change.")
R2_SCOPE = ("review-1", "c.py", "ask-user", "Adds an option beyond the brief.")
R2_TEST = ("review-2", "d.py", "auto-fix", "No test covers the new branch.")


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state = self.dir / "state"
        (self.state / "logs").mkdir(parents=True)
        db = sqlite3.connect(self.state / "state.sqlite")
        db.executescript(SCHEMA)
        db.execute("INSERT INTO repos VALUES (1, 'https://github.com/example/career-kit', '/w/career-kit')")
        db.execute("INSERT INTO repos VALUES (2, 'https://github.com/example/other', '/w/other')")
        for run, repo, branch, created in (("r1", 1, "fm/a", 100), ("r2", 1, "fm/b", 200), ("r3", 1, "fm/c", 300),
                                           ("r9", 2, "fm/other", 150)):
            db.execute("INSERT INTO runs VALUES (?, ?, ?, 'completed', ?, ?)", (run, repo, branch, created, created + 50))
        sid = iter(range(1, 20))

        def step(run, name, *rounds):
            s = next(sid)
            db.execute("INSERT INTO step_results VALUES (?, ?, ?)", (s, run, name))
            for n, (fj, sel) in enumerate(rounds, 1):
                db.execute("INSERT INTO step_rounds (step_result_id, round, findings_json, selected_finding_ids) "
                           "VALUES (?, ?, ?, ?)", (s, n, fj, sel))

        # r1: two rounds, review-1 repeats in round 2 (counted once); only review-1 was sent to a fix round.
        step("r1", "review", (findings(R1_UNUSED, R1_README), json.dumps(["review-1"])),
             (findings(R1_UNUSED), json.dumps(["review-1"])))
        # r2: one round, both selected.
        step("r2", "review", (findings(R2_SCOPE, R2_TEST), json.dumps(["review-1", "review-2"])))
        # r3: clean review round, then a test round whose stored findings are unparseable.
        step("r3", "review", (None, None))
        step("r3", "test", ("{not json", None))
        step("r9", "review", (findings(R1_UNUSED), json.dumps(["review-1"])))  # another repo: never counted
        db.commit()
        db.close()
        for run, rebase, push, review in (
                ("r1", "conflicts detected\n", "pushed successfully\n", "user-fix round starting\nuser-fix round starting\n"),
                ("r2", "", "pushed successfully\n", ""), ("r3", "", "", "")):
            d = self.state / "logs" / run
            d.mkdir()
            (d / "rebase.log").write_text(rebase)
            (d / "push.log").write_text(push)
            (d / "review.log").write_text(review)
            (d / "test.log").write_text("SECRET-TEST-OUTPUT\n")
        self.hooks = self.dir / "hooks.log.jsonl"
        # The runs span 100 (r1 created) to 350 (r3 updated_at); the two last records fall outside it.
        self.hooks.write_text("\n".join([
            json.dumps({"ts": ts(120), "hook": "PreToolUse", "decision": "allow"}),
            json.dumps({"ts": ts(220), "hook": "PreToolUse", "decision": "block:private-contract"}),
            json.dumps({"ts": ts(340), "hook": "Stop", "decision": "block:red-tests"}),
            "{this line is corrupt", "",
            json.dumps({"ts": ts(99), "hook": "PreToolUse", "decision": "block:before-the-window"}),
            json.dumps({"ts": ts(351), "hook": "Stop", "decision": "block:after-the-window"}),
        ]))

    def args(self, *extra):
        return ["--state-dir", str(self.state), "--hooks-log", str(self.hooks), "--window", "20", *extra]

    def summary(self, *extra):
        out = self.dir / "summary.json"
        self.assertEqual(attribution.main(self.args("--out", str(out), *extra)), 0)
        return json.loads(out.read_text())

    def digest(self):
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.dir.rglob("*"))
                if p.is_file() and p.name != "summary.json"}


class Allowed(Fixture):
    def test_counts_over_the_three_runs_of_this_repo_only(self):
        s = self.summary()
        self.assertEqual(s["window"]["runs"], 3)
        self.assertEqual((s["window"]["first_run"], s["window"]["last_run"]), ("r1", "r3"))
        self.assertEqual(s["findings_total"], 4)
        self.assertEqual(s["findings_by_owner"],
                         {"disposition": 2, "gate_error": 1, "decomposition": 1, "harness_load": 0})

    def test_recurrence_per_class_and_rounds_per_run(self):
        s = self.summary()
        for cls in ("style", "docs", "scope", "missing-test"):
            self.assertEqual(s["recurrence_by_class"][cls], {"findings": 1, "runs": 1, "recurring": False}, cls)
        self.assertEqual(s["review_rounds"]["per_run"], {"r1": 2, "r2": 1, "r3": 1})
        self.assertEqual((s["review_rounds"]["mean"], s["review_rounds"]["max"]), (1.33, 2))

    def test_rebase_conflicts_pushes_and_fix_rounds(self):
        s = self.summary()
        self.assertEqual((s["rebase_conflicts"], s["pushes"]), (1, 2))
        self.assertEqual({r["run"]: r["fix_rounds"] for r in s["runs"]}, {"r1": 2, "r2": 0, "r3": 0})

    def test_hook_fires_and_blocks_per_hook(self):
        h = self.summary()["hooks"]
        self.assertEqual(h["per_hook"]["PreToolUse"]["fires"], 2)
        self.assertEqual(h["per_hook"]["PreToolUse"]["blocks"], 1)
        self.assertEqual(h["per_hook"]["Stop"], {"fires": 1, "blocks": 1, "decisions": {"block": 1}})
        self.assertEqual((h["total_fires"], h["total_blocks"]), (3, 2))

    def test_hook_counts_are_windowed_to_the_session_range(self):
        h = self.summary("--since-ts", "200")["hooks"]  # r2 and r3: 200 to 350
        self.assertEqual(h["per_hook"]["PreToolUse"], {"fires": 1, "blocks": 1, "decisions": {"block": 1}})
        self.assertEqual(h["per_hook"]["Stop"]["fires"], 1)
        self.assertEqual((h["total_fires"], h["total_blocks"]), (2, 2))
        h = self.summary("--window", "1")["hooks"]  # r3 only: 300 to 350
        self.assertEqual(list(h["per_hook"]), ["Stop"])
        self.assertEqual(h["total_fires"], 1)

    def test_finding_text_never_leaves_the_script(self):
        self.summary()
        text = (self.dir / "summary.json").read_text()
        self.assertNotIn("unused import", text)
        self.assertNotIn("SECRET-TEST-OUTPUT", text)


class Blocked(Fixture):
    def test_a_corrupt_hook_line_is_reported_not_fatal(self):
        s = self.summary()
        self.assertEqual(s["hooks"]["corrupt_lines"], 1)
        self.assertIn({"source": "hooks-log", "file": "hooks.log.jsonl", "line": 4, "problem": "corrupt line skipped"},
                      s["warnings"])

    def test_an_unparseable_findings_row_is_reported_not_fatal(self):
        s = self.summary()
        self.assertTrue(any(w.get("problem") == "unparseable findings_json" and w.get("run") == "r3"
                            for w in s["warnings"]))

    def test_a_hook_record_without_a_timestamp_is_reported_not_counted(self):
        self.hooks.write_text(json.dumps({"hook": "PreToolUse", "decision": "allow"}) + "\n")
        h = self.summary()["hooks"]
        self.assertEqual((h["total_fires"], h["corrupt_lines"]), (0, 1))

    def test_no_runs_in_the_window_counts_no_hooks(self):
        self.assertEqual(self.summary("--since-ts", "1000")["hooks"]["total_fires"], 0)

    def test_a_missing_hooks_log_is_an_empty_summary_not_a_crash(self):
        self.hooks.unlink()
        self.assertEqual(self.summary()["hooks"]["total_fires"], 0)

    def test_embedding_into_a_page_without_a_summary_block_exits_2(self):
        page = self.dir / "page.html"
        page.write_text("<html></html>")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(attribution.main(self.args("--embed-into", str(page))), 2)
        self.assertEqual(page.read_text(), "<html></html>")


class ReadOnly(Fixture):
    def test_the_inputs_are_byte_identical_after_a_run(self):
        before = self.digest()
        self.summary()
        self.assertEqual(self.digest(), before)

    def test_embed_replaces_only_the_summary_block(self):
        page = self.dir / "page.html"
        page.write_text('<p>keep</p><script type="application/json" id="summary">{}</script><p>tail</p>')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(attribution.main(self.args("--embed-into", str(page))), 0)
        out = page.read_text()
        self.assertTrue(out.startswith("<p>keep</p>") and out.endswith("<p>tail</p>"))
        block = out.split('id="summary">')[1].split("</script>")[0]
        self.assertEqual(json.loads(block)["window"]["runs"], 3)


if __name__ == "__main__":
    unittest.main()
