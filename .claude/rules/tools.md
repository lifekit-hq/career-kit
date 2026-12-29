---
paths:
  - "tools/**"
  - "bin/**"
  - "docs/CONTRACT.md"
---

# Tools: one directory per verb family

**Why it exists:** `bin/career` is the agent-callable executor; a verb that drifts from the contract breaks every caller that parses its envelope.
**Retire when:** the `--json` envelope and exit codes are generated from a single schema the tests import.

- One `tools/<dir>` per verb family, each with its own tests (`python3 -m unittest discover -s tools/<dir>`); CI discovers them, so a new directory joins the gate without a list edit.
- Every verb honors `docs/CONTRACT.md`: JSON envelope via `--json`, exit codes, per-client resolution. `tools/career-cli/` holds the contract-level tests over `bin/career` itself, including the no-client-identities privacy guard.
- Python only (`uv` scripts); bash stays thin glue in `bin/`.
- No `career` verb writes to a LinkedIn account; the rule for job-platform writes is in `.claude/skills/job-sites-sweep/SKILL.md`.
