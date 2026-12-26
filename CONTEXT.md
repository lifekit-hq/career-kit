# career-kit
A multi-client career workbench driven from a local CLI (`bin/career`): YAML facts plus per-role framing render ATS-clean CVs, LinkedIn and job-post snapshots are captured and analysed, and applications are tracked. The glossary covers the tool's own nouns (layers, lanes, snapshots, frozen cuts, ledger); it deliberately contains no client data.

## Language

**Client**:
One person served by the workbench, held under `clients/<name>/`. Every command operates on exactly one client, resolved from `-c` or `clients/.default`. Every client is the same kind of thing; one whose honest-framing constraints also live in the owner's vault is still just a client.
_Avoid_: person, user (as names for a client)

**Data root**:
The directory that holds `clients/` and `build/`: `$CAREER_KIT_HOME` when set, else the checkout. It keeps the private tree out of the repo.

**Truth**:
The layer `clients/<client>/profile.yml`: facts stated once (contacts, keyed experience, education, default skills) that do not change per application.
_Avoid_: scaffold (the letter pack's `scaffold`, an outline of the letter, is a different thing)

**Profile**:
The `profile.yml` file that is the Truth layer. Its experience roles are keyed by `key:`.

**Framing**:
The layer `clients/<client>/variants/<role>.yml`: per-role selection, order and prose overrides; anything omitted falls back to the profile.

**Variant**:
One framing file for a target role (`baseline` by default), carrying `headline`, `summary`, `experience_order`, `experience_overrides` and `sections`.

**Look**:
The shared RenderCV design block `data/design.yaml`, applied to every variant (a client may override it).

**Lane**:
A domain of career work in the command grammar `career <lane> <verb>`: `cv`, `linkedin`, `apply`, `jd` implemented; `portfolio` and `strategy` reserved. `career doctor` is the one verb outside a lane (its envelope reads `lane: doctor, verb: check`).

**Verb**:
One precise, agent-callable chunk of work within a lane (`cv build`, `apply followup`). A verb never grows modes; new behaviour is a new verb.

**Executor contract**:
`docs/CONTRACT.md`: the rules every verb honours (JSON envelope, exit codes, per-client resolution, hard rules).

**Envelope**:
The single JSON object a verb prints with `--json` (`ok`, `lane`, `verb`, `client`, `data`, `error`). Exit 0 is success, 1 operational failure, 2 usage error.

**Built CV**:
The rendered output under `build/<client>/<variant>/` (PDF and RenderCV Markdown) that the verbs reading the CV text (`cv ats`, `cv match`, `cv letter`, `cv prep`, `linkedin keywords`) require first.

**ATS text**:
The RenderCV Markdown of a built CV, the exact text an applicant-tracking parser sees, with the header lines RenderCV's Markdown template drops (the headline, a labelled link) added back so it holds every word the PDF header prints.

**Snapshot**:
A dated, immutable, append-only record under `clients/<c>/captures/<ISO>/` with a `manifest.json`; its `kind` is `profile` or `job`.
_Avoid_: capture as a noun for it (the `captures/` directory and the `linkedin capture` verb keep the word; the act of taking one is capturing)

**Job snapshot**:
A snapshot of kind `job`: a job posting captured by `linkedin jd` or `jd add`, referred to as the JD snapshot.

**Vacancy id**:
The posting's own id (`jobId`, or `ashby-<id8>`, `lever-<id8>`, a Greenhouse number) that keys an application; the tool never mints one.

**Forbidden claims**:
An optional per-client `forbidden_claims.yml` of phrases the CV must never contain; a build that holds one fails.

**Cut**:
An immutable frozen copy `v<N>/` of the CV for one posting, written by `cv version` and never written twice; a build that is not one page is refused.
_Avoid_: version as a noun for it (the `cv version` verb, the `--version` flag and `VERSIONS.md` keep the word)

**Verdict**:
The review outcome recorded on a cut: `rejected`, `submittable`, or `confirm` (stored as submittable with confirmations), written to `VERSIONS.md` and `REVIEW.md` together.

**Gap list**:
The first written step of `tailor-cv`: every requirement of one posting, each matched to the **Profile** fact that backs it or marked MISSING, sent to the client as one message before any drafting. Drafting waits until the answers are written into the **Profile**; a row still MISSING is never claimed. Its terms are checked against the gap terms `cv letter` (`unevidenced`) and `cv prep` (`gaps`) both derive from the posting's requirement lines.
_Avoid_: gaps (as a name for the list; `cv prep`'s `gaps` are its terms, not the list)

**Grounding review**:
The review step of `tailor-cv` that checks every CV and letter claim against the client's facts, and each security or architecture claim against the code and README of every repository the CV or letter links to.

**Credibility review**:
The review step of `tailor-cv` that enforces the writing rules (problem and decision before framework feature).

**Application folder**:
`applications/<company>/<application-id>-<title>/` under the client: one application to one posting, holding `VERSIONS.md` and its **Cuts**. The application id is the **Vacancy id**, or `<vacancy-id>-<n>` for a reapplication, the same id as its ledger row.
_Avoid_: application (alone); the **Application ledger** is the record of what was sent, not the folder.

**Application ledger**:
`applications.yml`, the record of applications sent or drafted, one row per posting with a status and derived days-quiet and chase count, plus the **Referrals** asked under `referrals:`.

**Application status**:
The ledger row's state: `drafted`, `sent`, `replied`, `interview`, then ending `rejected`, `ghosted` or `withdrawn`. Only `sent`, `replied` and `interview` are ever due to chase.

**Chase**:
A recorded follow-up against a posting (`apply set --chased`), which restarts the follow-up clock; `apply followup` lists what is due.

**Referral**:
A request to a person (`via`) to refer the client to an employer, optionally for one posting's **Vacancy id**, recorded by `apply refer` in the **Application ledger** under `referrals:`. Its outcome is `asked`, then `referred`, `declined` or `no-reply` (`apply outcome`); its id is a minted `ref-<n>` handle, since a referral is not a posting.

**Weekly number**:
The count `apply week` reports for one ISO week (Monday to Sunday): applications sent, by their applied date, plus **Referrals** asked, by their asked date.

**Response rate**:
What `apply review` reports over the **Application ledger** rows at `sent` or later: the share at `replied` or `interview`, overall, by **Variant** and by coverage band (how many of its posting's requirement terms the sent **Cut** carries). Below 15 rows sent it gives the counts only; a rejection is not a response.

**Submission pack**:
What `apply pack` gathers for one drafted **Application ledger** row: the company's application page, the **Cut** it names with its **Verdict**, the letter for that cut, the client's details from the **Profile**, and a digest of all of it. The client confirms that one application before it is submitted on the company's site; the row is set `sent` only after the site confirms the submission.

**Prep pack**:
`cv prep`: an interview pack with a story per CV claim, the gaps, and questions to ask, inventing nothing.

## Relationships
- A **Client** has one **Profile** (Truth), many **Variants** (Framing) and a shared **Look**; `generate.py` merges them into a RenderCV input.
- A **Variant** is built into a **Built CV**, which yields the **ATS text**.
- A **Job snapshot** is the input of `cv match`, `cv letter`, `cv version`, `cv prep`, `apply add` and `linkedin keywords` (every job snapshot of the client, or one with `--job`), and names the application for `cv verdict --jd`.
- `cv version` freezes a **Cut** from a **Variant** and a **Job snapshot**, under one **Application folder** keyed by the **Vacancy id**.
- An **Application folder** and its **Application ledger** row share one id; a reapplication's folder and row are both `<vacancy-id>-<n>`.
- A **Gap list** is written from one **Job snapshot** and the **Profile** before a **Variant** is drafted for it.
- A **Cut** gets one **Verdict** after the **Grounding review** and **Credibility review**; **Forbidden claims** block a build before it is frozen.
- An **Application ledger** row is keyed by a **Vacancy id**, names the **Cut** sent and has one **Application status**.
- A **Referral** sits in the same **Application ledger** and may name the **Vacancy id** it targets; the **Weekly number** counts both from the dates the ledger stamps.
- A **Submission pack** is read from one `drafted` **Application ledger** row, the **Cut** it names (reviewed submittable) and the **Profile**; it never writes the ledger.
- The **Response rate** reads each sent **Application ledger** row with the **Cut** it names and that cut's **Job snapshot**.
- Every **Verb** but `doctor` belongs to one **Lane** and takes one **Client**; every verb answers with the **Envelope** under `--json`.

## Resolved ambiguities
Each was resolved to the canonical term above; prose uses it, while code identifiers and on-disk paths keep the older word.
- "snapshot" vs "capture": **Snapshot** names the dated directory; `captures/` and `linkedin capture` stay.
- "cut" vs "version": **Cut** names the frozen `v<N>/`; `cv version`, `--version` and `VERSIONS.md` stay.
- "Truth" vs "scaffold": **Truth** names the profile layer; "scaffold" is only the letter pack's outline.
- "Client" vs "person"/"user": **Client** names whoever a command serves; the tailor-cv skill's vault-backed constraints are an extra source for one client, not another kind of client.
