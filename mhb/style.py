"""The text rules that hold for every Markdown and YAML file: of the handbook, and of this repository.

- W001: no em dash, no en dash, no ellipsis character.
- S004: no page break (a form feed or a LaTeX page break command).
- S005: one paragraph is one line; no tab, no trailing space, and a final newline.

The rule on paragraphs applies to the body of a Markdown file only; the front matter, YAML files, code blocks and
the lines of lists, tables, quotes, headings, fenced divs and displays are not paragraphs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DASHES = {"\u2014": "em dash", "\u2013": "en dash", "\u2026": "ellipsis character"}
PAGEBREAK = re.compile(r"\\(newpage|clearpage|pagebreak)\b|\f")
# a line that opens or belongs to a block which is not a paragraph
BLOCK = re.compile(r"^\s*(:::|#|[-*+] |\d+\. |\||>|<|```|~~~|\$\$|---$|- \[|!\[)")


@dataclass(frozen=True)
class Fault:
    line: int
    col: int
    code: str
    message: str
    hint: str = ""


def front_end(lines: list[str]) -> int:
    """The number of lines of the YAML front matter of a Markdown file, with its two fences; 0 without one."""
    if not lines or lines[0] != "---":
        return 0
    return next((j + 1 for j in range(1, len(lines)) if lines[j] == "---"), 0)


def check_text(text: str, markdown: bool) -> list[Fault]:
    """The faults of the text of one file. `markdown` turns on the rule on paragraphs."""
    faults: list[Fault] = []
    if text and not text.endswith("\n"):
        faults.append(Fault(text.count("\n") + 1, 1, "S005", "the file does not end with a newline"))
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    front = front_end(lines) if markdown else 0
    fence = None
    for i, line in enumerate(lines, 1):
        for ch, name in DASHES.items():
            col = line.find(ch)
            if col >= 0:
                faults.append(Fault(i, col + 1, "W001", f"{name}"))
        m = PAGEBREAK.search(line)
        if m:
            faults.append(Fault(i, m.start() + 1, "S004", "page break"))
        if "\t" in line:
            faults.append(Fault(i, line.index("\t") + 1, "S005", "tab"))
        if line != line.rstrip():
            faults.append(Fault(i, len(line.rstrip()) + 1, "S005", "trailing space"))
        if not markdown or i <= front:
            continue
        f = re.match(r"^\s*(`{3,}|~{3,})", line)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif fence == f.group(1)[0]:
                fence = None
            continue
        if fence or not line.strip() or BLOCK.match(line) or line.startswith("    "):
            continue
        if i < len(lines):
            nxt = lines[i]
            if nxt.strip() and not BLOCK.match(nxt) and not nxt.startswith("    "):
                faults.append(Fault(i, len(line) + 1, "S005", "the paragraph continues on the next line"))
    return faults
