"""The conversion of the Markdown of the content format into the Markdown that pandoc reads.

The writer uses the forms of the content format: fenced divs with a kind, a label, a name and attributes,

    ::: theorem thm:rank-nullity (Rank and nullity)
    ::: exercise exr:rank-of-product {level=2}
    ::: figure fig:planes-meet {fig=a1-planes-meet width=0.8}
    ::: note {for=parents}

display math with a label `$$ ... $$ {#eq:system}`, references `@thm:rank-nullity` and `@thm:rank-nullity[(b)]`, and
citations `[@axler2024, Chapter 3]`. The converter gives each block its number and its head, each label an anchor,
each reference its text and link, and each citation its short form. It writes pandoc Markdown with the classes and
attributes that filters/mhb.lua turns into the commands of tex/math3.sty, or into HTML for the EPUB.

The book is read twice (book.py). The first pass collects the labels of all volumes, the exercises that have a
solution or a hint, and the checks that have an answer. The second pass writes the text and reports the faults.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field

from . import index, lists
from .diag import Diags
from .refs import CITE, Refs

# the statement kinds whose word a citation locator prints in the language of the page (Converter._locator)
_LOC_KINDS = ("definition", "theorem", "proposition", "lemma", "corollary", "example", "remark", "algorithm",
              "exercise", "figure", "equation", "section", "chapter", "appendix", "solution", "hint")


def _plural(word: str) -> str:
    """The English plural of a kind word: Theorems, Corollaries, Appendices."""
    if word.endswith("y"):
        return word[:-1] + "ies"
    if word.endswith("ix"):
        return word[:-2] + "ices"
    return word + "s"


@dataclass(frozen=True)
class Kind:
    prefix: str        # the prefix of its label; for answer, solution and hint the prefix of the label it names
    counter: str       # "stmt" (one counter for statements, examples, remarks and algorithms), "exercise",
                       # "figure", or "" for a block without a number
    env: str = ""      # the LaTeX environment
    refers: bool = False   # the label names another block
    formal: bool = False   # a formal statement: a tie to Lean is expected


KINDS = {
    "definition": Kind("def", "stmt", "mhbdefn", formal=True),
    "theorem": Kind("thm", "stmt", "mhbthm", formal=True),
    "proposition": Kind("prop", "stmt", "mhbthm", formal=True),
    "lemma": Kind("lem", "stmt", "mhbthm", formal=True),
    "corollary": Kind("cor", "stmt", "mhbthm", formal=True),
    "example": Kind("ex", "stmt", "mhbrem"),
    "remark": Kind("rem", "stmt", "mhbrem"),
    "algorithm": Kind("alg", "stmt", "mhbalgo"),
    "exercise": Kind("exr", "exercise", "mhbexercise"),
    "figure": Kind("fig", "figure"),
    "pitfall": Kind("pit", "", "mhbpitfall"),
    "check": Kind("chk", "", "mhbcheck"),
    "proof": Kind("", "", "mhbproof"),
    "note": Kind("", "", "mhbnote"),
    "informal": Kind("", "", "mhbinformal"),
    "answer": Kind("chk", "", refers=True),
    "solution": Kind("exr", "", refers=True),
    "hint": Kind("exr", "", refers=True),
    "lean": Kind("", "", "mhbleanbox", refers=True),
}
# the kind of each label prefix, for the text of a reference
PREFIXES = {k.prefix: name for name, k in KINDS.items() if k.prefix and not k.refers}
PREFIXES |= {"sec": "section", "eq": "equation"}
# the names of people, for the text of an open reference: a label is lower case ("bolzano-weierstrass"), and its text
# prints "Bolzano-Weierstrass". The converter adds the words with a capital in the terms of the concepts registry.
NAMES = {w.lower(): w for w in """
    Abel Archimedes Archimedean Banach Bayes Bernoulli Bessel Bolzano Boole Borel Cantor Cardano Cartesian Cauchy
    Cayley Chebyshev Cholesky Cramer Darboux Dedekind Descartes Dirichlet Eratosthenes Euclid Euclidean Euler
    Fermat Fibonacci Fourier Frobenius Fubini Galois Gauss Gaussian Gershgorin Givens Gram Hadamard Hamilton Heine
    Hermite Hermitian Heron Hilbert Householder Jacobi Jacobian Jensen Kepler Kronecker Lagrange Laplace Laurent
    Lebesgue Legendre Leibniz Lipschitz Liouville Maclaurin Markov Minkowski Moivre Napier Newton Pascal Peano
    Perron Pythagoras Pythagorean Rayleigh Riemann Rolle Schmidt Schur Schwarz Stieltjes Stirling Stokes Sylvester
    Taylor Thales Thomae Vandermonde Venn Vieta Wallis Weierstrass Wronski Zeno Zermelo Zorn
""".split()} | {"bezout": "Bézout", "cesaro": "Cesàro", "lhopital": "L'Hôpital", "mobius": "Möbius",
                "poincare": "Poincaré", "godel": "Gödel", "holder": "Hölder"}
PARTICLES = frozenset(("de", "van", "von", "der", "la", "le", "da", "di", "du"))
NOTES = ("parents", "teachers", "history")
TIED = ("def", "thm", "prop", "lem", "cor", "alg", "exr")   # the prefixes that a ::: lean box can name
LEAN_LINES = 8      # the lines of a Lean statement that a box shows in the PDF and the EPUB; the site shows all
LEAN_BOX = re.compile(r"^:{3,}\s*lean\s+(\S+)", re.M)   # a ::: lean box and the label it names
OUT_OF_TEXT = ("answer", "solution", "hint")                 # blocks of solutions.md, printed elsewhere
CAPTURED = OUT_OF_TEXT + ("algorithm",)                       # blocks whose body the converter reads as a whole

LABEL = r"[a-z]+:[a-z0-9]+(?:-[a-z0-9]+)*"
def lean_shown(statement) -> tuple[list[str], bool]:
    """The lines of a Lean statement that a box shows in the PDF and the EPUB, and whether the box cuts the
    statement there (then the box gives the file and the line of the full statement)."""
    lines = str(statement or "").split("\n")
    return lines[:LEAN_LINES], len(lines) > LEAN_LINES


_PARTIAL = re.compile(r"(?<![\w-])Partial:\s*(.*?)\s*(?:\n\s*\n|$)", re.S)


def lean_partial(d: dict | None) -> str | None:
    """The text after "Partial:" in the docstring of a tie, up to the end of its paragraph, on one line: what the
    Lean statement leaves out of the text. None when the docstring has no "Partial:"."""
    m = _PARTIAL.search(str((d or {}).get("docstring") or ""))
    return " ".join(m.group(1).split()) if m and m.group(1).strip() else None


_FENCE = re.compile(r"^(`{3,}|~{3,})")
_OPEN = re.compile(r"^(:{3,})\s*(\S.*?)\s*$")
_CLOSE = re.compile(r"^:{3,}\s*$")
_SPEC = re.compile(r"^([a-z]+)(?:\s+(" + LABEL + r"))?(?:\s+\(((?:[^()]|\([^()]*\))*)\))?"
                   r"(?:\s*\{([^{}]*)\}|\s+([a-z]+=[^\s{}]+(?:\s+[a-z]+=[^\s{}]+)*))?$")
_ATTR = re.compile(r'([a-z_]+)=(?:"([^"]*)"|([^\s"]+))')
_HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*(?:\{([^{}]*)\})?\s*$")
_EQ = re.compile(r"^(.*?)\$\$\s*\{#(" + LABEL + r")\}\s*$")
# S004: a {#...} after $$ that is no label, as {#eq:nsqz-K}: _EQ does not read it, so the page and the books print it
_EQ_ANY = re.compile(r"\$\$\s*\{#([^{}]*)\}\s*$")
NOT_A_LABEL = "a label has lower-case letters, digits and hyphens after its kind, as eq:nsqz-k or thm:main"
_XREF = re.compile(r"(?<![\w@\\/`])@(" + LABEL + r")(\[[^\]\n]*\])?")
# a reference to an equation alone in parentheses, as "(@eq:sum)": the reference prints its own, "(1.1)", so the
# parentheses of the text go, and the page does not print "((1.1))". With more text, as "(by @eq:sum)", they stay.
_EQ_ALONE = re.compile(r"(?<!\\)\(@eq:[a-z0-9]+(?:-[a-z0-9]+)*(?:\[[^\]\n]*\])?\)")
# R013: a reference whose kind has a capital, as @Thm:x, is no reference (LABEL is lower case), and the page and the
# book print it as it is
_CAPREF = re.compile(r"(?<![\w@\\/`])@([A-Z][A-Za-z]*):([a-z0-9]+(?:-[a-z0-9]+)*)")
# R012: a noun of a numbered thing at the end of the text before a reference, by the language of the text. In
# Vietnamese a word that ends in such a syllable is another word: "mô hình" is a model, "danh mục" a list
_NOUNS = {
    "en": re.compile(r"(?<![\w-])((?:theorem|lemma|proposition|definition|figure|section|chapter)s?|lemmata|"
                     r"corollary|corollaries)\s+$", re.I),
    "vi": re.compile(r"(?<!\w)(?<!mô )(?<!chỉnh )(?<!đơn )(?<!cấu )(?<!phân )(?<!điển )(?<!dời )(?<!biến )(?<!dựng )"
                     r"(?<!loại )(?<!địa )(?<!thư )(?<!danh )(?<!đề )(?<!hạng )(?<!cửu )"
                     r"(định lý|bổ đề|mệnh đề|hệ quả|định nghĩa|hình|mục|chương)\s+$", re.I),
}
_NO_NOUN = re.compile(r"(?!)")
_MATH = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$", re.S)
_CODE = re.compile(r"`[^`\n]*`")
_ALG_LINE = re.compile(r"^\s*(\d+)\.\s+((?:\|\s*)*)(.*?)\s*$")
_RAW_HTML = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")
_SECTION_FILE = re.compile(r"^[0-9]{2}-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
_CONCEPT = re.compile(r"\[\[([a-z0-9]+(?:-[a-z0-9]+)*)(>)?(?:\|([^\[\]|\n]+))?\]\]")
_LEFT_CONCEPT = re.compile(r"\[\[([^\[\]|\n]*)(\||\]\])")      # a [[...]] that _CONCEPT did not read
_CONCEPT_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*>?")
_COMMENT = re.compile(r"^\s*<!--.*-->\s*$")
_INFO = re.compile(r"^(`{3,}|~{3,})\s*([A-Za-z0-9_+#-]+)\s+(\S.*?)\s*$")   # ```go file=... region=...
_REGION = re.compile(r"^\s*//\s*region\s+(\S+)\s*$")
_ENDREGION = re.compile(r"^\s*//\s*endregion\b")


# what a title keeps as it is: code, mathematics, a link target, an attribute set, raw HTML and an escaped character
_TITLE_KEEP = re.compile(r"`[^`\n]*`|\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$|\]\([^)\n]*\)|\{[^{}\n]*\}"
                         r"|</?[A-Za-z][^<>\n]*>|\\.")
_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


def _concept_spans(ln: str) -> list[tuple[int, int]]:
    """Where the concept references of a line stand, outside its code and its math."""
    return [m.span() for m in _CONCEPT.finditer(index.mask(ln))] if "[[" in ln else []


def _flank(s: str, i: int, n: int) -> tuple[bool, bool]:
    """Whether the run of n delimiters at s[i] can open and can close emphasis (the flanking rules of CommonMark)."""
    before = s[i - 1] if i > 0 else " "
    after = s[i + n] if i + n < len(s) else " "
    left = not after.isspace() and (after not in _PUNCT or before.isspace() or before in _PUNCT)
    right = not before.isspace() and (before not in _PUNCT or after.isspace() or after in _PUNCT)
    if s[i] == "_":     # an underscore inside a word is a letter (intraword_underscores of pandoc)
        return left and not before.isalnum(), right and not after.isalnum()
    return left, right


def escape_title(s: str) -> str:
    """A title with a backslash before each * and _ that opens or closes no emphasis, outside code and mathematics.
    pandoc reads `# C*-algebras {#sec-x num="11.5"}` as no heading with attributes: the site printed the attributes as
    the title, and the section had no anchor (math3-agent#94). An escaped star prints the same star."""
    keep: list[str] = []

    def hold(m: re.Match) -> str:
        keep.append(m.group(0))
        return f"\x00{len(keep) - 1}\x00"

    t = _TITLE_KEEP.sub(hold, s)
    runs = [(m.start(), len(m.group(0)), m.group(0)[0]) for m in re.finditer(r"\*+|_+", t)]
    paired: set[int] = set()
    opened: list[tuple[int, int, str]] = []
    for i, n, c in runs:
        can_open, can_close = _flank(t, i, n)
        mate = next((k for k in range(len(opened) - 1, -1, -1) if opened[k][2] == c and opened[k][1] == n), None)
        if can_close and mate is not None:
            j = opened[mate][0]
            paired |= {j, i}
            del opened[mate:]
        elif can_open:
            opened.append((i, n, c))
    out, last = [], 0
    for i, n, c in runs:
        if i not in paired:
            out.append(t[last:i] + ("\\" + c) * n)
            last = i + n
    t = "".join(out) + t[last:]
    while "\x00" in t:
        t = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m[1])], t)
    return t


def label_id(label: str) -> str:
    """The anchor of a label: thm:rank-nullity gives thm-rank-nullity. The prefix has no hyphen and the slug no colon,
    so two labels never give one anchor."""
    return label.replace(":", "-")


def attrs(s: str) -> dict[str, str]:
    return {m[1]: m[2] if m[2] is not None else m[3] for m in _ATTR.finditer(s or "")}


@dataclass
class Label:
    volume: str      # the code of the volume: A1
    kind: str        # theorem, section, equation, ...
    number: str      # 4.2, or "" for a block without a number
    anchor: str
    path: str        # where it is defined
    line: int
    section: str = ""   # the number of the section where it is defined
    title: str = ""     # the title, for a section without a number


@dataclass
class State:
    """What the first pass gives the second: the labels of the whole book, the exercises with a solution or a hint,
    and the checks with an answer."""
    labels: dict[str, Label] = field(default_factory=dict)
    solved: dict[str, set[str]] = field(default_factory=dict)    # exr label: {"solution", "hint"}
    answered: set[str] = field(default_factory=set)              # chk labels
    lean: dict[str, dict] = field(default_factory=dict)          # label: entry of lean/book.json
    lean_at: tuple[str, str] = ("tamnd/math3-lean", "main")       # the repository and the commit of lean/book.json
    link_sections: dict[str, list[str]] = field(default_factory=dict)   # sec label of a Link section: its volumes


@dataclass
class Block:
    """A solution, a hint or an answer, converted, with the block it belongs to."""
    kind: str          # solution, hint or answer
    number: str        # the number of the exercise, or of the section of the check
    target: str        # the anchor of the exercise or of the check
    anchor: str        # the anchor of the block
    stars: str         # the level of the exercise as stars
    chapter: str       # the number of the chapter
    text: str          # the converted Markdown


@dataclass
class Exercise:
    label: str
    number: str
    level: int
    source: str
    lean: bool
    compute: bool
    path: str
    line: int
    text: str = ""     # the body, for the checks
    concepts: tuple[str, ...] = ()     # what the exercise trains, from concepts=basis,dimension


@dataclass
class Formal:
    """A definition, theorem, proposition, lemma or corollary, where the text has it."""
    kind: str
    label: str
    lean: str | None   # the attribute lean=, as lean="none: <reason>", or None
    path: str
    line: int


@dataclass
class _Open:
    """A fenced div that is open while the converter reads its body."""
    kind: str
    label: str = ""
    anchor: str = ""
    head: str = ""        # the head that waits for the first paragraph of the body
    close: str = ":::"
    body: list[str] = field(default_factory=list)   # the source lines, for blocks that the converter takes out
    start: int = 0
    out_at: int = 0       # where the output of the block starts
    attrs: dict = field(default_factory=dict)
    depth: int = 0        # the blocks open inside a captured block


@dataclass
class _Listing:
    """A Go listing that copies a region of a file of examples/, while the converter reads its code."""
    file: str
    region: str
    start: int
    lines: list[str] = field(default_factory=list)


def _code_lines(lines: list[str]) -> list[str]:
    """Code as the text and the file are compared: tabs as four spaces, no trailing space, no blank line at either
    end, and the common indent removed."""
    out = [ln.expandtabs(4).rstrip() for ln in lines]
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    ind = min((len(ln) - len(ln.lstrip()) for ln in out if ln), default=0)
    return [ln[ind:] for ln in out]


def region(text: str, name: str) -> tuple[list[str], int] | None:
    """The lines of a file of examples/ between `// region <name>` and the next `// endregion`, with the number of
    the line of the marker; None when the file has no such region."""
    lines = text.split("\n")
    for k, ln in enumerate(lines):
        m = _REGION.match(ln)
        if m and m.group(1) == name:
            body = []
            for x in lines[k + 1:]:
                if _ENDREGION.match(x):
                    return body, k + 1
                body.append(x)
            return None
    return None


_ATTR_BRACES = re.compile(r"\{\s*(?:[.#][^\s{}]|[A-Za-z][\w-]*=)[^{}\n]*\}")   # {.idx sub="..."}, {#sec:x}, {fig=...}
_CURLY = re.compile("[“”‘’]")


def curly(ln: str) -> int | None:
    """The index of the first curly quote (“ ” ‘ ’) of a line that is in the braces of pandoc
    attributes and not inside a value in straight quotes, or None. Pandoc does not read {.idx sub=“x y”}, so
    the page prints the mark as text. Code and inline math are left alone; a curly apostrophe in a value in straight
    quotes, as title="Euclid’s lemma", is right."""
    blank = lambda m: " " * len(m.group(0))  # noqa: E731
    ln = _MATH.sub(blank, _CODE.sub(blank, ln))
    for m in _ATTR_BRACES.finditer(ln):
        k = _CURLY.search(re.sub(r'"[^"]*"', blank, m.group(0)))
        if k:
            return m.start() + k.start()
    return None


_BAR = re.compile(r"(?<!\\)\|")


def table_bars(ln: str) -> list[tuple[int, str]]:
    """(index of the $, TeX) of each piece of inline math of a line with a bare bar | in it (not \\|), outside code."""
    masked = _CODE.sub(lambda m: " " * len(m.group(0)), ln)
    return [(m.start(), m.group(0)[1:-1]) for m in _MATH.finditer(masked)
            if not m.group(0).startswith("$$") and _BAR.search(m.group(0))]


# TeX that a row of a table prints as it is outside $...$ and code: a command (\alpha), a group after ^ or _ (x^{2},
# a_{ij}), a power (x^2) and a subscript of one letter (F_p)
_RAW_TEX = re.compile(r"\\[a-zA-Z]{2,}|[A-Za-z0-9)\]][_^]\{|[A-Za-z0-9)\]]\^[A-Za-z0-9]"
                      r"|(?<![A-Za-z0-9])[A-Za-z]_[A-Za-z0-9](?![A-Za-z0-9])")


def table_tex(ln: str) -> tuple[int, str] | None:
    """(index, text) of the first TeX of a row of a pipe table outside inline math and code, or None. The search
    reads the line with its math and its code taken out."""
    if not ln.lstrip().startswith("|"):
        return None
    keep = []           # the indices of ln that are not in code or in math
    last = 0
    masked = _CODE.sub(lambda m: "\0" * len(m.group(0)), ln)
    for m in _MATH.finditer(masked):
        keep += [k for k in range(last, m.start()) if masked[k] != "\0"]
        last = m.end()
    keep += [k for k in range(last, len(ln)) if masked[k] != "\0"]
    m = _RAW_TEX.search("".join(ln[k] for k in keep))
    return (keep[m.start()], m.group(0)) if m else None


# A formula in words in a row of a summary: the name of a Greek letter, or a sign = < > -> outside $...$ and code
_GREEK = re.compile(r"(?<![\w-])(?:alpha|beta|gamma|delta|epsilon|zeta|theta|lambda|sigma|omega|rho|tau|phi|psi"
                    r"|kappa|eta|xi|mu|nu|pi|chi)(?![\w-])")
# names of the subject that are words and no formula: "gamma function", "beta density", "Dirac delta", "beta numbers"
_GREEK_NAME = re.compile(
    r"\b(?:gamma|beta|zeta|theta|phi|xi|delta|psi|omega|lambda|chi|eta|sigma|tau|pi) (?:functions?|densit\w+"
    r"|distributions?|laws?|graphs?|complex\w*|calculus|terms?|rule|method|squared|series|value|system|constants?"
    r"|integrals?|variables?|algebras?|field|product)\b"
    r"|\b(?:Dirac|Kronecker|machine|the|hàm|đồ thị|phân phối|mật độ|phép tính) (?:delta|epsilon|gamma|beta|zeta"
    r"|theta|phi|lambda|eta)\b"
    r"|\bbeta numbers?\b|\bsố beta\b|\bepsilon máy|\bdelta (?:của )?(?:Dirac|Kronecker)", re.I)
_SIGN = re.compile(r"(?<![<>=-])(?:[<>]=?|=|!=|\|->|->)(?![<>])")
_REF_OR_TAG = re.compile(r"\[?@[a-z]+:[\w:-]+\]?|<[^<>]*>")
_WORDS_VI = {"phi", "chi", "xi", "nu", "pi", "eta", "tau"}     # Vietnamese words too


def summary_formula(ln: str, lang: str = "en") -> str | None:
    """The first name of a Greek letter or sign = < > -> of a row of a pipe table outside math, code, references and
    names of the subject, or None. A row with TeX (S013) gives None. In a language other than English, the names
    that are words of the language too (phi, pi, ...) do not count."""
    if not ln.lstrip().startswith("|") or table_tex(ln):
        return None
    u = _REF_OR_TAG.sub("", _GREEK_NAME.sub("", _MATH.sub("", _CODE.sub("", ln))))
    m = _GREEK.search(u) or _SIGN.search(u)
    if lang != "en" and m and m.group(0) in _WORDS_VI:
        m = _SIGN.search(u)
    return m.group(0) if m else None


def unbar(tex: str) -> str:
    """The TeX with its bare bars written as commands: in pairs \\lvert ... \\rvert, one bar alone \\mid."""
    bars = list(_BAR.finditer(tex))
    names = ["mid"] * len(bars) if len(bars) % 2 else ["rvert" if n % 2 else "lvert" for n in range(len(bars))]
    out, last = [], 0
    for name, b in zip(names, bars, strict=True):
        letter = tex[b.end():b.end() + 1].isalpha()     # \\lvert z, but \\rvert^2
        out += [tex[last:b.start()], "\\" + name + (" " if letter else "")]
        last = b.end()
    return "".join(out) + tex[last:]


def dollars(ln: str) -> int | None:
    """The index of the first dollar sign of a line that pandoc does not read as the start or the end of inline
    mathematics, or None. Pandoc's rule: an opening $ has no space after it, and math ends at the next $ that has no
    space before it and no digit after it. A $ escaped with a backslash, display math $$ ... $$ and code are left
    alone. Math that runs on to the next line is not checked (the line ends inside it)."""
    ln = _CODE.sub(lambda m: " " * len(m.group(0)), ln)
    i, n = 0, len(ln)
    while i < n:
        c = ln[i]
        if c == "\\":
            i += 2
            continue
        if c != "$":
            i += 1
            continue
        if ln.startswith("$$", i):
            j = ln.find("$$", i + 2)
            if j < 0:
                return None
            i = j + 2
            continue
        if i + 1 >= n or ln[i + 1].isspace():
            return i
        j = i + 1
        while j < n:
            if ln[j] == "\\":
                j += 2
                continue
            if ln[j].isspace():
                k = j
                while k < n and ln[k].isspace():
                    k += 1
                if k < n and ln[k] == "$":
                    return i
                j = k
                continue
            if ln[j] == "$":
                break
            j += 1
        if j >= n:
            return None
        if j + 1 < n and ln[j + 1].isdigit():
            return i
        i = j + 1
    return None


def _flip(fence: str | None, ln: str) -> str | None:
    f = _FENCE.match(ln)
    if not f:
        return fence
    return None if fence and f.group(1).startswith(fence) else (fence or f.group(1))


class Converter:
    """Converts the Markdown files of one volume. One converter for each volume and pass."""

    def __init__(self, volume, strings, state: State, refs: Refs, root: str, figdir: str = "",
                 collect: bool = False, diags: Diags | None = None, concepts=None, allowed: set[str] | None = None,
                 codes: set[str] | None = None, drafts: set[str] | None = None):
        self.volume = volume            # content.Volume
        self.s = strings
        self.text_lang = strings.lang    # the language of the file being converted
        self._loc: tuple | None = None   # the words of a citation locator in the language (_locator)
        self.fig_variant = ""            # in a translated book: ".vi", the translated pictures <name>.vi.pdf
        self.state = state
        self.labels = state.labels
        self.refs = refs
        self.root = root
        self.figdir = figdir            # .cache/figs/<code>, with <name>.pdf and <name>.svg
        self.collect = collect          # the first pass: collect labels and do not complain
        self.diags = diags if diags is not None else Diags()
        self.figures: list[str] = []    # the figure programs of the volume, in order
        self.exercises: list[Exercise] = []
        self.solutions: list[Block] = []
        self._taken = False   # the converter reads the body of a solution, a hint or an answer
        self.answers: list[Block] = []
        self.lean_reasons: list[tuple[str, str, str, int]] = []   # label, reason, path, line
        self.formal: list[Formal] = []   # the formal statements, for the Lean checks
        self.boxes: list[tuple[str, str, int]] = []               # ::: lean boxes: label, path, line
        self.links: list[tuple[str, str, str, int]] = []          # Link sections: label, volume, path, line
        self.index: list = []           # index.Place
        self.prose: list = []           # index.Prose
        self.case: Counter = Counter()
        self.scope = ""
        self.cited: list[str] = []      # the works cited by the chapter, in order
        self.cited_all: set[str] = set()   # by the volume
        self.concepts = concepts        # concepts.Registry, or None for no concept checks
        self.allowed = allowed if allowed is not None else {volume.code}   # the volume and its prerequisites
        self.codes = codes or set()     # the volume codes of the series
        # the volume codes that are drafts (volume.yaml lists a chapter that is not written yet)
        self.drafts = drafts if drafts is not None else ({volume.code} if getattr(volume, "planned", None) else set())
        self.here = ""                  # the home key of the file: A1/03-bases/02-basis
        self.place: tuple = (0, 0, 0)   # its place in the reading order: volume, chapter, section
        self.bolded: set[str] = set()   # the concepts whose bold term the volume prints at their home
        self.used: set[str] = set()     # the concepts named with [[...]] in the chapter
        self.seen: set[str] = set()     # the labels referred to so far, for R004
        self._link: tuple | None = None   # the open Link section: (volumes, heading level, label)
        self.chap = ""
        self.sec = ""
        self.role = "section"
        self._n: Counter = Counter()
        self._path, self._line0 = "", 1
        self._names: dict[str, str] | None = None
        self._terms_of: set[str] | None = None      # the registry terms in the language of the text (_known_term)

    # ------------------------------------------------------------------ diagnostics
    def fault(self, i: int, code: str, msg: str, hint: str = "", col: int = 1):
        if not self.collect:
            self.diags.fault(self._path, self._line0 + i, col, code, msg, hint)

    def warn(self, i: int, code: str, msg: str, hint: str = "", col: int = 1):
        if not self.collect:
            self.diags.warn(self._path, self._line0 + i, col, code, msg, hint)

    def listed(self, i: int, code: str, msg: str, hint: str = "", col: int = 1):
        if not self.collect:
            self.diags.listed(self._path, self._line0 + i, col, code, msg, hint)

    # ------------------------------------------------------------------ chapters and files
    def start_chapter(self, chap: str, scope: str = ""):
        """Reset the counters of a chapter (its number, "A" for an appendix, "" for the front matter). The scope
        names a file of the front matter, so that the works it cites have anchors of their own."""
        self.chap = chap
        self.scope = scope
        self.sec = chap
        self.cited = []
        self.used = set()
        self._n = Counter()

    def number(self, counter: str) -> str:
        self._n[counter] += 1
        n = self._n[counter]
        return f"{self.chap}.{n}" if self.chap else str(n)

    def register(self, key: str, kind: str, number: str, anchor: str, i: int, title: str = ""):
        """Record a label in the first pass. A label must have the prefix of its kind and be unique in the book."""
        if not self.collect:
            return
        want = KINDS[kind].prefix if kind in KINDS else {"section": "sec", "equation": "eq"}[kind]
        if key.split(":")[0] != want:
            self.diags.fault(self._path, self._line0 + i, 1, "R001", f"the label {key} of a {kind} must start with "
                             f"{want}:")
        old = self.labels.get(key)
        if old is not None:
            self.diags.fault(self._path, self._line0 + i, 1, "R001", f"the label {key} is defined twice",
                             f"the first is at {old.path}:{old.line}")
            return
        self.labels[key] = Label(self.volume.code, kind, number, anchor, self._path, self._line0 + i, self.sec,
                                 title)

    def heading(self, level: int, f, number: str, key: str = "", ident: str = "") -> str:
        """The heading of a file: a chapter (level 1) or a section (level 2), with its label and number. A heading
        with no number is unnumbered; `ident` is its anchor when it has no label."""
        self._path, self._line0 = f.rel, 1
        title = escape_title(self.inline(f.title, 1, plain=True)) if f.title else ""
        if level == 2 and number:
            self.sec = number
        if key:
            ident = label_id(key)
            self.register(key, "section", number, ident, 0, f.title)
        attrs = [f"#{ident}"] if ident else []
        attrs.append(f'num="{number}"' if number else ".unnumbered" if level > 1 else "")
        return f"{'#' * level} {title} {{{' '.join(a for a in attrs if a)}}}\n"

    def file(self, f, role: str = "section") -> str:
        """Convert the body of a file. `role` is section, index, part (notes, summary, exercises), solutions, front
        or back."""
        self._path, self._line0 = f.rel, f.line0
        self.text_lang = "en" if getattr(f, "fallback", False) else self.s.lang   # an untranslated file stays English
        self.role = role
        self._link = None
        return self.text(f.body)

    def at(self, here: str, place: tuple):
        """Set the home key and the place in the reading order of the file that comes next."""
        self.here, self.place = here, place

    # ------------------------------------------------------------------ inline
    def inline(self, s: str, i: int = 0, plain: bool = False) -> str:
        """Concept references, citations and cross references in a line of prose, outside code and mathematics.
        `plain` is for a title or a name: a concept is its term there, with no link and no home reference."""
        keep: list[str] = []

        def hold(m: re.Match) -> str:
            keep.append(m.group(0))
            return f"\x00{len(keep) - 1}\x00"

        s = _CODE.sub(hold, s)
        s = _MATH.sub(hold, s)
        if "[[" in s:
            s = _CONCEPT.sub(lambda m: self._concept(m, i, plain), s)
            for m in _LEFT_CONCEPT.finditer(s):
                self._left_concept(m, i)
        s = CITE.sub(lambda m: self._cite(m, i, plain), s)
        if "(@eq:" in s:
            s = _EQ_ALONE.sub(lambda m: self._xref(_XREF.match(m.string, m.start() + 1), i, m.start()), s)
        s = _XREF.sub(lambda m: self._xref(m, i), s)
        for m in _CAPREF.finditer(s):
            self.fault(i, "R013", f"{m[0]} is no reference: the kind of a label is lower case, so the page and the "
                       "book print it as it is", f"write @{m[1].lower()}:{m[2]}")
        if "idx" in s:
            s = index.plain(s)
        while "\x00" in s:
            s = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m[1])], s)
        return s

    def _cite(self, m: re.Match, i: int, plain: bool = False) -> str:
        """A citation as its short forms with links, in brackets: [[Marker 2002](#ref-2-marker2002), Section 3.1].
        A citation that opens the text of a line, a list item, a quote or a definition (lists.MARKS) and has a colon
        after it gets the colon escaped: pandoc reads `[...]: text` there as a link reference definition, with the
        text as its address, so the item printed empty and another citation with the same text became a link to that
        address (F8, 2026-12-27; S018). `\\:` prints a colon, in the page, the PDF and the EPUB. A citation further
        in the line stays as it was, so the Markdown of a volume with none at the start, and the key of its book,
        do not change."""
        keys = [m[1]] + re.findall(r"@([A-Za-z][A-Za-z0-9_+-]*)", m[2] or "")
        out = []
        for k in keys:
            r = self.refs.get(k)
            if r is None:
                self.fault(i, "R005", f"the citation key {k} is not in refs/")
                out.append(k)
                continue
            if k not in self.cited:
                self.cited.append(k)
            self.cited_all.add(k)
            out.append(f"[{r.short_in(self.s)}](#{self.cite_anchor(k)})")
        loc = f", {self._locator(m[3])}" if m[3] else ""
        colon = "\\" if (not plain and m.string.startswith(":", m.end())
                          and lists.MARKS.fullmatch(m.string, 0, m.start())) else ""
        return "[" + "; ".join(out) + loc + "]" + colon

    def _locator(self, loc: str) -> str:
        """The locator of a citation in the language of the page: "Theorems 2.1 and 2.3" is "Định lý 2.1 và 2.3" in
        Vietnamese. The words are those of the cross-references (kind.* in strings.yaml), and "and" comes from
        cite.two. A kind word changes only before a number, a Roman number, a single capital or §; another word
        (pp., a name) stays as the author wrote it."""
        if self.text_lang == "en" or self.text_lang != self.s.lang:
            return loc
        if self._loc is None:
            words: dict[str, str] = {}
            for k in _LOC_KINDS:
                en, tr = self.s.english.get(f"kind.{k}", ""), self.s(f"kind.{k}")
                if en and tr != en:
                    words[en.lower()] = words[_plural(en).lower()] = tr
            two = self.s("cite.two", first="\x01", second="\x02")
            alt = "|".join(sorted(map(re.escape, words), key=len, reverse=True)) or "(?!)"
            self._loc = (words, re.compile(r"\b(?i:(" + alt + r"))\b(?=\s+(?:[\d(§]|[IVXLC]+\b|[A-Z](?![a-z])))"),
                         re.compile(r"(?<=[\d)A-Z])\s+and\s+(?=[\d(§]|[IVXLC]+\b|[A-Z](?![a-z])|(?i:" + alt
                                    + r")\b)"),
                         two[two.find("\x01") + 1:two.find("\x02")])
        words, kind, conj, and_ = self._loc
        if and_:        # first: the "and" before a kind word is found by the English word
            loc = conj.sub(lambda m: and_, loc)
        return kind.sub(lambda m: words[m[1].lower()], loc)

    def _left_concept(self, m: re.Match, i: int):
        """C003: a [[...]] that is no concept reference, so the page, the PDF and the EPUB print it as written: an id
        that is not one of the registry, as [[nilpotent group]] (A15, 2026-12-28), or a text after | with a bracket or
        a line break in it. A forward reference, [[id>]] or [[id>|text]], is one."""
        body = m[1]
        shown = m[0] if m[2] == "]]" else m[0] + "...]]"
        if _CONCEPT_ID.fullmatch(body):
            self.fault(i, "C003", f"{shown} prints as written: the text after | has a bracket, or the reference goes "
                       "on to the next line", "take the brackets out of the text after |, and keep the reference on "
                       "one line")
            return
        cid = re.sub(r"[^a-z0-9]+", "-", body.lower()).strip("-") or "id"
        text = body.strip() or "text"
        # with a text after |, as [[nilpotent group|nhóm lũy linh]], only the id changes
        like = f"[[{cid}|...]]" if m[2] == "|" else f"[[{cid}]] or [[{cid}|{text}]]"
        self.fault(i, "C003", f"{shown} is no concept reference: an id has lower-case letters, digits and hyphens "
                   "only, so the page and the book print it as written",
                   f"write the id of the concept of the registry, as {like}")

    def _concept(self, m: re.Match, i: int, plain: bool) -> str:
        """`[[id]]`, `[[id|text]]` or `[[id>]]`: the term (or the text), with a link to the home in this volume, and
        at the first use in a chapter a short reference to the home, as "A1 §3.2", in the margin of the PDF."""
        cid, forward, alias = m[1], bool(m[2]), m[3]
        reg = self.concepts
        c = reg.get(cid) if reg is not None else None
        if c is None:
            self.fault(i, "C003", f"[[{cid}]] names no concept of the registry",
                       "add the concept to concepts/<shelf>.yaml, or correct the id")
            return alias or cid.replace("-", " ")
        lang = self.text_lang
        text = alias or c.term_of(lang)
        if not alias and lang not in c.term:
            self.warn(i, "I002", f"[[{cid}]] has no {self.s.lang} term in the registry, so it prints the English "
                      f"term {text}", f"write [[{cid}|...]] with the word of the text, or add `term: {self.s.lang}:` "
                      f"to {cid} in {c.path}")
        h = c.home
        if h is None:
            if forward:
                self.listed(i, "C009", f"[[{cid}>]] is a promise: the concept {cid} has no home yet")
            else:
                self.fault(i, "C003", f"the concept {cid} has no home yet", f"mark the reference forward: [[{cid}>]]")
            return text
        link = self._link[0] if self._link else []
        if not forward:
            # a Link section may use the concepts of its volume wherever that volume stands in the series. A
            # prerequisite is read first wherever it stands on the shelf (F6 comes before A4 and G1 in series.yaml),
            # so the order of the places counts only within the volume.
            if h.volume in link:
                pass
            elif h.volume not in self.allowed:
                self.fault(i, "C006", f"the concept {cid} has its home in {h.volume}, which is not a prerequisite of "
                           f"{self.volume.code}", f"add {h.volume} to the prerequisites, or put the text in a Link "
                           f"section: ## Title {{#sec:... link={h.volume}}}")
            elif h.volume == self.volume.code and h.place > self.place and h.volume in self.codes:
                self.fault(i, "C003", f"the concept {cid} is used before its home {c.home_key}",
                           f"mark the reference forward: [[{cid}>]]")
        if plain or self.collect:
            return text
        lab = self.labels.get(h.label)
        local = lab is not None and lab.volume == self.volume.code
        out = f"[{text}](#{lab.anchor})" if local else text
        if lab is not None and cid not in self.used and (h.volume, str(h.chapter)) != (self.volume.code, self.chap):
            where = self.s("concept.home", volume=h.volume, section=lab.number or lab.title)
            where = f"[{where}](#{lab.anchor})" if local else where
            out += f"[{where}]{{.homeref latex-cmd=\"mhbhomeref\"}}"
        self.used.add(cid)
        return out

    def cite_anchor(self, key: str) -> str:
        return f"ref-{self.chap or self.scope or 'front'}-{key}".replace(".", "-")

    def ref_text(self, key: str, part: str = "", bare: bool = False) -> tuple[str, Label | None]:
        """The text of a reference to a label: "Theorem 4.2", "Theorem 4.2(b)", "(4.1)", "A1, Theorem 4.2". `bare`
        leaves out the code of another volume, for a reference whose text names the volume right before it."""
        lab = self.labels.get(key)
        if lab is None:
            return self.open_text(key, part), None
        if lab.kind == "equation":
            text = self.s("ref.equation", number=lab.number + part)
        elif lab.kind == "section" and "." not in lab.number and lab.number:
            word = "appendix" if lab.number.isalpha() else "chapter"
            text = self.s("ref.number", word=self.s(f"kind.{word}"), number=lab.number + part)
        elif lab.number:
            text = self.s("ref.number", word=self.s(f"kind.{lab.kind}"), number=lab.number + part)
        elif lab.kind == "section":
            text = lab.title + part
        else:
            text = self.s("ref.unnumbered", word=self.s(f"kind.{lab.kind}"), section=lab.section) + part
        if lab.volume != self.volume.code and not bare:
            return self.s("ref.other_volume", volume=lab.volume, ref=text), lab
        return text, lab

    def open_text(self, key: str, part: str = "") -> str:
        """The text of an open reference, to a label that does not exist yet: "Theorem (limit algebra)", made of the
        kind of its prefix and the words of the label, with names of people as names ("Theorem
        (Bolzano-Weierstrass)"). An equation prints only its name, as "(sum rule)", as it prints only its number
        once it exists. Never "??" or the label itself."""
        prefix, _, words = key.partition(":")
        kind = {"chk": "check", "pit": "pitfall"}.get(prefix) or PREFIXES.get(prefix, "")
        name = self.name_words(words)
        if kind == "equation":
            return self.s("ref.equation", number=name) + part
        word = self.s(f"kind.{kind}") if kind else ""
        return self.s("ref.open", word=word, name=name).strip() + part

    def known_names(self) -> dict[str, str]:
        """The names of people and the other words with a capital: NAMES, and the words with a capital in the
        English terms of the concepts registry ("Cauchy sequence", "LU decomposition"), by their lower case."""
        if self._names is None:
            names = dict(NAMES)
            reg = self.concepts
            for c in (reg.concepts.values() if reg is not None else []):
                for t in [c.term.get("en", "")] + list(c.forms.get("en") or []):
                    for w in re.findall(r"[^\W\d_]+", t or ""):
                        if w[:1].isupper() and w.lower() not in PARTICLES:
                            names.setdefault(w.lower(), w)
            self._names = names
        return self._names

    def name_words(self, words: str) -> str:
        """The words of a label as text: "bolzano-weierstrass" is "Bolzano-Weierstrass", "cauchy-sequence" is
        "Cauchy sequence", "lu-decomposition" is "LU decomposition". Two names of people in a row keep the hyphen."""
        names = self.known_names()
        out: list[str] = []
        person = False
        for w in words.split("-"):
            p = names.get(w)
            is_person = p is not None and not p.isupper()
            if out:
                out.append("-" if person and is_person else " ")
            out.append(p or w)
            person = is_person
        return "".join(out)

    def ref_word(self, key: str, lab: Label | None) -> str:
        """The kind word that the text of a reference prints, as "Exercise" for "Exercise 6.3", or "" for a reference
        that prints no word: an equation "(4.1)", or a section with no number that prints its title."""
        if lab is None:
            prefix = key.partition(":")[0]
            kind = {"chk": "check", "pit": "pitfall"}.get(prefix) or PREFIXES.get(prefix, "")
            return "" if kind in ("", "equation") else self.s(f"kind.{kind}")
        if lab.kind == "equation":
            return ""
        if lab.kind == "section":
            if not lab.number:
                return ""
            if "." not in lab.number:
                return self.s("kind.appendix" if lab.number.isalpha() else "kind.chapter")
        return self.s(f"kind.{lab.kind}")

    def doubled_word(self, m: re.Match, i: int, key: str, lab: Label | None, text: str):
        """R011: the kind word right before a reference, as "Exercise @exr:x", prints twice: "Exercise Exercise 6.3".
        The reference prints its kind word itself. R012: a noun of another kind there, or of a name, as "Weyl's
        theorem @cor:x", prints two nouns in a row: "Weyl's theorem Corollary 8.2"."""
        word = self.ref_word(key, lab)
        if not word or self.collect:
            return
        hit = re.search(r"(?<!\w)(" + re.escape(word) + r"s?)\s+$", m.string[:m.start()], re.I)
        if hit:
            self.warn(i, "R011", f"the word {hit[1]} before @{key} prints twice: \"{hit[1]} {text}\"",
                      f"write @{key} alone: it prints \"{text}\"")
            return
        noun = _NOUNS.get(self.text_lang, _NO_NOUN).search(m.string[:m.start()])
        if noun:
            self.warn(i, "R012", f"the noun {noun[1]} right before @{key} prints as \"{noun[1]} {text}\"",
                      f"put the reference in parentheses, as \"{noun[1]} (@{key})\", or leave out the noun: "
                      f"the reference prints \"{text}\"")

    def open_ref(self, i: int, key: str):
        """A reference to no label. In a draft volume the label may come with a chapter that is not written yet
        (writers write chapters in parallel), so it is an open reference (R010, a warning). In a complete volume it
        is a fault (R002). A label that a release had and that is gone is R003 in any case."""
        if self.volume.code in self.drafts:
            self.warn(i, "R010", f"@{key} names no label yet: an open reference of the draft volume {self.volume.code}",
                      f"the chapter that defines {key} is not merged yet; it is a fault (R002) once "
                      f"{self.volume.code} is complete. Check the spelling of the label")
        else:
            self.fault(i, "R002", f"@{key} names no label")

    def _xref(self, m: re.Match, i: int, at: int | None = None) -> str:
        """The text of a reference. `at` is where the text of a reference to an equation alone in parentheses
        starts, at its parenthesis, which goes: "N4 (@eq:x)" prints "N4 (7.3)", as "N4, @eq:x" does."""
        key, part = m[1], (m[2] or "")[1:-1]
        text, lab = self.ref_text(key, part)
        if lab is not None or key.split(":")[0] in PREFIXES or key.split(":")[0] in ("chk", "pit"):
            self.doubled_word(m, i, key, lab, text)
        if lab is not None and not self.collect:
            self.seen.add(key)
            if key in self.state.link_sections and (self._link is None or self._link[2] != key):
                self.fault(i, "C006", f"@{key} refers to a Link section",
                           "a Link section ties to another volume, and no other text may depend on it")
        if lab is None:
            if key.split(":")[0] in PREFIXES or key.split(":")[0] in ("chk", "pit"):
                self.open_ref(i, key)
                return text
            return m.group(0)          # not a reference, as an address
        if lab.volume != self.volume.code:
            before = m.string[:m.start() if at is None else at]
            if re.search(r"(?<![\w.-])" + re.escape(lab.volume) + r",?[ \t]+$", before):
                return self.ref_text(key, part, bare=True)[0]       # "A1, @thm:x": the code prints once
            return text
        return f"[{text}](#{lab.anchor})"

    # ------------------------------------------------------------------ the index
    def _terms(self, ln: str, i: int) -> str:
        """Put an anchor before each term and mark of a line of prose, and keep its words for the checks."""
        if self.collect or self.role == "solutions" or not self.chap:
            return ln
        ws, caps = index.words(ln)
        self.case.update(w for w in ws if w.islower())
        self.case.update("^" + w for w in caps)
        line = self._line0 + i
        refs = [lab.number for lab in (self.labels.get(k) for k, _ in _XREF.findall(ln))
                if lab and lab.volume == self.volume.code and lab.number]
        self.prose.append(index.Prose(self.sec, len(self.index), self._path, line, ws, refs))
        if "**" not in ln and "idx" not in ln:
            return ln
        spans = _concept_spans(ln)
        if self.text_lang == "en":
            found = index.hits(ln)
        else:           # a long term of the language: a term of the registry, or bold in a concept reference
            found = index.hits(ln, index.WORDS_OTHER, self._known_term, spans)
        names = []
        for h in found:
            if h.kind == "term" and self.concepts is not None:
                self._bold(h.text, i, ln.find(h.text) + 1)
            names.append(f"idx-{len(self.index)}")
            self._place(h, names[-1], i, refs)
        # A term inside a concept reference, as [[derandomization|**Derandomization**]], gets its anchor before the
        # [[: inside it the anchor ([]{#idx-3}) is a bracket in the text of the reference, which _CONCEPT does not
        # read, so up to mhb 0.2.53 the page, the PDF and the EPUB printed the reference as it was written.
        for h, a in reversed(list(zip(found, names, strict=True))):
            at = next((s for s, e in spans if s < h.pos < e), h.pos)
            ln = ln[:at] + f"[]{{#{a}}}" + ln[at:]
        return ln

    def _known_term(self, text: str) -> bool:
        """Whether a bold text is a term of a concept of the registry, or one of its forms, in the language of the
        text."""
        from .concepts import norm
        if self._terms_of is None:
            reg = self.concepts
            self._terms_of = {norm(x) for c in (reg.concepts.values() if reg is not None else ())
                              for x in c.names(self.text_lang)}
        return norm(text) in self._terms_of

    def _bold(self, text: str, i: int, col: int):
        """C001: a bold term is the term of a concept whose home is this section. In another language the term is the
        one of that language in the registry (I002, a warning); a concept with no term in the language takes any bold
        text at its home."""
        lang = self.text_lang
        if lang != "en":
            from .concepts import norm
            mine = self.concepts.homed_in(self.here)
            hit = [c for c in mine if lang in c.term and norm(text) in {norm(x) for x in c.names(lang)}]
            free = [c for c in mine if lang not in c.term and c.id not in self.bolded]
            if hit or free:
                self.bolded.update(c.id for c in (hit or free[:1]))
                return
            want = ", ".join(f"**{c.term[lang]}** ({c.id})" for c in mine if lang in c.term)
            self.warn(i, "I002", f"the bold term {text} is not the {lang} term of a concept homed here" +
                      (f"; the registry has {want}" if want else ""),
                      "use the term of the concept registry, or do not make the text bold", col=max(col, 1))
            return
        cs = self.concepts.find(text)
        mine = [c for c in cs if c.home and c.home.key == self.here]
        if mine:
            self.bolded.update(c.id for c in mine)
            return
        if cs:
            c = cs[0]
            self.fault(i, "C001", f"the bold term {text} is the term of the concept {c.id}, whose home is "
                       f"{c.home_key or 'not set'}",
                       f"write [[{c.id}]] here, or move the home of {c.id} to {self.here}", col=max(col, 1))
        else:
            self.fault(i, "C001", f"the bold term {text} is not the term of a concept of the registry",
                       f"add a concept with home {self.here} to concepts/{self.volume.shelf}.yaml, or do not make it "
                       "bold", col=max(col, 1))

    def _place(self, hit, anchor_id: str, i: int, refs: list[str] | None = None):
        if hit is None or self.collect or not self.chap:
            return
        self.index.append(index.Place(hit.kind, hit.text, hit.key, anchor_id, self.sec, hit.start, len(self.index),
                                      self._path, self._line0 + i, refs or []))

    # ------------------------------------------------------------------ the text
    def text(self, md: str) -> str:
        lines = md.split("\n")
        self._out: list[str] = []
        self._stack: list[_Open] = []
        self._display: int | None = None   # the output line where an open display starts
        self._listing: _Listing | None = None   # the open Go listing
        fence: str | None = None
        for i, ln in enumerate(lines):
            top = self._stack[-1] if self._stack else None
            if fence is None and (top is None or top.kind not in OUT_OF_TEXT):   # their body is read again, below
                self._curly(ln, i)
            if fence is None and top is None and self.role == "solutions" and not self._taken:
                self._loose(ln, i)
            if top is not None and top.kind in CAPTURED:
                if fence is None and _CLOSE.match(ln) and not top.depth:
                    self._close(i)
                    continue
                if _FENCE.match(ln) or fence:
                    fence = _flip(fence, ln)
                elif _CLOSE.match(ln):
                    top.depth -= 1
                elif _OPEN.match(ln):
                    top.depth += 1
                top.body.append(ln)
                continue
            if _FENCE.match(ln) or fence:
                was = fence
                self._fence_form(ln, fence, i)
                fence = _flip(fence, ln)
                if was is None and fence:
                    ln = self._code_open(ln, i)
                elif was and fence is None and self._listing is not None:
                    self._emit(ln)
                    self._code_close(i)
                    continue
                elif self._listing is not None:
                    self._listing.lines.append(ln)
                self._emit(ln)
                continue
            if _CLOSE.match(ln):
                if not self._stack:
                    self.fault(i, "S004", "a ::: closes no block")
                    continue
                self._close(i)
                continue
            m = _OPEN.match(ln)
            if m:
                self._open(m, i)
                continue
            m = _HEAD.match(ln)
            if m:
                self._head(m, i)
                continue
            self._line(ln, i)
        if fence:
            self.fault(len(lines) - 1, "S004", "a code block is not closed")
        while self._stack:
            self.fault(self._stack[-1].start, "S004", f"the block {self._stack[-1].kind} is not closed")
            self._close(len(lines) - 1)
        return "\n".join(self._out)

    def _emit(self, ln: str):
        """Add a line of output; a statement head that waits goes in front of the first paragraph."""
        top = next((o for o in reversed(self._stack) if o.head), None)
        if top is not None:
            if not ln.strip():
                return
            head, top.head = top.head, ""
            if re.match(r"^\s*(\$\$|[-*+] |\d+\. |```|~~~|:::|\||#|>)", ln):
                self._out += [head, ""]
            else:
                ln = f"{head} {ln}"
        self._out.append(ln)

    def _code_open(self, ln: str, i: int) -> str:
        """Check the line that opens a code block, and give the line that pandoc reads. Pandoc takes an info string
        of one word, or attributes in braces: ```go file=examples/A1/lu/lu.go region=factor is no code block for it,
        so a Go listing becomes ```{.go data-file="..." data-region="..."}."""
        lang = re.sub(r"^(`{3,}|~{3,})\s*", "", ln).strip("{} .")
        if not lang:
            self.fault(i, "S004", "a code block needs a language, as ```text")
        m = _INFO.match(ln)
        if m:
            fence, lang, rest = m.groups()
            a = attrs(rest)
            if not a or _ATTR.sub("", rest).strip():
                self.fault(i, "S004", f"pandoc cannot read the code block ```{lang} {rest}",
                           "write the language alone, as ```go, then file=... and region=... for a Go listing")
                return f"{fence}{lang}"
            self._listing = _Listing(a.get("file", ""), a.get("region", ""), i)
            if a.get("file"):   # the name of the file, over the listing
                if self._out and self._out[-1].strip() and not any(o.head for o in self._stack):
                    self._out.append("")    # pandoc reads a div only after a blank line, not right after text
                self._emit(f'::: codesrc\n[`{a["file"]}`]{{latex-cmd="mhbcodesrc"}}\n:::\n')
            return f"{fence}{{.{lang} " + " ".join(f'data-{k}="{v}"' for k, v in a.items()) + "}"
        if lang == "go":
            self.fault(i, "X001", "a Go listing needs file= and region=",
                       "the Go code of the text comes from examples/: write ```go file=examples/<code>/<pkg>/<file>.go "
                       "region=<name>, with the code between // region <name> and // endregion in that file")
        return ln

    def _fence_form(self, ln: str, fence: str | None, i: int):
        """S012: a fence that mhb reads as the start or the end of a code block, where pandoc does not print a code
        block. Pandoc ends a code block only at a fence with nothing after it, so with ```go as the end of one block
        and the start of the next the rest of the page prints as code. A code block inside display math or inside a
        figure (whose body is its caption, and a caption is text) prints as text."""
        if self.collect:
            return
        f = _FENCE.match(ln)
        if not f:
            return
        if fence is not None:
            if f.group(1).startswith(fence) and ln[len(f.group(1)):].strip():
                self.fault(i, "S012", f"pandoc does not end a code block at {ln.strip()[:40]}, with text after the "
                           "fence, and prints the rest of the page as code",
                           f"end the block with {fence} alone on its line, and open the next block after it")
            return
        if self._display is not None:
            self.fault(i, "S012", "a code block inside display math prints as text",
                       "close the display with $$ before the code block")
        elif any(o.kind == "figure" for o in self._stack):
            self.fault(i, "S012", "a code block inside a figure prints as text: the body of a figure is its caption",
                       "put the code block before or after the figure")

    def _code_close(self, i: int):
        """The end of a Go listing: check it against its region."""
        lst, self._listing = self._listing, None
        self._check_listing(lst)

    def _check_listing(self, lst: _Listing):
        if self.collect:
            return
        i, name, f = lst.start, lst.region, lst.file
        hint = f"the code between ``` and ``` is a copy of the lines between // region {name} and // endregion in {f}"
        if not f or not name:
            self.fault(i, "X001", "a Go listing needs file= and region=", hint)
            return
        path = os.path.normpath(os.path.join(self.root, f))
        if not f.startswith("examples/") or not path.startswith(os.path.join(os.path.normpath(self.root), "examples")):
            self.fault(i, "X001", f"the listing names {f}, which is not under examples/", hint)
            return
        if not os.path.isfile(path):
            self.fault(i, "X001", f"the listing names {f}, which does not exist", hint)
            return
        got = region(open(path, encoding="utf-8").read(), name)
        if got is None:
            self.fault(i, "X001", f"{f} has no region {name}",
                       f"mark the code in {f} with a line // region {name} before it and // endregion after it")
            return
        want, at = got
        text, code = _code_lines(lst.lines), _code_lines(want)
        if text == code:
            return
        k = next((k for k, (a, b) in enumerate(zip(text, code, strict=False)) if a != b), min(len(text), len(code)))
        off = next((j for j, ln in enumerate(lst.lines) if ln.strip()), 0)   # the first line of code in the text
        line = i + 1 + off + min(k, len(text) - 1) if text else i
        fl = at + 1 + next((j for j, ln in enumerate(want) if ln.strip()), 0) + k
        if k < len(text) and k < len(code):
            msg = f"the listing differs from region {name} of {f}:{fl}: the file has {code[k].strip()!r}"
        elif k < len(code):
            msg = f"the listing stops before the end of region {name} of {f}: the file goes on at line {fl}"
        else:
            msg = f"the listing has more lines than region {name} of {f}"
        self.fault(line, "X001", msg, hint + "; copy the region again")

    def _line(self, ln: str, i: int):
        """A line of text outside a code block."""
        s = ln.strip()
        if self._display is None and _COMMENT.match(ln):
            self._emit("")          # a comment, as <!-- mhb:allow W003 reason -->, is not printed
            return
        if self._display is None and s.startswith("$$"):
            self._display = len(self._out)
            ends = s.count("$$") >= 2
        elif self._display is not None:
            ends = "$$" in s
        else:
            self._forms(ln, i)
            if not s.startswith("|") and not (self._stack and self._stack[-1].kind == "figure"):
                ln = self._terms(ln, i)
            self._emit(self.inline(ln, i))
            return
        m = _EQ.match(ln) if ends else None
        if m:
            self._equation(m, i)
            return
        bad = _EQ_ANY.search(ln) if ends else None
        if bad:
            self.fault(i, "S004", f"{{#{bad.group(1)}}} after $$ is not a label, so it prints as text", NOT_A_LABEL,
                       col=bad.start(0) + 1 + ln[bad.start(0):].find("{"))
        self._emit(ln)
        if ends:
            self._display = None

    def _forms(self, ln: str, i: int):
        """Faults for the forms that the format does not allow, outside code and mathematics."""
        if self.collect:
            return
        bare = _MATH.sub("", _CODE.sub("", ln))
        m = _RAW_HTML.search(bare)
        if m:
            self.fault(i, "S004", f"raw HTML {m.group(0)} is not allowed", col=ln.find(m.group(0)) + 1)
        if "\\begin" in bare or "\\newcommand" in bare:
            self.fault(i, "S004", "raw LaTeX outside mathematics is not allowed")
        if re.search(r"\[\^[^\]]+\]", bare):
            self.fault(i, "S004", "footnotes are not allowed: put the note into the text or into notes.md")
        if re.search(r"!\[[^\]]*\]\(", bare):
            self.fault(i, "S004", "images are not allowed: draw a figure with a figure program")
        self._dollars(ln, i)
        self._table_bars(ln, i)
        self._table_tex(ln, i)

    def _table_tex(self, ln: str, i: int):
        """S013: TeX in a row of a pipe table outside $...$ and code. The reader, the EPUB and the PDF print it as it
        is, with its backslash, caret or underscore. S014: in a summary, a row with the name of a Greek letter or a
        sign = < > in words, which is often a formula outside $...$."""
        if self.collect:
            return
        got = table_tex(ln)
        if got:
            k, tex = got
            self.warn(i, "S013", f"the table row shows the TeX {tex} as it is, outside $...$",
                       "put the mathematics of the cell in $...$, or write it in words", col=k + 1)
        if self._path.endswith("summary.md"):
            word = summary_formula(ln, self.text_lang)
            if word:
                self.warn(i, "S014", f"the row of the summary has {word} outside $...$; is it a formula?",
                          "put a formula in $...$; a name of the subject in words (gamma function) is right",
                          col=max(ln.find(word), 0) + 1)

    def _table_bars(self, ln: str, i: int):
        """S011: a bare bar | in the inline math of a row of a pipe table. Pandoc and mhb read the math as one piece,
        but GitHub and other Markdown readers split the cell at the bar, so the row breaks there."""
        if self.collect or not ln.lstrip().startswith("|"):
            return
        for k, tex in table_bars(ln):
            self.fault(i, "S011", f"a bar | in the math ${tex}$ of a table row; GitHub and other Markdown readers "
                       "split the cell there",
                       f"write ${unbar(tex)}$: \\lvert and \\rvert for |x|, \\mid for \"such that\", "
                       "\\| or \\lVert and \\rVert for a norm", col=k + 1)

    def _dollars(self, ln: str, i: int):
        """S006: a dollar sign that pandoc does not take for inline mathematics prints as it is."""
        if self.collect:
            return
        k = dollars(ln)
        if k is not None:
            self.fault(i, "S006", "pandoc does not read this $ as inline math, and the page prints the dollar sign",
                       "write no space after the opening $ and none before the closing $, and no digit right after "
                       "it, as $c_1 =$ or $c_1 = 0$; write \\$ for a dollar sign", col=k + 1)

    def _curly(self, ln: str, i: int):
        """S007: a curly quote in the braces of pandoc attributes. Pandoc then does not read the attributes, and the
        page prints the mark as text, as {.idx sub=“của vectơ”}."""
        if self.collect:
            return
        k = curly(ln)
        if k is not None:
            self.fault(i, "S007", "pandoc does not read attributes with curly quotes, and the page prints them as text",
                       'write straight quotes in the braces, as {.idx sub="..."}', col=k + 1)

    def _loose(self, ln: str, i: int):
        """S008: a line of solutions.md outside its solution, hint and answer blocks. The build keeps only these
        blocks (the solutions go to the appendix, the answers to the end of the chapter), so a loose figure or
        paragraph is in neither the PDF nor the site. Blank lines, headings and comments are not printed anyway."""
        if self.collect or not ln.strip() or _HEAD.match(ln) or _COMMENT.match(ln) or _CLOSE.match(ln):
            return
        m = _OPEN.match(ln)
        s = _SPEC.match(m.group(2)) if m else None
        if s and s.group(1) in OUT_OF_TEXT:
            return
        self.fault(i, "S008", "solutions.md keeps only its solution, hint and answer blocks; the build drops this "
                   "line, so it is in neither the PDF nor the site",
                   "put it inside the solution, hint or answer block that it belongs to")

    def _equation(self, m: re.Match, i: int):
        key = m.group(2)
        start = self._display if self._display is not None else len(self._out)
        if self.collect:
            num = self.number("eq")
            self.register(key, "equation", num, label_id(key), i)
        else:
            self.number("eq")
            lab = self.labels.get(key)
            num = lab.number if lab else "?"
        self._emit(f"{m.group(1)}\\tag{{{num}}}$$")
        self._out.insert(start, f"[]{{#{label_id(key)}}}")
        self._display = None

    def _head(self, m: re.Match, i: int):
        level, title, extra = len(m.group(1)), m.group(2), m.group(3) or ""
        if self._stack:
            self.fault(i, "S004", "a heading inside a block is not allowed")
        if level == 1 or level > 3:
            self.fault(i, "S004", "inside a file only ## and ### headings are allowed")
            level = min(max(level, 2), 3)
        key_m = re.search(r"#(\S+)", extra)
        key = key_m.group(1) if key_m else ""
        a = attrs(extra)
        anchor_id = label_id(key) if key else ""
        if key:
            if not re.fullmatch(LABEL, key):
                self.fault(i, "S004", f"{key} is not a label", NOT_A_LABEL)
            self.register(key, "section", self.sec if self.chap else "", anchor_id, i, title)
        if self._link and level <= self._link[1]:
            self._link = None
        if "link" in a:
            codes = [c.strip() for c in a["link"].split(",") if c.strip()]
            for c in codes:
                if self.codes and c not in self.codes:
                    self.fault(i, "C006", f"link={c} names no volume of the series")
            if not key:
                self.fault(i, "S004", "a Link section needs a label, as {#sec:basis-link link=A1}")
            self._link = (codes, level, key)
            self.links.append((key, a["link"], self._path, self._line0 + i))
            if self.collect and key:
                self.state.link_sections[key] = codes
        ident = f"#{anchor_id}" if anchor_id else ""
        self._emit(f"{'#' * (level + 1)} {self.inline(title, i, plain=True)} {{{ident} .unnumbered}}"
                   .replace("{ ", "{"))

    # ------------------------------------------------------------------ blocks
    def _open(self, m: re.Match, i: int):
        colons, spec = m.group(1), m.group(2)
        s = _SPEC.match(spec)
        if not s or s.group(1) not in KINDS:
            word, *rest = spec.split()
            if word in KINDS and rest and ":" in rest[0] and not re.fullmatch(LABEL, rest[0]):
                self.fault(i, "S004", f"::: {word} {rest[0]}: {rest[0]} is not a label", NOT_A_LABEL)
            else:
                self.fault(i, "S004", f"::: {word} is not a block of the format",
                           f"the blocks are {', '.join(KINDS)}")
            self._stack.append(_Open("unknown", start=i, close=colons))
            self._emit(f"{colons} {{.unknown}}")
            return
        kind, key, name, a = s.group(1), s.group(2) or "", s.group(3), attrs(s.group(4) or s.group(5) or "")
        if s.group(4) and re.search(r"(?:^|\s)#\S", re.sub(r'"[^"]*"', "", s.group(4))):
            like = f"{s.group(1)} {KINDS[s.group(1)].prefix or 'thm'}:x"
            self.fault(i, "S004", f"::: {s.group(1)} {{{s.group(4)}}}: a {{#...}} of a block is not read",
                       f"the label of a block goes after its kind, as ::: {like}")
        k = KINDS[kind]
        if key and k.prefix and key.split(":")[0] != k.prefix:
            what = "name" if k.refers else "have"
            self.fault(i, "R001", f"a {kind} must {what} a label {k.prefix}:..., not {key}")
        if k.refers and not key:
            self.fault(i, "S004", f"::: {kind} needs the label of its {'check' if kind == 'answer' else 'block'}")
        if self._stack and kind not in ("proof", "figure", "informal", "note"):
            self.fault(i, "S004", f"a {kind} block cannot be inside a {self._stack[-1].kind} block")
        o = _Open(kind, key, label_id(key) if key and not k.refers else "", start=i, close=colons,
                  out_at=len(self._out), attrs=a)
        self._stack.append(o)
        getattr(self, f"_open_{kind}", self._open_box)(o, name, k, i)

    def _anchor(self, o: _Open, number: str) -> str:
        if not o.anchor:
            o.anchor = f"{o.kind}-{(self.chap or 'front').lower()}-{number or self._n['anon']}".replace(".", "-")
            self._n["anon"] += 1
        return o.anchor

    def _numbered(self, o: _Open, k: Kind, i: int) -> str:
        num = self.number(k.counter)
        if o.label:
            if self.collect:
                self.register(o.label, o.kind, num, o.anchor, i)
        self._anchor(o, num)
        return num

    def _head_text(self, word: str, number: str, name: str | None, i: int, extra: str = "") -> str:
        t = f"{word} {number}".strip() + extra
        if name:
            t += f" ({self.inline(name, i, plain=True)})"
        return t + "."

    def _open_statement(self, o: _Open, name: str | None, k: Kind, i: int):
        num = self._numbered(o, k, i)
        if "lean" in o.attrs and k.formal:
            self.lean_reasons.append((o.label, o.attrs["lean"], self._path, self._line0 + i))
        if k.formal and not self.collect:
            self.formal.append(Formal(o.kind, o.label, o.attrs.get("lean"), self._path, self._line0 + i))
        if name and o.kind in ("theorem", "algorithm"):
            self._place(index.name_hit(name), o.anchor, i)
        text = self._head_text(self.s(f'kind.{o.kind}'), num, name, i)
        head = f"[{text}]{{latex-cmd=\"mhbsthead\"}}"
        if o.kind == "algorithm":
            # the anchor goes inside the head: the PDF keeps the head, its anchor and the box together (\mhbalgohead,
            # from the class algohead in filters/mhb.lua; filters/site.lua reads it as any \mhbsthead)
            self._emit(f"[[]{{#{o.anchor}}}{text}]{{.algohead latex-cmd=\"mhbsthead\"}}")
            self._emit("")
            return
        self._emit(f"{o.close} {{#{o.anchor} .stmt .{o.kind} latex-env=\"{k.env}\"}}")
        o.head = head

    _open_definition = _open_theorem = _open_proposition = _open_lemma = _open_corollary = _open_statement
    _open_example = _open_remark = _open_algorithm = _open_statement

    def _open_exercise(self, o: _Open, name: str | None, k: Kind, i: int):
        num = self._numbered(o, k, i)
        lvl = o.attrs.get("level", "")
        level = int(lvl) if lvl.isdigit() and 1 <= int(lvl) <= 4 else 0
        if not level:
            self.fault(i, "S004", "an exercise needs a level from 1 to 4, as {level=2}")
        src = o.attrs.get("source", "")
        if src and src not in self.refs:
            self.fault(i, "R005", f"the source {src} of the exercise is not in refs/")
        if src and src not in self.cited and src in self.refs:
            self.cited.append(src)
            self.cited_all.add(src)
        yes = ("true", "yes")
        ex = Exercise(o.label, num, level, src, o.attrs.get("lean") in yes, o.attrs.get("compute") in yes,
                      self._path, self._line0 + i, concepts=self._trains(o.attrs.get("concepts", ""), i))
        if not self.collect:
            self.exercises.append(ex)
        stars = self.s("exercise.stars", level=level) if level else ""
        marks = "".join(f" ({self.s(f'exercise.{w}')})" for w, on in (("lean", ex.lean), ("compute", ex.compute)) if on)
        head = self._head_text(self.s("kind.exercise"), num, name, i, (f" {stars}" if stars else "") + marks)
        self._emit(f"{o.close} {{#{o.anchor} .exercise latex-env=\"{k.env}\"}}")
        o.head = f"[{head}]{{latex-cmd=\"mhbsthead\"}}"

    def _trains(self, value: str, i: int) -> tuple[str, ...]:
        """The concepts that an exercise trains, from {concepts=basis,dimension}. The text does not print them. A pack
        (`mhb pack`) has them, so that learn3 can show the exercises of a concept."""
        ids = tuple(dict.fromkeys(c.strip() for c in value.split(",") if c.strip()))
        if self.concepts is None:
            return ids
        for cid in ids:
            c = self.concepts.get(cid)
            if c is None:
                self.fault(i, "C003", f"concepts={cid} names no concept of the registry",
                           "give the ids of concepts/ with commas and no spaces, as {level=2 concepts=basis,dimension}")
            elif c.home is not None and self.allowed is not None and c.home.volume not in self.allowed:
                self.fault(i, "C006", f"the concept {cid} of the exercise has its home in {c.home.volume}, which is "
                           f"not a prerequisite of {self.volume.code}")
        return ids

    def _open_figure(self, o: _Open, name: str | None, k: Kind, i: int):
        num = self._numbered(o, k, i)
        prog = o.attrs.get("fig", "")
        if not prog:
            self.fault(i, "S004", "a figure needs the name of its program, as {fig=a1-planes-meet}")
        elif not self.collect:
            self.figures.append(prog)
            if o.label and self.role != "index" and o.label not in self.seen:
                self.warn(i, "R004", f"the figure {o.label} comes before the text refers to it",
                          f"refer to it with @{o.label} before the figure")
            if not _figure_exists(self.root, self.volume.code, prog):
                self.fault(i, "F001", f"the figure program figs/{self.volume.code}/{prog}.py does not exist")
        base = os.path.join(self.figdir, prog)
        pic = base                      # the picture of the web and of the EPUB
        if self.fig_variant and self.text_lang != "en":
            if any(os.path.exists(base + self.fig_variant + e) for e in (".pdf", ".png")):
                base += self.fig_variant     # the picture with the labels of the language (mhb figs --lang)
                pic = base
            else:
                # Not drawn here (its draw failed): the committed picture of the language beside the program, not
                # the English one. The PDF keeps the English picture, as LaTeX takes no SVG.
                there = os.path.join(self.root, "figs", self.volume.code, prog + self.fig_variant)
                if any(os.path.exists(there + e) for e in (".svg", ".png")):
                    pic = there
        pdf = next((base + e for e in (".pdf", ".png") if os.path.exists(base + e)), base + ".pdf")
        svg = next((pic + e for e in (".svg", ".png") if os.path.exists(pic + e)), pic + ".svg")
        width = o.attrs.get("width", "")
        try:
            w = float(width) if width else 0.8
        except ValueError:
            self.fault(i, "S004", f"the width {width} of a figure must be a number from 0.1 to 1")
            w = 0.8
        word = self.s("kind.figure")
        alt = ""
        if prog and not self.collect:   # the alt of the record, of the sidecar in a translated book; else the caption
            from .figs import figure_alt
            folder = self.fig_variant[1:] if self.fig_variant and self.text_lang != "en" else ""
            alt = figure_alt(self.root, self.volume.code, prog, folder)
            alt = alt.replace("&", "&amp;").replace('"', "&quot;").replace("$", "&#36;")   # $: no math for notation
        self._emit(f"{o.close} {{#{o.anchor} .mhbfig num=\"{num}\" word=\"{word}\" pdf=\"{pdf}\" svg=\"{svg}\" "
                   f"name=\"{prog}\" width=\"{w:g}\"" + (f" alt=\"{alt}\"" if alt else "") + "}")

    def _box(self, o: _Open, kind: str, title: str):
        k = KINDS[kind]
        ident = f"#{o.anchor} " if o.anchor else ""
        title = title.replace('"', "&quot;")
        self._emit(f"{o.close} {{{ident}.box .{kind} latex-env=\"{k.env}\" title=\"{title}\"}}")

    def _open_box(self, o: _Open, name: str | None, k: Kind, i: int):
        """pitfall, check and informal: a box with a title."""
        if o.label:
            self.register(o.label, o.kind, "", o.anchor, i)
        title = self.s(f"kind.{o.kind}")
        if name:
            title += f" ({self.inline(name, i, plain=True)})"
        self._box(o, o.kind, title)

    def _open_note(self, o: _Open, name: str | None, k: Kind, i: int):
        who = o.attrs.get("for", "")
        if who not in NOTES:
            self.fault(i, "S004", "a note needs for=parents, for=teachers or for=history")
            who = "history"
        title = self.s(f"note.{who}")
        if name:
            title += f" ({self.inline(name, i, plain=True)})"
        self._box(o, "note", title)

    def _open_proof(self, o: _Open, name: str | None, k: Kind, i: int):
        self._emit(f"{o.close} {{.proof latex-env=\"mhbproof\"}}")
        title = self.inline(name, i, plain=True) if name else self.s("kind.proof")
        o.head = f"[{title}.]{{.prooftitle latex-cmd=\"mhbprooftitle\"}}"

    def _open_lean(self, o: _Open, name: str | None, k: Kind, i: int):
        if o.label and o.label.split(":")[0] not in TIED:
            self.fault(i, "R001", f"a lean box names a statement, not {o.label}")
        d = self.state.lean.get(o.label)
        why = lean_partial(d)
        self._box(o, "lean", self.s("kind.lean" if why is None else "kind.lean_partial"))
        if o.label and not self.collect:
            self.boxes.append((o.label, self._path, self._line0 + i))
        if o.label and not self.collect and o.label not in self.labels:
            self.fault(i, "R002", f"the lean box names {o.label}, which is no label")
        if d is None:
            self._emit(self.s("lean.missing", label=o.label))
            return
        if why is not None:     # the docstring is English: another language gives the place of the docstring
            path, line, url = self._lean_source(d)
            self._emit(self.s("lean.partial", why=why) if self.s.lang == "en" else
                       self.s("lean.partial_link", path=path, line=line, url=url))
            self._emit("")
        self._emit(self.s("lean.name", name=f"`{d.get('name', '')}`"))
        self._emit("")
        full = str(d.get("statement", "")).split("\n")
        shown, cut = lean_shown(d.get("statement", ""))
        if cut:     # the PDF and the EPUB show the first lines and where the rest is; the site shows it all
            self._emit("::: {.lean-short}")
            self._lean_code(shown)
            self._emit(self._lean_more(d))
            self._emit(":::")
            self._emit("")
            self._emit("::: {.lean-full}")
            self._lean_code(full)
            self._emit(":::")
            self._emit("")
        else:
            self._lean_code(full)
        done = "sorryAx" not in (d.get("axioms") or [])
        self._emit(self.s("lean.complete" if done else "lean.open"))

    def _lean_code(self, lines: list[str]):
        self._emit("```lean")
        self._out += lines
        self._emit("```")
        self._emit("")

    def _lean_more(self, d: dict) -> str:
        """The line under a cut statement: the file and the line of the full statement in math3-lean."""
        path, line, url = self._lean_source(d)
        return self.s("lean.more", path=path, line=line, url=url)

    def _lean_source(self, d: dict) -> tuple[str, int, str]:
        """The file, the line and the URL of a statement in math3-lean."""
        path = str(d.get("file") or (str(d.get("module", "")).replace(".", "/") + ".lean"))
        lines = d.get("lines") or [1]
        line = int(lines[0]) if isinstance(lines, list) and lines else 1
        repo, commit = self.state.lean_at
        return path, line, f"https://github.com/{repo}/blob/{commit}/{path}#L{line}"

    def _open_answer(self, o: _Open, name, k, i):
        self._out_of_text(o, i)

    _open_solution = _open_hint = _open_answer

    def _out_of_text(self, o: _Open, i: int):
        if self.role != "solutions" and not self.collect:
            self.fault(i, "S004", f"a {o.kind} block belongs in solutions.md")
        if o.kind == "answer":
            if self.collect:
                self.state.answered.add(o.label)
        elif self.collect:
            got = self.state.solved.setdefault(o.label, set())
            if o.kind in got:
                self.diags.fault(self._path, self._line0 + i, 1, "E002", f"the exercise {o.label} has two {o.kind}s")
            got.add(o.kind)

    # ------------------------------------------------------------------ the end of a block
    def _close(self, i: int):
        o = self._stack.pop()
        if o.head:                       # a block with no body: the head stands alone
            self._out.append(o.head)
            o.head = ""
        if o.kind == "algorithm":
            self._algorithm(o)
            return
        if o.kind in OUT_OF_TEXT:
            self._take_out(o, i)
            return
        if o.kind == "proof":
            self._qed()
        if o.kind == "exercise" and o.label:
            self._links([("solution", f"sol-{label_id(o.label)}"), ("hint", f"hint-{label_id(o.label)}")],
                        self.state.solved.get(o.label, set()))
            if not self.collect and self.exercises:
                self.exercises[-1].text = "\n".join(self._out[o.out_at:])
        if o.kind == "check" and o.label and o.label in self.state.answered:
            self._links([("answer", f"ans-{label_id(o.label)}")], {"answer"})
        self._out.append(o.close)

    def _links(self, targets: list[tuple[str, str]], have: set[str]):
        links = [f"[{self.s(f'kind.{k}')}](#{a}){{.pageref}}" for k, a in targets if k in have]
        if links:
            self._out += ["", f"[{' · '.join(links)}]{{latex-cmd=\"mhbsolrefs\"}}"]

    def _algorithm(self, o: _Open):
        """The numbered steps of an algorithm, its prose, and its code blocks. A fence opens a code block here as in
        the text, with or without a blank line before it, and a Go listing gets its file name and its check (X001);
        the lines of the block are code, not prose."""
        self._out.append(f"{o.close} {{.algorithm latex-env=\"mhbalgo\"}}")
        fence: str | None = None
        for j, ln in enumerate(o.body):
            at = o.start + 1 + j
            if _FENCE.match(ln) or fence:
                was = fence
                self._fence_form(ln, fence, at)
                fence = _flip(fence, ln)
                if was is None and fence:
                    self._out.append(self._code_open(ln, at))
                    continue
                self._out.append(ln)
                if was and fence is None:
                    if self._listing is not None:
                        self._code_close(at)
                    self._out.append("")
                elif self._listing is not None:
                    self._listing.lines.append(ln)
                continue
            lab = _EQ_ANY.search(ln)
            if lab and not self.collect:
                self.fault(at, "S004", f"{{#{lab.group(1)}}}: a display in an algorithm has no number, so its label "
                           "prints as text", "leave the label out, or put the display outside the algorithm",
                           col=ln.rfind("{#") + 1)
            m = _ALG_LINE.match(ln)
            if not m:
                self._out.append(self.inline(ln, o.start + 1 + j))
                continue
            num, bars, text = m.groups()
            self._dollars(text, o.start + 1 + j)
            cm = ""
            if " ▷ " in text:
                text, c = text.split(" ▷ ", 1)
                cm = f" [{self.inline(c, o.start + 1 + j)}]{{.cm latex-cmd=\"mhbalcm\"}}"
            self._out.append(f"[{num}]{{.ln depth=\"{bars.count('|')}\"}}{self.inline(text, o.start + 1 + j)}{cm}")
            self._out.append("")
        self._out.append(o.close)

    def _take_out(self, o: _Open, i: int):
        """Convert a solution, a hint or an answer for the appendix or the end of the chapter."""
        if self.collect:
            return
        if o.kind == "answer":
            lab = self.labels.get(o.label)
            if lab is None:
                self.fault(o.start, "R002", f"the answer names {o.label}, which is no check")
                return
            number, stars, target = lab.section, "", lab.anchor
        else:
            lab = self.labels.get(o.label)
            if lab is None or lab.kind != "exercise":
                self.fault(o.start, "R002", f"the {o.kind} names {o.label}, which is no exercise")
                return
            ex = next((e for e in self.exercises if e.label == o.label), None)
            number, target = lab.number, lab.anchor
            stars = self.s("exercise.stars", level=ex.level) if ex and ex.level else ""
        prefix = {"answer": "ans", "solution": "sol", "hint": "hint"}[o.kind]
        anchor = f"{prefix}-{label_id(o.label)}"
        keep = (self._out, self._stack, self._display, self.role, self._line0, self._taken)
        self._line0, self._taken = self._line0 + o.start + 1, True
        body = self.text("\n".join(o.body))
        self._out, self._stack, self._display, self.role, self._line0, self._taken = keep
        block = Block(o.kind, number, target, anchor, stars, self.chap, body)
        (self.answers if o.kind == "answer" else self.solutions).append(block)

    def _qed(self):
        """Put the end mark of a proof at the end of its last paragraph, or on a line of its own after a display,
        a list or a block."""
        out = self._out
        j = len(out) - 1
        while j >= 0 and not out[j].strip():
            j -= 1
        last = out[j] if j >= 0 else ""
        mark = "[∎]{.qed latex-cmd=\"mhbqed\"}"
        if j >= 0 and last.strip() and not re.match(r"^\s*(\$\$|[-*+] |\d+\. |```|~~~|:::|\||#)", last) \
                and not last.rstrip().endswith("$$"):
            out[j] = last.rstrip() + " " + mark
        else:
            out += ["", mark]


def glue(head: str, text: str) -> str:
    """Put a head in front of the first paragraph of a text, or on its own line when the text starts with a display,
    a list or a block."""
    body = text.strip("\n")
    if body and not re.match(r"^\s*(\$\$|[-*+] |\d+\. |```|~~~|:::|\||#|\[\]\{#|>)", body):
        return f"{head} {body}"
    return f"{head}\n\n{body}"


def _figure_exists(root: str, code: str, name: str) -> bool:
    """A program figs/<code>/<name>.py, or a module of figs/<code>/ that registers <name> with @figure."""
    if os.path.exists(os.path.join(root, "figs", code, name + ".py")):
        return True
    from .figs import known
    return name in known(root, code)
