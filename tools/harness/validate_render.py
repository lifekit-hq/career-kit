#!/usr/bin/env python3
"""Render gate: a CV that does not render is a build failure (exercise 3 of #66).

Reads the `career cv build --json` envelope and checks the artifacts it names:
  - the envelope says ok and names a PDF
  - the PDF exists, is non-empty and is a real PDF
  - the build is exactly one page (RenderCV writes one PNG per page)
  - the ATS Markdown beside it exists and carries the expected headings
  - the build's stderr holds no warning line (warnings are errors)

Usage: validate_render.py ENVELOPE.json [--stderr FILE] [--expect-heading H ...]
Exit 0 = renders clean, 1 = a problem (each printed on stderr). Read-only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_HEADINGS = ("Experience", "Education")
WARNING_RE = re.compile(r"warning", re.I)  # also matches UserWarning


def check(envelope, stderr_text="", headings=DEFAULT_HEADINGS):
    """Return the list of problems (empty = renders clean)."""
    if not envelope.get("ok"):
        return [f"build envelope is not ok: {envelope.get('error')}"]
    pdf_name = (envelope.get("data") or {}).get("pdf")
    if not pdf_name:
        return ["build envelope names no pdf"]
    pdf = Path(pdf_name)
    problems = []
    if not pdf.is_file() or pdf.stat().st_size == 0:
        return [f"pdf missing or empty: {pdf}"]
    if pdf.read_bytes()[:5] != b"%PDF-":
        problems.append(f"not a PDF: {pdf}")
    pages = len(list(pdf.parent.glob("*_CV_*.png")))
    if pages != 1:
        problems.append(f"build is {pages} page(s), not one")
    mds = sorted(pdf.parent.glob("*_CV.md"))
    if not mds:
        problems.append(f"no ATS markdown beside {pdf.name}")
    else:
        md = mds[0].read_text(encoding="utf-8")
        for h in headings:
            if not re.search(rf"^#+\s*{re.escape(h)}\b", md, re.M):
                problems.append(f"ATS markdown has no '{h}' heading")
    for line in stderr_text.splitlines():
        if WARNING_RE.search(line):
            problems.append(f"build warning (treated as error): {line.strip()}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("envelope")
    ap.add_argument("--stderr", help="file holding the build's stderr")
    ap.add_argument("--expect-heading", action="append", dest="headings")
    args = ap.parse_args(argv)
    envelope = json.loads(Path(args.envelope).read_text(encoding="utf-8"))
    err = Path(args.stderr).read_text(encoding="utf-8") if args.stderr else ""
    problems = check(envelope, err, tuple(args.headings or DEFAULT_HEADINGS))
    for p in problems:
        print(f"validate-render: {p}", file=sys.stderr)
    if not problems:
        print("validate-render: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
