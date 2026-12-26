# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.40"]
# ///
"""li_scrape.py - free LinkedIn profile/job-post -> analyzable data. No paid API, no OCR.

Drives an already-authenticated Chrome over CDP, visits each profile section
(or a job post), and extracts the RENDERED TEXT from the DOM (exact - not
screenshots, not OCR). Screenshots are saved alongside only as a human-viewable
artifact / vision fallback. A best-effort structured parse is written too; for
a rich parse, hand `profile.raw.txt` to an LLM.

The pure text/URL helpers are plain functions covered by test_li_scrape.py;
the browser runner only executes under __main__.

One-time setup (headed Chrome you log into once):
    "$CHROME_BIN" --user-data-dir="$HOME/.cache/pw-li-profile" \
        --remote-debugging-port=9777 --no-first-run about:blank &
    # ...log into LinkedIn once; the session persists in the profile dir.

Usage:
    uv run li_scrape.py <profile-url-or-public-id> [outDir]
    uv run li_scrape.py <jobs-view-url-or-job-id>  [outDir]
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

CDP_ENDPOINT = "http://127.0.0.1:9777"
SCHEMA_PROFILE = "li-scrape/1"
SCHEMA_JOB = "li-scrape-job/1"

# Profile sections to visit. '' is the top card + activity.
SECTIONS = ["", "details/experience", "details/education", "details/skills", "details/interests"]

# Lines that mark the end of a profile's own content on a details page: the
# heading of the first aside after it. Someone else's profile shows the first
# four; the owner's own profile shows the last two.
SECTION_END_MARKERS = [
    "More profiles for you",
    "People you may know",
    "You might like",
    "Explore Premium profiles",
    "Profile language",
    "Who your viewers also viewed",
]

# The site footer's first two lines. They end every page, so a section stops
# here even when its aside is one the markers above do not name. 'About' alone
# is not enough: it is also the About heading on the top card, and markers
# match by prefix, which would cut a description line opening with 'About'.
FOOTER_START = ["About", "Accessibility"]

# The skills page's filter tabs, read as a row of lines under its heading.
SKILL_TABS = {"All", "Industry Knowledge", "Tools & Technologies",
              "Interpersonal Skills", "Languages", "Other Skills"}

# Lines that mark the end of the job description block.
JOB_END_MARKERS = [
    "About the company",
    "Set alert for similar jobs",
    "How you match",
    "Benefits found from the job description",
]

# ---------------------------------------------------------------------------
# Pure helpers (unit-tested)
# ---------------------------------------------------------------------------

def parse_public_id(value):
    """Public id from a profile URL, an `/in/<id>` fragment, or the bare id."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    s = re.split(r"[?#]", s)[0]
    s = s.rstrip("/")
    if "/in/" in s:
        s = s.split("/in/")[1]
    elif "linkedin.com" in s:
        return None  # a LinkedIn URL but not a profile
    return s.split("/")[0].strip() or None


def profile_base(public_id):
    return f"https://www.linkedin.com/in/{public_id}"


def section_url(public_id, section):
    base = profile_base(public_id)
    return f"{base}/{section}/" if section else f"{base}/"


def section_name(section):
    return section.split("/")[-1] if section else "profile"


def is_blocked_url(url):
    return isinstance(url, str) and bool(
        re.search(r"(authwall|/login|/checkpoint/|/uas/login)", url))


def out_dir_for(cwd, name, override=None):
    return str((Path(cwd) / override).resolve()) if override else str(Path(cwd) / f"out-{name}")


def normalize_lines(raw):
    """Trimmed non-empty lines, collapsing runs of the same line."""
    out = []
    for line in str(raw or "").split("\n"):
        t = line.strip()
        if t and (not out or out[-1] != t):
            out.append(t)
    return out


def slice_section(raw, heading, end_markers=SECTION_END_MARKERS):
    """Lines from `heading` (exclusive) to the first end marker or the site
    footer (exclusive)."""
    lines = normalize_lines(raw)
    try:
        start = lines.index(heading) + 1
    except ValueError:
        start = 0
    end = len(lines)
    for i in range(start, len(lines)):
        if (any(lines[i] == m or lines[i].startswith(m) for m in end_markers)
                or lines[i:i + len(FOOTER_START)] == FOOTER_START):
            end = i
            break
    return lines[start:end]


def split_company_type(line):
    parts = [p.strip() for p in str(line).split("·")]
    return {"company": parts[0] or None,
            "employmentType": parts[1] if len(parts) > 1 else None}


ARRANGEMENT = re.compile(r"(Remote|Hybrid|On-site|Onsite)", re.I)


def split_location_arrangement(line):
    parts = [p.strip() for p in str(line).split("·")]
    arr = parts[-1] if len(parts) > 1 else None
    if arr and ARRANGEMENT.fullmatch(arr):
        return {"location": " · ".join(parts[:-1]) or None, "arrangement": arr}
    return {"location": line.strip() or None, "arrangement": None}


_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
_DATE_POINT = rf"(?:{_MONTH}\s+)?(?:19|20)\d{{2}}"
# Anchored on the whole range: a month or year token anywhere plus any hyphen
# would also match 'NOVA INNOVATIONS · Full-time', whose hyphen is 'Full-time'.
DATE_RANGE = re.compile(rf"{_DATE_POINT}\s*[-–—]\s*(?:{_DATE_POINT}|present)", re.I)
DURATION_TAIL = re.compile(r"·\s*[^·]*\b(yr|yrs|mo|mos)\b[^·]*$", re.I)
# The line under a company that lists several roles: 'Full-time · 1 yr 7 mos'.
GROUP_HEADER = re.compile(
    r"(?:(?P<type>[^·]+?)\s*·\s*)?\d+\s+(?:yrs?|mos?)(?:\s+\d+\s+mos?)?", re.I)


def looks_like_date_line(line):
    """'Jan 2020 - Present · 4 yrs 6 mos', 'Sep 2016 - Jun 2018', '2016 - 2020'.
    Only the part before the first '·' is the range; the rest is a duration."""
    return bool(DATE_RANGE.fullmatch(str(line).split("·")[0].strip()))


def strip_duration(line):
    return DURATION_TAIL.sub("", str(line)).strip()


def is_group_header(line):
    # A date line with a duration tail also fits GROUP_HEADER's pattern.
    return bool(line) and not looks_like_date_line(line) and bool(GROUP_HEADER.fullmatch(line))


def _starts_entry(line):
    """`line` is an entry's second line - a single role's 'Company · Type' or a
    company's group header - so the line before it starts that entry."""
    return bool(line) and (("·" in line and not looks_like_date_line(line))
                           or is_group_header(line))


def _description(lines, j, stop):
    """Description lines from `j` until `stop(next line)`; returns (lines, next j)."""
    out = []
    while j < len(lines):
        l = lines[j]
        if stop(lines[j + 1] if j + 1 < len(lines) else None):
            break
        # The skills summary: 'X, Y and +20 skills' under a role, 'Skills: X, Y,
        # +17 skills' under each role of a company with several roles.
        if not (re.search(r"\band \+\d+ skills?$", l) or l.startswith("Skills: ")
                or re.fullmatch(r"…?\s*more", l, re.I) or l == "Show translation"):
            out.append(l)
        j += 1
    return out, j


def _parse_group(lines, i, positions):
    """One company with several roles: company, 'Type · total duration', an
    optional location, then per role a title, its date line, an optional
    arrangement line and a description. Returns the index after the group."""
    company = lines[i]
    etype = GROUP_HEADER.fullmatch(lines[i + 1]).group("type")
    location, arrangement = None, None
    j = i + 2
    if (j + 1 < len(lines) and not looks_like_date_line(lines[j])
            and not looks_like_date_line(lines[j + 1])):
        la = split_location_arrangement(lines[j])
        location, arrangement = la["location"], la["arrangement"]
        j += 1
    while (j + 1 < len(lines) and looks_like_date_line(lines[j + 1])
           and not looks_like_date_line(lines[j])):
        pos = {"title": lines[j], "company": company, "employmentType": etype,
               "dateRange": strip_duration(lines[j + 1]), "location": location,
               "arrangement": arrangement, "description": []}
        j += 2
        if j < len(lines):
            la = split_location_arrangement(lines[j])
            if ARRANGEMENT.fullmatch(lines[j]):
                pos["arrangement"] = lines[j]
                j += 1
            elif la["arrangement"]:
                pos["location"], pos["arrangement"] = la["location"], la["arrangement"]
                j += 1
        pos["description"], j = _description(
            lines, j, lambda peek: _starts_entry(peek) or bool(peek and looks_like_date_line(peek)))
        positions.append(pos)
    return j


def parse_experience(raw):
    """Best-effort Experience parse; see test fixtures for the shape."""
    lines = slice_section(raw, "Experience")
    positions = []
    i = 0
    while i < len(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if is_group_header(nxt) and not looks_like_date_line(lines[i]):
            i = _parse_group(lines, i, positions)
        elif nxt and "·" in nxt and not looks_like_date_line(nxt) and not looks_like_date_line(lines[i]):
            ct = split_company_type(nxt)
            pos = {"title": lines[i], "company": ct["company"],
                   "employmentType": ct["employmentType"], "dateRange": None,
                   "location": None, "arrangement": None, "description": []}
            j = i + 2
            if j < len(lines) and looks_like_date_line(lines[j]):
                pos["dateRange"] = strip_duration(lines[j])
                j += 1
            if (j < len(lines) and not looks_like_date_line(lines[j])
                    and not (j + 1 < len(lines) and _starts_entry(lines[j + 1]))):
                la = split_location_arrangement(lines[j])
                pos["location"], pos["arrangement"] = la["location"], la["arrangement"]
                j += 1
            pos["description"], j = _description(lines, j, _starts_entry)
            positions.append(pos)
            i = j
        else:
            i += 1
    return positions


def parse_education(raw):
    """Best-effort Education parse: school / 'Degree, Field' / date range."""
    lines = slice_section(raw, "Education")
    edu = []
    i = 0
    while i < len(lines):
        detail = lines[i + 1] if i + 1 < len(lines) else None
        date = lines[i + 2] if i + 2 < len(lines) else None
        if (detail and date and looks_like_date_line(date)
                and not looks_like_date_line(lines[i]) and not looks_like_date_line(detail)):
            degree, _, rest = detail.partition(",")
            edu.append({
                "school": lines[i],
                "degree": degree.strip() if rest else None,
                "field": rest.strip() if rest else degree.strip(),
                "dateRange": strip_duration(date),
            })
            i += 3
        else:
            i += 1
    return edu


def parse_skills(raw):
    """Best-effort Skills parse -> [{name, endorsements}]."""
    lines = slice_section(raw, "Skills")
    # Only the leading row is tabs: 'Interpersonal Skills' and 'Languages' are
    # also skill names someone can list.
    while lines and lines[0] in SKILL_TABS:
        lines = lines[1:]
    skills = []
    # The page lists each skill once. A line printed under several skills is
    # one of their contexts, such as a course the skills were earned in, which
    # has no ' at ' to mark it the way a role does.
    printed = Counter(lines)

    def is_noise(l):
        return (re.search(r"\bendorsement", l, re.I) or l == "Endorsed"
                or " at " in l or l.startswith("Show") or printed[l] > 1)

    for i, l in enumerate(lines):
        if is_noise(l):
            continue
        endorsements = 0
        for k in range(1, 4):
            if i + k < len(lines):
                m = re.search(r"(\d+)\s+endorsement", lines[i + k], re.I)
                if m:
                    endorsements = int(m.group(1))
                    break
        skills.append({"name": l, "endorsements": endorsements})
    return skills


def extract_email(text):
    m = re.search(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", str(text or ""), re.I)
    return m.group(0) if m else None


def parse_job_id(value):
    """Numeric job id from a /jobs/view/ URL or a bare id."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    s = re.split(r"[?#]", s)[0]
    if re.fullmatch(r"\d{6,}", s):
        return s
    m = re.search(r"/jobs/view/(\d+)", s)
    return m.group(1) if m else None


def job_url(job_id):
    return f"https://www.linkedin.com/jobs/view/{job_id}/"


def parse_job_text(raw):
    """Best-effort job-page parse.

    Anchors on the meta line ('Location · N days ago · M applicants'): the line
    before it is the title, the one before that the company. Description =
    lines after 'About the job' up to the first end marker.
    """
    lines = normalize_lines(raw)
    meta_idx = next((i for i, l in enumerate(lines)
                     if "·" in l and re.search(r"\bapplicants?\b|\bago\b", l, re.I)), -1)
    title = lines[meta_idx - 1] if meta_idx > 0 else None
    company = lines[meta_idx - 2] if meta_idx > 1 else None
    location = (lines[meta_idx].split("·")[0].strip() or None) if meta_idx >= 0 else None
    description = []
    try:
        start = lines.index("About the job") + 1
        end = len(lines)
        for i in range(start, len(lines)):
            if any(lines[i] == m or lines[i].startswith(m) for m in JOB_END_MARKERS):
                end = i
                break
        description = lines[start:end]
    except ValueError:
        pass
    return {"title": title, "company": company, "location": location,
            "description": description}


# ---------------------------------------------------------------------------
# Browser runner (only under __main__)
# ---------------------------------------------------------------------------

def _connect():
    from playwright.sync_api import sync_playwright
    p = sync_playwright().start()
    try:
        browser = p.chromium.connect_over_cdp(CDP_ENDPOINT)
    except Exception:
        print(f"Cannot reach Chrome at {CDP_ENDPOINT}. Start it and log into "
              "LinkedIn once (see header).", file=sys.stderr)
        raise SystemExit(1) from None
    ctx = browser.contexts[0]
    page = next((pg for pg in ctx.pages if "linkedin.com" in pg.url), None) or ctx.new_page()
    page.set_viewport_size({"width": 1440, "height": 1000})
    return p, browser, page


EXPAND_JS = """async () => {
  const a = document.querySelector('aside.msg-overlay-list-bubble, aside#msg-overlay');
  if (a) a.style.display = 'none';
  document.querySelectorAll('main button').forEach((b) => {
    if ((b.innerText || '').trim().toLowerCase().includes('see more')) b.click();
  });
  const s = document.scrollingElement;
  for (let y = 0; y < s.scrollHeight; y += 700) {
    s.scrollTop = y; await new Promise((r) => setTimeout(r, 150));
  }
  s.scrollTop = 0;
}"""

MAIN_TEXT_JS = "() => (document.querySelector('main') || document.body).innerText"


def _grab(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    time.sleep(3.5)
    if is_blocked_url(page.url):
        print("\nNOT LOGGED IN - log into LinkedIn in the Chrome window first.",
              file=sys.stderr)
        raise SystemExit(2)
    page.evaluate(EXPAND_JS)
    time.sleep(0.8)
    return page.evaluate(MAIN_TEXT_JS)


def run_profile(public_id, out_dir):
    raw_dir = Path(out_dir) / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    p, browser, page = _connect()
    texts = {}
    for section in SECTIONS:
        name = section_name(section)
        print(f"  {name} … ", end="", file=sys.stderr, flush=True)
        txt = _grab(page, section_url(public_id, section))
        texts[name] = txt
        (raw_dir / f"{name}.txt").write_text(txt, encoding="utf-8")
        try:
            page.screenshot(path=str(raw_dir / f"{name}.png"), full_page=True)
        except Exception:
            pass
        print(f"{len(txt)} chars", file=sys.stderr)

    # Contact-info modal (email lives here, not on the section pages).
    contact_email = None
    try:
        print("  contact … ", end="", file=sys.stderr, flush=True)
        page.goto(profile_base(public_id) + "/", wait_until="domcontentloaded", timeout=60000)
        time.sleep(3)
        page.evaluate("""() => {
          for (const el of document.querySelectorAll('a,button,span')) {
            const own = [...el.childNodes].filter((n) => n.nodeType === 3)
              .map((n) => n.textContent.trim()).join('');
            if (own === 'Contact info') { el.click(); return; }
          }
        }""")
        time.sleep(2)
        modal = page.evaluate("""() => {
          const m = document.querySelector('[role="dialog"], .artdeco-modal');
          return m ? m.innerText : null;
        }""")
        contact_email = extract_email(modal)
        if modal:
            (raw_dir / "contact.txt").write_text(modal, encoding="utf-8")
        page.keyboard.press("Escape")
        print(contact_email or "(none)", file=sys.stderr)
    except Exception as e:
        print(f"(skipped: {e})", file=sys.stderr)

    (Path(out_dir) / "profile.raw.txt").write_text(
        "\n".join(f"\n===== {k} =====\n{v}" for k, v in texts.items()), encoding="utf-8")
    structured = {
        "schema": SCHEMA_PROFILE,
        "publicId": public_id,
        "source": profile_base(public_id),
        "contact": {"email": contact_email},
        "positions": parse_experience(texts.get("experience", "")),
        "education": parse_education(texts.get("education", "")),
        "skills": parse_skills(texts.get("skills", "")),
    }
    (Path(out_dir) / "profile.json").write_text(
        json.dumps(structured, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone -> {out_dir}", file=sys.stderr)
    print("  raw/*.txt + raw/*.png per section, contact.txt", file=sys.stderr)
    print("  profile.json      (best-effort structured parse)", file=sys.stderr)
    print("  profile.raw.txt   (feed to an LLM for a rich parse)", file=sys.stderr)
    browser.close()
    p.stop()


def run_job(job_id, out_dir):
    raw_dir = Path(out_dir) / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    p, browser, page = _connect()
    print("  job … ", end="", file=sys.stderr, flush=True)
    txt = _grab(page, job_url(job_id))
    (raw_dir / "job.txt").write_text(txt, encoding="utf-8")
    try:
        page.screenshot(path=str(raw_dir / "job.png"), full_page=True)
    except Exception:
        pass
    print(f"{len(txt)} chars", file=sys.stderr)
    parsed = parse_job_text(txt)
    job = {"schema": SCHEMA_JOB, "jobId": job_id, "source": job_url(job_id), **parsed}
    (Path(out_dir) / "job.json").write_text(
        json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nDone -> {out_dir}", file=sys.stderr)
    print("  raw/job.txt + raw/job.png, job.json", file=sys.stderr)
    browser.close()
    p.stop()


def main(argv):
    if not argv:
        print("usage: uv run li_scrape.py <profile-url-or-id | jobs-view-url-or-job-id> [outDir]",
              file=sys.stderr)
        return 1
    target, override = argv[0], (argv[1] if len(argv) > 1 else None)
    job_id = parse_job_id(target) if ("/jobs/" in target or re.fullmatch(r"\d{6,}", target.strip())) else None
    if job_id:
        run_job(job_id, out_dir_for(Path.cwd(), f"job-{job_id}", override))
        return 0
    public_id = parse_public_id(target)
    if not public_id:
        print(f"could not parse a public id or job id from: {target}", file=sys.stderr)
        return 1
    run_profile(public_id, out_dir_for(Path.cwd(), public_id, override))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
