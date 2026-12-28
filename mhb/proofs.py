"""S019: a `::: proof` block that ends in a hand-written end mark.

The converter (md.py, `_qed`) puts the end mark of a proof at the end of the last paragraph of each `::: proof`
block, or on a line of its own after a display, a list or a block, in the PDF, the EPUB and on the site. A mark that
the text writes there too prints as a second mark: "... is open. ∎ ∎". The rule is a warning, for English and each
language, on the last line of a proof block that is not blank and not a comment, when it ends in a mark:

- a mark after the text or alone on the line: `∎`, `□` or `■`;
- inline math that holds the mark only: `... is open. $\\square$`, also `$\\blacksquare$`, `$\\Box$`, `$\\qed$`;
- the end of a display, after spacing or a sign: `... = 0 . \\qquad \\square $$`, or the same on the last line of a
  display whose closing `$$` stands alone on the line after it.

A formula that uses `\\square` or `\\Box` as an operator, as `$$ \\Box u = 0 . $$`, ends in no mark, and a proof
written as an ordinary section, outside a `::: proof` block, gets no mark from the converter, so its own mark is right.
"""

from __future__ import annotations

import re

from .style import Fault, front_end

_FENCE = re.compile(r"^ *(`{3,}|~{3,})")
_OPEN = re.compile(r"^:{3,}\s*(\w+)")
_CLOSE = re.compile(r"^:{3,}\s*$")
_COMMENT = re.compile(r"^\s*<!--.*-->\s*$")
_MARK = r"(?:\\(?:square|blacksquare|Box|qed|qedsymbol)(?![A-Za-z])|[∎□■])"
_GAP = r"(?:\\q?quad|\\hfill|\\[,;:!]|~|\s)*"
_FORMS = (
    re.compile(r"(?:^|\s)([∎□■])\s*$"),                                         # ∎ after the text
    re.compile(rf"(?<!\$)\$(?!\$){_GAP}({_MARK}){_GAP}\$\.?\s*$"),               # $\square$
    re.compile(rf"(?:\\q?quad|\\hfill|[.,;:]|\$\$){_GAP}({_MARK})\s*\.?\s*\$\$\s*$"),    # ... \qquad \square $$
)
# the line before a closing `$$` that stands alone: the mark after spacing or a sign, or alone on its line
_BEFORE_CLOSE = re.compile(rf"(?:^|\\q?quad|\\hfill|[.,;:]){_GAP}({_MARK})\s*\.?\s*$")


def check(text: str) -> list[Fault]:
    """S019 in the text of a Markdown file."""
    lines = text.split("\n")
    faults: list[Fault] = []
    blocks: list[tuple[str, int]] = []      # the open blocks: kind and the index of the line that opens it
    fence = None
    for i in range(front_end(lines), len(lines)):
        line = lines[i]
        f = _FENCE.match(line)
        if f and (fence is None or f.group(1).startswith(fence)):
            fence = f.group(1) if fence is None else None
            continue
        if fence:
            continue
        o = _OPEN.match(line)
        if o:
            blocks.append((o.group(1), i))
        elif _CLOSE.match(line) and blocks:
            kind, start = blocks.pop()
            if kind == "proof":
                _last_line(faults, lines, start, i)
    return faults


def _last_line(faults: list[Fault], lines: list[str], start: int, end: int):
    """S019 for the proof block of the lines start (its opening) to end (its closing)."""
    j = end - 1
    while j > start and (not lines[j].strip() or _COMMENT.match(lines[j])):
        j -= 1
    if j <= start:
        return
    line, m = lines[j], None
    if line.strip() == "$$":
        k = j - 1
        while k > start and not lines[k].strip():
            k -= 1
        if k > start and (m := _BEFORE_CLOSE.search(lines[k])):
            j, line = k, lines[k]
    else:
        m = next((m for p in _FORMS if (m := p.search(line))), None)
    if m:
        faults.append(Fault(j + 1, m.start(1) + 1, "S019", f"the proof block ends in a hand-written end mark "
                            f"{m.group(1)}: mhb puts its own mark at the end of each `::: proof` block, so the page, "
                            "the PDF and the EPUB print two", "remove the mark; a proof written outside a `::: proof` "
                            "block keeps its own"))
