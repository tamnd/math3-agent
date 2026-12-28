"""The boxes that are too wide in a PDF: lines of text, displays, tables and code past the right margin.

TeX writes a line `Overfull \\hbox (26.3pt too wide)` to main.log for each box that is wider than its column, with a
line number of body.tex. boxes() reads the kind of the box there (a display, a table, a code block or text), and
place() finds the line in the Markdown source: it compares the start of the LaTeX line with each source line, without
the spaces, the braces and the dollar signs. A box that it cannot place gets the label before it in the book.

`mhb build` keeps the boxes of at least MIN_PT in the info of each volume (`overfull`, beside `missing_glyphs`), and
writes them to the log of the build and of the release as a warning: v0.1.74 had formulas up to 60 pt past the margin
(G16, N24), and the log said nothing (math3-agent#149). scripts/overfull.py lists them for a folder of built books.
"""

from __future__ import annotations

import json
import os
import re

MIN_PT = 5.0          # less is a matter of a letter or two, which TeX and the eye forgive
FILE = "overfull.json"  # the boxes of a book, kept beside it in the store of books (bookstore.py)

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


def placed(log: str, body: str, files: list[tuple[str, str]], least: float = MIN_PT) -> list[dict]:
    """The wide boxes of one book, the widest first, each as {"pt", "kind", "at"}: `at` is the file and the line of
    the source (`files` are its paths and texts), else "near" the label before the box."""
    found = boxes(log, body, least)
    source = [(rel, n, bare(s)) for rel, text in files for n, s in enumerate(text.split("\n"), 1)] if found else []
    return [{"pt": w, "kind": kind, "at": place(text, source) or "near " + (label or "an unknown place")}
            for w, kind, label, text in found]


def of_build(outdir: str, files: list[tuple[str, str]], least: float = MIN_PT) -> list[dict] | None:
    """The wide boxes of the LaTeX run in `outdir` (main.log and body.tex), written to FILE there for the store of
    books; None when the run left no log."""
    try:
        log = open(os.path.join(outdir, "main.log"), encoding="utf-8", errors="replace").read()
        body = open(os.path.join(outdir, "body.tex"), encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    found = placed(log, body, files, least)
    with open(os.path.join(outdir, FILE), "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False)
    return found


def stored(entry: str) -> list[dict] | None:
    """The wide boxes of a book of the store, None for a book kept before mhb wrote them."""
    try:
        return json.load(open(os.path.join(entry, FILE), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def warning(found: list[dict], most: int = 10) -> list[str]:
    """The lines of the log of a build for the wide boxes of a volume: one line, then the widest `most`."""
    if not found:
        return []
    n = len(found)
    out = [f"warning: {n} box{'es' * (n != 1)} past the right margin of the PDF by {MIN_PT:g} pt or more, up to "
           f"{found[0]['pt']:.1f} pt (all of them in report.json)"]
    out += [f"  {b['pt']:.1f} pt {b['kind']}: {b['at']}" for b in found[:most]]
    if n > most:
        out.append(f"  and {n - most} more")
    return out
