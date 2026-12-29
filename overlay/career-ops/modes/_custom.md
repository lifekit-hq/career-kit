# Custom Instructions -- career-ops (house rules)

Copy to `modes/_custom.md` in the career-ops root. User layer: an update never touches
it. It holds procedure only; who the candidate is lives in `modes/_profile.md`, and no
client data belongs here.

## House Rules

1. **Read the truth rules first.** Before drafting any CV, letter or form answer, read
   the candidate's truth rules in `~/memory/domains/career.md` (the employers and
   technologies that must not be reframed, and the claims never to make). Where it is
   missing, ask the candidate for the equivalent; never draft without one.
2. **One gap list before any drafting.** For a posting, list every stated requirement
   and named nice-to-have, each matched to the line of `cv.md` or `article-digest.md`
   that backs it (quote it) or marked **MISSING**. Send the whole list as one message
   asking, for each MISSING row, whether a real fact backs it, then stop. Drafting
   starts after the answers are written into `cv.md` or `article-digest.md`. A row the
   candidate confirms is not backed stays MISSING and is never claimed; in a letter it
   gets one forward-facing sentence at most. Check the finished draft against the list:
   every row ends matched or honestly gapped, never silently omitted.
3. **Nothing built in a personal project is attributed to an employer.**
4. **Internal-only lines are hidden, not deleted.** A `cv.md` or `article-digest.md`
   entry that is true but must never reach a CV (a confidential client, an internal
   note) starts, on its first non-blank line under the heading, with the marker
   `<!-- visibility: hidden -->`. career-ops' fact gate then never counts it as evidence
   and blocks any document that names it.
5. **Forbidden claims are a gate.** A claim a review finds the facts cannot back goes
   into `config/cv-facts.json` `forbidden_phrases`, written in both its hyphen and
   its space spelling (the gate matches the exact text). Never reword around the list.
6. **Date every internal-referral ask.** Put `referral asked YYYY-MM-DD` in the notes
   cell of an `internal-referral` contact in `data/contacts.tsv` on the day the ask goes
   out, never on a save alone; the weekly count reads that date. When importing that
   contact's reply with `contact-extract.mjs`, pass `--type internal-referral` and put the
   date back in the notes, since the import replaces both.
7. **A tailored CV and letter are reviewed before the candidate sees them**
   (`/review-application`). The session that drafted them is never their only judge.
8. **Voice:** `voice-dna.md` in this folder's parent. No hedges, no "so that", implied
   first person.

## Custom Workflows

(none yet)

## Output Preferences

- Lead each report with the score and the one-line verdict.

## Off-Limits

- Never press Submit, Send or Apply without the candidate confirming that one
  application (`/submit-application`).
- Never apply through LinkedIn. An application through Djinni's own Apply follows the
  rule in `/job-sites-sweep`. Never attach to a browser the candidate already has
  open (`connectOverCDP`).
- Never type, read back or store a sign-in, password or one-time code.
