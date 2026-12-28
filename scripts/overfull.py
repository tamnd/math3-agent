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
from the store of finished books have no main.log, so the list leaves them out: build them again to see them, or read
the `overfull` of report.json, where `mhb build` keeps the boxes of 5 pt or more of each volume (mhb/overfull.py).
Fix a display with a `gathered` or an `aligned` block, a table with more dashes under its wide column, and a long
list of numbers with one formula for each number.
"""

from __future__ import annotations

import argparse
import pathlib

from mhb.overfull import boxes, placed  # noqa: F401  boxes: the list without the source, for tests/test_overfull.py


def volume(run: pathlib.Path, content: pathlib.Path, code: str, least: float) -> list[str]:
    """The lines of the list for one volume."""
    log = (run / "main.log").read_text(errors="replace")
    files = [(str(f.relative_to(content)), f.read_text()) for d in sorted(content.glob(f"{code}-*"))
             for f in sorted(d.rglob("*.md"))]
    return [f"  {b['pt']:.1f} pt {b['kind']}: {b['at']}"
            for b in placed(log, (run / "body.tex").read_text(errors="replace"), files, least)]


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
