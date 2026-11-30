# CLAUDE.md

career-kit is a multi-client career workbench driven from `bin/career`: YAML facts plus per-role framing render ATS-clean CVs through RenderCV, LinkedIn and job-post snapshots are captured and analysed, applications are tracked. A local tool, not a service; Python, with bash only as CLI glue. Nouns (client, truth, framing, variant, snapshot, frozen cut, ledger): `CONTEXT.md`.

This file is a pointer. Open the doc when its branch applies.

## Where things live

- Verb reference, flags, exit behaviour: [docs/COMMANDS.md](docs/COMMANDS.md). Every verb honors [docs/CONTRACT.md](docs/CONTRACT.md); changing a verb's envelope or exit codes starts there.
- CV engine (the Truth / Framing / Look layers, `generate.py` merge rules, how to add a section): [docs/ENGINE.md](docs/ENGINE.md). Open it before editing `generate.py`, a variant, or `data/design.yaml`.
- Branch, commit, PR and issue conventions, and why `PRIVATE.md` sits at the root: [docs/ENGINE.md](docs/ENGINE.md#conventions-ecosystem-standard).
- Destination, milestones, backlog: [docs/PLAN.md](docs/PLAN.md); open work is GitHub issues.
- Tailoring a CV to a posting: the `/tailor-cv` skill (`.claude/skills/tailor-cv/SKILL.md`). It reads the honest-framing constraints in `~/memory/domains/career.md` before drafting a variant.
- Scraping LinkedIn: the `/linkedin-scrape` skill and `tools/linkedin-scrape/README.md`. The LinkedIn lane is read-only; a write to a LinkedIn account is out of bounds.

## Private data

The tool is publishable; the content is not. `PRIVATE.md` is the contract.

- `clients/` (profiles, variants, captures, docs) and `build/` are gitignored. A real client name, email, phone or LinkedIn id belongs in `clients/` and nowhere else, this file included; the repo is public.
- `examples/profile.example.yml` is the committed schema, written with fabricated data. A schema change updates it in the same diff.
- Facts go in `clients/<client>/profile.yml`; per-role prose goes in that client's variants.

## Edit data, regenerate output

`build/**/*.rendercv.yaml` and `build/**/*.typ` are generated: change the YAML source and run `bin/cv build`. `generate.py` fails the build on the known text hazards (a spaced hyphen inside a bullet, an unquoted `": "`, a non-ASCII lookalike) and names the bullet; the rules behind each failure are in the Editing rules section of [docs/ENGINE.md](docs/ENGINE.md#editing-rules-important).

## Gates

Green locally before a PR; CI runs the same four and none soft-fails.

```bash
ruff check .
mypy                                                                        # --strict on the modules in .mypy.ini
python3 -W error -m unittest test_generate                                  # any warning fails
for d in tools/*/; do python3 -W error -m unittest discover -s "$d"; done
python3 tools/harness/check_instruction_file.py   # this file: under 100 lines, every pointer resolves
```

CI adds a render gate over `examples/profile.example.yml` (`tools/harness/validate_render.py`; needs network, so not in the local hook).

Install the local wall once per clone: `git config core.hooksPath .githooks`.

## Memory

Durable decisions go to the vault (`~/memory/projects/career-kit/`), not to files here. Root docs are `README.md`, `CLAUDE.md`, `PRIVATE.md`; durable docs live in `docs/`.
