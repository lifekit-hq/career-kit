---
paths:
  - "clients/**"
  - "build/**"
  - "examples/**"
  - "PRIVATE.md"
---

# Data layer: private tree, generated output, frozen evidence

**Why it exists:** the repo is public and a client's directory name is an identity; one committed name is unrecoverable.
**Retire when:** the data root lives outside the checkout for every client (`$CAREER_KIT_HOME`), so nothing private can sit beside the code.

- `clients/` and `build/` are gitignored. A real name, email, phone or LinkedIn id lives under `clients/` and nowhere else. `PRIVATE.md` is the contract.
- Facts go in `clients/<client>/profile.yml`; per-role prose goes in that client's variants.
- `build/**` is generated: change the YAML and run `bin/cv build`.
- `captures/<ISO-timestamp>/` holds dated profile and job snapshots with a `manifest.json`; they are append-only evidence, a new snapshot replaces an edit. A legacy flat capture directory is wrapped as a snapshot with `"legacy": true`.
- `applications/<company>/<application-id>-<title-kebab>/` (the application folder; the id is the vacancy id, `-<n>` for a reapplication, matching the ledger row) holds one application: `VERSIONS.md`, a letter per cut (`letter-v<N>.md`), and immutable `v<N>/` cuts frozen by `career cv version` (fabricated layout: `examples/applications/`).
- `docs/` under a client holds intake, strategy and research notes.
