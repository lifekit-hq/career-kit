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
