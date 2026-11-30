# Conventions, divergences and the tailoring skill

Moved out of `CLAUDE.md` so the instruction file stays a pointer. Domain nouns: `CONTEXT.md`. The engine, data-layer and tool rules load by path from `.claude/rules/`.

## Conventions (ecosystem-standard)

Per the lifekit [repo gold standard](https://github.com/lifekit-hq/.github/blob/main/REPO-STANDARD.md):

- **Branch**: `<type>/<issue#>-<slug>` (e.g. `feat/20-apply-ledger`); create via
  `gh issue develop <n>`.
- **Commits / PR titles**: conventional commits; scope = tool or lane where it
  helps (`feat(apply): …`, `fix(linkedin-scrape): …`).
- **PR body**: what + why, then a **Validation** section stating exactly what
  was run and green.
- **Issues**: imperative title, no priority prefix — priority lives in the
  `P1`/`P2` label. P1 issues carry acceptance criteria; P2/P3 stay one-liners
  until promoted.
- **Milestones**: `M<n> — <outcome>`, named for the outcome, never a date.
- Main is protected in spirit: all changes land via squash-merged PR, CI green
  first.
- Only `README.md` and `CLAUDE.md` belong at the repo root — durable docs live
  in `docs/` (destination/milestones: `docs/PLAN.md`); session artifacts don't
  get files.

### Gold-standard divergences

- **`PRIVATE.md` stays at the root** (a third root doc): it is the privacy
  contract for the gitignored `clients/` tree, referenced by `.gitignore`, the
  code, and the privacy tests. Privacy failure is this repo's one unrecoverable
  mistake, so the contract stays unmissable at the root rather than in `docs/`.
- **No release-please / Weekly Release / publish job** (§5): career-kit
  publishes no artifact — it is a local tool, has no package, no CHANGELOG, and
  cuts no releases. Revisit if it ever ships one.
- **No format check** (§6): the lint gate is deliberately correctness-only
  (`.ruff.toml`, F + E9). Adopting `ruff format`/full style rules would rewrite
  most of `tools/`; do it as its own change if ever, never silently in CI.

## The tailor-cv skill

`.claude/skills/tailor-cv/SKILL.md` (project-scoped, so `/tailor-cv` is available when working in this repo) orchestrates the tailoring loop: draft → build → grounding review → credibility review → verdict → freeze (`career cv version`). Before drafting any variant it reads `~/memory/domains/career.md` for **hard truth constraints and honest-framing rules** (e.g. what NOT to claim about a given employer). Two governing rules: truth over keyword-matching — every claim must survive a technical interview and a real work-trial; stretch framing is fine, fabrication is not — and credibility over coverage — a true CV that reads as the posting mirrored back loses at the first human reader, so the credibility review (recruiter's chair, engineer's chair, written verdict) may drop keywords the grounding review would have allowed.
