# Engine, editing rules and conventions

Moved out of `CLAUDE.md` so the instruction file stays a pointer. Domain nouns: `CONTEXT.md`.

## Architecture

The CV engine is a **three-layer split** that RenderCV itself has no concept of — the one-profile/many-variants overlay is exactly what this repo adds on top of the engine. Layers are per-client under `clients/<client>/`, except the shared look:

| Layer | File | Role |
|-------|------|------|
| **Truth** | `clients/<client>/profile.yml` | Facts stated once: name, contacts, keyed experience, education, default skills. Stable across applications. |
| **Framing** | `clients/<client>/variants/<role>.yml` | Per-role: selection, order, and prose overrides. Everything optional; omitted keys fall back to profile. |
| **Look** | `data/design.yaml` | Shared RenderCV `design` block. Applied to every variant; a client may override with `clients/<client>/design.yaml`. |

`generate.py` resolves the client (`-c`, else `clients/.default`), then: deep-copies that client's profile, overlays the variant (`merge()`), translates the authoring schema into a RenderCV input file (`to_rendercv()`), and RenderCV renders it to PDF + Markdown. **The RenderCV Markdown *is* the ATS text** — that's why `ats`/`match` read from `build/<client>/<variant>/*_CV.md`.

Beyond the CV engine, a client dir also holds `captures/` (dated LinkedIn snapshots — `<ISO-timestamp>/` dirs with a `manifest.json`, append-only evidence; legacy flat captures are wrapped as a snapshot with `"legacy": true`) `applications/<company>/<vacancy-id>-<title-kebab>/` (one folder per posting: `VERSIONS.md`, the letter, and immutable `v<N>/` cuts frozen by `career cv version`; see `examples/applications/` for the fabricated layout), and `docs/` (intake, strategy, research). Standalone tooling lives under `tools/`, one directory per verb-family, each with its own tests: `linkedin-scrape/`, `linkedin-diff/`, `linkedin-audit/`, `linkedin-benchmark/`, `jd-intel/` (the `keywords` verb), `career-lint/`, `career-apply/` (the application ledger), `career-letter/`, `career-doctor/`, and `career-cli/` (contract-level tests over `bin/career` itself: the `--json` envelope, exit codes, and the no-client-identities privacy guard).

### `generate.py` internals

- `merge()`: scalar/list keys (`name`, `headline`, `summary`, `contacts`, `skills`, `projects`, `education`, `languages`, `sections`) are **replaced wholesale** by the variant if present. Experience is special: `profile.yml` owns the canonical roles keyed by `key:`; the variant picks order via `experience_order` and patches individual roles via `experience_overrides.<key>` (a shallow `dict.update` per role). Referencing an unknown experience key is a hard error.
- Section builders (`_sec_profile`, `_sec_experience`, …) live in the `BUILDERS` dict keyed by section name (`profile · experience · projects · skills · education · languages`). The `sections:` list controls both **which** sections render and **their order**; empty sections are dropped.
- `_contacts()` maps our flat `contacts` list to RenderCV's `email`/`phone`/`website`/`social_networks` by sniffing the `href` (mailto:, tel:, linkedin.com/in/, github.com/).

To add a new section type, add a builder to `BUILDERS` and reference its name in `sections:`.

## Editing rules (important)

- **Edit data, never the generated output.** `build/**/*.rendercv.yaml` and `build/**/*.typ` are generated — regenerate from YAML, never hand-edit.
- Facts go in `clients/<client>/profile.yml`; only framing/prose goes in that client's variants.
- `examples/profile.example.yml` is the schema documented with **fabricated** data. Keep it in sync when the schema changes.
- **Never write `" - "` (space-hyphen-space) inside a bullet.** RenderCV treats it as a new list
  item and splits that bullet into two, in the rendered PDF *and* in the ATS Markdown. Use a comma,
  a semicolon, or a rewrite instead. The same string is fine in `summary` and in `location`, which
  are not list items. `generate.py` enforces this and fails the build naming the offending bullets.
- **A bullet holding `": "` (colon-space) must be quoted.** To YAML a plain scalar with `": "`
  inside is a one-key mapping, not text; unguarded, RenderCV dies with an opaque `KeyError`.
  `generate.py` fails the build naming the bullet. Quote it, or use a comma or a semicolon.
- **Keep CV text plain ASCII.** `generate.py` silently deletes invisible controls
  (zero-width, bidi, soft hyphen, variation selectors) and folds exotic spaces (NBSP,
  thin, narrow-NBSP) to `U+0020` across every rendered field, then **hard-errors** on a
  non-Latin lookalike (Cyrillic `а` in "Manager", fullwidth `Ａ`) - an ATS keyword
  search never matches those, and `career cv match` cannot see the problem either since
  it reads the same text. Model-drafted YAML is where they come from; retype the word.
- To restyle everything, edit `data/design.yaml` (shared); for one client only, add `clients/<client>/design.yaml`. Full option list: `uvx --from "rendercv[full]" rendercv new "x" --theme sb2nov`.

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
