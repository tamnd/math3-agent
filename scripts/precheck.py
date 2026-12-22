#!/usr/bin/env python3
"""The quick part of `mhb check` for one volume: run it on a draft before the full check is queued.

    uv run python scripts/precheck.py HANDBOOK VOLUME [CHAPTER]     # as: ... ~/math3-handbook C8 11

It takes 10 to 90 seconds with one thread, draws nothing, writes nothing in the handbook and needs no pandoc and no
LaTeX. It reads the text once, as the full check does, and prints the faults and warnings of

- labels, references, citations and links (R codes), listings against their Go regions (X001),
- concepts and their bold terms (C001 to C006), tables of symbols against notation/registry.yaml (C007, C008),
- the parts of a chapter, the records, the size and the colors of the pictures (F and M codes),
- the style of the Markdown and YAML files of the volume (S and W codes).

It does not run the formulas through pandoc, KaTeX or LaTeX, and it checks no page count and no web page. So the full
`mhb check` is still needed before a merge. The exit code is 1 when a fault is left. A warning, and a reference to a
label of a chapter that is not in the tree yet (R010), does not count.

With CHAPTER, the number of a chapter, only the lines of that chapter and of the concept files are printed. In a sparse
checkout a volume that is not on the disk gives lines about missing labels, so check out the prerequisites as well.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mhb import check, notation, prose, style  # noqa: E402
from mhb.check import Book  # noqa: E402
from mhb.diag import FAULT, Diag  # noqa: E402

QUIET = {"L001", "L002", "B001"}         # long lines and page counts: the full check reports them


def precheck(root: str, code: str) -> list[Diag]:
    """The diagnostics of the volume `code` in the handbook at `root`, each one once."""
    book = Book(root)
    book.collect()
    v = next((v for v in book.volumes if v.code == code), None)
    if v is None:
        raise SystemExit(f"precheck: no volume {code} in {root}")
    diags = book.diags
    conv = book.markdown(v)[2]
    check._concepts(book, v, conv, diags)
    check._anatomy(v, diags)
    check._pictures(book, code, diags)
    check._heavy(book, code, diags)
    check._colours(book, code, diags)
    homes: dict[str, list[str]] = {}
    for c in book.concepts.concepts.values():
        if c.home and c.home.volume == code:
            homes.setdefault(str(c.home.chapter), []).append(c.id)
    notation.check_tables(v, notation.collect(v), book.notation, homes, diags)
    words = prose.load_words(book.root, book.s.lang)
    for path, rel in check._files(book):
        if not rel.startswith(f"content/{code}-"):
            continue
        text = pathlib.Path(path).read_text(encoding="utf-8")
        md = rel.endswith(".md")
        for f in style.check_text(text, md) + (prose.check(text, words) if md else []):
            add = diags.warn if f.code in check.WARNINGS else diags.fault
            add(rel, f.line, f.col, f.code, f.message, f.hint)
    concepts = {c.path for c in book.concepts.concepts.values() if c.home and c.home.volume == code}
    return [d for d in dict.fromkeys(diags) if d.code not in QUIET and
            (f"/{code}/" in d.path or f"/{code}-" in d.path or d.path in concepts)]


def of_chapter(d: Diag, number: int) -> bool:
    """Is the diagnostic in the chapter with this number, or outside the text of the volume?"""
    parts = d.path.split("/")
    return parts[0] != "content" or len(parts) < 4 or parts[2].startswith(f"{number:02d}-")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("handbook")
    ap.add_argument("volume")
    ap.add_argument("chapter", nargs="?", type=int)
    a = ap.parse_args(argv)
    found = [d for d in precheck(a.handbook, a.volume) if a.chapter is None or of_chapter(d, a.chapter)]
    for d in found:
        print(f"{d.path}:{d.line}: {d.code} {d.level}: {d.msg}")
    faults = sum(d.level == FAULT and d.code != "R010" for d in found)
    print(f"precheck: {faults} faults, {len(found) - faults} other lines")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
