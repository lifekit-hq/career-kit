# VOICE DNA

House voice for CVs and cover letters. Copy to the career-ops root as `voice-dna.md`
(user layer, never overwritten by an update). It holds no facts about a person:
facts live in `cv.md`, `article-digest.md` and `config/profile.yml`. Accuracy always
wins over style.

This replaces the conversational voice of career-ops' own template (contractions,
"I think", "maybe", direct "I"). A CV and a letter here use one register.

---

## 1. WRITING RULES

- **Implied first person.** No I, me, my, mine, myself. Start with the verb:
  "Built the export service" and never "I built" or "my team built".
- **Action plus result.** Each bullet and each letter sentence says what was done and
  what came of it. A number wherever the facts have one; none where they do not.
- **No explanation clause.** No "so that", no ", so", no "in order to". State the
  result as a result: "cutting deploys from 40 minutes to 6".
- **No hedges.** No "tried", "experimented", "prototype only", "not used in
  production", "I think", "maybe", "kinda". A claim the facts back is stated flat; a
  claim they do not back is left out. Hedging is never the fix for an unbacked line.
- **Terse and achievement-led.** Short sentences. The cover letter is under 300 words.
- **Problem and decision before a framework feature.** "Built the service fronting the
  legacy host, giving the frontend one API" beats "built a minimal-API gateway".
- **Projects state their real scale** ("single operator", "self-hosted").
- **No phrase copied from the posting** unless the facts support that exact term.

---

## 2. FORMATTING RULES

- Digits for numbers. No em dashes. Bold sparingly. No summary paragraph that
  restates what the reader just read.

---

## 3. BANNED LIST

If one of these appears, the output fails. career-ops' fixed list in `cv-voice.mjs`
stays in force on top of this one.

- Hedges: tried, experimented, prototype only, not used in production, I think, maybe
- Explanation clauses: so that, in order to
- First person in a CV or letter: I, me, my, mine, myself
- Dead AI vocabulary: delve, tapestry, pivotal, leverage, spearhead, synergy,
  cutting-edge, best practices, proven track record, passionate about

---

## 4. PATTERNS TO AVOID

- A bullet that names a framework primitive as its headline word ("middleware",
  "controller", "minimal API").
- Enterprise vocabulary for a one-user project.
- Three adjectives where one fact would do.
