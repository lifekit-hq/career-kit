# career-readback

The first AXI built from the chore count (the tool rule in
`.claude/skills/career-upkeep/SKILL.md`). One job: read a saved surface back
and list where it differs from the CV data. Read-only; it never writes to a
surface, to the data root or to a client folder.

## The count

Task record for career-kit, Dec 26 to Dec 29 2026, every `Chores by hand` line
(only CAK-47, 48, 54, 55 and 60 wrote one: the line starts once the upkeep
skill merged) and every task that did a chore without writing the line.

| Chore (verb, input, output) | Tasks | Seen |
|---|---|---|
| Read LinkedIn back, compare with the CV: LinkedIn text, cv.md, a difference list | CAK-7, 11, 33, 42, 54 (CAK-19 captured the text for it) | 5 tasks in 4 days, 2 routes: the Aug snapshot and `career cv lint`/`linkedin audit`, then the Save-to-PDF and `intake.mjs` |
| Recount profile numbers: public counts, the numbers table | CAK-48, 55 | 2 |
| Read surfaces (LinkedIn PDF, Djinni, GitHub) | CAK-48 | 1 |
| Draft profile fields; rebuild an unpushed commit | CAK-48; CAK-54 | 1 each |

Only the first reaches 3 with the same input and output. The monthly review
counts again; the recount row is next at 2.

## Existing tools, and why each falls short

| Tool | What it does | Why not |
|---|---|---|
| career-kit `career cv lint`, `linkedin diff`, `linkedin audit` | compare the profile YAML with a CDP snapshot; snapshot against snapshot; rubric score | read career-kit's client folders and snapshot layout, not career-ops' data root; headline, roles and education only, no numbers or contact; CAK-30 deletes them |
| career-ops `intake.mjs` | extracts text from `documents/` and fingerprints it | extraction and bookkeeping only; its mode asks an agent to compare, by hand each time. This tool starts from the text it prints |
| career-ops `cv-sync-check.mjs`, `verify-cv-facts.mjs` | cv.md against profile.yml and the CV's own claims | never read a public surface |
| career-ops `verify-ats.mjs` | scores a generated CV's ATS parse | a different question: can an ATS read the CV |
| linkedin-skills (profile optimizer, humanizer audit) | score a profile against a best-practice rubric | judge quality, not agreement with the CV facts |
| `gh-axi`, `infinitary-browser-axi` | read GitHub and pages | fetch only: they return the page, not the comparison |

## Command

```
career-readback                                    # home view
career-readback diff [--surface linkedin|github|djinni] [--file PATH]
                     [--data DIR] [--full] [--json]
```

- **Input**: the data root (`--data`, else `$CAREER_OPS_DATA`, else the folder
  `.career-ops-data` names in `$CAREER_OPS_HOME`, default `~/career-ops`) holding `cv.md`
  and `numbers.md`; the surface text at `documents/<surface>/...` (LinkedIn:
  `documents/linkedin/Profile.pdf`, read with `pdftotext`) or `--file` (PDF or
  text, for a surface saved elsewhere, such as the Friday copy).
- **Checked**: `Email` and `Phone` lines of cv.md; each role's company and date
  range (company named on a line, the range within the next five lines); each
  numbers.md row that lists the surface (LI, GH, DJ): the number found beside the
  row's first plural noun must equal the row's number.
- **Output**: TOON, four fields per item.

```
surface: linkedin
source: documents/linkedin/Profile.pdf
read: 2026-12-29
checked: 12
by_kind: differs 1, absent 1
differences[2]{field,cv,seen,kind}:
  phone,+353 85 000 0001,+380 50 000 0002,differs
  number tools,eight write tools,-,absent
help[1]: A difference in a CV fact goes to the first mate; ...
```

`kind` is `differs` (the surface shows another value) or `absent` (the surface
shows none). Empty state: `differences: 0 of 12 checked fields differ`.
Long values are cut at 80 characters, with a `--full` hint. A missing
`numbers.md` is a `warning:` line, not a failure.
- **Errors**: `error: <code>: <message>` then `help:`; exit 1 operational
  (`no_data_root`, `no_cv`, `no_surface_text`, `no_pdf_extractor`,
  `pdf_unreadable`, `empty_surface`), exit 2 usage (`usage`: unknown command, surface or flag).
  A difference is data: exit 0. With `--json`: the CONTRACT.md envelope
  (`lane: readback`) around the same data.
- **Known limit**: a number is matched by its noun, so a surface that shows a
  different quantity of the same noun reads as `differs` or `absent`;
  `seen` shows what matched, for the reader to judge.

## AXI's ten principles

| # | Principle | Here |
|---|---|---|
| 1 | TOON output | yes; `--json` only for the contract envelope |
| 2 | 3 to 4 fields | `field, cv, seen, kind` |
| 3 | Truncation | 80 characters, `--full` |
| 4 | Aggregates | `checked`, `by_kind` |
| 5 | Empty state | `0 of N checked fields differ` |
| 6 | Structured errors, exit codes | above; read-only, so idempotent; unknown flags fail loud; no prompts |
| 7 | Ambient context | not done: no session hook. The career-upkeep skill names the command |
| 8 | Content first | no arguments shows the data root, saved surfaces and commands |
| 9 | Next steps | `help[]` after every result |
| 10 | Help | `--help` shows the home view; one command, so no per-subcommand reference |

Checked against Kun Chen's `/kun` (ENTRY, TOOLS, OPINIONS) and the AXI README:
his stance is a purpose-built CLI over a generic MCP surface or raw page
dumps, compact output, and building at once what is already clear instead of
queuing it; this tool matches all three. His TOOLS list holds no tool for
comparing a profile with a CV, so there was nothing of his to reuse.
Principle 7 is the one gap, kept on purpose: one command run weekly gains
little from a session hook.

## Open-source verdict

Not a candidate. Test 2 fails (proven): it has not done real work for two
weeks; the first Friday read-back to call it is Jan 1. Test 3 (wanted) names
no public sign: no issue or similar project was found. Test 4 (separable)
also fails today: the numbers.md table, the cv.md header shape and the
`documents/` layout are this setup's own. Test 1 holds (table above).
