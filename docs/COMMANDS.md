# Commands

The verb reference for `bin/career`, moved out of `CLAUDE.md` so the instruction file stays a pointer. Destination, milestones and backlog: `docs/PLAN.md`.

`bin/career` is the executor CLI — one precise chunk of career work per verb (JSON envelope via `--json`, exit codes, per-client resolution: `docs/CONTRACT.md`).

```bash
bin/career cv build [variant] [-c client] [--json]  # merge + render -> build/<client>/<variant>/..._CV.pdf
bin/career cv ats [variant] [-c client]  # the built CV's ATS text (RenderCV's .md, headline and labelled links added back)
bin/career cv match <variant> <jd-file|job-snapshot> [-c client]  # JD keywords absent from the built CV
bin/career cv lint [variant] [-c client]  # cross-check CV vs latest LinkedIn snapshot (exit 1 on mismatch)
                                          # headline: the role noun (before the first '|') must match;
                                          # a variant may tailor the modifiers after it (warn, not fail)
bin/career cv letter <jd-snapshot> [variant] [-c client]  # grounded pack for a cover letter (facts, matched JD language, unbacked terms, scaffold)
bin/career cv version <variant> <jd-snapshot> [--id X] [-c client]  # build + freeze an immutable cut: applications/<company>/<application-id>-<title>/v<N>/
                                          # (variant.yml, cv.rendercv.yaml, CV.pdf, CV.md, REVIEW.md skeleton) + a VERSIONS.md row; refuses a 2-page build
bin/career cv verdict v<N> <rejected|submittable|confirm> [--jd S|--app <company/vacancy-dir>] [--note T] [-c client]
                                          # record the review verdict on a cut in VERSIONS.md and v<N>/REVIEW.md at once
bin/career cv prep <jd-snapshot> [variant] [--version vN] [--id X] [-c client]  # interview-prep pack: a story per CV claim, gaps, questions to ask

bin/career linkedin capture <url|id> [-c client]  # profile snapshot -> clients/<c>/captures/<ISO>/ (+manifest)
bin/career linkedin diff [snapA snapB] [-c client]  # compare snapshots (default: two latest)
bin/career linkedin audit [snapshot] [-c client]  # rubric-score a snapshot (default: latest)
bin/career linkedin jd <jobs-url|job-id> [-c client]  # snapshot a job post (manifest kind: job)
bin/career linkedin keywords [variant] [--job <snapshot>] [-c client]  # JD keyword corpus, marked against the CV text
                                          # (every job snapshot of the client; --job: that one posting)
bin/career linkedin benchmark <snap-dir>...  # target model from reference-profile snapshots (ad-hoc out-dirs)

bin/career jd add <ashby|greenhouse|lever-url | file> [--company X --title Y --location Z --id ID --source URL] [-c client]
                                          # job snapshot from a public posting: no login, no browser

bin/career apply add <jd-snapshot> [--variant v] [--version vN] [--id X] [--reapply] [--status drafted|sent] [-c client]
                                          # record an application (company/role read from the snapshot; --version = the frozen cut sent, refused if that cut was never frozen)
                                          # row id = the posting's vacancy id (jobId); --id when the snapshot has none;
                                          # the same posting twice is refused unless --reapply (id gets a -2 suffix; refused while the latest row is open);
                                          # --status drafted: prepared, not sent (no dates, never chased)
bin/career apply list [--status s] [-c client]  # the ledger (+ derived days-quiet / chase count)
bin/career apply set <vacancy-id> --status drafted|sent|replied|interview|rejected|ghosted|withdrawn [--followup DATE]
bin/career apply set <vacancy-id> --chased [DATE]  # record a chase (notes marker); restarts the follow-up clock
bin/career apply followup [--on DATE] [-c client]  # what is due to chase, most overdue first
bin/career apply refer <company> [--id <vacancy-id>] [--via <name>] [--on DATE] [-c client]  # record a referral asked (same ledger, id ref-<n>)
bin/career apply outcome <ref-id> asked|referred|declined|no-reply [--on DATE]  # what came of a referral, dated
bin/career apply referrals [-c client]  # the referrals recorded
bin/career apply week [--on DATE] [-c client]  # the weekly number: applications sent + referrals asked in that ISO week
bin/career apply review [-c client]  # response rate by variant and by coverage band: each sent row joined to its cut's
                                          # coverage of the posting's requirement terms; counts only below 15 rows sent
bin/career apply pack <vacancy-id> [--url URL] [-c client]  # what one drafted application is submitted with, for the client to confirm:
                                          # the company's page, the cut's PDF and verdict, the letter, the profile's details, a digest;
                                          # refuses a row not drafted, a cut not reviewed submittable, a LinkedIn address (read-only)

bin/career doctor [-c client]  # preflight: python, uv/uvx, CDP Chrome, client, design (the one verb outside a lane)

bin/career-readback [diff [--surface linkedin|github|djinni] [--file PATH] [--data DIR] [--full]]  # read a saved surface back against career-ops' cv.md and numbers.md (TOON, read-only; spec: docs/READBACK.md)

bin/cv build [variant] [-c client]   # back-compat alias: merge YAML + render -> PDF
bin/cv ats   [variant] [-c client]   # print RenderCV's .md (the exact text an ATS parser sees)
bin/cv match [variant] <jd> [-c client]   # list JD keywords absent from the CV text
uv run generate.py [variant] [-c client]  # merge only -> build/<client>/<variant>.rendercv.yaml
```

`linkedin capture` needs the logged-in CDP Chrome from
`tools/linkedin-scrape/README.md` and takes profiles only: a `/jobs/` URL is
refused with a pointer to `linkedin jd`, which snapshots job posts. No verb writes to a LinkedIn account; the rule for the crew's own writes is in
`.claude/skills/job-sites-sweep/SKILL.md`.

`cv ats`, `cv match`, `cv letter`, `cv prep` and `linkedin keywords` read the
built CV: run `cv build` for that variant first. A build fails on any phrase
listed in the client's optional `clients/<c>/forbidden_claims.yml`
(`examples/forbidden_claims.example.yml`), naming the phrase and its reason;
`cv version` builds first, so no cut is frozen with one.

`clients/` and `build/` live under `$CAREER_KIT_HOME` when it is set (an
existing directory; every verb, `bin/cv` and `generate.py` then read and write
there), else under the checkout.

`variant` defaults to `baseline`; `client` defaults to whatever `clients/.default` names; with no `-c` and no `.default`, commands refuse rather than guess. Requires [`uv`](https://docs.astral.sh/uv/); RenderCV self-fetches via `uvx --from "rendercv[full]" rendercv` on first run (needs internet once). **Single stack: Python** (decided 2026-08-19) — every tool is Python (`uv` scripts; the scraper declares its `playwright` dep inline), with bash only as thin CLI glue (`bin/career`, `bin/cv`). Each `tools/<dir>` carries its own tests (`python3 -m unittest discover -s tools/<dir>`); the CV engine's live beside it at the repo root (`python3 -m unittest test_generate`).


## Which tool runs each verb

One `tools/<dir>` per verb family, each with its own tests; `bin/career` resolves the client and calls it.

| Tool | Verbs |
|------|-------|
| `generate.py` (repo root) + RenderCV | `cv build`, `cv ats` |
| `jd-intel/` | `cv match`, `linkedin keywords`; its requirement terms also feed `cv letter` and `cv prep` |
| `career-lint/` | `cv lint` |
| `career-letter/` | `cv letter` |
| `career-version/` | `cv version` |
| `career-verdict/` | `cv verdict` |
| `career-prep/` | `cv prep` |
| `linkedin-scrape/` | `linkedin capture`, `linkedin jd` |
| `linkedin-diff/` | `linkedin diff` |
| `linkedin-audit/` | `linkedin audit` |
| `linkedin-benchmark/` | `linkedin benchmark` |
| `jd-add/` | `jd add` |
| `career-apply/` | `apply add`, `apply list`, `apply set`, `apply followup`, `apply refer`, `apply outcome`, `apply referrals`, `apply week`, `apply review`, `apply pack` (the application ledger, referrals, the weekly number, the response rate and the submission pack; `apply review` reads `jd-intel/`'s requirement terms) |
| `career-doctor/` | `doctor` |
| `career-readback/` | `career-readback` (outside the lane grammar: TOON by default, the envelope under `--json`) |
| `career-cli/` | none: contract-level tests over `bin/career` itself (envelope, exit codes, the docs naming every verb, the no-client-identities privacy guard) |
| `domain-invariants/`, `harness/` | none: the domain-invariant slots for variants and job snapshots; the harness checks, render gate and scorecard |
