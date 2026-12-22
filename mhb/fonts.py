"""The fallback fonts.

Libertinus Serif lacks some characters of the corpus (⌊ ⌋ ∎, box drawing, CJK, Hangul, ...). The builder wraps each
such character, outside mathematics, in \\mhbfb{X}{c}, where X names the first font of the chain that has it.
Mathematics needs no help: unicode-math takes the glyph from Libertinus Math.
"""

from __future__ import annotations

import functools
import glob
import os
import re
import subprocess
import tempfile

# the fonts the text uses, and the chain of fallbacks with their letters in tex/math3.sty
TEXT_FONTS = ["LibertinusSerif-Regular.otf", "LibertinusSerif-Italic.otf", "LibertinusSerif-Bold.otf",
              "LibertinusSans-Regular.otf", "LibertinusSans-Bold.otf", "DejaVuSansMono.ttf"]
CHAIN = [("F", "LibertinusSerif-Regular.otf"), ("A", "LibertinusMath-Regular.otf"), ("B", "DejaVuSansMono.ttf"),
         ("C", "STIXTwoMath-Regular.otf"), ("D", "FreeSerif.otf"), ("E", "FandolSong-Regular.otf"),
         ("G", "UnBatang.ttf"), ("H", "DejaVuSans.ttf")]

# letters that no font of the chain has, with LaTeX that draws a glyph of the same look. Mathlib writes the orthogonal
# complement Kᗮ with U+15EE (CANADIAN SYLLABICS CARRIER P): a raised up tack ⊥ in one cell of the mono font.
# The Japanese long vowel mark ー (U+30FC, in パーセント, S6) is a full-width bar: the em dash of FandolSong, a
# Chinese font, has the same look. The PDF outline keeps the letter.
LOOKALIKE = {
    "ᗮ": r"\texorpdfstring{\makebox[\fontcharwd\font77][l]{\textsuperscript{\mhbfbB{}⊥}}}{ᗮ}",
    "ー": r'\texorpdfstring{{\mhbfbE{}\symbol{"2014}}}{ー}',
}


def _cache_dirs():
    """The folders where tectonic keeps the files of its bundle. On Linux it follows $XDG_CACHE_HOME, and
    $TECTONIC_CACHE_DIR comes before all: a font looked for only in ~/.cache is missed under another XDG_CACHE_HOME,
    and the books then wrap other letters (\\mhbfb), so that their sources depend on what else filled ~/.cache."""
    pats = ["~/Library/Caches/TectonicProject.Tectonic/bundles/data/*/", "~/.cache/Tectonic/bundles/data/*/",
            "~/.cache/tectonic/bundles/data/*/"]
    if os.environ.get("XDG_CACHE_HOME"):
        pats[:0] = [os.path.join(os.environ["XDG_CACHE_HOME"], d, "bundles/data/*/") for d in ("Tectonic", "tectonic")]
    if os.environ.get("TECTONIC_CACHE_DIR"):
        pats.insert(0, os.path.join(os.environ["TECTONIC_CACHE_DIR"], "bundles/data/*/"))
    out = []
    for p in pats:
        out += glob.glob(os.path.expanduser(p))
    return out


def _find(name: str) -> str | None:
    for d in _cache_dirs():
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def ensure_fonts():
    """Make tectonic fetch every font of the chain into its cache, so that fontTools can read them."""
    names = sorted(set(TEXT_FONTS) | {f for _, f in CHAIN})
    if all(_find(n) for n in names):
        return
    body = "".join(rf"\newfontfamily\f{'abcdefghijklmnop'[i]}{{{n}}}" for i, n in enumerate(names))
    doc = r"\documentclass{article}\usepackage{fontspec}" + body + r"\begin{document}x\end{document}"
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "f.tex"), "w").write(doc)
        subprocess.run(["tectonic", "f.tex"], cwd=d, capture_output=True)


@functools.cache
def cmap(name: str) -> frozenset:
    from fontTools.ttLib import TTFont
    p = _find(name)
    if not p:
        return frozenset()
    return frozenset(TTFont(p, fontNumber=0).getBestCmap())


class Fallback:
    def __init__(self, keep: str = ""):
        """`keep`: letters that stay in the text font, though not every font of TEXT_FONTS has them."""
        ensure_fonts()
        self.common = set.intersection(*(set(cmap(f)) for f in TEXT_FONTS))
        self.common |= {ord(c) for c in keep if ord(c) in cmap(TEXT_FONTS[0])}
        self.memo: dict[str, str | None] = {}
        self.missing: dict[str, int] = {}

    def letter(self, c: str) -> str | None:
        if c in self.memo:
            return self.memo[c]
        o = ord(c)
        res = None
        if o >= 128 and o not in self.common and not (0x300 <= o <= 0x36F):
            for letter, f in CHAIN:
                if o in cmap(f):
                    res = letter
                    break
            else:
                self.missing[c] = self.missing.get(c, 0) + 1
        self.memo[c] = res
        return res

    # A scanner over pandoc's LaTeX: skip \( … \), \[ … \], math environments, \url{…} and \href{…}.
    # A delimiter preceded by a backslash is not one: in `\\[2ex]` the row break is followed by an option.
    _ENVS = r"(equation\*?|align\*?|gather\*?|multline\*?|displaymath|math)"
    _TOKEN = re.compile(r"(?<!\\)\\\(|(?<!\\)\\\)|(?<!\\)\\\[|(?<!\\)\\\]|\\begin\{" + _ENVS + r"\}"
                        r"|\\end\{" + _ENVS + r"\}|\\(?:url|href|label|hyperref\[)")

    def apply(self, s: str) -> str:
        out, i, n = [], 0, len(s)
        math = 0
        while i < n:
            m = self._TOKEN.search(s, i)
            j = m.start() if m else n
            seg = s[i:j]
            out.append(seg if math else self._wrap(seg))
            if not m:
                break
            tok = m.group(0)
            i = m.end()
            if tok in ("\\(", "\\[") or tok.startswith("\\begin"):
                math += 1
                out.append(tok)
            elif tok in ("\\)", "\\]") or tok.startswith("\\end"):
                math = max(0, math - 1)
                out.append(tok)
            elif tok.endswith("["):   # \hyperref[...]: copy the option as it is
                k = s.find("]", i)
                out.append(s[m.start():k + 1])
                i = k + 1
            elif i < n and s[i] == "{":   # \url{...}, \href{...}, \label{...}: copy the argument as it is
                k = _group_end(s, i)
                out.append(s[m.start():k + 1])
                i = k + 1
            else:
                out.append(tok)
        return "".join(out)

    def _wrap(self, seg: str) -> str:
        if seg.isascii():
            return seg
        buf = []
        for c in seg:
            if c in LOOKALIKE:
                buf.append(LOOKALIKE[c])
                continue
            L = self.letter(c) if ord(c) >= 128 else None
            buf.append(f"\\mhbfb{{{L}}}{{{c}}}" if L else c)
        return "".join(buf)


def _group_end(s: str, k: int) -> int:
    """The index of the brace that closes the group that opens at s[k]."""
    depth = 0
    for j in range(k, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    return len(s) - 1
