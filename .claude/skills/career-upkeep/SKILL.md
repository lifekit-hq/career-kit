---
name: career-upkeep
description: >-
  How the crew keeps the client's career surfaces (LinkedIn profile and posts,
  Djinni, CV and applications in career-ops, GitHub profile README and pins)
  true, consistent and up to the bar: who writes each surface, the one fact
  source, the numbers file, the cadence, owed changes, the chore line and the
  tool rule. Use for any career task that reads or changes a surface, for "what
  is owed", "update my profiles", or when a fact about the client changed.
---

# career-upkeep

One loop, so a fact changed once reaches every surface that shows it, and nothing
the client has not seen is written. Writes to LinkedIn and Djinni follow the one
rule in `.claude/skills/job-sites-sweep/SKILL.md`; this file never restates it.

## Surfaces
| Surface | Read back by | Written by |
|---|---|---|
| LinkedIn profile and posts | Friday: own profile saved to PDF, one page load | the weekday sweep, after the client's yes on that item |
| Djinni profile | Friday: read in the task browser | the weekday sweep, after the client's yes on that item |
| CV and applications (career-ops) | any day: the rendered CV and the career-ops report | the first mate edits the CV facts in career-ops; career-ops tailoring drafts variants and `/review-application` reviews them; `/submit-application` sends |
| GitHub profile README and pins | Friday: public page, signed out | a pull request on the profile repository, merged on the client's yes |

The Friday read-back covers every row: LinkedIn profile and own posts, Djinni,
the CV against the data root, GitHub.
`bin/career-readback` (spec: `docs/READBACK.md`) does the compare for contact lines, role dates and numbers;
the rest of the read is by hand against the bar.

## The one fact source
career-ops' data root is the only place a career fact lives. Which server and
folder hold it comes from the run's brief (where it names none, ask the first
mate), never from a public file. The data root is the folder the file
`.career-ops-data` in that server's career-ops checkout names. The vault holds rules and voice only, no facts. A surface that
differs from the data root is wrong until shown otherwise.

## The numbers file
A private file in the data root, `numbers.md`, lists every number any surface shows. One row
each: the number as written, the surfaces that show it, its source, and the
recount command. Each number is written as a floor that stays true ("over 100"
once the count passed 100), so a recount only changes the text when it crosses a
floor. A number on a surface and not in the file is a defect: add it before the
text ships. The file lives on the server beside the facts, so the first mate
writes it. Each recount command reads only public pages or files the sweep can
copy from the data root (`cv.md`, `config/profile.yml`). While it does
not exist, the Friday read-back says so on the card, skips the recount, still shows
any number that differs from `cv.md` as a difference marked not recounted, and asks the first mate to create it.

## Cadence
- **Weekday**: the sweep (`job-sites-sweep`): feeds, inboxes, one card.
- **Friday**: read-back of every surface against the data root and the numbers
  file (the sweep's Friday step).
- **Weekly**: one batch of applications, drafted, reviewed (`/review-application`)
  and sent only on the client's yes on each.
- **Monthly, first Monday**: review of the bar, the numbers file, the post
  count (at most one post a month, none rather than a weak one) and the chores.

## A changed fact is owed everywhere
When a fact changes, every surface that shows it is owed that day. Owed changes
the client already approved on another card go in `sweeps/owed.json` in the
sweep state folder, on the computer that runs the sweep. A task on another
computer cannot write there: it hands the entry to the first mate with
needs_firstmate, who puts it in the next sweep's brief, and the sweep records it.
A change not yet approved goes on the next sweep card as its own item.
A CV fact edit goes to the first mate.

`owed.json` is a list of entries: `id`, `surface`, `card` and `item` (where the
client said yes), `text` (the exact approved text, character for character) and
`written_at` (absent until attempted). The sweep attempts an entry once, only when
`written_at` is absent, and only its `text`; it sets `written_at` after any
attempt, and when the outcome is unclear it asks the client and never repeats it. The
Friday read-back checks only entries with `written_at` set and removes one whose
surface reads back as its `text`. One that does not read back is never rewritten: it becomes a profile-change item
with its own yes.

## The bar
Every field and post is judged against the bar, `~/memory/domains/voice/linkedin/bar.md` in the vault, and written in the voice of `~/memory/domains/voice/linkedin/voice.md`: the bar per
surface, the post voice guide and the post test. Read it before drafting. A
draft that fails it is never shown; post nothing rather than a weak post.

## The chore line
Every career task's report ends with one line per chore done by hand:
`Chores by hand: verb | input | output | minutes`. None done: `Chores by hand: none`.

## The tool rule
A chore seen 3 times with the same input and output becomes an AXI candidate (the first, `career-readback`, came from reading LinkedIn back against the CV).
Build it to Kun Chen's AXI principles (token-efficient TOON output, one command
per job, structured errors), check the design with `/kun`, and put the
open-source verdict in the report (the standing open-source rule: candidate, or not and which test
failed).
