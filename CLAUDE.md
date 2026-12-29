# CLAUDE.md

career-kit is a multi-client career workbench driven from `bin/career`: YAML facts plus per-role framing render ATS-clean CVs through RenderCV, LinkedIn and job-post snapshots are captured and analysed, applications are tracked. A local tool, not a service; Python, with bash only as CLI glue. Nouns (client, truth, framing, variant, snapshot, frozen cut, ledger): `CONTEXT.md`.

This file is a pointer. Open the doc when its branch applies.

## Where things live

- Verb reference, flags, exit behaviour: [docs/COMMANDS.md](docs/COMMANDS.md). Every verb honors [docs/CONTRACT.md](docs/CONTRACT.md); changing a verb's envelope or exit codes starts there.
- Rules that depend on the file you touch (CV engine, data layer, tools) load by path from `.claude/rules/`; nothing to open by hand.
- Branch, commit, PR and issue conventions, and why `PRIVATE.md` sits at the root: [docs/ENGINE.md](docs/ENGINE.md#conventions-ecosystem-standard).
- Destination, milestones, backlog: [docs/PLAN.md](docs/PLAN.md); open work is GitHub issues.
- The career-ops overlay (what career-ops 2.0.0 lacks: submit, review, house-rule templates, weekly count): [overlay/career-ops/README.md](overlay/career-ops/README.md).
- Tailoring a CV to a posting: the `/tailor-cv` skill (`.claude/skills/tailor-cv/SKILL.md`). It reads the honest-framing constraints in `~/memory/domains/career.md` before drafting a variant.
- Submitting a drafted application once the client confirms it: the `/submit-application` skill (`.claude/skills/submit-application/SKILL.md`), on the company's own site, never through LinkedIn.
- Keeping every career surface true and up to the bar (facts, numbers, cadence, owed changes, chore line, AXI rule): the `/career-upkeep` skill (`.claude/skills/career-upkeep/SKILL.md`).
- Reading a saved LinkedIn, Djinni or GitHub page back against the CV data (the Friday compare): `bin/career-readback`, spec in [docs/READBACK.md](docs/READBACK.md).
- Scraping LinkedIn: the `/linkedin-scrape` skill and `tools/linkedin-scrape/README.md`; its CDP route on the career-kit Chrome is stopped for the client's own account. The one rule for what the crew may read or write on LinkedIn and Djinni, and the weekday sweep: the `/job-sites-sweep` skill (`.claude/skills/job-sites-sweep/SKILL.md`).

## Private data

The repo is public: a real client name, email, phone or LinkedIn id belongs under `clients/` (gitignored, with `build/`) and nowhere else, this file included. `PRIVATE.md` is the contract.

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
