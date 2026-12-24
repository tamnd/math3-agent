"""S015: a letter of the text that no font of the books has.

The build of a book finds such a letter too (`missing_glyphs`), but only after TeX. The check runs on hosts with no
TeX, so it reads letters.txt, a table of the code points that the fonts of the chain (fonts.CHAIN) have. After a change
of the chain, or of the bundle of tectonic, write the table again on a host whose tectonic has the fonts:

    uv run python -m mhb.letters

A test compares the table with the fonts when the cache of tectonic has them.
"""

from __future__ import annotations

import bisect
import functools
import os
import textwrap
import unicodedata

from .fonts import CHAIN, LOOKALIKE, cmap, ensure_fonts
from .style import Fault

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "letters.txt")
HEAD = ("# the code points from 80 (hexadecimal) that a font of mhb/fonts.py CHAIN has; "
        "written by mhb/letters.py\n")


@functools.cache
def ranges() -> tuple[tuple[int, ...], tuple[int, ...]]:
    """The first and the last code point of each range of the table, in order."""
    pairs = []
    with open(TABLE, encoding="ascii") as f:
        for ln in f:
            if not ln.startswith("#"):
                for w in ln.split():
                    a, _, b = w.partition("-")
                    pairs.append((int(a, 16), int(b or a, 16)))
    return tuple(a for a, _ in pairs), tuple(b for _, b in pairs)


@functools.cache
def has_font(c: str) -> bool:
    """Whether the books can print the letter: ASCII, a combining accent (fonts.Fallback leaves it to the text font), a
    letter with LaTeX of its own (LOOKALIKE), or a letter that a font of the chain has."""
    o = ord(c)
    if o < 128 or 0x300 <= o <= 0x36F or c in LOOKALIKE:
        return True
    first, last = ranges()
    i = bisect.bisect_right(first, o) - 1
    return i >= 0 and o <= last[i]


def check(text: str) -> list[Fault]:
    """S015: one fault for each letter of a line that no font has, at its first place in the line."""
    if text.isascii() or all(map(has_font, set(text))):
        return []
    found = []
    for n, ln in enumerate(text.split("\n"), 1):
        for c in dict.fromkeys(ln):
            if not has_font(c):
                name = unicodedata.name(c, "a letter with no name")
                found.append(Fault(n, ln.index(c) + 1, "S015",
                                   f"no font of the books has the letter {c} (U+{ord(c):04X}, {name})",
                                   "write another letter, or add LaTeX that draws it to LOOKALIKE in mhb/fonts.py"))
    return found


def table() -> str:
    """The text of letters.txt, from the fonts in the cache of tectonic."""
    have = sorted(o for o in frozenset().union(*(cmap(f) for _, f in CHAIN)) if o >= 128)
    words, i = [], 0
    while i < len(have):
        j = i
        while j + 1 < len(have) and have[j + 1] == have[j] + 1:
            j += 1
        words.append(f"{have[i]:X}" if i == j else f"{have[i]:X}-{have[j]:X}")
        i = j + 1
    return HEAD + "\n".join(textwrap.wrap(" ".join(words), 119, break_on_hyphens=False)) + "\n"


if __name__ == "__main__":
    ensure_fonts()
    if not all(cmap(f) for _, f in CHAIN):
        raise SystemExit("letters: the cache of tectonic does not have every font of the chain")
    with open(TABLE, "w", encoding="ascii") as out:
        out.write(table())
