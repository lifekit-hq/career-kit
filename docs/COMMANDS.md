# Commands

The verb reference for `bin/career`, moved out of `CLAUDE.md` so the instruction file stays a pointer. Destination, milestones and backlog: `docs/PLAN.md`.

`bin/career` is the executor CLI — one precise chunk of career work per verb (JSON envelope via `--json`, exit codes, per-client resolution: `docs/CONTRACT.md`).

```bash
bin/career cv build|ats|match [...] [-c client] [--json]  # CV lane: render, ATS text, JD match
bin/career cv lint [variant] [-c client]  # cross-check CV vs latest LinkedIn snapshot (exit 1 on mismatch)
                                          # headline: the role noun (before the first '|') must match;
                                          # a variant may tailor the modifiers after it (warn, not fail)
bin/career linkedin capture <url|id> [-c client]  # snapshot -> clients/<c>/captures/<ISO>/ (+manifest)
bin/career linkedin diff [snapA snapB] [-c client]  # compare snapshots (default: two latest)
bin/career linkedin audit [snapshot] [-c client]  # rubric-score a snapshot (default: latest)
bin/career linkedin jd <jobs-url|job-id> [-c client]  # snapshot a job post (manifest kind: job)
bin/career linkedin keywords [variant] [-c client]  # JD keyword corpus, marked against the CV text
bin/career linkedin benchmark <snap-dir>...  # target model from reference-profile captures (ad-hoc out-dirs)

bin/career cv letter <jd-snapshot> [variant] [-c client]  # grounded pack for a cover letter (facts, matched JD language, unbacked terms, scaffold)
bin/career cv version <variant> <jd-snapshot> [--id X] [-c client]  # build + freeze an immutable cut: applications/<company>/<vacancy-id>-<title>/v<N>/
                                          # (variant.yml, cv.rendercv.yaml, CV.pdf, CV.md, REVIEW.md skeleton) + a VERSIONS.md row; refuses a 2-page build

bin/career apply add <jd-snapshot> [--variant v] [--version vN] [--id X] [--reapply] [-c client]  # record an application (company/role read from the capture; --version = the frozen cut sent)
                                          # row id = the posting's vacancy id (jobId); --id when the capture has none;
                                          # the same posting twice is refused unless --reapply (id gets a -2 suffix)
bin/career apply list [--status s] [-c client]  # the ledger (+ derived days-quiet / chase count)
bin/career apply set <vacancy-id> --status drafted|sent|replied|interview|rejected|ghosted|withdrawn [--followup DATE]
bin/career apply set <vacancy-id> --chased [DATE]  # record a chase (notes marker); restarts the follow-up clock
bin/career apply followup [--on DATE] [-c client]  # what is due to chase, most overdue first
bin/career apply refer <company> [--id <vacancy-id>] [--via <name>] [--on DATE] [-c client]  # record a referral asked (same ledger, id ref-<n>)
bin/career apply outcome <ref-id> asked|referred|declined|no-reply [--on DATE]  # what came of a referral, dated
bin/career apply referrals [--outcome o] [-c client]  # the referrals recorded
bin/career apply week [--on DATE] [-c client]  # the weekly number: applications sent + referrals asked in that ISO week

bin/career doctor [-c client]  # preflight: python, uv/uvx, CDP Chrome, client, design

bin/cv build [variant] [-c client]   # back-compat alias: merge YAML + render -> PDF
bin/cv ats   [variant] [-c client]   # print RenderCV's .md (the exact text an ATS parser sees)
bin/cv match [variant] <jd> [-c client]   # list JD keywords absent from the CV text
uv run generate.py [variant] [-c client]  # merge only -> build/<client>/<variant>.rendercv.yaml
```

`linkedin capture` needs the logged-in CDP Chrome from
`tools/linkedin-scrape/README.md` and also takes `/jobs/view/` URLs (job-post
snapshots). The LinkedIn lane is **read-only** — never automate writes to a
LinkedIn account (contract hard rule).

`variant` defaults to `baseline`; `client` defaults to whatever `clients/.default` names; with no `-c` and no `.default`, commands refuse rather than guess. Requires [`uv`](https://docs.astral.sh/uv/); RenderCV self-fetches via `uvx --from "rendercv[full]" rendercv` on first run (needs internet once). **Single stack: Python** (decided 2026-08-19) — every tool is Python (`uv` scripts; the scraper declares its `playwright` dep inline), with bash only as thin CLI glue (`bin/career`, `bin/cv`). Each `tools/<dir>` carries its own tests (`python3 -m unittest discover -s tools/<dir>`); the CV engine's live beside it at the repo root (`python3 -m unittest test_generate`).

