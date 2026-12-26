# career-kit

A multi-client, end-to-end career workbench: research → strategy → optimized
LinkedIn → ATS-ready CV → application, tracked. YAML is the single source of
truth for a client's facts; per-role variants control framing;
[RenderCV](https://github.com/rendercv/rendercv) renders ATS-clean PDFs. Part of
the lifekit ecosystem — a local tool/skill, not a deployed service.

## career-ops overlay

career-kit does not own what open source already does. The career-ops overlay
(`overlay/career-ops/`, `tools/career-ops-overlay/`, the `/submit-application` and
`/review-application` skills) adds only what career-ops lacks.

**Tested against career-ops 2.0.0** (tag `career-ops-v2.0.0`, MIT, used
unchanged). Re-test before moving to another version. Everything below this
section describes the engine that the overlay sits beside; nothing in it was
removed.

## Why

Tailoring a CV per role shouldn't mean editing a template. The truth (who/
where/when) never changes; only the framing does. career-kit separates the two,
and delegates rendering to RenderCV (MIT) instead of a hand-rolled engine:

| Layer | File | Changes per application? |
|-------|------|--------------------------|
| **Truth** | `clients/<client>/profile.yml` | No — facts stated once |
| **Framing** | `clients/<client>/variants/<role>.yml` | Yes — selection, order, prose |
| **Look** | `data/design.yaml` | No — shared RenderCV design |
| **Engine** | RenderCV (via `uvx`) | No — renders any variant |

RenderCV has no notion of "one profile → many variants"; that overlay is what
career-kit adds. `generate.py` merges profile+variant and emits a RenderCV input
file; RenderCV turns it into PDF + Markdown (the Markdown *is* the ATS text;
`generate.py` adds back the headline and labelled links RenderCV's Markdown
header leaves out).

## Layout

```
bin/career                     the executor CLI - every verb, JSON in/out
bin/cv                         back-compat alias for the cv lane
generate.py                    merge profile+variant -> RenderCV input YAML
data/design.yaml               shared RenderCV look (committed)
docs/CONTRACT.md               the contract every verb honors
docs/COMMANDS.md               the verb reference, and which tool runs each verb
tools/<verb-family>/           one dir per tool, each with its own tests
examples/profile.example.yml   the schema, with fabricated data
.claude/skills/tailor-cv/      the /tailor-cv skill: draft, build, grounding review, credibility review, verdict, freeze
.claude/skills/submit-application/  the /submit-application skill: one confirmed draft submitted on the company's site, then marked sent
.claude/hooks/                 PreToolUse/PostToolUse guards for private data and destructive git, Stop runs the diff-scoped tests (.claude/rules/hooks.md)

clients/<client>/              PRIVATE (gitignored) - one dir per client
  profile.yml                  the truth (facts, keyed experience)
  variants/<role>.yml          the framing (select/order/prose overrides)
  captures/<ISO>/              dated profile and job snapshots
  applications.yml             the application ledger
  applications/<company>/<application-id>-<title>/   one folder per application (vacancy id, -<n> on a reapply): VERSIONS.md, letter-v<N>.md, immutable v<N>/ cuts
  docs/                        intake, strategy, research
build/<client>/<variant>/      generated output (gitignored)
```

## Usage

```bash
mkdir -p clients/<name> && cp examples/profile.example.yml clients/<name>/profile.yml
echo <name> > clients/.default          # or pass -c <name> to every command

bin/career doctor                            # preflight: what's installed, what's missing

bin/career cv build acme                     # merge + render -> build/<client>/acme/..._CV.pdf
bin/career cv ats   acme                     # the text an ATS parser sees (RenderCV .md)
bin/career cv match acme jd.txt              # JD keywords missing from the CV
bin/career cv lint  acme                     # cross-check the CV (that variant) against the LinkedIn snapshot; warns when it is stale

bin/career linkedin capture <profile-url>    # snapshot a profile into the client's captures/
bin/career linkedin jd <jobs-url>            # snapshot a job post
bin/career jd add <ashby|greenhouse|lever-url | file>   # snapshot a public posting: no login, no browser
bin/career linkedin keywords acme            # JD keyword corpus, marked against the CV (--job <snapshot>: one posting)
bin/career linkedin diff                     # compare the two latest snapshots
bin/career linkedin audit                    # rubric-score the latest profile snapshot
bin/career linkedin benchmark <snapshot-dir>...   # target model from reference-profile snapshots (ad-hoc out-dirs)

bin/career cv letter <jd-snapshot> acme      # grounded input pack for a cover letter
bin/career cv version acme <jd-snapshot>     # build + freeze the cut as applications/<company>/<application-id>-<title>/v<N>/
bin/career cv verdict v1 submittable         # record the review verdict in VERSIONS.md and REVIEW.md at once (rejected|submittable|confirm)
bin/career cv prep <jd-snapshot> acme        # interview-prep pack: a story per CV claim, the gaps, questions to ask
bin/career apply add <jd-snapshot> --variant acme --version v2   # record an application you sent (row id = the posting's vacancy id)
bin/career apply add <jd-snapshot> --status drafted   # prepared, not sent: listed, never chased
bin/career apply list                        # the ledger, with days quiet and chase count
bin/career apply set <vacancy-id> --chased   # record a chase against that posting
bin/career apply followup                    # what's due to chase
bin/career apply refer <company> --via <name>   # record a referral asked (--id <vacancy-id> for one posting)
bin/career apply outcome ref-1 referred       # what came of it: asked|referred|declined|no-reply
bin/career apply referrals                    # the referrals recorded
bin/career apply week                        # the weekly number: applications sent + referrals asked this ISO week
bin/career apply review                      # response rate by variant and by the sent cut's keyword coverage (counts only below 15 sent)
bin/career apply pack <vacancy-id>           # what a drafted application is submitted with, to confirm before it goes out (/submit-application)
```

Every verb takes `-c <client>` and `--json`. With `--json` it prints exactly one
envelope object; exit 2 is a usage error, 1 is an operational failure. There is
no default client fallback — with no `-c` and no `clients/.default`, commands
refuse rather than guess which client they are building a CV for.

To keep the private tree outside the checkout, point `CAREER_KIT_HOME` at a
directory that holds `clients/` and `build/`; every verb (and `bin/cv`,
`generate.py`) then reads and writes there and nowhere in the repo:

```bash
export CAREER_KIT_HOME=~/career-data      # ~/career-data/clients/<name>/profile.yml ...
```

Requires [`uv`](https://docs.astral.sh/uv/). RenderCV runs via
`uvx --from "rendercv[full]" rendercv` — no global install; it self-fetches on
first run.

## Adding / tailoring a variant

Create `clients/<client>/variants/<role>.yml`. Everything is optional; anything
you omit falls back to `profile.yml`:

```yaml
headline: Software Engineer | Backend & Platform
summary: >-
  Rewritten for this role...
experience_order: [acme, globex]        # select + order roles by key
experience_overrides:
  acme:
    bullets:
      - Restated for the target JD (truthfully).
sections: [profile, experience, skills, projects, education]   # order + which
```

Keys under `experience_overrides` match the `key:` of each role in
`profile.yml`. Section names map to builders in `generate.py`
(profile · experience · projects · skills · education · languages).

Rules the build enforces, because each fails invisibly in the YAML and ships
straight to a recruiter:

- **Never write `" - "` inside a bullet.** RenderCV parses it as a new list item
  and splits the bullet in two, in the PDF *and* the ATS text.
- **Quote a bullet that holds `": "`.** YAML reads a plain scalar with a
  colon-space as a mapping, not text; the build fails naming the bullet.
- **Keep the text plain ASCII.** Invisible and exotic-space characters are
  folded automatically; a non-Latin lookalike (a Cyrillic `а` in "Manager")
  hard-fails the build, because an ATS keyword search never matches it.
- **Write in the CV voice.** A bullet or the summary fails the build on a
  first-person pronoun (I, me, my, mine, myself), a "so that" or ", so"
  explanation clause, or a hedge ("prototype only", "not used in production",
  "tried", "experimented"); any field fails on a stray HTML entity (`&amp;`) and
  a name on a stray trailing `;`. Whole words only: "economy" and "I/O" pass.

## Restyle everything at once

Edit `data/design.yaml` (margins, fonts, spacing, bullets) — the RenderCV
`design` block applied to every variant. A single client can override it with
`clients/<client>/design.yaml`. Full option list:
`uvx --from "rendercv[full]" rendercv new "x" --theme sb2nov`.

## Data / code split

The tool is publishable; the content is not. The whole `clients/` tree and
`build/` are gitignored and never committed — **a client's directory name is
itself an identity**, so it must not appear in a committed file either. That
rule is enforced by a test (`tools/career-cli/test_privacy.py`), not just
documented. See `PRIVATE.md`.

## Tests

```bash
ruff check .                                      # correctness lint (.ruff.toml)
mypy                                              # strict typing (.mypy.ini)
python3 -W error -m unittest test_generate        # the CV engine
for d in tools/*/; do python3 -W error -m unittest discover -s "$d"; done
```

CI runs all four on every push and PR, plus a render gate over
`examples/profile.example.yml` — the only profile it can see, since `clients/`
is private.
