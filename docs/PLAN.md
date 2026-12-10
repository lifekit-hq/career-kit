# career-kit - plan

## Destination

career-kit carries client #1 through a real Dublin job hunt end to end -
apply, track, follow up, learn - and every verb it grows is one that hunt
demanded. It stays the executor layer of a career platform: one unified CLI
(`bin/career`) exposing each chunk as a precise, agent-callable command with
JSON in/out. Lanes get built on demand, never to complete a grid.
(Agreed 2026-08-21; supersedes the 2026-08-19 lane-coverage destination, which
the LinkedIn and CV lanes fulfilled.)

## How work is tracked

The backlog lives in GitHub issues (labels `P1` = firmed and sized, `P2` =
named, unsized). The contract every command honors is `docs/CONTRACT.md`.
Architecture and editing rules load by path from `.claude/rules/`; `CLAUDE.md` is the pointer to them.
The harness is measured by `docs/harness/scorecard.html` (refresh command on the page).

## Milestones

Named for the outcome, never a date (`docs/ENGINE.md`, Conventions); each
one's work is its GitHub issues. The milestones before these (executor
contract, snapshot store, the LinkedIn analysis verbs, cross-artifact lint:
issues #1-#8) shipped; their record is git history.

- **M1 - Ready to start applying** (the January start of the 90-day goal): a
  ranked list of captured target postings (#68), the baseline CV re-cut and
  submittable (#69), tailor-cv stopping on one fact-gap list and writing in
  the agreed voice (#70), a build that fails on voice-rule breaks (#71), and
  referrals plus the weekly applications-and-referrals number in the ledger
  (#72).

## Out of scope

- Any write automation against LinkedIn accounts (see CONTRACT.md hard rules).
- A deployed service, database, or UI - career-kit stays a local tool a
  human or agent drives.
