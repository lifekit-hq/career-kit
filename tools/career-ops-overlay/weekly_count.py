"""Weekly count: applications marked Applied and internal-referral contacts asked.
    python3 weekly_count.py <career-ops data dir> [YYYY-MM-DD]
Reads status-log.tsv ({tracker#} {date} {from} {to} {source}) and contacts.tsv. The date
picks its Monday-Sunday week. A `-` target retracts the row's latest entry; a `correction`
line replaces the entry with its target. contacts.tsv has no date column, so an
internal-referral contact counts in the week named by `referral asked YYYY-MM-DD` in its notes.
"""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

def rows(path: Path):
    if path.is_file():
        for line in path.read_text(encoding="utf-8").replace("\r", "").split("\n"):
            if line.strip() and not line.startswith("#"):
                yield [c.strip() for c in line.split("\t")]

def applied_in_week(log: Path, first: str, last: str) -> set[str]:
    seen: dict[str, list[tuple[str, str]]] = {}
    for num, day, _from, to, source, *_ in (r + [""] * 5 for r in rows(log)):
        if not (num.isdigit() and day and to):
            continue
        obs, to = seen.setdefault(num, []), to.lower()
        i = max([k for k, (_, t) in enumerate(obs) if t == to and source == "correction"], default=-1)
        if to == "-":
            obs[-1:] = []
        elif i >= 0:
            obs[i] = (day, to)
        else:
            obs.append((day, to))
    return {n for n, obs in seen.items() if any(t == "applied" and first <= d <= last for d, t in obs)}

def main(argv: list[str]) -> int:
    if not argv:
        return print(__doc__, file=sys.stderr) or 2
    day = date.fromisoformat(argv[1]) if len(argv) > 1 else date.today()
    monday = day - timedelta(days=day.weekday())
    first, last = monday.isoformat(), (monday + timedelta(days=6)).isoformat()
    applied = applied_in_week(Path(argv[0]) / "status-log.tsv", first, last)
    asked = (re.search(r"referral asked (\d{4}-\d{2}-\d{2})", r[8]) for r in rows(Path(argv[0]) / "contacts.tsv")
             if len(r) > 8 and r[2] == "internal-referral")
    referrals = [m for m in asked if m and first <= m[1] <= last]
    print(f"Week {first} to {last}\nApplications marked Applied: {len(applied)}")
    print(f"Internal-referral contacts asked: {len(referrals)}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
