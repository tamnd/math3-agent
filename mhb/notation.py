"""The notation of a volume: the appendix "Notation" and the check of the symbols.

Each summary file of a chapter has a table with the columns Symbol, Meaning and Section:

    | Symbol | Meaning | Section |
    | --- | --- | --- |
    | $\\operatorname{rank} A$ | the rank of a matrix $A$ | @sec:rank |

The build collects the tables of all chapters of a volume into the appendix "Notation", after the chapters and the
appendices. A row of the appendix is a row of a table, as the writer wrote it. The rows are grouped as Latin letters,
Greek letters and other symbols, by the first letter of the first symbol of the row, and each row gives the chapter
where it first appears, with a link to its section. A row that comes again in a later chapter with the same symbols
and the same meaning is left out.

A cell of the column Symbol can hold more than one symbol: `$\\mathbf{p}$, $\\mathbf{d}$`, `$D, k, h$` or the words
`In, On, Out`. The check splits it into its symbols. A symbol is the text of its mathematics with the spaces left
out, with `\\ldots` and `\\cdots` read as `\\dots` and `\\boldsymbol` as `\\mathbf`, and with its arguments replaced by
a dot: $B_{i,n}(t)$ and $B_{i,n}(u)$ are the same symbol, and $w(t)$ is not the symbol $w$. A list with dots, as
$\\mathbf{P}_0, \\dots, \\mathbf{P}_n$, is one symbol. In $U = (u_0, \\dots, u_m)$ the symbol is $U$, and a part such as
$t \\in [0, 1]$ only qualifies the symbol before it.

The meaning of a symbol. A row with one symbol gives it the whole meaning. A row with more symbols gives each symbol
its part of the meaning when the meaning is a list with one part for each symbol: "the focal distance and the
eccentricity of a conic" gives $c$ "the focal distance of a conic" and $e$ "the eccentricity of a conic". Symbols
that differ only in their index, as $\\mathbf{n}_1$, $\\mathbf{n}_2$, share the whole meaning. A part that starts with
"its" or "their" names a thing of another symbol ("its unit vector"), and a row that does not split is not compared:
the check does not guess.

Two meanings of one symbol are the same when they say the same thing in other words. The check compares the words of
the two meanings that carry the content (it leaves out the mathematics, the articles and the other small words, and
reads a plural as the singular). The meanings are the same when the words of one are all in the other, when they
start with the same word or have the same head word (the last word before "of", "in", "from" ...) that is not a
general word such as "number" or "point", or when at least two thirds of the words of the shorter one are in the
longer one. So "the multiplicity of a root" and "the index of a subgroup" are two meanings of $m$, and "the normal
of a plane" and "the unit normal" are one meaning of $\\mathbf{n}$.

What the check reports (`clashes`):

- a symbol with two meanings in one chapter;
- a symbol other than a plain letter with two meanings in the volume. A plain letter ($c$, $D$, $\\lambda$) is a
  short-lived name, and the table of each chapter says what it means there: $c$ can be a focal distance in one
  chapter and the speed of light in the next;
"""

from __future__ import annotations

import functools
import os
import re
from dataclasses import dataclass, field

import yaml

from . import yamlio
from .concepts import DOUBLE, DOUBLE_HINT
from .md import _FENCE, _flip, label_id
from .paths import asset

_HEADER = re.compile(r"^\|\s*Symbol\s*\|\s*Meaning\s*\|\s*Section\s*\|\s*$")
_HEADER3 = re.compile(r"^\|(?:[^|\n]*\|){3}\s*$")
_RULE = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+\s*$")
_SECREF = re.compile(r"@(sec:[A-Za-z0-9_-]*[A-Za-z0-9])")


@dataclass
class Row:
    """One row of a symbol table."""
    cell: str             # the text of the cell Symbol
    meaning: str
    refs: list[str]       # the keys sec:... of the cell Section
    chapter: str = ""     # the number of the chapter: 2.3, or A
    anchor: str = ""      # the anchor of the chapter: v2-c3, or v2-app-a
    order: int = 0        # the place of the row in the volume
    path: str = ""        # the file of the row
    line: int = 0         # its line in the file
    symbols: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return " ".join(self.symbols) or norm_text(self.cell)


def _cells(ln: str) -> list[str]:
    """The cells of a row of a pipe table; `\\|` is a bar in a cell. Inline math $...$ and code are one piece each, as
    pandoc reads them: a bar in them does not end the cell, and `\\|` in math stays the TeX of a double bar."""
    s = ln.strip()
    if s.startswith("|"):
        s = s[1:]
    cells, cur, i = [], "", 0
    while i < len(s):
        m = _ATOM.match(s, i)
        if m:
            cur += m.group(0)
            i = m.end()
        elif s.startswith("\\|", i):
            cur += "|"
            i += 2
        elif s[i] == "|":
            cells.append(cur)
            cur, i = "", i + 1
        else:
            cur += s[i]
            i += 1
    if cur.strip() or not cells:
        cells.append(cur)
    return [c.strip() for c in cells]


# a piece that a bar does not split: code, or inline math as pandoc reads it (no space after the opening $, none
# before the closing $)
_ATOM = re.compile(r"`[^`]*`|(?<![\\$])\$(?=[^\s$])(?:\\.|[^$\\])*?(?<=[^\s\\])\$(?!\d)|\\\$")


def tables(md: str, translated: bool = False) -> list[tuple[int, str, str, list[str]]]:
    """The rows of the symbol tables of a text: (line number from 1, symbol cell, meaning, section keys). The header
    of a symbol table is | Symbol | Meaning | Section |; in a translated file (`translated`) it is in the language,
    so a table of three columns whose third column refers to sections is one too."""
    out = []
    lines = md.split("\n")
    fence = None
    i = 0
    while i < len(lines):
        ln = lines[i]
        if _FENCE.match(ln):
            fence = _flip(fence, ln)
        elif not fence and (_HEADER.match(ln) or (translated and _HEADER3.match(ln) and _refers(lines, i + 2))) \
                and i + 1 < len(lines) and _RULE.match(lines[i + 1]):
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                c = _cells(lines[j])
                if len(c) >= 3 and c[0]:
                    out.append((j + 1, c[0], c[1], _SECREF.findall(c[2])))
                j += 1
            i = j
            continue
        i += 1
    return out


def _refers(lines: list[str], j: int) -> bool:
    """The rows of the table from line j refer to a section in their third column."""
    while j < len(lines) and lines[j].lstrip().startswith("|"):
        c = _cells(lines[j])
        if len(c) >= 3 and _SECREF.search(c[2]):
            return True
        j += 1
    return False


# ------------------------------------------------------------------ symbols
_MATH = re.compile(r"\$([^$]+)\$")
_CODE = re.compile(r"`([^`]+)`")
_OPEN, _CLOSE = "{([", "})]"


def _top_split(s: str, sep: str) -> list[str]:
    """Split a formula at the separator where it is outside all braces, parentheses and brackets."""
    parts, depth, cur, i = [], 0, "", 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            m = re.match(r"\\(?:[A-Za-z]+|.)", s[i:])
            word = m.group(0)
            if word in (r"\langle", r"\lvert", r"\lVert", r"\left", r"\{", r"\lbrace", r"\lfloor", r"\lceil"):
                depth += 1
            elif word in (r"\rangle", r"\rvert", r"\rVert", r"\right", r"\}", r"\rbrace", r"\rfloor", r"\rceil"):
                depth -= 1
            cur += word
            i += len(word)
            continue
        if c in _OPEN:
            depth += 1
        elif c in _CLOSE:
            depth -= 1
        if depth == 0 and s.startswith(sep, i):
            parts.append(cur)
            cur = ""
            i += len(sep)
            continue
        cur += c
        i += 1
    parts.append(cur)
    return parts


def norm_math(s: str) -> str:
    """The normal form of one symbol in mathematics."""
    s = re.sub(r"\\[,;:!]|\\quad|\\qquad|~", "", s)
    s = re.sub(r"\\(?:ldots|cdots|dotsc|dotsb)(?![A-Za-z])", r"\\dots", s)
    s = re.sub(r"\\(?:boldsymbol|bm|symbf)(?![A-Za-z])", r"\\mathbf", s)
    # a bar: \lvert x \rvert, \vert and \mid are |x| (a table writes them so, see S011), and \lVert, \Vert are \|
    s = re.sub(r"\\(?:[lr]?vert|mid)(?![A-Za-z])", "|", s)
    s = re.sub(r"\\[lr]?Vert(?![A-Za-z])", r"\\|", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"([_^])\{(\\?[A-Za-z0-9]+)\}", r"\1\2", s)   # x_{i} is x_i
    # the arguments of a function: B_{i,n}(t) is B_{i,n}(·)
    s = re.sub(r"(?<=[A-Za-z0-9}'])\((?:[^()]|\([^()]*\))*\)$", "(·)", s)
    return s


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


_BARE = re.compile(r"\\[A-Za-z]+|\\?[^\sA-Za-z0-9{}\\$]")     # one sign or one command: <, =, \le, \cdot


def symbols(cell: str) -> list[str]:
    """The symbols of a cell of the column Symbol, in normal form."""
    out: list[str] = []
    rest = cell
    for m in _MATH.finditer(cell):
        body = m.group(1).strip()
        if re.search(r"\\dots|\\ldots|\\cdots", body) and "=" not in body:
            out.append(norm_math(body))
            continue
        for part in (p for q in _top_split(body, ";") for p in _top_split(q, ",")):
            part = part.strip()
            if not part:
                continue
            if _BARE.fullmatch(part):
                out.append(part)      # a sign on its own, as $<$ or $\\le$, is the symbol of the row
                continue
            if re.search(r"\\in(?![A-Za-z])|\\subset|\\le(?![A-Za-z])|\\ge(?![A-Za-z])|<|>", part):
                continue      # t \in [0, 1] qualifies the symbol before it
            left = _top_split(part, "=")[0].strip()
            if left:
                out.append(norm_math(left))
    rest = _MATH.sub(" ", rest)
    for m in _CODE.finditer(rest):
        out.append("`" + m.group(1).strip() + "`")
    rest = _CODE.sub(" ", rest)
    for w in re.split(r",|\band\b", rest):
        w = norm_text(w)
        if w:
            out.append(w)
    return [s for s in out if s and s != r"\dots" and (re.search(r"[A-Za-z0-9]", s) or _BARE.fullmatch(s))]


# ------------------------------------------------------------------ meanings
_STOP = set("""a an the of and or with its their his her in on at to by for from that which who is are be as each
one two three any all this these those it them into onto over under about its own than then so not no
such either both between after before when where whose what how per also only some""".split())
# words that start many meanings and so say little on their own
_GENERAL = set("""number count point value function set index vector matrix parameter size length distance
angle sum list map part kind pair element entry first last new given""".split())
_IRREGULAR = {"vertices": "vertex", "matrices": "matrix", "indices": "index", "radii": "radius", "axes": "axis",
              "counts": "number", "count": "number", "numbers": "number", "abscissae": "abscissa",
              "polyhedra": "polyhedron", "simplices": "simplex", "bases": "basis", "genera": "genus"}


def _stem(w: str) -> str:
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("ches", "shes", "sses", "xes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def words(meaning: str) -> list[str]:
    """The words of a meaning that carry its content, in order."""
    t = _MATH.sub(" ", meaning)
    t = _CODE.sub(" ", t)
    t = re.sub(r"@[a-z]+:[A-Za-z0-9_-]+", " ", t)
    out = []
    for w in re.findall(r"[^\W\d_][\w'-]*", t.lower()):
        w = w.strip("'-")
        if w and w not in _STOP:
            out.append(_stem(w))
    return out


def same_meaning(a: str, b: str) -> bool:
    """Do the two meanings say the same thing (see the docstring of the module)?"""
    if norm_text(a).lower() == norm_text(b).lower():
        return True
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return True       # nothing to compare: no warning
    sa, sb = set(wa), set(wb)
    if sa <= sb or sb <= sa:
        return True
    if wa[0] == wb[0] and wa[0] not in _GENERAL:
        return True
    ha, hb = _head(a), _head(b)
    if ha and ha == hb and ha not in _GENERAL:
        return True       # "the normal of a plane" and "the unit normal"
    return len(sa & sb) / min(len(sa), len(sb)) >= 2 / 3


_PREP = re.compile(r"\b(?:of|from|to|in|on|at|along|between|with|for|that|which|whose|where|by|above|below|around|"
                   r"toward|towards|through|over|under|across|per|or|and)\b|[,;:($]")


def _head(meaning: str) -> str:
    """The head word of a meaning, the last word before the first preposition: "normal" in "the outward normal of a
    face"."""
    t = _PREP.split(norm_text(meaning).lower(), 1)[0]
    w = re.findall(r"[a-z]+", t)
    return _stem(w[-1]) if w else ""


# ------------------------------------------------------------------ a volume
def _english_has_table(f) -> bool:
    """The English file that the translated file `f` translates has a symbol table. A translated header cannot be
    told from the header of another table of three columns whose third column refers to sections, as the table
    | Fact | Label | Section | of S16; only a translation of a symbol table is one. True when the English file
    cannot be read."""
    root = f.path[: len(f.path) - len(f.rel)] if f.path.replace(os.sep, "/").endswith(f.rel) else ""
    try:
        with open(os.path.join(root, f.source), encoding="utf-8") as g:
            return bool(tables(g.read()))
    except OSError:
        return True


def collect(volume) -> list[Row]:
    """The rows of the symbol tables of the summaries of the chapters of a volume, in the order of the volume."""
    rows: list[Row] = []
    for ch in volume.chapters:
        f = ch.summary
        if f is None:
            continue
        if f.source and not _english_has_table(f):
            continue
        for line, cell, meaning, refs in tables(f.body, bool(f.source)):
            rows.append(Row(cell, meaning, refs, str(ch.num), label_id(f"sec:{ch.slug}"), len(rows), f.rel,
                            line + f.line0 - 1, symbols(cell)))
    return rows


def _top_parts(meaning: str, sep: str) -> list[str]:
    """Split a meaning at a separator outside mathematics, code, parentheses and brackets."""
    held: list[str] = []
    t = re.sub(r"\$[^$]*\$|`[^`]*`", lambda m: held.append(m.group(0)) or f"\x00{len(held) - 1}\x00", meaning)
    parts = _top_split(t, sep)
    return [re.sub(r"\x00(\d+)\x00", lambda m: held[int(m[1])], p) for p in parts]


def _parts(text: str) -> list[str]:
    """The parts of a meaning that is a list: "the numbers of vertices, edges and faces" gives "the numbers of
    vertices", "the numbers of edges" and "the numbers of faces". A short later part without an article of its own
    gets the head of the first part ("the numbers of")."""
    parts = []
    for a in _top_parts(text, ", "):
        parts += _top_parts(a, " and ")
    parts = [re.sub(r"^(?:and|or)\s+", "", p.strip()) for p in parts if p.strip()]
    head = re.match(r"^(.*? of )", parts[0]) if parts else None
    if head:
        for i in range(1, len(parts)):
            p = parts[i]
            if any(re.match(r"(?:its|their)\b", q) for q in parts[:i]):
                break
            if p.startswith("of "):
                parts[i] = head.group(1) + p[3:]        # "the numbers of mechanisms and of states"
            elif len(p.split()) <= 2 and " of " not in f" {p} " and not re.match(r"(?:the|its|their|\$)", p):
                parts[i] = head.group(1) + p
    return parts


def meanings(row: Row) -> list[tuple[str, str, bool]]:
    """The meaning of each symbol of a row: (symbol, meaning, aligned). A row with one symbol gives its symbol the
    whole meaning. A row with more symbols gives each symbol its part of the meaning when the meaning is a list of as
    many parts ("the focal distance and the eccentricity of a conic" for $c$, $e$); otherwise each symbol gets the
    whole meaning, not aligned."""
    syms = list(dict.fromkeys(row.symbols))
    if len(syms) <= 1 or _family(syms):
        return [(s, row.meaning, True) for s in syms]
    for cut in (None, ";", ", with ", ", whose ", ", where ", ": "):
        t = _top_parts(row.meaning, cut)[0] if cut else row.meaning
        cands = [t]
        if not cut:
            head, _, tail = t.partition(": ")
            if tail:
                cands.append(head)
                if "$" not in head:
                    cands.append(tail)       # "numbers: a radius, a parameter, a count, an angle"
        for cand in cands:
            parts = _parts(cand)
            if len(parts) == len(syms) + 1 and re.match(r"(?:or|and)?\s*(?:their|its)\b", parts[-1]):
                parts = [f"{p}, {parts[-1]}" for p in parts[:-1]]    # "a face, an edge, ..., or their counts"
            if len(parts) == len(syms):
                return [(s, p, ok) for s, (p, ok) in zip(syms, _own(_complete(parts)), strict=False)]
    return [(s, row.meaning, False) for s in syms]


def _family(syms: list[str]) -> bool:
    r"""Symbols that differ only in their indices, as $\mathbf{n}_1$, $\mathbf{n}_2$."""
    return len({re.sub(r"[_^].*$|\(·\)$", "", s) for s in syms}) == 1


def _complete(parts: list[str]) -> list[str]:
    """Give the short parts of a list the words they share with the last part: "the mean and the Gaussian curvature"
    gives "the mean curvature"; "the parametric form and the implicit function of a surface" gives "the parametric
    form of a surface"."""
    last = parts[-1].split()
    out = []
    for p in parts[:-1]:
        w = p.split()
        if (len(w) == 2 and w[0] in ("the", "a", "an") and len(last) >= 3 and last[0] == w[0]
                and " of " not in parts[-1]):
            p = f"{p} {' '.join(last[2:])}"
        elif (len(parts) == 2 and " of " in parts[-1] and " of " not in p and len(w) <= 3
              and not re.match(r"(?:its|their)\b", p)):
            p = f"{p} of {parts[-1].split(' of ', 1)[1]}"
        out.append(p)
    return out + [parts[-1]]


def _own(parts: list[str]) -> list[tuple[str, bool]]:
    """Mark the parts that name a thing of their own. A part that starts with "its" or "their" names a thing of
    another symbol ("its unit vector"), and so do the short parts after it ("its axes to the right, up and
    forward")."""
    out, rel = [], False
    for p in parts:
        if re.match(r"(?:its|their)\b", p):
            rel = True
        elif re.search(r"\b(?:it|its|their|them)\b", p):
            out.append((p, False))      # "an estimate of it"
            continue
        elif re.match(r"(?:the|a|an)\b|\$", p):
            rel = False
        out.append((p, not rel))
    return out


def _lax(a: str, b: str) -> bool:
    """Two meanings of which one is not aligned to the symbol: the same when they share a word that is not a general
    word, or when one has no words to compare."""
    wa, wb = set(words(a)), set(words(b))
    if not wa or not wb:
        return True
    return bool((wa & wb) - _GENERAL) or wa <= wb or wb <= wa


@dataclass
class Use:
    """One meaning of a symbol: the row and the part of its meaning."""
    meaning: str
    row: Row
    aligned: bool = True


def _same(a: Use, b: Use) -> bool:
    if a.aligned and b.aligned:
        return same_meaning(a.meaning, b.meaning)
    return _lax(a.meaning, b.meaning)


def senses(rows: list[Row]) -> dict[str, list[list[Use]]]:
    """The meanings of each symbol of the rows, in classes of the same meaning, in the order of the rows."""
    out: dict[str, list[list[Use]]] = {}
    for r in rows:
        for s, m, al in meanings(r):
            u = Use(m, r, al)
            classes = out.setdefault(s, [])
            for c in classes:
                if any(_same(u, x) for x in c):
                    c.append(u)
                    break
            else:
                classes.append([u])
    return out


_GREEK = ("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho "
          "varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon "
          "Phi Psi Omega ell").split()
_PLAIN = re.compile(r"^(?:[A-Za-z]|\\(?:" + "|".join(_GREEK) + r"))$")


def plain(symbol: str) -> bool:
    """A plain letter: one Latin or Greek letter with no bold, index or argument, as $c$, $D$ or $\\lambda$."""
    return bool(_PLAIN.match(symbol))


# The kinds of the general meanings of the shared notation ("a point", "a vector", "a matrix"): a later
# meaning fits the shared one when it names a thing of the same kind ("the vertex" for $\mathbf{p}$, "the outward
# normal" for $\mathbf{n}$).
_KINDS = {
    "point": "point vertex centre center foot corner end start origin midpoint apex eye contact position site pole "
             "focus",
    "vector": "vector direction normal tangent axis binormal derivative velocity gradient ruling offset displacement "
              "difference",
    "matrix": "matrix transform map rotation jacobian hessian",
    "curve": "curve line circle arc conic ellipse path spine rail boundary",
    "surface": "surface patch plane sphere cylinder cone torus",
}
_KIND = {k: {_stem(w) for w in ws.split()} for k, ws in _KINDS.items()}


def _fits(meaning: str, base: str) -> bool:
    """A meaning that fits a shared meaning: the same meaning, or a thing of the same kind."""
    if same_meaning(meaning, base):
        return True
    wm, wb = set(words(meaning)), set(words(base))
    return any(wb & kind and wm & kind for kind in _KIND.values())


def clashes(rows: list[Row], base: list[Row] | None = None) -> dict[str, list[Use]]:
    """The symbols with two meanings, each with the first use of each meaning:

    - a symbol with two meanings in one chapter;
    - a symbol other than a plain letter with two meanings in the volume (a plain letter is a short-lived name: the
      table of each chapter says what it means there);
    - with `base`, the shared rows, a symbol other than a plain letter whose meaning in the volume does not fit the
      shared one. Its list starts with the shared use.

    Only meanings that belong to the symbol count: the meaning of a row with one symbol, or the part of the meaning
    of a row with more symbols. A row whose meaning does not split into one part for each symbol is not compared."""
    known = {s: [u for c in cl for u in c] for s, cl in senses(base or []).items()}
    out = {}
    for s, classes in senses(rows).items():
        classes = [k for k in ([u for u in c if u.aligned] for c in classes) if k]
        firsts = []
        if plain(s):
            for chap in dict.fromkeys(u.row.chapter for c in classes for u in c):
                local = [c for c in classes if any(u.row.chapter == chap for u in c)]
                if len(local) > 1:
                    firsts = [next(u for u in c if u.row.chapter == chap) for c in local]
                    break
        else:
            firsts = [c[0] for c in classes]
            shared = [u for u in known.get(s, []) if u.aligned]
            if shared:
                odd = [c[0] for c in classes if not any(_fits(x.meaning, b.meaning) for b in shared for x in c)]
                if odd:
                    firsts = [shared[0]] + (firsts if len(firsts) > 1 else odd)
        if len(firsts) > 1:
            out[s] = firsts
    return out


# ------------------------------------------------------------------ the appendix
GROUPS = ("latin", "greek", "other")
_DECOR = re.compile(r"\\(?:mathbf|mathcal|mathbb|mathrm|mathsf|mathit|mathfrak|operatorname|bar|hat|tilde|overline|"
                    r"widehat|widetilde|vec|dot|ddot|check|breve)\b|[{}\s]")


def sort_key(row: Row) -> tuple[int, tuple]:
    """The group of a row (0 Latin, 1 Greek, 2 other) and its place in the group: by the first letter of its first
    symbol, a small letter before the capital, a plain letter before a decorated one. The script $\\ell$ sorts as l."""
    first = row.symbols[0] if row.symbols else norm_text(row.cell)
    bare = _DECOR.sub("", first)
    decorated = bare != first
    if row.cell.lstrip().startswith("`"):
        return 2, (first.lower(), first)
    if re.match(r"\\ell(?![A-Za-z])", bare):
        bare = "l" + bare[4:]
    m = re.match(r"\\(" + "|".join(_GREEK) + r")(?![A-Za-z])", bare)
    if m:
        g = m.group(1)
        low = g.lower()
        return 1, (_GREEK.index(low) if low in _GREEK else len(_GREEK), g != low, decorated, first)
    if bare[:1].isascii() and bare[:1].isalpha():
        c = bare[0]
        return 0, (c.lower(), c.isupper(), decorated, len(bare), first)
    return 2, (first, )


def entries(rows: list[Row], shared: list[Row] | None = None) -> list[tuple[Row, bool]]:
    """The rows of the appendix, in the order of the groups, each with True when it comes from `shared`, the rows that
    all volumes share.

    A shared row is listed once when the volume uses one of its symbols with its meaning. A row of the volume whose
    symbols all have the shared meaning is then left out, and so is a row that an earlier row of the volume gives with
    the same symbols and the same meaning."""
    known: dict[str, list[str]] = {}
    for r in shared or []:
        for sym, m, ok in meanings(r):
            if ok:
                known.setdefault(sym, []).append(m)
    used: set[str] = set()
    kept: list[Row] = []
    for r in rows:
        ms = meanings(r)
        fit = [sym for sym, m, ok in ms if sym in known and any((_fits if ok else _lax)(m, b) for b in known[sym])]
        used.update(fit)
        if ms and len(fit) == len(ms):
            continue
        if any(k.key == r.key and same_meaning(k.meaning, r.meaning) for k in kept):
            continue
        kept.append(r)
    out = [(r, True) for r in shared or [] if any(sym in used for sym in r.symbols)]
    out += [(r, False) for r in kept]
    return sorted(out, key=lambda e: sort_key(e[0]))


def _cell(s: str) -> str:
    """A cell for a pipe table: a bar outside math and code as `\\|`. Pandoc reads math and code as one piece, and
    keeps a `\\|` in them as it is (in math the TeX of a double bar), so a bar there stays."""
    out, i = "", 0
    while i < len(s):
        m = _ATOM.match(s, i)
        if m:
            out += m.group(0)
            i = m.end()
        else:
            out += "\\|" if s[i] == "|" else s[i]
            i += 1
    return out


def appendix(rows: list[Row], shared: list[Row] | None, inline, link, s) -> str:
    """The Markdown of the appendix "Notation" of a volume. `inline` converts a cell of the source; `link(row)` gives
    the anchor of the section where the row is defined; `s` gives the fixed words."""
    es = entries(rows, shared)
    if not es:
        return ""
    out = [f"# {s('notation.title')} {{#notation}}\n", s("notation.intro") + "\n"]
    groups: dict[int, list[tuple[Row, bool]]] = {}
    for e in es:
        groups.setdefault(sort_key(e[0])[0], []).append(e)
    for g, items in sorted(groups.items()):
        name = GROUPS[g]
        out.append(f"## {s('notation.' + name)} {{#notation-{name} .unnumbered}}\n")
        lines = [f"| {s('notation.symbol')} | {s('notation.meaning')} | {s('notation.chapter')} |",
                 "| :--- | :-------------- | :--- |"]
        for r, base in items:
            where = r.chapter if base else f"[{r.chapter}](#{link(r)})"
            lines.append(f"| {_cell(inline(r.cell))} | {_cell(inline(r.meaning))} | {where} |")
        out.append("\n".join(lines) + "\n")
    return "\n".join(out)


# ------------------------------------------------------------------ the registry
# notation/registry.yaml lists each symbol of the series once:
#
#     - latex: '\mathbb{N}'
#       macro: '\N'
#       meaning: the natural numbers
#       concept: natural-number
#       volume: P1
#     - latex: '\lvert #1 \rvert'
#       macro: '\abs'
#       args: 1
#       meaning: the absolute value of a number
#       volume: P2
#     - latex: 'e'
#       meaning: the base of the natural logarithm
#       volume: P4
#       local:
#         - scope: A1/05-eigenvalues
#           meaning: an eigenvector
#
# `latex` is the symbol, and with `args` the body of its macro, where #1 is the first argument. A dot can stand for
# an argument instead, as `\operatorname{rank} .` or `\mathbf{.}`: a macro then takes one argument for each dot, and
# a symbol of a table such as $\mathbf{v}$ matches the general form. `macro` is the command that the text writes;
# the build replaces it by `latex` in the Markdown, so that the PDF and the MathML of the EPUB both show the same
# thing. A macro that is a command of LaTeX (`\le` for `\le`), the symbol as the text writes it (`\{ \}` for
# `\{ . \}`), or a command inside the LaTeX (`\leftarrow` for `. \leftarrow .`) only names the symbol. A command that
# LaTeX or KaTeX knows (site/katex-commands.txt) with another body is a fault (S003): the build would change it in
# every book. A scope of `local` is a volume code or a chapter (CODE/NN-folder), where the
# symbol has another meaning: a plain letter often does. The file is this list, or a map whose key `symbols` holds it.
REG_FIELDS = {"latex", "macro", "args", "meaning", "concept", "volume", "local"}
_MACRO = re.compile(r"^\\[A-Za-z]+$")
_DOT = re.compile(r"(\{\.\}|(?<![0-9\\])\.(?![0-9]))")   # a dot that stands for an argument: \mathbf{.}, |.|


def _paired(text: str, group: bool = False) -> bool:
    """The braces of a text come in pairs, and none closes before it opens. With `group`, a text that opens with a
    brace is one group `{...}`: its first brace closes at its end."""
    text = text.replace("\\{", "").replace("\\}", "")
    group = group and text.startswith("{")
    depth = 0
    for k, c in enumerate(text):
        depth += (c == "{") - (c == "}")
        if depth < 0 or (group and depth == 0 and k < len(text) - 1):
            return False
    return depth == 0


def _fits(parts: list[str], sym: str) -> bool:
    """`sym` is the form of `parts`, fixed texts and dots in turn, with braces in pairs in each argument."""
    if len(parts) == 1:
        return sym == parts[0]
    if not sym.startswith(parts[0]):
        return False
    rest, dot = sym[len(parts[0]):], parts[1]
    return any(_paired(rest[:k], dot == "{.}") and _fits(parts[2:], rest[k:]) for k in range(1, len(rest) + 1))


@functools.cache
def known_commands() -> dict[str, str]:
    """The commands that KaTeX knows (site/katex-commands.txt, from the KaTeX of the site), each with its body when
    KaTeX defines it as a plain macro, else "". KaTeX takes the math commands of LaTeX and of amsmath, so this is also
    the list of LaTeX for the registry."""
    out = {}
    with open(asset("site", "katex-commands.txt"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("\\"):
                name, _, body = line.rstrip("\n").partition("\t")
                out[name] = body
    return out


_SCOPE = re.compile(r"^[A-Z][0-9]+(?:/[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*)?$")


@dataclass
class Symbol:
    latex: str
    meaning: str
    volume: str
    concept: str = ""
    macro: str = ""
    args: int = 0
    local: dict[str, str] = field(default_factory=dict)    # scope: meaning
    path: str = ""
    line: int = 0
    body: str = ""         # the LaTeX that replaces the macro, with #1 for the first argument; `latex` when empty

    @property
    def keys(self) -> list[str]:
        """The normal forms under which a symbol of a table finds this entry."""
        out = [norm_math(self.macro)] if self.macro else []
        if not self.args:
            out.append(norm_math(self.latex))
        return out

    def meaning_in(self, volume: str, chapter_key: str) -> str:
        return self.local.get(chapter_key) or self.local.get(volume) or self.meaning

    @property
    def names(self) -> bool:
        """The macro only names the symbol: it is the LaTeX itself (`\\le` for `\\le`), the LaTeX without its dots
        (`\\{ \\}` for `\\{ . \\}`, `\\mathbf` for `\\mathbf{.}`), or a command that the LaTeX holds (`\\leftarrow` for
        `. \\leftarrow .`, `\\Pr` for `\\Pr[.]`). A replacement by `latex` would put the macro back in each time."""
        m = norm_math(self.macro)
        if m in (norm_math(self.latex), norm_math(_DOT.sub("", self.latex))):
            return True
        at = self.latex.find(self.macro) if self.macro else -1
        while at >= 0:
            end = at + len(self.macro)
            if not self.latex[end:end + 1].isalpha():
                return True
            at = self.latex.find(self.macro, at + 1)
        return False

    @property
    def clash(self) -> bool:
        """The macro is a command that LaTeX or KaTeX knows, and the registry gives it another body: `\\deg` for
        `\\operatorname{degree}`. The same body, as `\\N` for `\\mathbb{N}` in KaTeX, is no clash."""
        if not _MACRO.match(self.macro) or self.names or self.macro not in known_commands():
            return False
        body = known_commands()[self.macro]
        return not body or norm_math(body) != norm_math(self.latex)

    @property
    def defines(self) -> bool:
        """The macro is a command of its own, which the build replaces by `latex` in every book. A macro that only
        names the symbol (see `names`), or a known command with another body (S003, see `clash`), defines nothing."""
        return bool(_MACRO.match(self.macro)) and not self.names and not self.clash

    def newcommand(self) -> str:
        n = f"[{self.args}]" if self.args else ""
        return f"\\newcommand{{{self.macro}}}{n}{{{self.latex}}}"


@dataclass
class Notation:
    symbols: list[Symbol] = field(default_factory=list)
    keys: dict[str, Symbol] = field(default_factory=dict)
    forms: list[tuple[list[str], Symbol]] = field(default_factory=list)   # the symbols with a dot for an argument
    _macros: tuple | None = field(default=None, repr=False, compare=False)   # the macros that expand, and their regex

    def find(self, sym: str) -> Symbol | None:
        """The entry of a symbol in normal form; a macro with an argument, as `\\abs{x}`, finds `\\abs`."""
        if sym in self.keys:
            return self.keys[sym]
        m = re.match(r"^(\\[A-Za-z]+)[{(]", sym)
        if m:
            return self.keys.get(m.group(1))
        # the normal form has no spaces, so `\rank A` is `\rankA`: a macro with arguments followed by more
        return next((s for k, s in self.keys.items() if s.args and k == norm_math(s.macro) and sym.startswith(k)
                     and len(sym) > len(k)), None)

    def find_form(self, sym: str) -> Symbol | None:
        """The entry whose LaTeX has a dot for each argument and matches the symbol: `\\operatorname{rank} .` for
        `\\operatorname{rank} A`. Each argument has its braces in pairs, so `\\mathbf{u}\\times\\mathbf{v}` is not
        a case of `\\mathbf{.}`. When more forms match, the one with the most fixed text wins, so `-\\mathbf{v}` finds
        `-\\mathbf{.}` and not `-.`."""
        hits = [s for parts, s in self.forms if _fits(parts, sym)]
        return max(hits, key=lambda s: len(_DOT.sub("", norm_math(s.latex))), default=None)

    def expand(self, md: str) -> str:
        """Replace each macro of the registry in the mathematics of a Markdown text by its LaTeX, so that the PDF and
        the MathML of the EPUB show the same thing. Code blocks and inline code keep their text."""
        if self._macros is None or self._macros[0] != len(self.symbols):     # once, after the load of the registry
            found = {s.macro: s for s in self.symbols if s.defines}
            rx = re.compile(r"(" + "|".join(re.escape(m) for m in sorted(found, key=len, reverse=True)) +
                            r")(?![A-Za-z])") if found else None
            self._macros = (len(self.symbols), found, rx)
        _, macros, rx = self._macros
        if not macros:
            return md

        def once(text: str) -> str:
            out, pos = [], 0
            for x in rx.finditer(text):
                if x.start() < pos:
                    continue
                sym = macros[x.group(1)]
                body, end = sym.body or sym.latex, x.end()
                for k in range(1, sym.args + 1):
                    arg, end = _argument(text, end)
                    body = body.replace(f"#{k}", arg)
                out.append(text[pos:x.start()] + "{" + body + "}")
                pos = end
            return "".join(out) + text[pos:]

        def one(m: re.Match) -> str:
            text = m.group(0)
            for _ in range(5):           # a macro whose LaTeX holds another macro
                if not rx.search(text):
                    break
                text = once(text)
            return text

        chunks = re.split(r"(^(?:`{3,}|~{3,})[^\n]*\n(?:.*?\n)?(?:`{3,}|~{3,})[ \t]*$)", md, flags=re.M | re.S)
        for k in range(0, len(chunks), 2):
            keep: list[str] = []

            def hold(m: re.Match, keep=keep) -> str:
                keep.append(m.group(0))
                return f"\x00{len(keep) - 1}\x00"

            t = _INLINE_CODE.sub(hold, chunks[k])
            t = _MATHS.sub(one, t)
            chunks[k] = re.sub(r"\x00(\d+)\x00", lambda m, keep=keep: keep[int(m[1])], t)
        return "".join(chunks)


_MATHS = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$", re.S)
_INLINE_CODE = re.compile(r"`[^`\n]*`")


def _argument(text: str, pos: int) -> tuple[str, int]:
    """The argument of a macro at `pos`: a group in braces, or one character; with the place after it."""
    while pos < len(text) and text[pos] == " ":
        pos += 1
    if pos < len(text) and text[pos] == "{":
        depth = 0
        for j in range(pos, len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                return text[pos + 1:j], j + 1
    return text[pos:pos + 1], pos + 1


def _reg_line(lines: list[str], text: str, start: int = 0) -> int:
    for i in range(start, len(lines)):
        if text and text in lines[i] and not lines[i].lstrip().startswith("#"):
            return i + 1
    return 1


def load_registry(root: str, codes: set[str], concept_ids: set[str] | None, diags) -> Notation:
    """Read notation/registry.yaml (S003 for its fields, C008 for a symbol given twice, C007 a warning for a symbol
    other than a plain letter with no macro). An absent file is an empty registry."""
    reg = Notation()
    rel = "notation/registry.yaml"
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return reg
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    try:
        data, doubles = yamlio.load_keys(text)
        data = data or []
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        diags.fault(rel, mark.line + 1 if mark else 1, 1, "S003", f"the YAML does not parse: {e}")
        return reg
    for line, key in doubles:
        diags.fault(rel, line, 1, "S003", DOUBLE.format(key=key), DOUBLE_HINT)
    if isinstance(data, dict) and set(data) <= {"symbols"}:
        data = data.get("symbols") or []          # the form `symbols: [...]`
    if not isinstance(data, list):
        diags.fault(rel, 1, 1, "S003", "the notation registry is a list of symbols, or a map with `symbols:`")
        return reg
    at = 0
    for d in data:
        if not isinstance(d, dict) or not isinstance(d.get("latex"), str) or not d["latex"].strip():
            diags.fault(rel, 1, 1, "S003", f"a symbol needs `latex`: {d!r:.60}")
            continue
        line = _reg_line(lines, "latex:", at)
        at = line
        s = Symbol(d["latex"].strip(), str(d.get("meaning") or ""), str(d.get("volume") or ""),
                   str(d.get("concept") or ""), str(d.get("macro") or ""), path=rel, line=line)

        def bad(msg: str, code: str = "S003", line=line, s=s):
            diags.fault(rel, line, 1, code, f"the symbol {s.latex}: {msg}")

        for k in sorted(set(d) - REG_FIELDS):
            bad(f"`{k}` is not a field of a symbol")
        if not s.meaning:
            bad("`meaning` is missing")
        if s.volume not in codes:
            bad(f"`volume` must be the code of a volume of the series, not {s.volume or 'nothing'}")
        if concept_ids is not None and s.concept and s.concept not in concept_ids:
            bad(f"the concept {s.concept} is not in concepts/")
        if s.macro and not _MACRO.match(s.macro) and norm_math(s.macro) != norm_math(s.latex.replace(".", "")):
            bad(f"the macro {s.macro} must be a backslash and letters, or the symbol as the text writes it")
            s.macro = ""
        if s.clash:
            bad(f"the macro {s.macro} is a command of LaTeX or KaTeX, and the registry gives it another body; the "
                f"build would put {s.latex} for each {s.macro} of every book. Give the symbol a macro of its own, or "
                f"write the LaTeX with the command in it (as `. \\leftarrow .` for \\leftarrow), so that the macro "
                f"only names the symbol")
        args = d.get("args") or 0
        if not isinstance(args, int) or isinstance(args, bool) or not 0 <= args <= 9:
            bad("`args` must be a number from 0 to 9")
            args = 0
        s.args = args
        if args and not s.macro:
            bad("a symbol with arguments needs a macro")
        if _DOT.search(s.latex):
            parts = _DOT.split(norm_math(s.latex))
            reg.forms.append((parts, s))
            if s.defines and not args:
                n = iter(range(1, 10))
                s.body = _DOT.sub(lambda m, n=n: f"{{#{next(n)}}}" if m[1] == "{.}" else f"#{next(n)}", s.latex)
                s.args = len(_DOT.findall(s.latex))
        for loc in d.get("local") or []:
            if not isinstance(loc, dict) or not _SCOPE.match(str(loc.get("scope") or "")) or not loc.get("meaning"):
                bad("each `local` entry needs a scope (CODE or CODE/NN-chapter) and a meaning")
                continue
            if loc["scope"] in s.local:
                bad(f"two local meanings for the scope {loc['scope']}", "C008")
            s.local[loc["scope"]] = str(loc["meaning"])
        for k in s.keys:
            old = reg.keys.get(k)
            if old is not None:
                bad(f"the symbol is in the registry twice, with two meanings in one scope; the first is at line "
                    f"{old.line}", "C008")
                break
        else:
            reg.symbols.append(s)
            for k in s.keys:
                reg.keys[k] = s
        if not s.macro and not plain(norm_math(s.latex)):
            diags.warn(rel, line, 1, "C007", f"the symbol {s.latex} has no macro",
                       "give it a macro, so that the text and the tables write it one way")
    return reg


def check_tables(volume, rows: list[Row], reg: Notation, homes: dict[str, list[str]], diags):
    """C007: each symbol of the table of a chapter is in the registry, and each symbol of the registry whose concept
    has its home in a chapter is in the table of that chapter. C008: the meaning in the table is the meaning of the
    registry in the scope of the chapter. `homes` gives the concept ids homed in each chapter number."""
    chapters = {str(ch.num): ch for ch in volume.chapters}
    seen: dict[str, set[int]] = {}
    for r in rows:
        ch = chapters.get(r.chapter)
        ckey = f"{volume.code}/{ch.folder}" if ch else volume.code
        for sym, meaning, aligned in meanings(r):
            e = reg.find(sym)
            form = reg.find_form(sym) if e is None else None
            if form is not None:
                seen.setdefault(r.chapter, set()).add(id(form))
                continue       # a symbol of a general form, as \mathbf{v} of \mathbf{.}: its meaning is its own
            if e is None:
                diags.fault(r.path, r.line, 1, "C007", f"the symbol {r.cell} of the table is not in "
                            "notation/registry.yaml")
                continue
            seen.setdefault(r.chapter, set()).add(id(e))
            want = e.meaning_in(volume.code, ckey)
            if aligned and not same_meaning(meaning, want):
                diags.fault(r.path, r.line, 1, "C008", f"the symbol {r.cell} means \"{meaning}\" here, but the "
                            f"registry gives \"{want}\"", f"add a local meaning for {ckey} to notation/registry.yaml")
    for ch in volume.chapters:
        ids = set(homes.get(str(ch.num), []))
        for e in reg.symbols:
            if e.concept in ids and e.volume == volume.code and id(e) not in seen.get(str(ch.num), set()):
                where = ch.summary.rel if ch.summary else ch.yaml_rel
                diags.fault(where, 1, 1, "C007", f"the chapter introduces the symbol {e.macro or e.latex} "
                            f"({e.meaning}), but its table of symbols does not list it")
