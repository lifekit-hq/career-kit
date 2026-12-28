"""Copy a client's forbidden_claims.yml into career-ops' config/cv-facts.json.

    python3 forbidden_to_cv_facts.py <forbidden_claims.yml> <cv-facts.json>

career-ops' fact gate (verify-cv-facts.mjs) blocks a document holding any
`forbidden_phrases` entry, matched as a lowercase substring of the text. It
does not fold hyphens and spaces, so "least-privilege" would let "least
privilege" through; each phrase is written out in both spellings. Keys other
than forbidden_phrases in an existing cv-facts.json are kept untouched, and
the phrases that file already holds stay. Nothing is written when the yml is
malformed.
"""
import json
import re
import sys
from pathlib import Path

import yaml


def phrases(path: Path) -> list[str]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if isinstance(doc, dict):
        if "forbidden" not in doc:
            raise SystemExit(f"{path}: a mapping needs a `forbidden:` key, got {sorted(doc)}")
        doc = doc["forbidden"]
    if not isinstance(doc, list) or not doc:
        raise SystemExit(f"{path}: expected a non-empty list of phrases")
    out = []
    for entry in doc:
        phrase = entry.get("phrase") if isinstance(entry, dict) else entry
        if not isinstance(phrase, str) or not re.search(r"\w", phrase):
            raise SystemExit(f"{path}: every entry needs a non-empty phrase, got {entry!r}")
        phrase = " ".join(phrase.split())
        out += [phrase, phrase.replace("-", " "), phrase.replace(" ", "-")]
    return out


def merge(existing: list[str], new: list[str]) -> list[str]:
    seen: set[str] = set()
    merged = []
    for phrase in [*existing, *new]:
        if phrase.lower() not in seen:
            seen.add(phrase.lower())
            merged.append(phrase)
    return merged


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    source, target = Path(argv[0]), Path(argv[1])
    new = phrases(source)
    facts = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    facts["forbidden_phrases"] = merge(facts.get("forbidden_phrases") or [], new)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{target}: {len(facts['forbidden_phrases'])} forbidden phrases")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
