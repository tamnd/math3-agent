"""The lists that print wrong with no word from pandoc: S016, S017 and S018.

- S016: a list, a heading, a table or a quote directly under a line of a paragraph, with no blank line between them.
  Pandoc reads it as more text of the paragraph, so the page prints "Then 1. the set is open 2. the set is closed".
  A display is a part of its paragraph, so a list directly under `$$ ... $$` is the same fault.
- S017: an ordered list whose numbers do not run on, as 1, 2, 3, 5. Pandoc keeps the first number and counts from
  there, so the page prints 1, 2, 3, 4, and a reference to part 5 names nothing.
- S018: a line, a list item, a quote or a definition whose text starts with a citation and a colon, as
  "- [@marker2002, Section 3.1]: quantifier elimination". Pandoc reads `[...]: text` at the start of a block as a link
  reference definition: up to mhb 0.2.52 the item printed empty, and another citation with the same text became a
  link to the text (F8, 2026-12-27). md.py now escapes the colon, but the text is still one that another reader of
  Markdown, or an older mhb, prints wrong.

The steps of an algorithm are not a list of pandoc: md.py prints them line by line. The rule reads the source of a
file, in English and in each language, so the line of a fault is that of the file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .refs import CITE
from .style import Fault, front_end

_ITEM = re.compile(r"^( *)(?:(\d+)([.)])|[-*+]) +\S")
_FENCE = re.compile(r"^ *(`{3,}|~{3,})")
_COMMENT = re.compile(r"^\s*<!--.*-->\s*$")
_OPEN = re.compile(r"^:::+\s*(\w*)")
# the marks before the text of a block: list items, quotes and definitions, as "- ", "1. ", "> " or ": "
MARKS = re.compile(r"^ *(?:(?:[-*+]|\d+[.)]|[:~]) +|> ?)*")
_BLOCKS = ((re.compile(r"^#{1,6} +\S"), "heading"), (re.compile(r"^\|.*\|$"), "table"), (re.compile(r"^> "), "quote"))
# where a line stands: after a blank line or a block, in a paragraph, in a list, in an algorithm
_FREE, _TEXT, _LIST, _STEPS = "free", "text", "list", "steps"


@dataclass
class _Numbers:
    """An open ordered list: the indent of its items, the mark after the number, the last number, and the number that
    pandoc prints for it."""
    indent: int
    mark: str
    last: int
    printed: int


def _number(faults: list[Fault], lists: list[_Numbers], m: re.Match, i: int):
    """S017 for one item, and the lists that are open after it."""
    indent = len(m.group(1))
    while lists and lists[-1].indent > indent:
        lists.pop()
    same = lists and lists[-1].indent == indent
    if m.group(2) is None or (same and lists[-1].mark != m.group(3)):    # a bullet, or 1) after 1.: another list
        if same:
            lists.pop()
        same = False
    if m.group(2) is None:
        return
    n = int(m.group(2))
    if not same:
        lists.append(_Numbers(indent, m.group(3), n, n))
        return
    top = lists[-1]
    top.printed += 1
    if n != top.last + 1:
        faults.append(Fault(i, indent + 1, "S017", f"the item {n} of the list prints as {top.printed}, because "
                            "pandoc counts on from the first number", "number the items one by one, and correct the "
                            "text that names a part of the list, as \"part 5\"; or end the list with a paragraph "
                            "before this item"))
    top.last = n


def check(text: str) -> list[Fault]:
    """S016, S017 and S018 in the text of a Markdown file."""
    lines = text.split("\n")
    faults: list[Fault] = []
    lists: list[_Numbers] = []
    where, fence, display = _FREE, None, False
    front = front_end(lines)
    for i, line in enumerate(lines, 1):
        if i <= front:
            continue
        f = _FENCE.match(line)
        if f and (fence is None or f.group(1).startswith(fence)):
            fence = f.group(1) if fence is None else None
            if where == _TEXT:
                where = _FREE
            continue
        if fence:
            continue
        if line.replace("\\$", "").count("$$") == 1:
            display = not display
            if where == _FREE and line[0] == "$":
                where, lists = _TEXT, []
            continue
        if display:
            continue
        _cite_colon(faults, line, i)
        o = _OPEN.match(line)
        if o:
            where, lists = _STEPS if o.group(1) == "algorithm" else _FREE, []
        elif where == _STEPS:
            continue
        elif not line.strip() or _COMMENT.match(line):
            where = _FREE
        else:
            where = _block(faults, lists, line, i, where)
    return faults


def _cite_colon(faults: list[Fault], line: str, i: int):
    """S018: the text of the line, after its marks, starts with a citation and a colon."""
    at = MARKS.match(line).end()
    m = CITE.match(line, at)
    if m and line.startswith(":", m.end()):
        faults.append(Fault(i, at + 1, "S018", f"pandoc reads {m[0]}: at the start of a line, a list item, a quote or "
                            "a definition as a link reference definition: with mhb 0.2.52 and older the item prints "
                            "empty, and another citation with the same text becomes a link to the text",
                            "start with the words and put the citation after them, as \"Quantifier elimination in a "
                            f"graduate text {m[0]}.\""))


def _block(faults: list[Fault], lists: list[_Numbers], line: str, i: int, where: str) -> str:
    """The faults of a line of text, and where the next line stands."""
    what = next((name for pat, name in _BLOCKS if pat.match(line)), "")
    m = _ITEM.match(line)
    if (what and where != _FREE) or (m and where == _TEXT):
        faults.append(Fault(i, 1, "S016", f"pandoc reads this {what or 'list'} as text of the paragraph above it: "
                            f"{line.strip()[:40]!r}", f"put a blank line before the {what or 'list'}"))
    if what:
        lists.clear()
        return _FREE
    if m:
        _number(faults, lists, m, i)
        return _LIST
    if where == _FREE and line[0] != " ":     # a new paragraph, which ends each open list
        lists.clear()
        return _TEXT
    return _LIST if lists and where == _FREE else where
