"""The labels of a figure in another language.

A figure program keeps its English labels. A translator adds a sidecar beside the translated text,
i18n/<folder>/figs/<code>/<program>.yaml, that maps each English label to its translation:

    # i18n/vi/figs/S11/s11-bal-equals-chain.yaml
    "true": "đúng"
    "false": "sai"
    "one line": "một dòng"

`mhb figs --lang vi` then draws a second picture of each figure of that program, <name>.vi.pdf and <name>.vi.svg in
.cache/figs/<code>/, next to the English one, with each label of the map replaced. The Vietnamese books and the
/vi/ pages of the site use it; a figure with no sidecar stays English. A label the map does not have stays English,
and `mhb check --lang vi` lists it (I006, a warning).

A label is the text of a TikZ node, without the font switches in front of it (\\small, \\itshape, ...): for
\\node[font=\\small] at (1,2) {\\itshape true}; the label is "true". A label that has no word outside its math ($x$,
(a), 7) needs no translation. A word inside the math in \\text{...} (or \\textrm, \\textit, \\textbf, \\mbox) or in
\\mathrm{...} counts as a word, as in $\\text{saddle}$ or $\\log_{10}\\,\\mathrm{off}$, but not an operator name
(rank, rref, tr, det, span, Re, ...) or a unit (km, cm, kg, ...), and in \\mathrm not a name with a capital
(Even) or a name with no vowel (hn). \\operatorname{...} is always an operator name. In a matplotlib figure, the
labels are the texts of the figure (titles, axis labels, legends, annotations) as it is saved.

The sidecar is read with all values as text, so true, no and 7 stay words, and the keys of the front matter of a
translated file (source, source_hash, translator, reviewed_by) may sit at the top of it. A figure label that is one
of these words is still a label: `source: mã nguồn` translates the label "source", while `source: figs/F4/x.py` is
the front matter (is_meta).

The alt text of a figure in the language is in the map `alt:` of the sidecar, from the name of the figure to its alt:

    alt:
      s2-tally-cars: "Năm vạch đếm ..."

The record of the picture of the language takes it (`mhb figs --lang vi`), and the pages and the EPUB of the language
use it. A figure that is not in the map keeps the English alt. A sidecar with no label, only `alt:`, draws no second
picture (the picture of the language would be the English one): the books of the language use the English picture
and read the alt from the sidecar when they are built (draws, figs.figure_alt). A name in `alt:` that is no figure of
the program is I007 of `mhb check --lang vi`, a fault.
"""

from __future__ import annotations

import contextlib
import os
import re

META = ("source", "source_hash", "translator", "reviewed_by")
NODE = re.compile(r"(?<![A-Za-z@])node\b")
LEAD = re.compile(r"\s*(?:\\(?:tiny|scriptsize|footnotesize|small|normalsize|large|Large|LARGE|huge|Huge|itshape|"
                  r"bfseries|sffamily|rmfamily|ttfamily|upshape|scshape|slshape|mdseries|em|strut|centering|"
                  r"color\{[^{}]*\})(?![A-Za-z])\s*)*")
MATH = re.compile(r"\$\$.*?\$\$|\$[^$]*\$|\\\(.*?\\\)", re.S)
WORD = re.compile(r"[^\W\d_]{2,}")


def sidecar(root: str, folder: str, program: str) -> str:
    """The sidecar of a figure program: figs/S11/x.py gives i18n/<folder>/figs/S11/x.yaml (absolute)."""
    rel = os.path.relpath(program, root).replace(os.sep, "/")
    return os.path.join(root, "i18n", folder, rel[:-3] + ".yaml")


def load(path: str) -> dict[str, str]:
    """The map of a sidecar: English label to its translation. An empty translation is no translation."""
    whole = data(path)
    return {norm(k): v.strip() for k, v in whole.items()
            if isinstance(v, str) and v.strip() and not is_meta(k, v.strip())}


def data(path: str) -> dict:
    """The whole sidecar, as read (all values text), or {} when there is none."""
    import yaml

    if not os.path.exists(path):
        return {}
    out = yaml.load(open(path, encoding="utf-8").read(), Loader=yaml.BaseLoader) or {}
    if not isinstance(out, dict):
        raise ValueError(f"{path}: a sidecar is a map of English labels to their translations")
    return out


def alts(path: str) -> dict[str, str]:
    """The map `alt:` of a sidecar: the name of a figure to its alt text in the language. An empty alt is no alt. A
    value that is no text stays in the map as "" (I007 of mhb check reports it)."""
    m = data(path).get("alt")
    if not isinstance(m, dict):
        return {}
    return {str(k).strip(): norm(v) if isinstance(v, str) else "" for k, v in m.items()}


def draws(path: str) -> bool:
    """Whether a sidecar makes a picture of the language: it has an entry for a label, and not only `alt:`."""
    whole = data(path)
    if not isinstance(whole.get("alt"), dict):
        return True
    return any(k != "alt" and isinstance(v, str) and v.strip() and not is_meta(k, v.strip()) for k, v in whole.items())


def is_meta(key: str, value: str) -> bool:
    """Whether an entry of a sidecar is a key of the front matter, not a label. A figure may have the label
    "source" (f4-ide-cache), so `source` is the front matter only when its value is a path (figs/F4/x.py), and
    `source_hash` only when its value is a hash."""
    if key == "source":
        return "/" in value or value.endswith((".py", ".md", ".yaml"))
    if key == "source_hash":
        return re.fullmatch(r"[0-9a-f]{6,64}", value) is not None
    return key in META


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip()


def is_text(label: str) -> bool:
    """A label with a word of two letters or more outside its math and its commands, or with a word in the text of
    its math (math_words)."""
    rest = MATH.sub(" ", label)
    rest = re.sub(r"\\[A-Za-z]+", " ", rest)
    return bool(WORD.search(rest)) or any(math_words(m.group(0)) for m in MATH.finditer(label))


# the names that \mathrm or \text set upright in a formula and that are not words to translate
OPERATORS = frozenset("""
    adj arccos arcsin arctan arg card cis col cond cos cosh cot coth csc curl deg det diag dim div exp gcd glb grad
    hom id im inf ker lcm lim liminf limsup ln lnot log lub max min mod nul null nullity op ord proj rank rk rot rref
    sec sgn sign sin sinh span sup supp tan tanh tr trace Var Cov Pr Re Im Hom Ker End Aut GL SL
    km cm mm nm kg mg ms min ml mL kWh Hz kHz dB mph kmh
    """.split())
TEXT_CMD = re.compile(r"\\(text|textrm|textit|textbf|textsf|texttt|textup|mbox|mathrm)\s*(?=\{)")
VOWEL = re.compile(r"[aeiouyAEIOUY]")


def math_words(math: str) -> list[str]:
    """The words of the text inside a formula: in \\text{...} and its kin, every word that is not an operator name
    or a unit; in \\mathrm{...}, only a word in small letters with a vowel (sweep, off), since \\mathrm also sets
    names upright (Even, hn, V)."""
    out = []
    for m in TEXT_CMD.finditer(math):
        end = _close(math, m.end(), "{", "}")
        if end < 0:
            continue
        inner = re.sub(r"\\[A-Za-z]+", " ", math[m.end() + 1:end - 1])
        for w in WORD.findall(inner):
            if w in OPERATORS:
                continue
            if m.group(1) == "mathrm" and not (w.islower() and VOWEL.search(w)):
                continue
            out.append(w)
    return out


# ------------------------------------------------------------------ TikZ
def _close(s: str, i: int, op: str, cl: str) -> int:
    """The index after the group that opens at s[i] (a bracket op), or -1."""
    depth = 0
    j = i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == op:
            depth += 1
        elif c == cl:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return -1


def bodies(tikz: str) -> list[tuple[int, int]]:
    """The spans of the texts of the nodes, inside their braces: \\node[o] (n) at (x,y) {text}, node[o] {text}."""
    out = []
    for m in NODE.finditer(tikz):
        i = m.end()
        while i < len(tikz):
            while i < len(tikz) and tikz[i] in " \t\n":
                i += 1
            if i >= len(tikz):
                break
            c = tikz[i]
            if c in "[(":
                i = _close(tikz, i, c, "]" if c == "[" else ")")
                if i < 0:
                    break
            elif tikz.startswith("at", i) and not tikz[i + 2:i + 3].isalpha():
                i += 2
            elif c == "{":
                j = _close(tikz, i, "{", "}")
                if j > 0:
                    out.append((i + 1, j - 1))
                break
            else:
                break
    return out


def parts(body: str) -> tuple[str, str, str]:
    """The text of a node as (before, label, after): the font switches and outer braces stay round the label."""
    pre, post = "", ""
    while True:
        lead = LEAD.match(body).group(0)
        if lead:
            pre += lead
            body = body[len(lead):]
        stripped = body.rstrip()
        if stripped.startswith("{") and _close(stripped, 0, "{", "}") == len(stripped):
            pre += "{"
            post = "}" + body[len(stripped):] + post
            body = stripped[1:-1]
            continue
        break
    label = body.strip()
    if label:
        start = body.index(label)
        pre += body[:start]
        post = body[start + len(label):] + post
    return pre, label, post


def labels(tikz: str, words: dict[str, str] | None = None) -> list[str]:
    """The labels of a TikZ picture that need a translation, each once, in the order of the picture. A label that is
    a key of the map `words` counts too, even when is_text does not accept it (a single letter as h, t, o)."""
    out: dict[str, None] = {}
    for a, b in bodies(tikz):
        label = norm(parts(tikz[a:b])[1])
        if label and (is_text(label) or label in (words or {})):
            out.setdefault(label, None)
    return list(out)


def translate(tikz: str, words: dict[str, str]) -> str:
    """The TikZ picture with each label of the map in its translation."""
    for a, b in reversed(bodies(tikz)):
        pre, label, post = parts(tikz[a:b])
        new = words.get(norm(label))
        if new:
            tikz = tikz[:a] + pre + new + post + tikz[b:]
    return tikz


# ------------------------------------------------------------------ matplotlib
def _texts(fig):
    from matplotlib.text import Text

    return [t for t in fig.findobj(Text) if t.get_text().strip()]


@contextlib.contextmanager
def matplotlib_labels(words: dict[str, str], found: list[str]):
    """While it is open, a matplotlib figure that is saved has the labels of the map in their translation, and
    `found` gets the labels that need one: those that is_text accepts and those that are keys of the map."""
    try:
        from matplotlib.figure import Figure
    except ImportError:          # a draw() program without matplotlib: its labels stay as they are
        yield
        return
    save = Figure.savefig

    def savefig(self, *args, **kw):
        for t in _texts(self):
            label = norm(t.get_text())
            if not is_text(label) and label not in words:
                continue
            if label not in found:
                found.append(label)
            if words.get(label):
                t.set_text(words[label])
        return save(self, *args, **kw)

    Figure.savefig = savefig
    try:
        yield
    finally:
        Figure.savefig = save
