"""The application folder: what every verb on the application path knows.

From a job snapshot to a ledger row, an application walks one path: `cv
version` freezes a cut, `cv verdict` records the review, `cv prep` reads it
back, `cv letter` reads the posting and `apply add` records what was sent.
Everything those verbs share lives here, once:

  - a snapshot argument -> its directory (the path `linkedin jd` printed, one
    relative to the client dir, or the bare capture timestamp); a miss is a
    usage error that names every path tried
  - the snapshot's job.json, refused when it is not a readable job capture
  - the vacancy id (`jobId`, or `--id`), and the application id a ledger row
    and a cut folder share: a reapplication is `<id>-<n>` in both, and a cut
    starts one only once the posting's latest row is closed
  - the application folder `applications/<company>/<application-id>-<title>/`
    and its immutable `v<N>/` cuts
  - the cut's review record: VERSIONS.md (one row per cut) and v<N>/REVIEW.md
    (the review and its `Verdict:` line), written, rewritten and read here only

    python3 career_application.py snapshot <client-dir> <snapshot>

prints the resolved snapshot directory, for bin/career's own snapshot flags.

Exit codes: 0 = ok, 2 = usage error.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

APPLICATIONS = "applications"
CAPTURES = "captures"
VERSIONS = "VERSIONS.md"
REVIEW = "REVIEW.md"
VERDICT_HEADING = "## Verdict"
PENDING = "(pending review)"
# The ledger statuses that end an application: the next cut is a reapplication.
CLOSED_STATUSES = ("rejected", "ghosted", "withdrawn")

Job = dict[str, Any]
Row = Mapping[str, Any]


class Usage(Exception):
    """Bad arguments - exit 2, per docs/CONTRACT.md."""


class Failure(Exception):
    """Could not do the work - exit 1."""


def kebab(text: object) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "untitled"


def client_relative(client_dir: Path, path: Path) -> str:
    """`path` relative to the client dir, or absolute when it lies outside."""
    try:
        return str(path.resolve().relative_to(client_dir.resolve()))
    except ValueError:
        return str(path.resolve())


# --- the job snapshot -------------------------------------------------------

def resolve_snapshot(client_dir: Path, arg: str | Path) -> Path:
    """The snapshot directory an argument names: as given, relative to the
    client dir, or a bare capture timestamp under captures/."""
    tried = list(dict.fromkeys([Path(arg), client_dir / arg, client_dir / CAPTURES / arg]))
    for cand in tried:
        if cand.is_dir():
            return cand
    raise Usage(f"no such job snapshot: {arg} - tried: {', '.join(map(str, tried))}")


def load_job(snap: Path) -> Job:
    """The capture's job.json. A snapshot without one (a profile capture), or
    with one that is not a JSON object with content, is not a job capture."""
    try:
        job = json.loads((snap / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        job = None
    if not job or not isinstance(job, dict):
        raise Usage(f"{snap} has no readable job.json - is it a job capture? "
                    "(career linkedin jd <url>)")
    return job


def vacancy_id(job: Job, explicit: str | None) -> str:
    """The posting's own id, or --id when the capture carries none. Never minted."""
    vid = explicit or job.get("jobId")
    if not vid:
        raise Usage("this capture has no vacancy id (jobId) - pass --id <value>")
    return str(vid)


# --- the application id: one per application to a posting -------------------

def _recorded(rows: Sequence[Row], base: str) -> dict[int, Row]:
    """The ledger rows of one posting, keyed by application number: the base
    id is the first application, `<base>-<n>` the n-th."""
    out: dict[int, Row] = {}
    for row in rows:
        rid = str(row.get("id"))
        m = re.fullmatch(re.escape(base) + r"-(\d+)", rid)
        if rid == base:
            out[1] = row
        elif m and int(m.group(1)) >= 2:
            out[int(m.group(1))] = row
    return out


def ledger_id(rows: Sequence[Row], base: str, reapply: bool) -> str:
    """The id of a new ledger row. A second row for the same posting is
    refused: it is almost always the same application recorded twice. A
    genuine re-application says so with --reapply and gets a suffixed id, so
    the first row stays intact. A reapplication follows a closed row: while
    the posting's latest row is live, --reapply is refused, so the id agrees
    with the folder `cut_application_id` freezes cuts into."""
    used = {str(row.get("id")) for row in rows}
    if base not in used:
        return base
    if not reapply:
        raise Usage(f"application {base!r} is already recorded - see: career apply "
                    "list; pass --reapply if this is a genuine second application")
    recorded = _recorded(rows, base)
    latest = max(recorded)
    if recorded[latest].get("status") not in CLOSED_STATUSES:
        live = base if latest == 1 else f"{base}-{latest}"
        raise Usage(f"application {live!r} is still {recorded[latest].get('status')} - "
                    f"close it first: career apply set {live} --status "
                    "ghosted|withdrawn|rejected")
    n = 2
    while f"{base}-{n}" in used:
        n += 1
    return f"{base}-{n}"


def cut_application_id(rows: Sequence[Row], base: str) -> str:
    """The application a new cut belongs to. While the posting's latest ledger
    row is live (drafted, sent, replied, interview), that application; once it
    is closed (rejected, ghosted, withdrawn), a new cut prepares a
    reapplication, under the id `apply add --reapply` will record - so a
    ledger row and its cut folder always agree."""
    recorded = _recorded(rows, base)
    if not recorded:
        return base
    latest = max(recorded)
    if recorded[latest].get("status") in CLOSED_STATUSES:
        return ledger_id(rows, base, reapply=True)
    return base if latest == 1 else f"{base}-{latest}"


def check_version(version: str, what: str = "version") -> str:
    if not re.fullmatch(r"v[1-9]\d*", version):
        raise Usage(f"{what} must look like v1, v2, ..., got {version!r}")
    return version


# --- the cut's review record ------------------------------------------------

def review_skeleton(n: int, today: str, variant: str, snap_rel: str) -> str:
    return (f"# v{n} review ({today})\n\n"
            f"Variant: {variant}. JD snapshot: {snap_rel}.\n\n"
            "## Grounding\n\n"
            "Every claim traces to profile.yml or a public artifact; anything that\n"
            "rests on inference rather than a stated fact is listed here.\n\n"
            "## Credibility\n\n"
            "Read as the target company's recruiter (30 seconds) and as an engineer\n"
            "on the hiring team (2 minutes): what each would discount, per sentence.\n\n"
            f"{VERDICT_HEADING}\n\n"
            "Verdict: \n")


def versions_header(job: Job, snap_rel: str) -> str:
    return (f"# {job.get('company') or '?'}, {job.get('title') or '?'}, "
            f"vacancy {job.get('jobId') or '?'}\n\n"
            f"JD snapshot: {snap_rel}. Versions are frozen: never edit a v<N>/ "
            "folder; cut the next one.\n\n"
            "| version | date | one line | verdict |\n|---|---|---|---|\n")


def versions_row(version: str, today: str, one_line: str, verdict: str = PENDING) -> str:
    return f"| {version} | {today} | {one_line} | {verdict} |\n"


def set_review_verdict(text: str, verdict: str, note: str | None) -> str:
    """Set the `Verdict:` line under `## Verdict`, keeping everything else there
    (the reviewer's confirmations, an earlier note). A review with no such
    heading gets it. A note is added unless it is already in the review."""
    line = f"Verdict: {verdict}"
    i = text.find(VERDICT_HEADING)
    if i < 0:
        text = text.rstrip("\n") + f"\n\n{VERDICT_HEADING}\n\n{line}\n"
    else:
        head, tail = text[:i + len(VERDICT_HEADING)], text[i + len(VERDICT_HEADING):]
        tail, n = re.subn(r"(?m)^Verdict:.*$", line, tail, count=1)
        text = head + (tail if n else f"\n\n{line}{tail}")
    note = note.strip() if note else ""
    if note and note not in text:
        text = text.rstrip("\n") + f"\n\n{note}\n"
    return text


def set_versions_verdict(text: str, version: str, verdict: str) -> str:
    out, hit = [], False
    for line in text.splitlines(keepends=True):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and len(cells) == 4 and cells[0] == version:
            hit = True
            line = versions_row(cells[0], cells[1], cells[2], verdict)
        out.append(line)
    if not hit:
        raise Failure(f"{VERSIONS} has no row for {version}")
    return "".join(out)


# The skeleton's own lines are instructions, not review points.
_SKELETON_LINES = {line.strip() for line in review_skeleton(0, "", "", "").splitlines()}


def review_points(text: str) -> dict[str, Any]:
    """What the reviewer actually wrote: the lines of REVIEW.md that are not the
    skeleton's instructions, headings or blanks, tagged by section, and the
    verdict."""
    section, points, verdict = "", [], ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if (not line or line.startswith("#") or line in _SKELETON_LINES
                or re.match(r"Variant: .*JD snapshot: ", line)):
            continue
        if re.match(r"(?i)verdict:\s*\S", line):
            verdict = line.split(":", 1)[1].strip()
        elif section and not re.match(r"(?i)verdict:\s*$", line):
            points.append({"section": section, "text": line.lstrip("-* ").strip()})
    return {"points": points, "verdict": verdict}


# --- the application folder -------------------------------------------------

class Application:
    """One application to one posting: `applications/<company>/<id>-<title>/`
    with VERSIONS.md and the frozen `v<N>/` cuts."""

    def __init__(self, client_dir: Path, path: Path, job: Job | None = None):
        self.client_dir = client_dir
        self.path = path
        self.job = job or {}

    @classmethod
    def of(cls, client_dir: Path, job: Job, application_id: str) -> Application:
        return cls(client_dir, client_dir / APPLICATIONS / kebab(job.get("company"))
                   / f"{kebab(application_id)}-{kebab(job.get('title'))}", job)

    @classmethod
    def at(cls, client_dir: Path, rel: str) -> Application:
        """The folder named by its path under applications/ (`--app`)."""
        path = client_dir / APPLICATIONS / rel
        if not path.is_dir():
            raise Usage(f"no such application: {path}")
        return cls(client_dir, path)

    @classmethod
    def latest(cls, client_dir: Path, job: Job, explicit: str | None) -> Application:
        """The posting's most recent application folder (a reapplication's
        `<id>-<n>` over the first); the first one when none exists yet."""
        base = vacancy_id(job, explicit)
        first = cls.of(client_dir, job, base)
        name = re.compile(re.escape(kebab(base)) + r"(?:-(\d+))?-"
                          + re.escape(kebab(job.get("title"))))
        found = []
        if first.path.parent.is_dir():
            for p in first.path.parent.iterdir():
                m = name.fullmatch(p.name)
                if p.is_dir() and m and (not m.group(1) or int(m.group(1)) >= 2):
                    found.append((int(m.group(1) or 1), p))
        return cls(client_dir, max(found)[1], job) if found else first

    @classmethod
    def holding(cls, client_dir: Path, version: str) -> list[Application]:
        """Every application that holds the cut `version`."""
        root = client_dir / APPLICATIONS
        return [cls(client_dir, p.parent)
                for p in sorted(root.glob(f"*/*/{version}")) if p.is_dir()]

    @property
    def rel(self) -> str:
        return client_relative(self.client_dir, self.path)

    @property
    def versions(self) -> Path:
        return self.path / VERSIONS

    def cuts(self) -> list[int]:
        """The numbers of the frozen cuts, ascending."""
        if not self.path.is_dir():
            return []
        return sorted(int(p.name[1:]) for p in self.path.iterdir()
                      if p.is_dir() and re.fullmatch(r"v[1-9]\d*", p.name))

    def cut(self, version: str) -> Path:
        """The frozen cut `version`; a usage error when it was never frozen."""
        vdir = self.path / check_version(version)
        if not vdir.is_dir():
            have = ", ".join(f"v{n}" for n in self.cuts()) or "none"
            raise Usage(f"{vdir} does not exist (cuts: {have}) - see: career cv version")
        return vdir

    def freeze(self, files: Mapping[str, Path], today: str, one_line: str,
               snap_rel: str) -> str:
        """Freeze the next cut from `files` (name in the cut -> source), with a
        REVIEW.md skeleton and a pending VERSIONS.md row; returns `v<N>`.
        A v<N>/ is never written twice."""
        n = max(self.cuts(), default=0) + 1
        vdir = self.path / f"v{n}"
        if vdir.exists():
            raise Failure(f"{vdir} already exists - versions are never overwritten")
        vdir.mkdir(parents=True)
        for name, src in files.items():
            shutil.copy(src, vdir / name)
        (vdir / REVIEW).write_text(review_skeleton(n, today, one_line, snap_rel),
                                   encoding="utf-8")
        if not self.versions.is_file():
            self.versions.write_text(versions_header(self.job, snap_rel), encoding="utf-8")
        with self.versions.open("a", encoding="utf-8") as f:
            f.write(versions_row(f"v{n}", today, one_line))
        return f"v{n}"

    def record_verdict(self, version: str, verdict: str, note: str | None) -> list[Path]:
        """Write one verdict to both places it lives, the VERSIONS.md row and
        the REVIEW.md `Verdict:` line, so they cannot disagree."""
        if not (self.path / check_version(version)).is_dir():
            raise Usage(f"{self.path / version} does not exist - see {self.versions} "
                        "for the cuts")
        review = self.path / version / REVIEW
        if not self.versions.is_file():
            raise Failure(f"{self.versions} is missing")
        new_versions = set_versions_verdict(self.versions.read_text(encoding="utf-8"),
                                            version, verdict)
        old_review = review.read_text(encoding="utf-8") if review.is_file() else ""
        # Both texts are computed before either file is written, so a malformed
        # VERSIONS.md cannot leave REVIEW.md ahead of it.
        review.write_text(set_review_verdict(old_review, verdict, note), encoding="utf-8")
        self.versions.write_text(new_versions, encoding="utf-8")
        return [review, self.versions]

    def review(self, version: str | None = None) -> tuple[str, Path] | None:
        """(version, path) of the REVIEW.md of cut `version`, or of the latest
        cut that has one; None when there is none."""
        nums = [int(check_version(version)[1:])] if version else reversed(self.cuts())
        for n in nums:
            p = self.path / f"v{n}" / REVIEW
            if p.is_file():
                return f"v{n}", p
        return None

    def verdict(self, version: str) -> tuple[str, list[str]]:
        """The verdict on cut `version` ("" while unreviewed) and the lines the
        reviewer wrote under it: for "submittable with confirmations", the
        phrasings the client confirms before the cut is sent."""
        found = self.review(version)
        if found is None:
            return "", []
        read = review_points(found[1].read_text(encoding="utf-8"))
        return read["verdict"], [p["text"] for p in read["points"]
                                 if p["section"] == "Verdict"]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3 or args[0] != "snapshot":
        print("usage: career_application.py snapshot <client-dir> <snapshot>", file=sys.stderr)
        return 2
    try:
        print(resolve_snapshot(Path(args[1]), args[2]))
    except Usage as e:
        print(e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
