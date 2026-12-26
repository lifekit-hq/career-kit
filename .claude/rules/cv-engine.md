---
paths:
  - "generate.py"
  - "test_generate.py"
  - "data/design.yaml"
  - "clients/*/variants/**"
  - "clients/*/design.yaml"
  - "examples/profile.example.yml"
---

# CV engine: three layers, one merge

**Why it exists:** RenderCV has no concept of one profile with many role variants; this repo adds that overlay on top of it. A fact edited in a variant instead of the profile silently drifts between CVs.
**Retire when:** the layer split is enforced by a schema check that rejects a fact key in a variant.

| Layer | File | Role |
|-------|------|------|
| **Truth** | `clients/<client>/profile.yml` | Facts stated once: name, contacts, keyed experience, education, default skills. |
| **Framing** | `clients/<client>/variants/<role>.yml` | Per-role selection, order and prose overrides; omitted keys fall back to the profile. |
| **Look** | `data/design.yaml` | Shared RenderCV `design` block; one client overrides it with `clients/<client>/design.yaml`. |

`generate.py` resolves the client (`-c`, else `clients/.default`), deep-copies the profile, overlays the variant (`merge()`), translates the authoring schema (`to_rendercv()`), and RenderCV renders PDF plus Markdown. The RenderCV Markdown is the ATS text: `ats` and `match` read `build/<client>/<variant>/*_CV.md`. Its header template drops the headline and every labelled link, so `generate.py --patch-ats` adds them back after the render (`patch_ats_markdown()`), and the build fails when `ats_header_gaps()` finds a header text the PDF prints still missing.

- `merge()` replaces scalar and list keys (`name`, `headline`, `summary`, `contacts`, `skills`, `projects`, `education`, `languages`, `sections`) wholesale. Experience is keyed: the variant orders roles with `experience_order` and patches one with `experience_overrides.<key>` (shallow `dict.update`). An unknown key is a hard error.
- Section builders live in `BUILDERS`, keyed by section name. `sections:` decides which sections render and in what order; empty ones drop. A new section type is a new builder plus its name in `sections:`.
- `_contacts()` maps the flat `contacts` list to RenderCV's `email`/`phone`/`website`/`social_networks` by sniffing the `href`.
- `examples/profile.example.yml` is the schema in fabricated data; the CI render smoke builds it. A schema change updates it in the same diff.
- Restyle everything in `data/design.yaml`. The option list: `uvx --from "rendercv[full]" rendercv new "x" --theme sb2nov`.
