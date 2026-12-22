"""The text rules that hold for every Markdown and YAML file: of the handbook, and of this repository.

- W001: no em dash, no en dash, no ellipsis character.
- S004: no page break (a form feed or a LaTeX page break command).
- S005: one paragraph is one line; no tab, no trailing space, and a final newline.
- W009 (`dash_faults`, for the handbook only): no `--` or `---` that the site shows as a dash.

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


# ------------------------------------------------------------------ W009: dashes made of hyphens
# Pandoc reads `--` as an en dash and `---` as an em dash (the extension smart), so the site, the EPUB and the PDF print
# a dash that W001 does not see in the source. W009 finds them in the text that a reader sees: the prose of a page,
# outside code, mathematics, HTML comments, link targets and attributes, and the text fields of the YAML files.
_HYPHENS = re.compile(r"--+")
_NOT_PROSE = re.compile(r"<!--.*?-->|`+[^`]*`+|\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$|\]\([^)\n]*\)"
                        r"|<[a-z]+:[^>\n]*>|https?://\S+|\{(?:[#.]|[A-Za-z_-]+=)[^{}\n]*\}|\\-")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_BREAK = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_YAML_LINE = re.compile(r"^(\s*)(?:-\s+)?(?:([A-Za-z_][\w-]*)\s*:(?=\s|$))?\s*(.*)$")
# the keys of YAML values that no reader sees as text: addresses, file names and codes
NOT_TEXT = frozenset(("url", "urls", "href", "link", "path", "file", "files", "fig", "key", "code", "id", "label",
                      "labels", "commit", "doi", "isbn", "accessed", "lean", "region", "home", "prerequisites",
                      "mathlib", "chapters", "volumes"))
DASH_HINT = ("pandoc prints -- as an en dash and --- as an em dash; write a hyphen for a range or a compound, and a "
             "comma, a colon or brackets for a break in a sentence")


def _dash(faults: list[Fault], i: int, line: str, masked: str):
    m = _HYPHENS.search(masked)
    if m:
        what = "---" if len(m.group(0)) >= 3 else "--"
        faults.append(Fault(i, m.start() + 1, "W009", f"{what} prints as a dash: {line.strip()[:60]!r}", DASH_HINT))


def _blank(m: re.Match) -> str:
    return " " * len(m.group(0))


def yaml_dash_faults(lines: list[str], first: int = 1, dashes: bool = False) -> list[Fault]:
    """W009 in YAML text: `--` in a value, or in a line of a block scalar, of a key that is text. With `dashes`, an em
    or an en dash too (refs/ and concepts/, which W001 does not read)."""
    faults: list[Fault] = []
    skip_indent = None          # the indent of a key that is not text, while its block lasts
    for i, line in enumerate(lines, first):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _YAML_LINE.match(line)
        indent, key, value = len(m.group(1)), m.group(2), m.group(3)
        if skip_indent is not None and indent > skip_indent:
            continue
        skip_indent = None
        if key is not None and key.lower() in NOT_TEXT:
            skip_indent = indent
            continue
        masked = _NOT_PROSE.sub(_blank, value)
        masked = " " * (len(line) - len(value)) + masked
        _dash(faults, i, line, masked)
        if dashes:
            for ch in ("\u2014", "\u2013"):
                col = masked.find(ch)
                if col >= 0:
                    faults.append(Fault(i, col + 1, "W009", f"{DASHES[ch]} in a text field: {line.strip()[:60]!r}",
                                        "write a hyphen, a comma, a colon or brackets"))
    return faults


def dash_faults(text: str, markdown: bool, dashes: bool = False) -> list[Fault]:
    """W009: the dashes made of hyphens in the text that a reader sees. In a Markdown file: its front matter as YAML,
    and its prose outside fenced code, display mathematics, HTML comments, table rules and thematic breaks. In a YAML
    file: the values of its text keys (yaml_dash_faults)."""
    lines = text.split("\n")
    if not markdown:
        return yaml_dash_faults(lines, dashes=dashes)
    front = front_end(lines)
    faults = yaml_dash_faults(lines[1:front - 1], 2) if front else []
    fence = None
    display = False
    comment = False
    for i, line in enumerate(lines, 1):
        if i <= front:
            continue
        f = re.match(r"^\s*(`{3,}|~{3,})", line)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif fence == f.group(1)[0]:
                fence = None
            continue
        if fence or _TABLE_RULE.match(line) or _BREAK.match(line):
            continue
        s = line
        if comment:
            k = s.find("-->")
            if k < 0:
                continue
            s = " " * (k + 3) + s[k + 3:]
            comment = False
        if display:
            k = s.find("$$")
            if k < 0:
                continue
            s = " " * (k + 2) + s[k + 2:]
            display = False
        s = _NOT_PROSE.sub(_blank, s)
        k = s.find("<!--")
        if k >= 0:
            comment = True
            s = s[:k]
        k = s.find("$$")
        if k >= 0:
            display = True
            s = s[:k]
        _dash(faults, i, line, s)
    return faults
