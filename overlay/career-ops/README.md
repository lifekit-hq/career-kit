# career-ops overlay

What [career-ops](https://github.com/career-ops-hq/career-ops) 2.0.0 (MIT, used
unchanged) does not do, kept beside career-kit and holding no client data.

| File | Goes to | Does |
|------|---------|------|
| `modes/_custom.md` | `<career-ops>/modes/_custom.md` | house rules: truth rules first, one gap list before drafting, hidden marker, off-limits |
| `voice-dna.md` | `<career-ops>/voice-dna.md` | the CV and letter voice: implied first person, action plus result, no "so that", no hedges |
| `../../tools/career-ops-overlay/forbidden_to_cv_facts.py` | run in place | one-time move of an existing `forbidden_claims.yml` into `config/cv-facts.json` `forbidden_phrases`; later phrases go straight into that file |
| `../../tools/career-ops-overlay/weekly_count.py` | run in place | applications marked Applied and internal-referral contacts asked in a week (by `referral asked YYYY-MM-DD` in the contact's notes) |

Skills: `/submit-application` (fill the company's form, submit once after the
client confirms, then `node set-status.mjs --report N Applied`) and
`/review-application` (grounding, credibility and blind-judge review, ending in a
verdict).

Install into a career-ops checkout. Both files are user-layer files that career-ops
modes also write rules into, so `cp -n` never overwrites one that exists; where it
does, merge the template into it by hand:

```bash
cp -n overlay/career-ops/modes/_custom.md <career-ops>/modes/_custom.md
cp -n overlay/career-ops/voice-dna.md     <career-ops>/voice-dna.md
python3 tools/career-ops-overlay/forbidden_to_cv_facts.py \
    clients/<client>/forbidden_claims.yml <career-ops-data>/config/cv-facts.json
python3 tools/career-ops-overlay/weekly_count.py <career-ops-data>/data
```

The weekly count stays only while `node stats.mjs` does not print the same
numbers: in 2.0.0 it prints lifetime funnel counts and no weekly Applied or
referral count. The count needs `python3` with PyYAML only for the converter.

## Weekday scan and the Djinni feed

The job-sites sweep (`.claude/skills/job-sites-sweep/SKILL.md`) reads what a
`node scan.mjs` run found each weekday before it starts. On the server that
holds career-ops, one crontab line runs it, as career-ops' `docs/AUTOMATION.md`
describes, and keeps the run's receipt for the sweep:

```cron
30 7 * * 1-5 cd <career-ops> && D=<career-ops-data>/data && echo "== $(date -Is)" >> $D/scan.log && PATH=<node-22-bin>:/usr/bin:/bin CAREER_OPS_SCAN_TRIGGER=schedule node scan.mjs --json --quiet > $D/scan-receipt.json.tmp 2>> $D/scan.log; [ -s $D/scan-receipt.json.tmp ] && mv $D/scan-receipt.json.tmp $D/scan-receipt.json
```

Cron reads the time in the server's own zone, so pick the hour for the
client's. career-ops 2.0.0 needs Node 22.13 or later, and cron's `PATH` may
find an older one. `CAREER_OPS_SCAN_TRIGGER=schedule` marks the run as
scheduled, so it never offers to share boards. A failed run leaves the old
receipt in place, and the sweep reports it as stale.

Djinni has no career-ops provider. Its public feed is read by a private local
parser kept only in the data folder's `local/`, never in this repository or in
career-ops, and named under `job_boards` in `portals.yml` with the feed URL,
the jobs page's filters on `djinni.co/jobs/rss/`, as its argument. The feed
names no employer, and the scan dedups on company and role, so the parser reads
each new posting's page once for its employer and keeps what it read in
`data/parser-output/djinni/postings.json`.
