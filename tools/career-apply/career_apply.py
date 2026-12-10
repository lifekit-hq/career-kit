"""career apply - the application ledger.

    python3 career_apply.py add  <client-dir> <jd-snapshot> [--status drafted|sent] [--variant V] [--version vN] [--id X] [--reapply] ...
    python3 career_apply.py list <client-dir> [--status S] [--json]
    python3 career_apply.py set  <client-dir> <id> [--status S] [--followup D] ...
    python3 career_apply.py followup <client-dir> [--on DATE] [--json]
    python3 career_apply.py refer <client-dir> <company> [--id X] [--via NAME] [--on DATE] ...
    python3 career_apply.py outcome <client-dir> <ref-id> <asked|referred|declined|no-reply> [--on DATE]
    python3 career_apply.py referrals <client-dir> [--json]
    python3 career_apply.py week <client-dir> [--on DATE] [--json]
    python3 career_apply.py review <client-dir> [--json]

A hunt without a ledger loses the thread: which variant went where, on what
date, and what came back. The store is `<client-dir>/applications.yml`, private
like the rest of clients/ (PRIVATE.md), append-mostly, and readable by hand -
the point is that a human can audit it, not that a tool can parse it fast.

`add` reads the job snapshot's job.json for company/title/source so the ledger
never restates by hand what the capture already knows. The row's `id` is the
posting's own vacancy id (`jobId`), the one thing that tells two live postings
of the same role apart and the thing a human already types when chasing; a
capture without one needs an explicit `--id`, never a guessed counter.
`--version vN` names a cut `career cv version` froze for this posting; one
that does not exist is refused. Snapshot, job.json and id rules live in
tools/career-application.

A referral (`refer`) is a request to a person to refer the client to an
employer, kept in the same file under `referrals:`. It is not a posting, so it
has no vacancy id of its own: its row id is a `ref-<n>` handle the tool mints,
and the posting it targets, when there is one, is carried as `vacancy`. The
person asked (`via`) is a name, which is why it lives only here, under
clients/.

`week` is the weekly number: for one ISO week, the applications sent (their
`applied` date, the date `add` or `set --status sent` stamps when a row goes
out) and the referrals asked (their `asked` date).

`review` turns tailoring from taste into evidence: every row at `sent` or later
is joined to the frozen cut it names (`--version`) and that cut's keyword
coverage of its own job snapshot, the requirement terms `cv prep` reads, and
the response rate (rows at `replied` or `interview` over rows sent) is
reported by variant and by coverage band. Below MIN_ROWS_FOR_RATES rows it
gives the counts only: a rate over a handful of rows is noise that reads like a
finding. It only reads; nothing it computes is written back.

Exit codes: 0 = ok, 1 = operational failure, 2 = usage error.
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parents[1]
for _sub in ("career-application", "jd-intel"):
    sys.path.insert(0, str(TOOLS / _sub))

import career_application as ca                  # noqa: E402
import jd_intel                                    # noqa: E402

SCHEMA = "career-apply/1"
LEDGER = "applications.yml"

# The lifecycle of an application. `drafted` is prepared-not-sent: the row
# exists so the hunt has one place to look, but nothing has gone out, so there
# is no applied date and nothing to chase. `ghosted` and `withdrawn` are real
# terminal states, not missing values - naming them keeps them out of the
# follow-up queue and says why the thread ended (they dropped us / we left).
STATUSES = ("drafted", "sent", "replied", "interview", "rejected", "ghosted",
            "withdrawn")
OPEN_STATUSES = ("sent", "replied", "interview")
# What `add` can start a row as: prepared, or actually submitted.
ADD_STATUSES = ("drafted", "sent")
# No follow-up date is carried by these: drafted has not been sent, the rest
# are over.
NO_FOLLOWUP_STATUSES = ("drafted", "rejected", "ghosted", "withdrawn")

FOLLOWUP_DAYS = 7

# What came of a referral request. `asked` is where every one starts; the rest
# are what the person did: referred us, said no, or never answered.
OUTCOMES = ("asked", "referred", "declined", "no-reply")

# `review`: a row counts as sent once it is past `drafted`, and as answered at
# `replied` or `interview`. A rejection is not counted as a response: the rate
# is meant to say which cuts open doors, and a rejection closes one.
SENT_STATUSES = tuple(s for s in STATUSES if s != "drafted")
RESPONDED_STATUSES = ("replied", "interview")
# Below this many sent rows a rate is noise; `review` reports counts only.
MIN_ROWS_FOR_RATES = 15
# Lower bound of each coverage band, highest first; a cut falls in the first
# band whose bound it reaches. Rows whose coverage cannot be read go to NO_CUT.
COVERAGE_BANDS = ((0.75, "75-100%"), (0.50, "50-74%"), (0.25, "25-49%"),
                  (0.0, "0-24%"))
NO_CUT = "no cut"


# Bad arguments - exit 2, per docs/CONTRACT.md. One class for every verb on the
# application path, so `cv version` reading this ledger fails the same way.
Usage = ca.Usage


def load(client_dir: Path) -> dict:
    """The file is advertised as hand-editable, so it has to tolerate what a
    hand writes: an `applications:` key with nothing under it parses as None,
    not as an empty list."""
    p = client_dir / LEDGER
    if not p.exists():
        return {"schema": SCHEMA, "applications": [], "referrals": []}
    try:
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise Usage(f"{p} is not valid YAML - fix the hand edit ({e})") from None
    if not isinstance(doc, dict):
        raise Usage(f"{p} is not a mapping - expected `applications:` at the top level")
    doc["schema"] = doc.get("schema") or SCHEMA
    for key, what, fields in (("applications", "application", ("applied", "followup")),
                              ("referrals", "referral", ("asked", "answered"))):
        rows = doc.get(key) or []
        if not isinstance(rows, list):
            raise Usage(f"{p}: `{key}` must be a list, got {type(rows).__name__}")
        doc[key] = [_normalize(r, p, what, fields) for r in rows]
    return doc


def _normalize(entry, path, what="application", fields=("applied", "followup")):
    """YAML parses an unquoted 2026-08-01 as a date object, and we compare and
    store these as ISO strings. Our own writer quotes them, so this only bites
    a hand-edited file - which is exactly the file we tell people to edit."""
    if not isinstance(entry, dict):
        raise Usage(f"{path}: every {what} must be a mapping, got "
                    f"{type(entry).__name__}")
    for k in fields:
        v = entry.get(k)
        if isinstance(v, datetime):
            entry[k] = v.date().isoformat()
        elif isinstance(v, date):
            entry[k] = v.isoformat()
    return entry


def save(client_dir: Path, doc: dict) -> None:
    # A ledger that never recorded a referral keeps the shape it always had.
    if not doc.get("referrals"):
        doc = {k: v for k, v in doc.items() if k != "referrals"}
    (client_dir / LEDGER).write_text(
        "# career-kit application ledger - `career apply`. Hand-editable.\n"
        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000),
        encoding="utf-8")


_COMPANY_SUFFIX = {"inc", "ltd", "llc", "gmbh", "plc", "corp", "corporation",
                   "limited", "co", "company", "sa", "bv", "ag"}
_TITLE_ALIASES = {"sr": "senior", "jr": "junior", "eng": "engineer",
                  "engineering": "engineer", "dev": "developer"}


def _words(s) -> list:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower().replace("&", " and ")
                  ).split()


def norm_company(s) -> str:
    """Case, punctuation and legal-form suffixes ("Inc.", "Ltd") are not what
    tells two employers apart."""
    return " ".join(w for w in _words(s) if w not in _COMPANY_SUFFIX)


def norm_title(s) -> str:
    """A parenthetical is a team or a location, not the role; "Sr." is
    "Senior". Anything subtler is a human judgement, so it stays a warning."""
    return " ".join(_TITLE_ALIASES.get(w, w)
                    for w in _words(re.sub(r"\([^)]*\)", " ", str(s or ""))))


def duplicates_of(apps: list, job: dict, new_id: str) -> list:
    """Rows for the same company and role under a different id - the same job
    posted on LinkedIn and on the company's own board has two vacancy ids, and
    the id check alone cannot see that. A re-application's suffixed id is the
    same posting, which `--reapply` already declared on purpose."""
    company, title = norm_company(job.get("company")), norm_title(job.get("title"))
    if not (company and title):
        return []
    base = re.sub(r"-\d+$", "", new_id)
    return [a for a in apps
            if re.sub(r"-\d+$", "", str(a.get("id"))) != base
            and norm_company(a.get("company")) == company
            and norm_title(a.get("role")) == title]


def parse_date(s: str, field: str) -> str:
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        raise Usage(f"--{field} must be an ISO date (YYYY-MM-DD), got {s!r}") from None


# A chase lives in `notes` as a dated marker rather than a separate field, so a
# hand-written "chased 2026-09-01" counts exactly like one `--chased` recorded.
CHASE_RE = re.compile(r"chased (\d{4}-\d{2}-\d{2})")


def chase_dates(entry: dict) -> list:
    return CHASE_RE.findall(str(entry.get("notes") or ""))


def days_quiet(entry: dict, today: str):
    """Days since the last thing WE did - applying, or the latest chase. Derived
    at read time, never stored; a terminal application has no quiet to measure.
    A hand-typed garbage date degrades to no value, not a crash."""
    if entry.get("status") not in OPEN_STATUSES:
        return None
    try:
        last = max(d for d in [entry.get("applied"), *chase_dates(entry)] if d)
        return (date.fromisoformat(today) - date.fromisoformat(last)).days
    except (ValueError, TypeError):
        return None


def cmd_add(args) -> dict:
    client_dir = Path(args.client_dir)
    snap = ca.resolve_snapshot(client_dir, args.jd)
    job = ca.load_job(snap)
    if not any(job.get(k) for k in ("title", "company", "location", "jobId", "source")):
        raise Usage(f"{snap} has no readable job.json - is it a job capture? "
                    "(career linkedin jd <url>)")

    if args.status not in ADD_STATUSES:
        raise Usage(f"--status for add is one of {', '.join(ADD_STATUSES)}; "
                    "record later states with: career apply set")
    drafted = args.status == "drafted"
    if drafted and (args.applied or args.followup):
        raise Usage("a drafted application has not been sent: it has no applied "
                    "or follow-up date (set --status sent when it goes out)")
    # A draft is not an application date: leave it empty rather than write a
    # date for something that has not happened.
    applied = (None if drafted else
               parse_date(args.applied, "applied") if args.applied else args.today)
    followup = (None if drafted else
                parse_date(args.followup, "followup") if args.followup else
                (date.fromisoformat(applied) + timedelta(days=FOLLOWUP_DAYS)).isoformat())

    doc = load(client_dir)
    # The row id and the cut folder are the same application id, so the cut
    # named by --version is looked up where `cv version` froze it.
    row = ca.ledger_id(doc["applications"], ca.vacancy_id(job, args.id), args.reapply)
    if args.version:
        ca.Application.of(client_dir, job, row).cut(args.version)

    entry = {
        "id": row,
        "jd": ca.client_relative(client_dir, snap),
        "company": job.get("company"),
        "role": job.get("title"),
        "source": job.get("source"),
        "variant": args.variant,
        "version": args.version,
        "applied": applied,
        "channel": args.channel,
        "status": args.status,
        "followup": followup,
        "notes": args.notes or "",
    }
    warnings = [f"{a['id']} already records {a.get('company')} - {a.get('role')} "
                f"(status {a.get('status')}); is {entry['id']} the same role under "
                "another id? see: career apply list"
                for a in duplicates_of(doc["applications"], job, entry["id"])]
    doc["applications"].append(entry)
    save(client_dir, doc)
    return {"added": entry, "count": len(doc["applications"]), "warnings": warnings}


def cmd_list(args) -> dict:
    apps = load(Path(args.client_dir))["applications"]
    if args.status:
        if args.status not in STATUSES:
            raise Usage(f"unknown status {args.status!r}; one of {', '.join(STATUSES)}")
        apps = [a for a in apps if a.get("status") == args.status]
    # Derived fields only - cmd_list never save()s, so these cannot leak into
    # the ledger file.
    for a in apps:
        a["days_quiet"] = days_quiet(a, args.today)
        a["chases"] = len(chase_dates(a))
    return {"applications": apps, "count": len(apps)}


def cmd_set(args) -> dict:
    client_dir = Path(args.client_dir)
    doc = load(client_dir)
    match = [a for a in doc["applications"] if a.get("id") == args.id]
    if not match:
        raise Usage(f"no application with id {args.id!r} - see: career apply list")
    entry = match[0]
    if args.status:
        if args.status not in STATUSES:
            raise Usage(f"unknown status {args.status!r}; one of {', '.join(STATUSES)}")
        entry["status"] = args.status
        # A terminal state has nothing left to chase (and a draft has nothing
        # sent to chase yet); leaving a date behind would keep it surfacing in
        # the follow-up queue forever.
        if args.status in NO_FOLLOWUP_STATUSES:
            entry["followup"] = None
        elif not entry.get("followup"):
            # ...and reopening one has to give the date back, or the
            # application reads as live while being invisible to `followup`
            # forever - the exact lost thread this ledger exists to prevent.
            entry["followup"] = (date.fromisoformat(args.today)
                                 + timedelta(days=FOLLOWUP_DAYS)).isoformat()
        # Going out is what dates an application: a draft that is now sent was
        # applied today, not on the day it was prepared.
        if args.status in OPEN_STATUSES and not entry.get("applied"):
            entry["applied"] = args.today
    if args.notes is not None:
        entry["notes"] = args.notes
    if args.chased is not None:
        # Recording a chase against a closed application would fake activity
        # on something that has nothing left to chase.
        if entry.get("status") not in OPEN_STATUSES:
            raise Usage(f"{args.id} is {entry.get('status')} - nothing to chase")
        chased = parse_date(args.chased, "chased") if args.chased else args.today
        notes = str(entry.get("notes") or "")
        entry["notes"] = (f"{notes}; " if notes else "") + f"chased {chased}"
        # A chase restarts the clock; an explicit --followup below still wins.
        entry["followup"] = (date.fromisoformat(chased)
                             + timedelta(days=FOLLOWUP_DAYS)).isoformat()
    if args.followup:
        entry["followup"] = parse_date(args.followup, "followup")
    save(client_dir, doc)
    return {"updated": entry}


def cmd_followup(args) -> dict:
    """What is due. Open statuses only - a rejected or ghosted application has
    nothing left to chase, and its followup date was cleared when it got there."""
    on = parse_date(args.on, "on") if args.on else args.today
    due = [a for a in load(Path(args.client_dir))["applications"]
           if a.get("status") in OPEN_STATUSES and a.get("followup")
           and a["followup"] <= on]
    due.sort(key=lambda a: a["followup"])          # most overdue first
    for a in due:
        a["days_overdue"] = (date.fromisoformat(on)
                             - date.fromisoformat(a["followup"])).days
        a["chases"] = len(chase_dates(a))     # how many times already chased
    return {"due": due, "count": len(due), "on": on}


def ref_id(refs: list) -> str:
    """A referral is not a posting, so there is no vacancy id to key it by;
    `ref-<n>`, one past the highest in the file, is a handle to update it by."""
    nums = [int(m.group(1)) for r in refs
            if (m := re.fullmatch(r"ref-(\d+)", str(r.get("id"))))]
    return f"ref-{max(nums, default=0) + 1}"


def cmd_refer(args) -> dict:
    client_dir = Path(args.client_dir)
    company = (args.company or "").strip()
    if not company:
        raise Usage("refer needs the employer: career apply refer <company>")
    asked = parse_date(args.on, "on") if args.on else args.today
    doc = load(client_dir)
    entry = {
        "id": ref_id(doc["referrals"]),
        "company": company,
        "vacancy": args.id,
        "via": args.via,
        "asked": asked,
        "outcome": "asked",
        "answered": None,
    }
    doc["referrals"].append(entry)
    save(client_dir, doc)
    return {"added": entry, "count": len(doc["referrals"])}


def cmd_outcome(args) -> dict:
    client_dir = Path(args.client_dir)
    if args.outcome not in OUTCOMES:
        raise Usage(f"unknown outcome {args.outcome!r}; one of {', '.join(OUTCOMES)}")
    doc = load(client_dir)
    match = [r for r in doc["referrals"] if str(r.get("id")) == args.ref_id]
    if not match:
        raise Usage(f"no referral with id {args.ref_id!r} - see: career apply referrals")
    entry = match[0]
    entry["outcome"] = args.outcome
    # Back to `asked` means nothing has come back yet, so there is no answer
    # date to keep.
    entry["answered"] = (None if args.outcome == "asked" else
                         parse_date(args.on, "on") if args.on else args.today)
    save(client_dir, doc)
    return {"updated": entry}


def cmd_referrals(args) -> dict:
    refs = load(Path(args.client_dir))["referrals"]
    return {"referrals": refs, "count": len(refs)}


def cmd_week(args) -> dict:
    """The weekly number: applications sent and referrals asked in the ISO week
    (Monday to Sunday) holding --on. Read from the dates the ledger already
    stamps, so the count is never rebuilt from memory."""
    on = date.fromisoformat(parse_date(args.on, "on") if args.on else args.today)
    monday = on - timedelta(days=on.weekday())
    start, end = monday.isoformat(), (monday + timedelta(days=6)).isoformat()
    year, week, _ = on.isocalendar()
    doc = load(Path(args.client_dir))

    def within(v) -> bool:
        return isinstance(v, str) and start <= v <= end

    # `applied` is stamped only when a row goes out, so a draft never counts.
    sent = sorted((a for a in doc["applications"]
                   if a.get("status") != "drafted" and within(a.get("applied"))),
                  key=lambda a: a["applied"])
    asked = sorted((r for r in doc["referrals"] if within(r.get("asked"))),
                   key=lambda r: r["asked"])
    return {"week": f"{year}-W{week:02d}", "from": start, "to": end,
            "sent": sent, "referrals": asked,
            "count": {"sent": len(sent), "referrals": len(asked),
                      "total": len(sent) + len(asked)}}


def cut_coverage(client_dir: Path, entry: dict) -> dict:
    """The cut a row names and how much of its posting's requirement terms
    (jd_intel.requirement_tokens, the terms `cv prep` reads) its ATS text
    carries. Whatever is missing is said in `reason` instead of guessed: a row
    with no --version, a snapshot that is gone, a cut never frozen."""
    out = {"cut": None, "terms": None, "covered": None, "coverage": None,
           "reason": None}
    version = entry.get("version")
    if not version:
        out["reason"] = "no cut recorded (apply add --version)"
        return out
    jd = entry.get("jd")
    snap = Path(str(jd)) if jd else None
    if snap is not None and not snap.is_absolute():
        snap = client_dir / snap
    job = jd_intel.load_job(snap) if snap is not None and snap.is_dir() else None
    if not job:
        out["reason"] = f"job snapshot unreadable: {jd or '(none)'}"
        return out
    # The row's id is its application id, so its cut sits in that folder (the
    # one `apply add --version` checked).
    try:
        md = (ca.Application.of(client_dir, job, str(entry.get("id") or ""))
              .cut(str(version)) / "CV.md")
    except Usage:
        md = None
    if md is None or not md.is_file():
        out["reason"] = f"cut {version} not found (career cv version)"
        return out
    out["cut"] = ca.client_relative(client_dir, md.parent)
    terms = set(jd_intel.requirement_tokens(job))
    if not terms:
        out["reason"] = "the posting has no requirement terms"
        return out
    missing = set(jd_intel.missing_from_cv(job, md.read_text(encoding="utf-8")))
    out["terms"], out["covered"] = len(terms), len(terms - missing)
    out["coverage"] = round(out["covered"] / out["terms"], 3)
    return out


def band(coverage) -> str:
    if coverage is None:
        return NO_CUT
    return next(label for floor, label in COVERAGE_BANDS if coverage >= floor)


def cmd_review(args) -> dict:
    """Response rate by variant and by coverage band, over every row that went
    out. Reads the ledger, the cuts and the snapshots; writes nothing."""
    client_dir = Path(args.client_dir)
    rows = []
    for a in load(client_dir)["applications"]:
        if a.get("status") not in SENT_STATUSES:
            continue
        rows.append({"id": a.get("id"), "company": a.get("company"),
                     "role": a.get("role"), "variant": a.get("variant"),
                     "version": a.get("version"), "status": a.get("status"),
                     "responded": a.get("status") in RESPONDED_STATUSES,
                     **cut_coverage(client_dir, a)})
    for r in rows:
        r["band"] = band(r["coverage"])
    rates = len(rows) >= MIN_ROWS_FOR_RATES

    def group(key, order) -> list:
        out = []
        for name in order:
            members = [r for r in rows if key(r) == name]
            if not members:
                continue
            n, hit = len(members), sum(r["responded"] for r in members)
            out.append({"name": name, "sent": n, "responded": hit,
                        "response_rate": round(hit / n, 3) if rates else None})
        return out

    variants = sorted({r["variant"] or "(none)" for r in rows})
    bands = [label for _, label in COVERAGE_BANDS] + [NO_CUT]
    responded = sum(r["responded"] for r in rows)
    return {
        "sent": len(rows), "responded": responded,
        "response_rate": (round(responded / len(rows), 3) if rates else None),
        "threshold": MIN_ROWS_FOR_RATES, "rates": rates,
        "note": (None if rates else
                 f"{len(rows)} row(s) sent, fewer than {MIN_ROWS_FOR_RATES}: "
                 "the sample is too small for rates, so only counts are given"),
        "by_variant": group(lambda r: r["variant"] or "(none)", variants),
        "by_coverage": group(lambda r: r["band"], bands),
        "rows": rows,
    }


def _ref_line(r: dict) -> str:
    return (f"  {r['id']}  {r.get('outcome') or '':<8} {r.get('asked') or '-':<11} "
            f"{r.get('company') or '?'}"
            + (f" [{r['vacancy']}]" if r.get("vacancy") else "")
            + (f" via {r['via']}" if r.get("via") else ""))


def render(verb: str, data: dict) -> str:
    if verb == "refer":
        r = data["added"]
        return (f"→ {r['id']}  asked {r.get('via') or '(someone)'} about "
                f"{r['company']}" + (f" [{r['vacancy']}]" if r.get("vacancy") else "")
                + f" on {r['asked']}")
    if verb == "outcome":
        r = data["updated"]
        return (f"→ {r['id']}  {r['company']} · {r['outcome']}"
                + (f" on {r['answered']}" if r.get("answered") else ""))
    if verb == "referrals":
        refs = data["referrals"]
        if not refs:
            return "no referrals recorded"
        return f"{len(refs)} referral(s):\n" + "\n".join(_ref_line(r) for r in refs)
    if verb == "week":
        c = data["count"]
        out = [f"{data['week']} ({data['from']} - {data['to']}): weekly number "
               f"{c['total']} - {c['sent']} application(s) sent, "
               f"{c['referrals']} referral(s) asked"]
        out += [f"  {a['id']}  {a['applied']}  {(a.get('company') or '?')} - "
                f"{(a.get('role') or '?')}" for a in data["sent"]]
        out += [_ref_line(r) for r in data["referrals"]]
        return "\n".join(out)
    if verb == "review":
        return render_review(data)
    if verb == "add":
        e = data["added"]
        when = (f"applied {e['applied']} · follow up {e['followup']}"
                if e.get("applied") else "drafted, not sent")
        return (f"→ {e['id']}  {e['company']} - {e['role']}\n"
                f"  variant {e['variant'] or '(none)'}"
                + (f" {e['version']}" if e.get('version') else "")
                + f" · {when}"
                + "".join(f"\n  warning: {w}" for w in data.get("warnings", [])))
    if verb == "set":
        e = data["updated"]
        return f"→ {e['id']}  status {e['status']} · follow up {e['followup'] or '-'}"
    if verb == "followup":
        due = data["due"]
        if not due:
            return f"nothing due as of {data['on']}"
        rows = [f"  {a['id']}  {a['days_overdue']:>3}d  "
                f"{(a.get('company') or '?')} - {(a.get('role') or '?')}"
                f"  (due {a['followup']}"
                + (f", chased x{a['chases']}" if a.get("chases") else "") + ")"
                for a in due]
        return f"{len(due)} follow-up(s) due as of {data['on']}:\n" + "\n".join(rows)
    apps = data["applications"]
    if not apps:
        return "no applications recorded"
    rows = [f"  {a['id']}  {a.get('status') or '':<9} {a.get('applied') or '-':<11} "
            f"{(a.get('company') or '?')} - {(a.get('role') or '?')}"
            + (f"  [{a['version']}]" if a.get("version") else "")
            + (f"  · quiet {a['days_quiet']}d" if a.get("days_quiet") is not None
               else "")
            + (f" · chased x{a['chases']}" if a.get("chases") else "")
            for a in apps]
    return f"{len(apps)} application(s):\n" + "\n".join(rows)


def render_review(data: dict) -> str:
    def line(g: dict) -> str:
        rate = (f"  {g['response_rate'] * 100:.0f}%"
                if g["response_rate"] is not None else "")
        return f"  {g['name']:<20} {g['responded']:>3} of {g['sent']:<3} answered{rate}"

    head = (f"{data['sent']} application(s) sent, {data['responded']} answered "
            "(replied or interview)")
    if data["rates"]:
        head += f": response rate {data['response_rate'] * 100:.0f}%"
    out = [head]
    if data["note"]:
        out.append(f"  {data['note']}")
    out += ["", "by variant:"] + [line(g) for g in data["by_variant"]]
    out += ["", "by coverage of the posting's requirement terms:"]
    out += [line(g) for g in data["by_coverage"]]
    if data["rows"]:
        out += ["", "rows:"]
        for r in data["rows"]:
            cov = (f"{r['covered']}/{r['terms']} terms ({r['coverage'] * 100:.0f}%)"
                   if r["coverage"] is not None else r["reason"])
            out.append(f"  {r['id']}  {r['status']:<9} {r['variant'] or '(none)'}"
                       f" {r['version'] or ''}  {cov}")
    return "\n".join(out)


def main(argv=None, today=None):
    # --json has to work on both sides of the subcommand: bin/career appends
    # global flags at the end of the line, argparse wants them before the verb.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true")

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 parents=[common])
    sub = ap.add_subparsers(dest="verb", required=True)

    a = sub.add_parser("add", parents=[common]); a.set_defaults(fn=cmd_add)
    a.add_argument("client_dir"); a.add_argument("jd")
    a.add_argument("--variant"); a.add_argument("--channel", default="linkedin")
    a.add_argument("--id", help="vacancy id, when the capture carries none")
    a.add_argument("--version", help="the frozen cut that was sent (career cv version), e.g. v2")
    a.add_argument("--reapply", action="store_true",
                   help="record a genuine second application to the same posting")
    a.add_argument("--status", default="sent",
                   help="drafted (prepared, not sent) or sent (default)")
    a.add_argument("--applied"); a.add_argument("--followup"); a.add_argument("--notes")

    l = sub.add_parser("list", parents=[common]); l.set_defaults(fn=cmd_list)
    l.add_argument("client_dir"); l.add_argument("--status")

    f = sub.add_parser("followup", parents=[common]); f.set_defaults(fn=cmd_followup)
    f.add_argument("client_dir")
    f.add_argument("--on", help="evaluate as of this ISO date (default: today)")

    s = sub.add_parser("set", parents=[common]); s.set_defaults(fn=cmd_set)
    s.add_argument("client_dir"); s.add_argument("id")
    s.add_argument("--status"); s.add_argument("--followup"); s.add_argument("--notes")
    s.add_argument("--chased", nargs="?", const="", metavar="DATE",
                   help="record a chase sent on DATE (default: today); "
                        "restarts the follow-up clock")

    r = sub.add_parser("refer", parents=[common]); r.set_defaults(fn=cmd_refer)
    r.add_argument("client_dir"); r.add_argument("company")
    r.add_argument("--id", help="vacancy id of the posting the referral is for")
    r.add_argument("--via", help="who was asked")
    r.add_argument("--on", help="the date they were asked (default: today)")

    o = sub.add_parser("outcome", parents=[common]); o.set_defaults(fn=cmd_outcome)
    o.add_argument("client_dir"); o.add_argument("ref_id")
    o.add_argument("outcome", help=" | ".join(OUTCOMES))
    o.add_argument("--on", help="the date it came back (default: today)")

    rl = sub.add_parser("referrals", parents=[common]); rl.set_defaults(fn=cmd_referrals)
    rl.add_argument("client_dir")

    w = sub.add_parser("week", parents=[common]); w.set_defaults(fn=cmd_week)
    w.add_argument("client_dir")
    w.add_argument("--on", help="any date in the ISO week to count (default: today)")

    rv = sub.add_parser("review", parents=[common]); rv.set_defaults(fn=cmd_review)
    rv.add_argument("client_dir")

    args = ap.parse_args(argv)
    args.today = today or date.today().isoformat()
    try:
        data = args.fn(args)
    except Usage as e:
        print(f"{e}", file=sys.stderr)
        return 2
    print(json.dumps(data) if args.json else render(args.verb, data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
