"""career-readback - read a surface back and list where it differs from the CV.

    career-readback                       home view: data root, saved surfaces, commands
    career-readback diff [--surface linkedin|github|djinni] [--file PATH]
                         [--data DIR] [--full] [--json]

A thin piece over career-ops' data root (cv.md, numbers.md, documents/): it
copies nothing and writes nothing. Compared per surface: the contact lines,
each role's company and date range, and every number in numbers.md that lists
the surface. Output is TOON (docs/READBACK.md); --json wraps the same data in
docs/CONTRACT.md's envelope.

Exit codes: 0 = ran (differences are data, not failure), 1 = operational
(no data root, no surface text, no PDF extractor), 2 = usage.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

SURFACES = {  # name -> (numbers.md code, saved file under the data root)
    "linkedin": ("LI", "documents/linkedin/Profile.pdf"),
    "github": ("GH", "documents/github/README.md"),
    "djinni": ("DJ", "documents/djinni/profile.txt"),
}
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
NUM = r"\d[\d,]*|" + "|".join(w for w in WORDS if w != "zero")
DATE = r"([A-Za-z]{3})[a-z]*\.? (\d{4})"
RANGE = re.compile(DATE + r"\s*[-–—]+\s*(?:" + DATE + r"|(Present))", re.I)
PHONE = re.compile(r"\+?\d[\d ()\-]{7,}\d")


class Fail(Exception):
    def __init__(self, code: str, message: str, help_: str, exit_code: int = 1):
        super().__init__(message)
        self.code, self.help, self.exit_code = code, help_, exit_code


def cell(v: object) -> str:
    s = str(v)
    return json.dumps(s) if re.search(r'[,"\n]|^\s|\s$|^$', s) else s


def scalar(v: object) -> str:
    s = str(v)
    return json.dumps(s) if re.search(r'["\n]|^\s|\s$|^$', s) else s


def toon(rows: list[tuple[str, Any]]) -> str:
    """Encode (key, value) pairs; a list of dicts becomes a TOON table."""
    out: list[str] = []
    for key, val in rows:
        if isinstance(val, list):
            if not val or not isinstance(val[0], dict):
                out.append(f"{key}[{len(val)}]: " + ",".join(cell(v) for v in val))
                continue
            head = list(val[0])
            out.append(f"{key}[{len(val)}]{{{','.join(head)}}}:")
            out += ["  " + ",".join(cell(item[h]) for h in head) for item in val]
        else:
            out.append(f"{key}: {scalar(val)}")
    return "\n".join(out)


def data_root(arg: str | None) -> Path:
    if arg:
        root = Path(arg)
    elif os.environ.get("CAREER_OPS_DATA"):
        root = Path(os.environ["CAREER_OPS_DATA"])
    else:
        pointer = Path(os.environ.get("CAREER_OPS_HOME", Path.home() / "career-ops")) / ".career-ops-data"
        if not pointer.is_file():
            raise Fail("no_data_root", "no career-ops data root found",
                       "pass --data <dir>, or set CAREER_OPS_DATA, or point CAREER_OPS_HOME at a career-ops checkout with .career-ops-data")
        root = Path(pointer.read_text(encoding="utf-8").strip())
    if not (root / "cv.md").is_file():
        raise Fail("no_cv", f"{root}/cv.md does not exist", "the data root is the folder that holds cv.md")
    return root


def surface_text(path: Path) -> str:
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    if not shutil.which("pdftotext"):
        raise Fail("no_pdf_extractor", "pdftotext is not installed",
                   "install poppler-utils, or save the text with `node intake.mjs --text` and pass that file with --file")
    done = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise Fail("pdf_unreadable", f"pdftotext failed on {path.name}", "save the profile to PDF again")
    return done.stdout


def month_year(m: str, y: str) -> tuple[int, int]:
    return int(y), MONTHS.get(m[:3].lower(), 0)


def cv_facts(text: str) -> dict[str, Any]:
    contact = {k.lower(): v.strip() for k, v in re.findall(r"^\*\*(Email|Phone):\*\*\s*(.+)$", text, re.M)}
    roles = []
    for block in re.split(r"^### ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        company = re.split(r"\s+--\s+", head)[0].strip()
        found = RANGE.search(body.split("\n## ")[0])
        if company and found:
            roles.append({"company": company, "range": found.group(0).strip()})
    return {"contact": contact, "roles": roles}


def parse_range(rng: str) -> tuple[tuple[int, int], tuple[int, int] | None]:
    m = RANGE.search(rng)
    assert m
    start = month_year(m.group(1), m.group(2))
    return start, (month_year(m.group(3), m.group(4)) if m.group(3) else None)


def check_contact(cv: dict[str, str], surface: str) -> tuple[int, list[dict[str, str]]]:
    diffs: list[dict[str, str]] = []
    if "email" in cv:
        if cv["email"].lower() not in surface.lower():
            diffs.append({"field": "email", "cv": cv["email"], "seen": "-", "kind": "absent"})
    if "phone" in cv:
        want = re.sub(r"\D", "", cv["phone"])
        seen = [p.strip() for p in PHONE.findall(surface)]
        if not any(re.sub(r"\D", "", p) == want for p in seen):
            diffs.append({"field": "phone", "cv": cv["phone"], "seen": seen[0] if seen else "-",
                          "kind": "differs" if seen else "absent"})
    return len(cv), diffs


def company_key(s: str) -> str:
    """Company names compared without case, spacing, punctuation or a legal suffix."""
    s = re.sub(r"\b(llc|ltd|limited|inc|gmbh|plc)\b\.?", "", s.replace("&", " and ").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def check_roles(roles: list[dict[str, str]], surface: str) -> list[dict[str, str]]:
    """A role matches when a line naming the company has the CV's date range within the next 5 lines."""
    diffs: list[dict[str, str]] = []
    lines = surface.splitlines()
    for role in roles:
        key = company_key(role["company"])
        want = parse_range(role["range"])
        spots = [i for i, line in enumerate(lines) if key in company_key(line)]
        shown: list[str] = []
        matched = False
        for i in spots:
            for m in RANGE.finditer("\n".join(lines[i:i + 6])):
                if parse_range(m.group(0)) == want:
                    matched = True
                shown.append(m.group(0))
        if not matched:
            diffs.append({"field": f"role {role['company']}", "cv": role["range"],
                          "seen": shown[0] if shown else "-",
                          "kind": "differs" if shown else "absent"})
    return diffs


def value(token: str) -> int:
    t = token.lower().replace(",", "")
    return int(t) if t.isdigit() else WORDS[t]


def number_rows(text: str, code: str) -> list[tuple[str, str]]:
    """(row as written, phrase without its parenthetical) for each row listing `code`."""
    rows: list[tuple[str, str]] = []
    for line in text.splitlines():
        cols = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cols) >= 5 and line.lstrip().startswith("|") and code in re.split(r"[,\s]+", cols[2]):
            rows.append((cols[0], re.sub(r"\s*\(.*\)", "", cols[0]).strip()))
    return rows


def check_numbers(rows: list[tuple[str, str]], surface: str) -> tuple[int, list[dict[str, str]]]:
    """Each row's phrase is looked up as `<number> ... <noun>`; the noun is its first plural word.

    A surface hit that equals another row's number for the same noun belongs to
    that row, so two rows sharing a noun ("tools") do not report each other.
    """
    parsed = []
    for _, phrase in rows:
        m = re.match(rf"^(?:(?:over|more than)\s+)?({NUM})\s+(.+)$", phrase, re.I)
        if m:
            words = re.findall(r"[A-Za-z]+", m.group(2))
            noun = next((w for w in words if w.endswith("s") and not w.endswith("ss")), words[-1])
            parsed.append((phrase, value(m.group(1)), noun))
    flat = re.sub(r"\s+", " ", surface)
    diffs: list[dict[str, str]] = []
    for phrase, want, noun in parsed:
        others = {v for _, v, n in parsed if n == noun and v != want}
        hits = [(value(h.group(1)), h.group(0)) for h in re.finditer(
            rf"(?:(?:over|more than)\s+)?\b({NUM})\s+(?:[A-Za-z][\w'-]*,?\s+){{0,4}}?{noun}\b", flat, re.I)]
        hits = [h for h in hits if h[0] not in others]
        if any(v == want for v, _ in hits):
            continue
        diffs.append({"field": f"number {noun}", "cv": phrase,
                      "seen": hits[0][1] if hits else "-", "kind": "differs" if hits else "absent"})
    return len(parsed), diffs


def saved_date(path: Path) -> str:
    return date.fromtimestamp(path.stat().st_mtime).isoformat()


def home(root: Path | None, fail: Fail | None) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = [
        ("tool", "career-readback"),
        ("description", "Read a saved surface back and list where it differs from cv.md and numbers.md"),
    ]
    if root is None:
        out.append(("data", "not found: " + (fail.help if fail else "")))
    else:
        out.append(("data", str(root)))
        out.append(("numbers", "present" if (root / "numbers.md").is_file() else "missing"))
        out.append(("surfaces", [
            {"surface": n, "file": f, "saved": saved_date(root / f) if (root / f).is_file() else "none"}
            for n, (_, f) in SURFACES.items()]))
    out.append(("commands", [
        {"command": "diff", "usage": "career-readback diff [--surface linkedin|github|djinni] [--file PATH] [--data DIR] [--full] [--json]",
         "description": "list each field where the surface differs from the CV data"}]))
    out.append(("help", ["Run `career-readback diff` for the saved LinkedIn profile"]))
    return out


LIMIT = 80  # characters a table cell keeps unless --full


def clip(diffs: list[dict[str, str]], full: bool) -> int:
    """Shorten long cells in place; returns how many were cut."""
    cut = 0
    for d in diffs:
        for k, v in d.items():
            if not full and len(v) > LIMIT:
                d[k], cut = v[:LIMIT - 1] + "\u2026", cut + 1
    return cut


def diff(root: Path, surface: str, file_arg: str | None, full: bool) -> list[tuple[str, Any]]:
    code, saved = SURFACES[surface]
    path = Path(file_arg) if file_arg else root / saved
    if not path.is_file():
        raise Fail("no_surface_text", f"no saved {surface} text at {path}",
                   "save the surface first (LinkedIn: Save to PDF into documents/linkedin/), or pass --file")
    text = surface_text(path)
    if not text.strip():
        raise Fail("empty_surface", f"{path.name} has no text", "the PDF may be an image; save the page again")
    cv = cv_facts((root / "cv.md").read_text(encoding="utf-8"))
    n_contact, diffs = check_contact(cv["contact"], text)
    diffs += check_roles(cv["roles"], text)
    nums_file = root / "numbers.md"
    rows = number_rows(nums_file.read_text(encoding="utf-8"), code) if nums_file.is_file() else []
    n_numbers, num_diffs = check_numbers(rows, text)
    diffs += num_diffs
    checked = n_contact + len(cv["roles"]) + n_numbers
    out: list[tuple[str, Any]] = [
        ("surface", surface), ("source", str(path)), ("read", saved_date(path)), ("checked", checked)]
    if diffs:
        kinds = {k: sum(d["kind"] == k for d in diffs) for k in ("differs", "absent")}
        out.append(("by_kind", ", ".join(f"{k} {n}" for k, n in kinds.items() if n)))
        cut = clip(diffs, full)
        out.append(("differences", diffs))
        notes = [f"{cut} long values were cut: add --full to read them"] if cut else []
        out.append(("help", notes + ["A difference in a CV fact goes to the first mate; a difference on the surface is a profile-change item with its own yes"]))
    else:
        out.append(("differences", f"0 of {checked} checked fields differ"))
        out.append(("help", ["Nothing is owed from this read"]))
    if not (root / "numbers.md").is_file():
        out.append(("warning", "numbers.md is missing: numbers were not checked; ask the first mate to create it"))
    return out


def run(argv: list[str]) -> tuple[list[tuple[str, Any]], int]:
    args = list(argv)
    opts: dict[str, str] = {}
    pos: list[str] = []
    i = 0
    while i < len(args):
        if args[i] in ("--surface", "--file", "--data"):
            if i + 1 >= len(args):
                raise Fail("usage", f"{args[i]} needs a value", "career-readback --help", 2)
            opts[args[i][2:]], i = args[i + 1], i + 2
        elif args[i] in ("--help", "--full"):
            i += 1
        elif args[i].startswith("--"):
            raise Fail("usage", f"unknown flag {args[i]}", "career-readback --help", 2)
        else:
            pos.append(args[i])
            i += 1
    if not pos or "--help" in args:
        try:
            return home(data_root(opts.get("data")), None), 0
        except Fail as f:
            return home(None, f), 0
    if pos != ["diff"]:
        raise Fail("usage", f"unknown command {' '.join(pos)}", "the one command is `diff`", 2)
    surface = opts.get("surface", "linkedin")
    if surface not in SURFACES:
        raise Fail("usage", f"unknown surface {surface}", f"one of: {', '.join(SURFACES)}", 2)
    return diff(data_root(opts.get("data")), surface, opts.get("file"), "--full" in args), 0


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    verb = argv[0] if argv and not argv[0].startswith("--") else "home"
    try:
        rows, code = run(argv)
        error = None
    except Fail as f:
        rows, code = [], f.exit_code
        error = f
    if as_json:
        data = None if error else {k: v for k, v in rows}
        print(json.dumps({"ok": error is None, "lane": "readback", "verb": verb, "client": None, "data": data,
                          "error": None if not error else {"message": str(error), "code": error.code, "help": error.help}}))
    elif error:
        print(toon([("error", f"{error.code}: {error}"), ("help", error.help)]))
    else:
        print(toon(rows))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
