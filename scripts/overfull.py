#!/usr/bin/env python3
"""List the boxes that are too wide in the books of a build, with the source line of each one.

    uv run python scripts/overfull.py BOOKS CONTENT [VOLUME ...] [--lang vi] [--min 10]

BOOKS is the folder of the built books, with one folder of the LaTeX run for each volume (`A1/`, or `A1-vi/` with
--lang vi) that holds main.log and body.tex, as .cache/release/0.1.49 of `mhb publish`. CONTENT is the folder of the
source, as content/ or i18n/vi/. Without a VOLUME the script reads each volume of BOOKS.

TeX writes a line `Overfull \\hbox (26.3pt too wide)` to main.log for each box that is wider than its column, with a
line number of body.tex. The script reads the kind of the box there (a display, a table, a code block or text), and
finds the line in the Markdown source: it compares the start of the LaTeX line with each source line, without the
spaces, the braces and the dollar signs. A box that it cannot place gets the label before it in the book.

It prints the boxes that are at least --min points too wide, the widest first in each volume. The volumes that came
from the store of finished books have no main.log, so the list leaves them out: build them again to see them.
Fix a display with a `gathered` or an `aligned` block, a table with more dashes under its wide column, and a long
list of numbers with one formula for each number.
"""

from __future__ import annotations

import argparse
import pathlib
import re

BOX = re.compile(r"Overfull \\hbox \(([\d.]+)pt too wide\) (detected at line|in paragraph at lines|"
                 r"in alignment at lines|has occurred while \\output is active)(?: (\d+)(?:--(\d+))?)?")
# the head of a solution: \mhbsthead{...}, or \mhbstheadline[n]{anchors}{...} when it has a line of its own
HEAD = r"\\mhbsthead(?:line\[\d+\]\{(?:[^{}]|\{[^{}]*\})*\})?\{\\mhbseeref\{([^}]+)\}"
LABEL = re.compile(HEAD + r"|\\label\{([^}]+)\}")
LAYOUT = re.compile(r"\\tag\{[^}]*\}|\\textstyle|\\[\[\]()]")
SPACING = re.compile(r"[\s{}$&|]|\\[,;!]")


def bare(s: str) -> str:
    """A line of LaTeX or of Markdown without the marks that differ between the two."""
    return SPACING.sub("", LAYOUT.sub("", s))


def boxes(log: str, body: str, least: float) -> list[tuple[float, str, str, str]]:
    """The wide boxes of one book: the width, the kind, the label before the box and the LaTeX line."""
    lines = body.split("\n")
    out, seen = [], set()
    for width, where, first, last in BOX.findall(log):
        if float(width) < least or (width, first) in seen:
            continue
        seen.add((width, first))
        if not first:
            out.append((float(width), "page", "", ""))
            continue
        n, m = int(first), int(last or first)
        near = "\n".join(lines[max(0, n - 4):m])
        before = "\n".join(lines[:n])
        if where.startswith("in al") or before.rfind("\\begin{longtable}") > before.rfind("\\end{longtable}"):
            kind = "table"
        elif "Verbatim" in near or "Highlighting" in near:
            kind = "code"
        else:
            kind = "display" if where.startswith("det") else "text"
        label = ""
        for ln in reversed(lines[:n]):
            if found := LABEL.findall(ln):
                label = "the solution of " + found[-1][0] if found[-1][0] else found[-1][1]
                break
        text = lines[n - 1].strip() if n <= len(lines) else ""
        if len(text) < 6 and n > 1:
            text = lines[n - 2].strip()
        out.append((float(width), kind, label, text))
    return sorted(out, key=lambda b: -b[0])


def place(text: str, source: list[tuple[str, int, str]]) -> str:
    """The file and the line of a LaTeX line in the source, or an empty string. `source` holds the bare lines."""
    key = bare(text)
    for size in (90, 60, 40, 25, 15):
        part = key[:size]
        if len(part) < 8:
            continue
        hits = [(f, n) for f, n, s in source if part in s]
        if hits:
            more = f" (or {len(hits) - 1} more)" if len(hits) > 1 else ""
            return f"{hits[0][0]}:{hits[0][1]}{more}"
    return ""


def volume(run: pathlib.Path, content: pathlib.Path, code: str, least: float) -> list[str]:
    """The lines of the list for one volume."""
    log = (run / "main.log").read_text(errors="replace")
    found = boxes(log, (run / "body.tex").read_text(errors="replace"), least)
    source = []
    if found:
        source = [(str(f.relative_to(content)), n, bare(s)) for d in sorted(content.glob(f"{code}-*"))
                  for f in sorted(d.rglob("*.md")) for n, s in enumerate(f.read_text().split("\n"), 1)]
    return [f"  {w:.1f} pt {kind}: {place(text, source) or 'near ' + (label or 'an unknown place')}"
            for w, kind, label, text in found]


def main() -> int:
    ap = argparse.ArgumentParser(description="List the boxes that are too wide in the books of a build.")
    ap.add_argument("books", type=pathlib.Path)
    ap.add_argument("content", type=pathlib.Path)
    ap.add_argument("volumes", nargs="*")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--min", type=float, default=10.0, dest="least", help="the least excess in points")
    a = ap.parse_args()
    end = "" if a.lang == "en" else "-" + a.lang
    runs = {}
    for log in sorted(a.books.glob("*/main.log")):
        name = log.parent.name
        code = name.removesuffix(end)
        if name == code + end and "-" not in code and (not a.volumes or code in a.volumes):
            runs[code] = log.parent
    total = 0
    for code, run in runs.items():
        rows = volume(run, a.content, code, a.least)
        total += len(rows)
        if rows:
            print(f"{code}: {len(rows)}", *rows, sep="\n")
    print(f"{total} boxes at least {a.least:g} pt too wide in {len(runs)} volumes")
    if missing := [v for v in a.volumes if v not in runs]:
        print("no LaTeX log for", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
