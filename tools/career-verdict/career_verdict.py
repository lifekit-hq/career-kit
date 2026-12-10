"""career cv verdict - record the reviewer's verdict on a frozen CV cut.

    python3 career_verdict.py <client-dir> <v<N>> <rejected|submittable|confirm>
                              [--jd <snapshot> [--id X] | --app <company/vacancy-dir>]
                              [--note TEXT] [--json]

`career cv version` freezes a cut with `(pending review)` in VERSIONS.md and an
empty `Verdict:` in v<N>/REVIEW.md. The verdict lives in two places, and two
places drift: this writes both, in one step, so they cannot disagree.

    rejected      the cut is dropped; cut again
    submittable   ready to send
    confirm       submittable once the client confirms the phrasings that rest
                  on inference (list them with --note); stored as
                  "submittable with confirmations"

The application is found from --jd (the same snapshot the cut was frozen from),
or --app (its path under applications/); with neither, the version must exist
in exactly one application. Recording again replaces the earlier verdict: a
review can change its mind, the frozen artifacts cannot. --jd names the
posting's latest application folder (a reapplication's over the first). The
folder and its record are owned by tools/career-application.

Exit codes: 0 = ok, 1 = operational failure, 2 = usage error.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "career-application"))
import career_application as ca                  # noqa: E402

VERDICTS = {"rejected": "rejected", "submittable": "submittable",
            "confirm": "submittable with confirmations"}


def find_application(client_dir: Path, version: str, jd, explicit_id, app) -> ca.Application:
    if app:
        return ca.Application.at(client_dir, app)
    if jd:
        job = ca.load_job(ca.resolve_snapshot(client_dir, jd))
        return ca.Application.latest(client_dir, job, explicit_id)
    holders = ca.Application.holding(client_dir, version)
    if len(holders) == 1:
        return holders[0]
    root = client_dir / ca.APPLICATIONS
    if not holders:
        raise ca.Usage(f"no application holds {version} - see: {root}")
    listing = "\n".join(f"  {h.path.relative_to(root)}" for h in holders)
    raise ca.Usage(f"{version} exists in {len(holders)} applications; say which with "
                   f"--jd <snapshot> or --app <path>:\n{listing}")


def record(client_dir: Path, version: str, verdict_key: str, jd=None, explicit_id=None,
           app=None, note=None) -> dict:
    ca.check_version(version)
    if verdict_key not in VERDICTS:
        raise ca.Usage(f"verdict is one of {', '.join(VERDICTS)}, got {verdict_key!r}")
    verdict = VERDICTS[verdict_key]
    found = find_application(client_dir, version, jd, explicit_id, app)
    files = found.record_verdict(version, verdict, note)
    return {"application": found.rel, "version": version, "verdict": verdict,
            "files": [str(f) for f in files]}


def render(d: dict) -> str:
    return (f"→ {d['application']}/{d['version']}  verdict: {d['verdict']}\n"
            f"  written to {ca.REVIEW} and {ca.VERSIONS}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("client_dir"); ap.add_argument("version")
    ap.add_argument("verdict", help="|".join(VERDICTS))
    ap.add_argument("--jd", help="the job snapshot the cut was frozen from")
    ap.add_argument("--id", help="vacancy id, when the capture carries none")
    ap.add_argument("--app", help="the application's path under applications/")
    ap.add_argument("--note", help="written under the verdict in REVIEW.md, e.g. "
                    "the phrasings the client must confirm")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        data = record(Path(args.client_dir), args.version, args.verdict,
                      args.jd, args.id, args.app, args.note)
    except ca.Usage as e:
        print(e, file=sys.stderr)
        return 2
    except ca.Failure as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(data) if args.json else render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
