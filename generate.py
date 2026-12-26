# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""career-kit CV generator.

Merges a per-role variant onto the canonical profile, then translates our
authoring schema into a RenderCV input file. RenderCV (the engine) does the
rendering — we own the one-profile/many-variants layer it lacks.

    uv run generate.py [variant] [-c client]   # -> build/<client>/<variant>.rendercv.yaml

Render it with:  rendercv render build/<client>/<variant>.rendercv.yaml
(`career cv build` does both.)

Design contract (per client, under clients/<client>/):
  profile.yml   = the truth (facts stated once): who/where/when, contact,
                  education, default skills. Stable across applications.
  variants/*.yml = the framing (per role): selection, order, and prose.
  design.yaml    = RenderCV design block (the look). Shared from data/design.yaml,
                   overridable per client at clients/<client>/design.yaml.
  forbidden_claims.yml = optional: phrases this client must never claim; a build
                   whose CV contains one fails naming it (see load_forbidden).
"""
import argparse
import copy
import html.entities
import os
import re
import unicodedata
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"                 # shared assets (design.yaml)


def data_root() -> Path:
    """Where the private tree lives: $CAREER_KIT_HOME, else the checkout itself.

    clients/ and build/ resolve under it. Pointing it outside the checkout keeps
    every private byte out of the repo's reach, with no symlinks to forget (and
    a symlink is not matched by a directory-only ignore rule). bin/career
    resolves it the same way.
    """
    home = os.environ.get("CAREER_KIT_HOME", "")
    if not home:
        return ROOT
    path = Path(home).expanduser()
    if not path.is_dir():
        raise SystemExit(f"CAREER_KIT_HOME is not a directory: {home}")
    return path.resolve()


CLIENTS = data_root() / "clients"    # per-client data: <client>/profile.yml, variants/
BUILD = data_root() / "build"


def default_client() -> str:
    """The client used when none is given: whatever clients/.default names.

    There is deliberately no fallback. Guessing a client silently builds a CV
    for the wrong person, and a name baked in here would be a real identity in
    a public repo - which PRIVATE.md forbids.
    """
    marker = CLIENTS / ".default"
    name = marker.read_text().strip() if marker.exists() else ""
    if not name:
        raise SystemExit(
            "no client: pass -c <name>, or write one into clients/.default")
    return name


FORBIDDEN_FILE = "forbidden_claims.yml"


def _phrase_key(text: str) -> str:
    """Case, punctuation and runs of spaces carry no claim: "Least-privilege"
    and "least privilege" are the same words."""
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", str(text).lower()).split())


def load_forbidden(cdir: Path) -> list[Any]:
    """The client's list of claims the CV must never make, from
    clients/<client>/forbidden_claims.yml (absent = no list). Either a bare YAML
    list or a `forbidden:` list; each entry a phrase, or {phrase, reason}.

    Truth review is a process unless something stops a build: the facts a client
    cannot back (a capability the job never had, a scope inflated in a past cut)
    are written down once and every later cut is checked against them."""
    path = cdir / FORBIDDEN_FILE
    if not path.is_file():
        return []
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if isinstance(doc, dict):
        if "forbidden" not in doc:
            raise SystemExit(f"{path}: a mapping needs a `forbidden:` key "
                             f"holding the list, got {sorted(doc)}")
        doc = doc["forbidden"]
    if doc is None:
        raise SystemExit(f"{path}: no phrases listed; add some or delete the file")
    entries = doc
    if not isinstance(entries, list):
        raise SystemExit(f"{path}: expected a list of phrases (or `forbidden:` "
                         "holding one)")
    out = []
    for e in entries:
        phrase, reason = ((e.get("phrase"), e.get("reason")) if isinstance(e, dict)
                          else (e, None))
        if not isinstance(phrase, str) or not _phrase_key(phrase):
            raise SystemExit(f"{path}: every entry needs a non-empty `phrase`, "
                             f"got {e!r}")
        out.append({"phrase": phrase.strip(), "key": _phrase_key(phrase),
                    "reason": str(reason).strip() if reason else ""})
    return out


def _strings(node: Any, path: str = "cv") -> Iterator[tuple[str, str]]:
    """Yield (path, text) for every string value under node."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _strings(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def _check_forbidden(cv: dict[str, Any], forbidden: Sequence[Any]) -> None:
    """Fail the build when any rendered text contains a forbidden phrase. The
    match is on the words, not the spelling, and deliberately inside longer
    words too ("audit" would catch "audited"): a gate that misses a variant of
    the claim is worse than one that over-asks, and the message names exactly
    what it hit."""
    hits = [(c, path, text) for path, text in _strings(cv)
            for c in forbidden if c["key"] in _phrase_key(text)]
    if not hits:
        return
    listing = "\n".join(
        f"  {c['phrase']!r}" + (f" ({c['reason']})" if c["reason"] else "")
        + f"\n      [{path}] {text}" for c, path, text in hits)
    raise SystemExit(
        f"{len(hits)} forbidden claim(s) in the CV, listed in {FORBIDDEN_FILE}. "
        "Rewrite the text to what the facts support (or, if the list is wrong, "
        "fix the list):\n" + listing)


# Keys a variant may replace wholesale. Named here rather than inline so the
# schema is introspectable - examples/profile.example.yml is held to this list.
VARIANT_KEYS = ("name", "headline", "location", "summary", "contacts", "skills",
                "skills_title", "projects", "education", "languages", "sections")

# Fields _sec_experience reads off every role; a role missing one is a KeyError
# at render time, so the example has to demonstrate all of them.
EXPERIENCE_FIELDS = ("key", "title", "company", "start", "end", "location", "bullets")


def merge(profile: dict[str, Any], variant: dict[str, Any]) -> dict[str, Any]:
    """Overlay a variant onto the profile.

    - Scalars/lists (headline, summary, skills, projects, education, languages,
      sections, contacts): variant value replaces profile value if present.
    - experience: profile owns the canonical keyed roles; the variant selects
      order via `experience_order` and patches fields via `experience_overrides`.
    """
    cfg = copy.deepcopy(profile)
    v = variant or {}

    for key in VARIANT_KEYS:
        if key in v:
            cfg[key] = v[key]

    roles = {r["key"]: r for r in profile.get("experience", [])}
    order = v.get("experience_order") or [r["key"] for r in profile.get("experience", [])]
    overrides = v.get("experience_overrides") or {}
    final = []
    for k in order:
        if k not in roles:
            raise SystemExit(f"variant references unknown experience key: {k!r}")
        role = copy.deepcopy(roles[k])
        role.update(overrides.get(k, {}))
        final.append(role)
    cfg["experience"] = final
    return cfg


def _contacts(cfg: dict[str, Any]) -> dict[str, Any]:
    """Map our contacts list -> RenderCV email/phone/social_networks.

    A link contact whose `label` differs from its bare href becomes a
    custom_connection: the label is displayed, the href is the link target
    (e.g. a short LinkedIn label over the long auto-generated profile URL).
    """
    out, socials, customs = {}, [], []
    for c in cfg.get("contacts", []):
        href = c["href"].rstrip("/")
        bare = href.split("://", 1)[-1]
        if href.startswith("mailto:"):
            out["email"] = href[len("mailto:"):]
        elif href.startswith("tel:"):
            out["phone"] = href[len("tel:"):]           # RenderCV formats it
        elif c.get("label") and c["label"] != bare:
            # fontawesome_icon is required by RenderCV even when the design
            # hides icons (header.connections.show_icons: false).
            icon = ("linkedin" if "linkedin.com" in href
                    else "github" if "github.com" in href else "link")
            customs.append({"placeholder": c["label"], "url": href,
                            "fontawesome_icon": icon})
        elif "linkedin.com/in/" in href:
            socials.append({"network": "LinkedIn", "username": href.split("/in/")[-1]})
        elif "github.com/" in href:
            socials.append({"network": "GitHub", "username": href.split("github.com/")[-1]})
        else:
            out["website"] = href
    if socials:
        out["social_networks"] = socials
    if customs:
        out["custom_connections"] = customs
    return out


# Section builders: our schema -> RenderCV entry lists. Keyed by section name.
def _sec_profile(cfg: dict[str, Any]) -> Any:
    return "Profile", [cfg["summary"]]


def _sec_experience(cfg: dict[str, Any]) -> Any:
    return "Experience", [
        {"position": j["title"], "company": j["company"],
         "date": f'{j["start"]} – {j["end"]}', "location": j["location"],
         "highlights": j["bullets"]}
        for j in cfg.get("experience", [])
    ]


def _sec_projects(cfg: dict[str, Any]) -> Any:
    entries = []
    for p in cfg.get("projects", []):
        name = f'[**{p["name"]}**]({p["url"]})'
        if p.get("tech"):
            name += f' | {p["tech"]}'
        entries.append({"name": name, "highlights": p["bullets"]})
    return "Projects", entries


def _sec_skills(cfg: dict[str, Any]) -> Any:
    return cfg.get("skills_title", "Technical Skills"), [
        {"label": g["group"], "details": g["items"]} for g in cfg.get("skills", [])
    ]


def _sec_education(cfg: dict[str, Any]) -> Any:
    entries = []
    for e in cfg.get("education", []):
        entry = {"institution": e["school"], "area": e["area"],
                 "date": e["dates"], "location": e["location"]}
        if e.get("degree"):
            entry["degree"] = e["degree"]
        if e.get("bullets"):
            entry["highlights"] = e["bullets"]
        entries.append(entry)
    return "Education", entries


def _sec_languages(cfg: dict[str, Any]) -> Any:
    return "Languages", [
        {"label": l["name"], "details": l["level"]} for l in cfg.get("languages", [])
    ]


BUILDERS = {
    "profile": _sec_profile, "experience": _sec_experience, "projects": _sec_projects,
    "skills": _sec_skills, "education": _sec_education, "languages": _sec_languages,
}


# Model-drafted YAML carries Unicode that is invisible in the editor and broken
# in the output: zero-width and bidi controls, and spaces that are not U+0020.
# An NBSP is not a word boundary to a naive ATS tokenizer, and a Cyrillic "a"
# inside "Manager" makes that keyword unmatchable - by the recruiter's parser and
# by `career cv match` alike, since both read the same text. See #18.
# Tables borrowed from watermarks-remover (MIT, guillaumemeyer), Layer A only.
STRIP_CODEPOINTS = frozenset(
    {0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180C,
     0x180D, 0x180E, 0x180F, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A,
     0x202B, 0x202C, 0x202D, 0x202E, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064,
     0x2066, 0x2067, 0x2068, 0x2069, 0x206A, 0x206B, 0x206C, 0x206D, 0x206E,
     0x206F, 0x3164, 0xFEFF, 0xFFA0, 0xFFF9, 0xFFFA, 0xFFFB}
    | set(range(0xFE00, 0xFE10))            # variation selectors VS1-VS16
)

# Everything that looks like a space but is not one. Folding is meaning-
# preserving, so it happens silently rather than failing the build.
SPACE_HOMOGLYPHS = {cp: " " for cp in
                    (0x00A0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F,
                     0x3000)}

# Non-Latin letters that render as Latin ones. Never folded: substituting would
# quietly rewrite what the CV says, so the author is told instead.
CONFUSABLES = {
    0x0410: "A", 0x0412: "B", 0x0415: "E", 0x041A: "K", 0x041C: "M",
    0x041D: "H", 0x041E: "O", 0x0420: "P", 0x0421: "C", 0x0422: "T",
    0x0425: "X", 0x0430: "a", 0x0435: "e", 0x043E: "o", 0x0440: "p",
    0x0441: "c", 0x0443: "y", 0x0445: "x", 0x0456: "i",
}
CONFUSABLES.update({cp: chr(cp - 0xFEE0)    # fullwidth Latin
                    for cp in (*range(0xFF21, 0xFF3B), *range(0xFF41, 0xFF5B))})

_FOLD = {**{cp: None for cp in STRIP_CODEPOINTS}, **SPACE_HOMOGLYPHS}


def _fold_unicode(node: Any) -> Any:
    """Delete invisible controls and fold exotic spaces to U+0020, recursively."""
    if isinstance(node, str):
        return node.translate(_FOLD)
    if isinstance(node, dict):
        return {k: _fold_unicode(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_fold_unicode(v) for v in node]
    return node


def _confusables(node: Any, path: str = "cv") -> Iterator[tuple[str, str, list[str]]]:
    """Yield (path, text, offending chars) for every string holding a lookalike."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _confusables(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _confusables(v, f"{path}[{i}]")
    elif isinstance(node, str):
        hits = sorted({ch for ch in node if ord(ch) in CONFUSABLES})
        if hits:
            yield path, node, hits


def _check_confusables(cv: dict[str, Any]) -> None:
    bad = list(_confusables(cv))
    if not bad:
        return
    listing = "\n".join(
        "  [{}] {}\n      {}".format(path, text, ", ".join(
            f"U+{ord(c):04X} {unicodedata.name(c, '?')} -> {CONFUSABLES[ord(c)]!r}"
            for c in hits))
        for path, text, hits in bad)
    raise SystemExit(
        f"{len(bad)} field(s) contain a non-Latin lookalike character. An ATS "
        "keyword search never matches these, and `career cv match` cannot see "
        "it either - it reads the same text.\nRetype the word in plain ASCII:\n"
        + listing)


# RenderCV renders each highlight as a Markdown list item, so a " - " *inside*
# one is parsed as a new list item and the bullet silently becomes two - in the
# PDF and in the ATS Markdown alike. Caught here rather than documented, because
# the failure is invisible in the YAML and ships straight to a recruiter.
BULLET_SPLITTER = " - "


def _bullet_text(h: Any) -> str:
    """How the offending bullet read in the YAML, so the message names it."""
    if isinstance(h, dict):
        return "; ".join(f"{k}: {v}" for k, v in h.items())
    return repr(h)


def _check_bullet_types(sections: dict[str, Any]) -> None:
    # A plain scalar holding ": " is a one-key mapping to YAML, not a string.
    # Passed through, RenderCV dies with an opaque KeyError deep in its error
    # handler and the build prints nothing. Name the bullet instead.
    bad = [(title, _bullet_text(h))
           for title, entries in sections.items()
           for entry in entries if isinstance(entry, dict)
           for h in entry.get("highlights", [])
           if not isinstance(h, str)]
    if not bad:
        return
    listing = "\n".join(f"  [{title}] {h}" for title, h in bad)
    raise SystemExit(
        f"{len(bad)} bullet(s) are not plain strings. A bullet written as a "
        'plain YAML scalar with ": " inside is parsed as a mapping, not text.\n'
        "Quote the bullet, or replace the colon-space with a comma or a "
        "semicolon:\n" + listing)


def _check_highlights(sections: dict[str, Any]) -> None:
    bad = [(title, h)
           for title, entries in sections.items()
           for entry in entries if isinstance(entry, dict)
           for h in entry.get("highlights", [])
           if isinstance(h, str) and BULLET_SPLITTER in h]
    if not bad:
        return
    listing = "\n".join(f"  [{title}] {h}" for title, h in bad)
    raise SystemExit(
        f'{len(bad)} bullet(s) contain " - ", which RenderCV renders as a new '
        "list item - each of these would silently become two bullets in the PDF "
        "and the ATS Markdown.\nUse a comma, a semicolon, or a rewrite:\n" + listing)


# The CV voice (owner rule, 2026-11-27): implied first person, an action verb
# plus the result, no "so that" explanation, no hedging. Chat style reaches a
# drafted CV unless the build refuses it, and forbidden_claims.yml cannot carry
# these: its match runs inside longer words by design, so "my" there would hit
# "economy". These patterns match whole words only. Mixed tense inside a past
# role is not here: no regex reads it reliably, so it stays a review item.
_PRONOUN = re.compile(
    # "I" alone or contracted ("I'm"), not inside "I/O", "D&I" or "I-9";
    # me/my/mine/myself in lower or title case, so an all-caps abbreviation
    # ("ME") is left alone.
    r"(?<![\w/&])I(?![\w/&-])|\b[Mm](?:e|y|ine|yself)\b")
_SO_CLAUSE = re.compile(r"\bso\s+that\b|,\s*so\s", re.I)
HEDGES = ("prototype only", "not used in production", "tried", "experimented")
_HEDGE = re.compile(
    r"\b(?:" + "|".join(r"\s+".join(map(re.escape, h.split())) for h in HEDGES)
    + r")\b", re.I)
VOICE_RULES = (
    (_PRONOUN, "first-person pronoun"),
    (_SO_CLAUSE, '"so" explanation clause'),
    (_HEDGE, "hedge phrase"),
)


def _prose(sections: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """(section title, text) for the summary and every bullet: the CV's prose."""
    for title, entries in sections.items():
        for entry in entries:
            if isinstance(entry, str):
                yield title, entry
            elif isinstance(entry, dict):
                for h in entry.get("highlights", []):
                    if isinstance(h, str):
                        yield title, h


def _check_voice(sections: dict[str, Any]) -> None:
    bad = []
    for title, text in _prose(sections):
        found = [f"{why} {m.group(0).strip()!r}" for rx, why in VOICE_RULES
                 for m in rx.finditer(text)]
        if found:
            bad.append((title, text, found))
    if not bad:
        return
    listing = "\n".join(f"  [{title}] {text}\n      {', '.join(found)}"
                        for title, text, found in bad)
    raise SystemExit(
        f"{len(bad)} line(s) (bullet or summary) break the CV voice: implied first "
        'person, an action verb plus the result, no "so"/"so that" explanation, '
        "no hedging.\nRewrite the line; leave a hedged fact out or state what it "
        "was used for:\n" + listing)


# A name pasted from a web page carries its HTML escaping: "AT&amp;T", or a
# company name with the entity's trailing ";" left behind. Both reach the PDF.
_ENTITY = re.compile(r"&(?:([A-Za-z][A-Za-z0-9]*)|#[0-9]+|#[xX][0-9A-Fa-f]+);")
NAME_FIELDS = ("name", "company", "position", "institution", "area", "degree")


def _entities(text: str) -> list[str]:
    """HTML entities in `text`; "P&L;" is an abbreviation, not an entity."""
    return [m.group(0) for m in _ENTITY.finditer(text)
            if m.group(1) is None or m.group(1) + ";" in html.entities.html5]


def _check_entities(cv: dict[str, Any]) -> None:
    bad = [(path, text, "HTML entity " + ", ".join(_entities(text)))
           for path, text in _strings(cv) if _entities(text)]
    names = [(path, text) for path, text in _strings(cv)
             if path == "cv.name" or (path.startswith("cv.sections.")
                                      and path.rsplit(".", 1)[-1] in NAME_FIELDS)]
    for path, text in names:
        # A project name renders as "[**name**](url) | tech"; read the name.
        m = re.match(r"\[\*\*(.*?)\*\*\]", text)
        if (m.group(1) if m else text).rstrip().endswith(";") \
                and not _entities(text):
            bad.append((path, text, 'name ends in a stray ";"'))
    if not bad:
        return
    listing = "\n".join(f"  [{path}] {text}\n      {why}" for path, text, why in bad)
    raise SystemExit(
        f"{len(bad)} field(s) carry HTML escaping left over from a paste. Write "
        'the character itself ("&", not "&amp;") and drop the stray ";":\n'
        + listing)


# RenderCV's Markdown header template (2.8, and upstream main as of 2026-12)
# renders name, phone, email, location, website and social_networks, and nothing
# else: the headline and every custom_connection (our labelled link, e.g. a short
# "LinkedIn" over a long profile URL) reach the PDF but never the .md, which is
# the text an ATS parser reads and the text `cv match`, the keyword tools and a
# reviewer read. So after the render, the header lines the template dropped are
# added back, and the build fails while any header text is still missing.
_ICON_NETWORK = {"linkedin": "LinkedIn", "github": "GitHub"}

# Every key to_rendercv can put in the RenderCV `cv` block besides `sections`;
# each is printed in the PDF header, so ats_header_gaps has to vouch for it.
_SCALAR_HEADER = ("name", "headline", "location", "email", "website")
HEADER_FIELDS = (*_SCALAR_HEADER, "phone", "social_networks", "custom_connections")


def ats_connection_lines(doc: dict[str, Any]) -> list[str]:
    """Markdown bullets for the custom connections of a generated RenderCV doc,
    in the shape the template uses for social networks."""
    lines = []
    for c in (doc.get("cv") or {}).get("custom_connections") or []:
        network = _ICON_NETWORK.get(c.get("fontawesome_icon"), "Link")
        lines.append(f"- {network}: [{c['placeholder']}]({c['url']})")
    return lines


def patch_ats_markdown(md: str, doc: dict[str, Any]) -> str:
    """Add the header lines the template dropped: the headline as its own line
    directly under the `# <name>'s CV` title, where the PDF prints it under the
    name, and the custom connections after the header's last `- ` bullet.

    The header runs from the title to the next heading. Idempotent: a headline
    already in the header, or a bullet already present, is not repeated.
    """
    lines = md.split("\n")
    # The title is the first line the template writes; any other first line
    # means the template changed shape, and patching under some later "# "
    # heading would put the header into a section. ats_header_gaps then fails.
    start = next((i for i, l in enumerate(lines) if l.strip()), None)
    if start is None or not lines[start].startswith("# "):
        return md
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")),
               len(lines))
    header = lines[start:end]
    # Bullets first: they sit below the headline, so inserting them leaves the
    # title's index valid for the headline.
    add = [l for l in ats_connection_lines(doc) if l not in header]
    if add:
        last = max((i for i in range(start + 1, end) if lines[i].startswith("- ")),
                   default=start)
        lines[last + 1:last + 1] = add
    headline = str((doc.get("cv") or {}).get("headline") or "").strip()
    if headline and not any(headline in l for l in header[1:]):
        lines[start + 1:start + 1] = ["", headline]
    return "\n".join(lines)


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def ats_header_gaps(md: str, doc: dict[str, Any]) -> list[str]:
    """The header text of a generated RenderCV doc that the Markdown lacks, one
    `field: text` per gap.

    Compared on the words (`_phrase_key`), since the template rewrites the
    punctuation around them: "Ada Lovelace" is printed as "# Ada Lovelace's CV".
    A phone is compared on its digits, since the template prints it with spaces
    where the input had none.
    """
    cv = doc.get("cv") or {}
    words = f" {_phrase_key(md)} "
    want = [(k, str(cv[k])) for k in _SCALAR_HEADER if cv.get(k)]
    want += [(s.get("network", "social network"), str(s["username"]))
             for s in cv.get("social_networks") or []]
    want += [("link", str(c["placeholder"])) for c in cv.get("custom_connections") or []]
    gaps = [f"{field}: {text}" for field, text in want
            if f" {_phrase_key(text)} " not in words]
    if cv.get("phone"):
        phone = _digits(str(cv["phone"]))
        if not any(phone in _digits(l) for l in md.split("\n")):
            gaps.append(f"phone: {cv['phone']}")
    return gaps


def patch_ats_file(rendercv_yaml: Path, md_path: Path) -> bool:
    """Patch the rendered Markdown in place; True when it changed. Fails when a
    header text the PDF prints is still missing from the Markdown afterwards:
    an ATS text short of the PDF is how a keyword silently goes unmatched."""
    doc = yaml.safe_load(rendercv_yaml.read_text(encoding="utf-8"))
    before = md_path.read_text(encoding="utf-8")
    after = patch_ats_markdown(before, doc)
    if after != before:
        md_path.write_text(after, encoding="utf-8")
    gaps = ats_header_gaps(after, doc)
    if gaps:
        raise SystemExit(
            f"{len(gaps)} header text(s) the PDF prints are missing from the ATS "
            f"Markdown {md_path.name}, so `cv ats` and `cv match` would not see "
            "them. RenderCV's Markdown template has likely changed shape; adjust "
            "patch_ats_markdown in generate.py:\n"
            + "\n".join(f"  {g}" for g in gaps))
    return after != before


def to_rendercv(cfg: dict[str, Any], design: dict[str, Any],
                forbidden: Sequence[Any] = ()) -> dict[str, Any]:
    cv = {"name": cfg["name"], "headline": cfg["headline"]}
    if cfg.get("location"):
        cv["location"] = cfg["location"]
    cv.update(_contacts(cfg))
    sections = {}
    for name in cfg.get("sections", list(BUILDERS)):
        title, entries = BUILDERS[name](cfg)
        if entries:
            sections[title] = entries
    cv["sections"] = sections
    _check_bullet_types(sections)
    # Fold before the check below: an NBSP-wrapped separator has to reach it as
    # a plain " - " to be caught at all.
    cv = _fold_unicode(cv)
    _check_confusables(cv)
    _check_highlights(cv["sections"])
    _check_voice(cv["sections"])
    _check_entities(cv)
    _check_forbidden(cv, forbidden)
    return {"cv": cv, "design": design, "locale": {"language": "english"}}


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a RenderCV input file from YAML.")
    ap.add_argument("variant", nargs="?", default="baseline")
    ap.add_argument("-c", "--client", default=None,
                    help="client under clients/ (default: clients/.default)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--patch-ats", action="store_true",
                    help="after RenderCV has rendered: add the headline and "
                         "the custom connections (e.g. LinkedIn) its Markdown "
                         "template drops to build/<client>/<variant>/*_CV.md; "
                         "fails while any header text is still missing")
    args = ap.parse_args()

    client = args.client or default_client()
    cdir = CLIENTS / client
    if not cdir.is_dir():
        raise SystemExit(f"no such client: {client} (looked in {cdir})")

    if args.patch_ats:
        gen = BUILD / client / f"{args.variant}.rendercv.yaml"
        mds = sorted((BUILD / client / args.variant).glob("*_CV.md"))
        if not gen.is_file() or not mds:
            raise SystemExit(f"nothing to patch: build {args.variant} first "
                             f"({BUILD / client / args.variant})")
        patch_ats_file(gen, mds[0])
        print(mds[0])
        return

    ppath = cdir / "profile.yml"
    if not ppath.exists():
        raise SystemExit(f"no profile for client {client!r}: {ppath}")
    profile = yaml.safe_load(ppath.read_text())

    vpath = cdir / "variants" / f"{args.variant}.yml"
    if not vpath.exists() and args.variant != "baseline":
        raise SystemExit(f"no variant file: {vpath}")
    variant = yaml.safe_load(vpath.read_text()) if vpath.exists() else {}

    # Look is shared, but a client may override with clients/<client>/design.yaml.
    dpath = cdir / "design.yaml"
    design = yaml.safe_load((dpath if dpath.exists() else DATA / "design.yaml").read_text())

    doc = to_rendercv(merge(profile, variant), design, load_forbidden(cdir))

    outdir = BUILD / client
    outdir.mkdir(parents=True, exist_ok=True)
    out = Path(args.out) if args.out else outdir / f"{args.variant}.rendercv.yaml"
    out.write_text(
        "# Generated by career-kit generate.py — do not edit by hand.\n"
        f"# Edit clients/{client}/profile.yml + clients/{client}/variants/<name>.yml instead.\n"
        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)
    )
    print(out)


if __name__ == "__main__":
    main()
