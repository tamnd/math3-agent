"""The checks of `mhb check`.

The checks run in three steps, and each diagnostic has a code of the list of codes, a file, a line and a column:

1. The loader reads series.yaml, volume.yaml, chapter.yaml and the tree (S001, S003).
2. The text rules of style.py run on each Markdown and YAML file under content/ (W001, S004, S005).
3. The converter reads every volume twice, as the build does, and reports the forms it cannot read (S004), labels
   with a wrong prefix or defined twice (R001), references to no label (R002), citations of works that are not in
   refs/ (R005), an exercise with two solutions or two hints (E002), and figures with no program (F001).

The diagnostics come out sorted by file and line. A fault fails the check; a warning does not.
"""

from __future__ import annotations

import os

from . import style
from .book import Book
from .diag import FAULT, WARNING, Diags


def _style(book: Book, diags: Diags):
    base = os.path.join(book.root, "content")
    for d, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith((".md", ".yaml")):
                continue
            path = os.path.join(d, name)
            rel = os.path.relpath(path, book.root).replace(os.sep, "/")
            text = open(path, encoding="utf-8").read()
            for f in style.check_text(text, name.endswith(".md")):
                diags.fault(rel, f.line, f.col, f.code, f.message)


def check(book: Book, codes: list[str] | None = None) -> Diags:
    """All diagnostics of the volumes `codes` (all volumes when None). The loader and the first pass always read the
    whole series, because references cross volumes."""
    _style(book, book.diags)
    book.collect()
    for v in book.volumes:
        if codes is None or v.code in codes:
            book.markdown(v)
    out = Diags(sorted(set(book.diags), key=lambda d: (d.path, d.line, d.col, d.code, d.msg)))
    return out


def counts(diags: Diags) -> tuple[int, int]:
    return sum(d.level == FAULT for d in diags), sum(d.level == WARNING for d in diags)
