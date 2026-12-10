"""career cv version - freeze a CV cut as an immutable version of an application.

    python3 career_version.py <client-dir> <variant-file> <jd-snapshot> <build-dir>
                              [--id X] [--json]

A variant file is overwritten on every re-cut and build/ is regenerated on
every build, so once an application goes out the exact artifact that was sent
is unrecoverable, and the reviewer's verdict on each cut lives nowhere. This
verb freezes one cut:

    <client-dir>/applications/<company>/<application-id>-<title-kebab>/
        VERSIONS.md      one row per version: date, one line, verdict
        v<N>/variant.yml the framing layer as it was
        v<N>/cv.rendercv.yaml  the merged input RenderCV rendered (facts + framing)
        v<N>/CV.pdf  v<N>/CV.md  the PDF and the ATS text
        v<N>/REVIEW.md   skeleton: grounding, credibility, an empty Verdict

The application id is the vacancy id. While the posting's latest ledger row
is live (drafted, sent, replied, interview), a new cut stays in that row's
application folder; once it is closed (rejected, ghosted, withdrawn), a new
cut prepares a reapplication and gets `<id>-<n>`, the id `career apply add
--reapply` records for it. The folder and the record are owned by
tools/career-application.

A v<N>/ folder is never written twice: the next cut is v<N+1>. The verb
refuses a build that is not one page, because a two-page cut is not a
candidate and freezing it would only record a mistake.

Exit codes: 0 = ok, 1 = operational failure, 2 = usage error.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
for sub in ("career-application", "career-apply"):
    sys.path.insert(0, str(TOOLS / sub))

import career_application as ca                  # noqa: E402
import career_apply                              # noqa: E402

# The names callers already use for the module's errors and the record.
Usage, Failure = ca.Usage, ca.Failure
APPLICATIONS, VERSIONS, REVIEW = ca.APPLICATIONS, ca.VERSIONS, ca.REVIEW


def build_artifacts(build_dir: Path) -> dict:
    """The PDF, the ATS Markdown, and the page count (RenderCV writes one PNG
    per page, so counting them needs no PDF library)."""
    pdfs = sorted(build_dir.glob("*_CV.pdf"))
    mds = sorted(build_dir.glob("*_CV.md"))
    if not pdfs or not mds:
        raise Failure(f"{build_dir} holds no rendered CV - build the variant first")
    pages = len(list(build_dir.glob("*_CV_*.png")))
    return {"pdf": pdfs[0], "md": mds[0], "pages": pages}


def freeze(client_dir: Path, variant_file: Path, snap, build_dir: Path,
           explicit_id, today: str) -> dict:
    if not variant_file.is_file():
        raise Usage(f"no variant file: {variant_file}")
    snap = ca.resolve_snapshot(client_dir, snap)
    job = ca.load_job(snap)
    art = build_artifacts(build_dir)
    if art["pages"] != 1:
        raise Failure(f"the build is {art['pages']} page(s), not one - a version "
                      "is a candidate, and a candidate is one page")
    merged = build_dir.parent / f"{variant_file.stem}.rendercv.yaml"
    vid = ca.vacancy_id(job, explicit_id)
    rows = career_apply.load(client_dir)["applications"]
    app = ca.Application.of(client_dir, job, ca.cut_application_id(rows, vid))
    files = {"variant.yml": variant_file, "CV.pdf": art["pdf"], "CV.md": art["md"]}
    if merged.is_file():
        files["cv.rendercv.yaml"] = merged
    version = app.freeze(files, today, variant_file.stem,
                         ca.client_relative(client_dir, snap))
    vdir = app.path / version
    return {"application": app.rel, "version": version, "dir": str(vdir),
            "company": job.get("company"), "role": job.get("title"),
            "vacancy_id": vid,
            "files": sorted(p.name for p in vdir.iterdir())}


def render(d: dict) -> str:
    return (f"→ {d['application']}/{d['version']}  {d['company']} - {d['role']}\n"
            f"  frozen: {', '.join(d['files'])}\n"
            f"  next: write the review and verdict in {d['version']}/{REVIEW}")


def main(argv=None, today=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("client_dir"); ap.add_argument("variant_file")
    ap.add_argument("jd"); ap.add_argument("build_dir")
    ap.add_argument("--id", help="vacancy id, when the capture carries none")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        data = freeze(Path(args.client_dir), Path(args.variant_file), args.jd,
                      Path(args.build_dir),
                      args.id, today or date.today().isoformat())
    except Usage as e:
        print(f"{e}", file=sys.stderr)
        return 2
    except Failure as e:
        print(f"{e}", file=sys.stderr)
        return 1
    print(json.dumps(data) if args.json else render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
