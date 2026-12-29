# The executor contract

career-kit is the **executor layer** of a career platform: every chunk of
career work is a precise, agent-callable command. This file is the contract
those commands honor. Higher-level agents (skills, devclaw, a future platform)
compose these chunks; the chunks themselves stay small, deterministic where
possible, and honest about failure.

## Command taxonomy

```
career <lane> <verb> [args] [-c|--client <name>] [--json]
```

- **lane** - a domain of career work. Current lanes:

  | Lane | Verbs (implemented) | Verbs (planned) |
  |------|---------------------|-----------------|
  | `cv` | `build`, `ats`, `match`, `lint`, `letter`, `version`, `verdict`, `prep` | - |
  | `linkedin` | `capture`, `diff`, `audit`, `jd`, `keywords`, `benchmark` | - |
  | `apply` | `add`, `list`, `set`, `followup`, `refer`, `outcome`, `referrals`, `week`, `review`, `pack` | - |
  | `jd` | `add` | - |
  | `portfolio` | - | (lane reserved: built when a client's case pulls it, per #27) |
  | `strategy` | - | (lane reserved) |

- `career doctor` is the one command outside the lane grammar: it reports what
  a verb needs (python, uv/uvx, the CDP Chrome the linkedin lane drives, the
  client, the shared design) **before** the verb needs it. It answers with the
  envelope as `lane: doctor, verb: check`; exit 1 means at least one failure,
  and a warning alone is exit 0.

- **verb** - one precise chunk of work with a defined result. A verb never
  grows modes; a new behavior is a new verb.
- **client** - resolved from `-c`, else `clients/.default`. Every command
  operates on exactly one client.
- **data root** - `clients/` and `build/` live under `$CAREER_KIT_HOME` when it
  is set (it must be an existing directory: a bad value is a usage error, never
  created), else under the checkout. Setting it is how the private tree stays
  out of the repo with no symlinks.
- **jd add** - `jd add <url|file>` writes a `kind: job` snapshot that every
  job-snapshot reader takes the way it takes one from `linkedin jd` (a
  `job.json` with the vacancy id, company, title and description), from a
  public Ashby, Greenhouse or Lever posting URL (their public JSON APIs, no
  login, no browser) or from a local text/HTML file given `--company` and
  `--title`. Read-only. Its manifest differs from the scraper's in two fields:
  `tool` is `career-jd-add` (the scraper's is `li-scrape`), and `pages` is
  `["raw/job.txt"]`, a path under the snapshot (the scraper lists the bare
  `.txt` file names in `raw/`). The vacancy id is `ashby-<id8>`,
  `lever-<id8>`, or Greenhouse's numeric id; a file has none unless `--id`.
- **job snapshot argument** - every verb that takes a `<jd-snapshot>` (`cv
  letter`, `cv version`, `cv verdict --jd`, `cv prep`, `apply add`, `linkedin
  keywords --job`) accepts the path `linkedin jd` printed, a path relative to
  the client dir, or the bare capture timestamp. One that names none of them
  is a usage error (exit 2) whose message names every path tried. For every
  verb except `linkedin keywords --job`, a snapshot with no readable
  `job.json` (a profile capture, a corrupt file) is a usage error too;
  `keywords` exits 1 on it. `tools/career-application` is the one place this
  is decided.
- **built CV** - a verb that reads the CV text (`cv ats`, `cv match`,
  `cv letter`, `cv prep`, `linkedin keywords`) needs the variant built first and
  exits 1 naming the missing `build/<client>/<variant>` when it is not.
- **version** - `cv version <variant> <jd-snapshot>` builds the variant and
  freezes the cut as `clients/<c>/applications/<company>/<application-id>-<title>/v<N>/`
  (the variant, the merged RenderCV input, the PDF, the ATS text, and a
  `REVIEW.md` skeleton), appending a row to that application's `VERSIONS.md`.
  The application id is the vacancy id. While the posting's latest ledger
  row is live (drafted, sent, replied, interview), a new cut stays in that
  row's application folder; once it is closed (rejected, ghosted,
  withdrawn), a new cut prepares a reapplication and goes under
  `<vacancy-id>-<n>`, the id `apply add --reapply` will record, so a ledger
  row and its cut folder always agree. A `v<N>/` is never written twice; a
  build that is not one page is refused (exit 1). `apply add --version v<N>`
  records which frozen cut was sent, and refuses (exit 2) a cut that does not
  exist in that row's application folder.
- **verdict** - `cv verdict v<N> <rejected|submittable|confirm>` records the
  review's verdict on a frozen cut in both places it lives, the row in
  `VERSIONS.md` and the `Verdict:` line of `v<N>/REVIEW.md`, in one step so
  they cannot disagree (`confirm` is stored as "submittable with
  confirmations"; `--note` writes the confirmations under it). The application
  is named with `--jd <snapshot>` (the posting's latest application folder)
  or `--app <company/application-dir>`, or implied when only one holds that
  `v<N>`. A later verdict replaces an earlier one;
  nothing else in a frozen `v<N>/` is touched.
- **prep** - `cv prep <jd-snapshot> [variant]` assembles an interview-prep pack
  and invents nothing: a story per CV claim (the claim verbatim, `[YOU: ...]`
  slots for the telling), the posting's requirement terms the built CV lacks,
  the latest frozen cut's `REVIEW.md` points (or `--version v<N>`), and
  questions to ask seeded from the posting's requirement terms. The variant
  must be built first.
- **lint** - `cv lint [variant]` checks the merged CV (profile plus that
  variant; a named variant with no file is a usage error) against the latest
  profile snapshot, and warns - never fails - when the snapshot is more than
  30 days old or cannot be dated.
- **forbidden claims** - an optional `clients/<c>/forbidden_claims.yml` lists
  phrases the client must never claim (`examples/forbidden_claims.example.yml`).
  A build whose CV text holds one fails, naming the phrase, its reason and the
  text it was found in; `cv version` builds first, so no cut is frozen with
  one. The match is on the words, not the spelling, and also inside longer words.
- **application status** - a ledger row is `drafted` (prepared, not sent: no
  applied or follow-up date, never chased), then `sent`, `replied`,
  `interview`, and ends `rejected`, `ghosted` or `withdrawn`. `apply add
  --status drafted|sent` chooses where a row starts; `apply set --status sent`
  on a draft dates it today. Only the open statuses (`sent`, `replied`,
  `interview`) are ever due to chase. Recording a role whose company and
  normalised title already sit in the ledger under another id succeeds with a
  `warnings` entry naming that row; only a human can say they are one job.
- **application id** - a ledger row (`apply` lane) is keyed by the posting's
  own vacancy id, read from the job snapshot (`jobId`); a snapshot without one needs
  an explicit `--id`, and the same id twice is a usage error unless `--reapply`
  (which suffixes it). A reapplication follows a closed row: `--reapply` is a
  usage error while the posting's latest row is open (drafted, sent, replied,
  interview), naming `career apply set <id> --status ghosted|withdrawn|rejected`.
  The tool never mints an id of its own.
- **referral** - `apply refer <company> [--id <vacancy-id>] [--via <name>]
  [--on DATE]` records a referral asked of a person, in the same
  `applications.yml` under `referrals:`, starting at outcome `asked`.
  `apply outcome <ref-id> <asked|referred|declined|no-reply> [--on DATE]`
  records what came back and dates it; `apply referrals` lists them. A
  referral is not a posting, so its id is a `ref-<n>` handle the tool mints;
  the posting it targets, if any, is its `vacancy`.
- **weekly number** - `apply week [--on DATE]` reports, for the ISO week
  (Monday to Sunday) holding DATE (default today), the applications sent (by
  their `applied` date; a draft has none) and the referrals asked (by their
  `asked` date), as `data.sent`, `data.referrals` and `data.count`
  (`sent`, `referrals`, `total`).
- **response rate** - `apply review` joins every ledger row at `sent` or later
  to the cut its `version` names
  (`applications/<company>/<vacancy-id>-<title>/v<N>/CV.md`) and that cut's
  coverage of its own job snapshot's requirement terms (the terms `cv prep`
  reads: covered terms over all terms), and reports the response rate (rows at
  `replied` or `interview` over rows sent) overall, by variant and by coverage
  band (`0-24%`, `25-49%`, `50-74%`, `75-100%`, and `no cut` for a row whose
  cut or snapshot cannot be read, with the reason on the row). Below 15 rows
  sent (`MIN_ROWS_FOR_RATES`) every rate is `null`, `data.rates` is false and
  `data.note` says the sample is too small. Read-only: it never writes a
  profile, a variant or the ledger.
- **submission pack** - `apply pack <id> [--url URL]` gathers what one
  drafted application is submitted with, for the client to confirm before
  anyone presses submit on the company's site (the confirm-then-submit step,
  `.claude/skills/submit-application/SKILL.md`): `data.url` (the row's
  `source`, or `--url`), `data.cut` (its `version`, `verdict` and the
  `confirmations` a `submittable with confirmations` verdict lists), `data.cv`
  (the cut's `CV.pdf` path and sha256), `data.letter` (`letter-v<N>.md`'s path
  and its text without the reviewer's HTML comment, or `null`), `data.fields`
  (name, location, email, phone, LinkedIn, GitHub, website, from the profile
  merged with the cut's frozen variant; `null` where the profile has none) and
  `data.digest`, 12 hex characters over all of it, so a confirmation can be
  checked against the pack at submit time. A row that is not `drafted`, a draft
  naming no cut or job snapshot, an address that is not http(s) and a LinkedIn
  address are usage errors (exit 2): applying through LinkedIn writes to the
  client's account (see Hard rules). A cut whose verdict is not submittable
  (unreviewed, rejected) or that has no `CV.pdf` is exit 1. Read-only: the row
  stays `drafted` until `apply set <id> --status sent` records the submission.

`bin/cv` remains as a back-compat alias for the `cv` lane.

## Output envelope

Default output is human-readable text. With `--json`, a command prints exactly
one JSON object to stdout:

```json
{
  "ok": true,
  "lane": "linkedin",
  "verb": "capture",
  "client": "some-client",
  "data": { "...verb-specific result..." },
  "error": null
}
```

- `ok: false` implies `error: {"message": "..."}` and `data: null`.
- Diagnostics and progress go to stderr, never stdout, so `--json` output is
  always parseable.
- **Every** verb honors this, on every path. A usage error, an unknown client
  and a missing argument all answer with the envelope and the exit code below -
  a failure that skips it breaks callers that do `json.loads(stdout)`.
  `tools/career-cli/test_envelope.py` holds the whole taxonomy to it.

`bin/career-readback` sits outside the lane grammar, like `doctor`: its default output is TOON for agents (docs/READBACK.md); under `--json` it answers with this envelope (`lane: readback`, `client: null`) and the exit codes below.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | success |
| 1 | operational failure (no snapshot captured yet, scraper error, render error) |
| 2 | usage error (unknown lane/verb, bad arguments, unknown client, a snapshot argument that names no snapshot) |

## Data layout the commands own

- `clients/<client>/captures/<ISO-8601-UTC>/` - one **snapshot** each time a
  profile or posting is captured: the capturing tool's output plus a `manifest.json` (`target`, `captured_at`,
  `tool`, `kind`, `pages`). `kind` is `profile` or `job` (absent reads as
  `profile`); default snapshot resolution filters by kind, so job snapshots
  never pollute profile diffs/audits. Snapshots are immutable evidence:
  append-only, never edited, never committed (the whole `clients/` tree is
  gitignored).
- A legacy flat capture directory is wrapped as a dated snapshot with
  `"legacy": true` in the manifest; readers must accept both layouts.
- `clients/<client>/applications.yml` - the application ledger (`apply`
  lane): one row per posting, keyed by its vacancy id.
- `clients/<client>/applications/<company>/<vacancy-id>-<title>/` - one folder
  per posting: `VERSIONS.md` (one row per cut, with its verdict), a letter per
  cut (`letter-v<N>.md`), and the immutable `v<N>/` cuts `cv version` freezes (fabricated layout:
  `examples/applications/`).
- `build/<client>/<variant>/` - CV lane output (generated, disposable).

## Hard rules

- **Job-platform accounts**: what may be read or written on LinkedIn and
  Djinni, and how fast, is one rule in
  [`/job-sites-sweep`](../.claude/skills/job-sites-sweep/SKILL.md). No `career`
  verb writes to such an account.
- **Truth over keyword-matching**: no verb fabricates content; synthesis verbs
  frame facts that exist in the client's truth layer.
