"""The index of a volume.

An entry comes from three places:

- a term in bold in a prose paragraph of a chapter, where the text defines it. Bold in an algorithm, a statement
  head, a table, a code block, a figure caption, a solution or a hint is not a term, and neither is a run-in head
  (`**Positivity.**`, bold that ends with a stop), a word of pseudocode (`**for**`, `**return**`) or a reference;
- the name of a theorem or an algorithm: `**Theorem (Convex hull).**` gives the entry "convex hull";
- a mark: `[text]{.idx}` for a place that talks about a term without defining it, `[text]{.idx sub="of a basis"}` for
  a sub-entry of it, or `[text]{.idx key="matrix!Gram"}` with another key, where `!` separates the main entry from
  the sub-entry. Bold with the mark `{.noidx}`
  (`**text**{.noidx}` or `[**text**]{.noidx}`) is not a term.

A term has at most 6 words in English (WORDS): a longer bold text is a sentence. In another language it has at most
10 (WORDS_OTHER), as Vietnamese writes each syllable as a word, and a term of the concept registry in that language, or
bold inside a concept reference, goes in at any length.

The key of an entry is its text in lower case, without its mathematics. Entries with the same key merge, and a
plural merges with its singular when the volume has both (the concept registry does not yet say which plurals fold). The
first word keeps its capital when it is a proper name: a word in bold at the start of a sentence is put in lower
case only when the volume also writes it in lower case.

The converter puts an anchor before each place. The PDF prints the page of each anchor with `\\mhbpages`, which
reads the page numbers of the labels (refcount), merges equal pages and prints the page of a definition in bold:
no external index program runs. The EPUB has no pages: it links each entry to the sections where it occurs.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from .util import tex

# the words of pseudocode and the small words that bold only stresses
STOP = {"if", "then", "else", "else if", "elif", "do", "for", "for each", "for all", "while", "repeat", "until",
        "loop", "return", "then return", "procedure", "function", "to", "and", "or", "not", "end", "continue",
        "break", "yield", "in", "is", "are", "no", "all", "each", "one", "only", "both", "every", "never", "always",
        "must", "may", "before", "after", "once", "twice", "first", "last", "next", "same", "other", "none"}

_CODE = re.compile(r"`[^`\n]*`")
_MATH = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$")
_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*(\{\.noidx\})?")
_MARK = re.compile(r"\[([^\[\]]+)\]\{\.idx(?:\s+(key|sub)=\"([^\"]*)\")?\s*\}")
_NOIDX = re.compile(r"\[\*\*(.+?)\*\*\]\{\.noidx\}")
_START = re.compile(r"(?:^\s*(?:(?:[-*+]|\d+\.|>)\s+)*|[.!?:]\)?\s+)$")
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.I)
_WORD = re.compile(r"[^\W\d_](?:[\w'’-]*\w)?")
# the most words of a bold term: English, and another language, as Vietnamese, which writes each syllable as a word:
# "Bài toán kích thước mạch nhỏ nhất" (7) is "Minimum circuit size problem" (4)
WORDS = 6
WORDS_OTHER = 10


@dataclass
class Hit:
    kind: str       # "term" (bold), "name" (of a theorem or an algorithm) or "mark"
    text: str       # as written, with its mathematics
    key: str        # the key of a mark, "main!sub", or ""
    pos: int        # where the anchor goes in the line
    start: bool     # at the start of a sentence: the case of the first word says nothing


@dataclass
class Place:
    kind: str
    text: str
    key: str
    anchor: str
    section: str    # "2.3.4", or "2.3" in the intro of a chapter
    start: bool
    order: int
    path: str = ""
    line: int = 0
    refs: list[str] = field(default_factory=list)   # the numbers that the references of its line name


@dataclass
class Entry:
    text: str
    places: list[Place] = field(default_factory=list)
    subs: dict[str, Entry] = field(default_factory=dict)
    see: str = ""   # the term that the book uses for this word (from the concept registry)


def mask(ln: str) -> str:
    """The line with its code and mathematics blanked out, at the same length."""
    f = lambda m: "\x01" * len(m.group(0))  # noqa: E731
    return _MATH.sub(f, _CODE.sub(f, ln))


def plain(s: str) -> str:
    """A line with the index marks taken out: `[text]{.idx ...}` gives text, `**text**{.noidx}` gives **text**."""
    s = _MARK.sub(lambda m: m.group(1), s)
    s = _NOIDX.sub(lambda m: f"**{m.group(1)}**", s)
    return s.replace("**{.noidx}", "**")


def is_term(text: str, words: int = WORDS, known: Callable[[str], bool] | None = None) -> bool:
    """Bold that can be a term: not a run-in head, not a word of pseudocode or of stress, not a reference, with
    some words outside its mathematics, and not a whole sentence: at most `words` words, or any number for a term
    that `known` knows (a term of the concept registry)."""
    if re.search(r"[.:;,?!]$", text) or "??" in text or "@" in text or "](" in text or _ARTICLE.match(text):
        return False
    k = key(text)
    if not k or k in STOP:
        return False
    return len(k.split()) <= words or (known is not None and known(text))


def _start(masked: str, pos: int) -> bool:
    return bool(_START.search(masked[:pos]))


def hits(ln: str, words: int = WORDS, known: Callable[[str], bool] | None = None,
         spans: list[tuple[int, int]] | None = None) -> list[Hit]:
    """The terms and marks of one line of prose, in order. `words` and `known` are those of is_term; bold inside one
    of `spans` (the concept references of the line) goes in at any length."""
    m = mask(ln)
    out, taken = [], []
    for x in _MARK.finditer(m):
        text = ln[x.start(1):x.end(1)]
        k = x.group(3) or ""
        if x.group(2) == "sub":   # [Gram matrix]{.idx sub="of a basis"}: entry "Gram matrix", sub-entry "of a basis"
            k = f"{key(text)}!{k}"
        out.append(Hit("mark", text, k, x.start(), _start(m, x.start())))
        taken.append(x.span())
    for x in _NOIDX.finditer(m):
        taken.append(x.span())
    for x in _BOLD.finditer(m):
        if x.group(2) or any(a <= x.start() < b for a, b in taken):
            continue
        text = ln[x.start(1):x.end(1)]
        linked = any(a < x.start() < b for a, b in spans or ())
        if is_term(text, words, (lambda _: True) if linked else known):
            out.append(Hit("term", text, "", x.start(), _start(m, x.start())))
    return sorted(out, key=lambda h: h.pos)


def name_hit(name: str) -> Hit | None:
    """The entry of the name of a statement, "The Bernstein basis" or "(The Bernstein basis)": the name without its
    article."""
    m = re.match(r"^\s*\((.*)\)\s*$", name or "")
    text = _ARTICLE.sub("", (m.group(1) if m else name or "").strip())
    return Hit("name", text, "", 0, True) if key(text) else None


def text_only(s: str) -> str:
    """Text without Markdown: emphasis, links and code marks go."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\{[^}]*\}", r"\1", s)
    s = s.replace("**", "").replace("`", "")
    s = re.sub(r"(?<![\w\\])\*(\S(?:.*?\S)?)\*", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def key(text: str) -> str:
    """The key: lower case, without mathematics, Markdown or end punctuation."""
    s = text_only(_MATH.sub(" ", text)).lower()
    s = re.sub(r"\s+", " ", s).strip(" ,;:.()'\"-")
    return s if re.search(r"[^\W\d_]", s) else ""


_TOKEN = re.compile(r"[^\W\d_](?:[\w'’-]*\w)?|[.!?:](?=\s)")


def words(ln: str) -> tuple[list[str], list[str]]:
    """The words of a line of prose, without its code and mathematics, and the words with a capital in the middle of
    a sentence."""
    ws, caps, start = [], [], True
    for m in _TOKEN.finditer(mask(ln).replace("\x01", " ")):
        w = m.group(0)
        if len(w) == 1 and w in ".!?:":
            start = True
            continue
        ws.append(w)
        if not start and w[:1].isupper():
            caps.append(w)
        start = False
    return ws, caps


def display(text: str, start: bool, case: Counter) -> str:
    """The text of an entry. At the start of a sentence (and in the name of a statement) the first word goes to lower
    case, unless the volume writes it more often with its capital in the middle of a sentence than in lower case:
    so "Gram matrix" and "Euler characteristic" keep their capital, and "Row space" does not. `case` counts the
    words in lower case under their own name and the words with a capital under "^" + word."""
    t = text_only(text)
    if start:
        m = _WORD.match(t)
        w = m.group(0) if m else ""
        if w[:1].isupper() and w[1:] == w[1:].lower() and case[w.lower()] >= case["^" + w]:
            t = t[:1].lower() + t[1:]
    return t


def _singular(k: str, keys: set[str]) -> str:
    """The singular of a key whose last word is plural, when the volume has it."""
    for end, rep in (("ies", "y"), ("es", ""), ("s", "")):
        if k.endswith(end) and len(k) > len(end) + 2:
            s = k[:-len(end)] + rep
            if s in keys:
                return s
    return k


def fold(places: list[Place]) -> dict[str, str]:
    """The key of each place, with the plural folded to the singular when both are in the volume."""
    raw = {}
    for p in places:
        if p.kind == "mark" and p.key:
            raw[id(p)] = p.key.split("!", 1)[0].strip().lower()
        else:
            raw[id(p)] = key(p.text)
    keys = set(raw.values())
    return {i: _singular(k, keys) for i, k in raw.items()}


def entries(places: list[Place], case: Counter) -> dict[str, Entry]:
    """The entries of a volume by key, with their places in the order of the text."""
    keys = fold(places)
    out: dict[str, Entry] = {}
    for p in sorted(places, key=lambda p: p.order):
        k = keys[id(p)]
        if p.kind == "mark" and p.key:
            main, _, sub = p.key.partition("!")
            e = out.setdefault(k, Entry(main.strip()))
            if sub.strip():
                e = e.subs.setdefault(sub.strip().lower(), Entry(sub.strip()))
        else:
            e = out.setdefault(k, Entry(""))
        e.places.append(p)
    for k, e in out.items():
        if not e.text:
            best = next((p for p in e.places if p.kind == "term" and not p.start and key(p.text) == k), None) \
                or next((p for p in e.places if not p.start and key(p.text) == k), None) \
                or next((p for p in e.places if key(p.text) == k), None) or e.places[0]
            e.text = display(best.text, best.start, case)
    return out


def sort_key(s: str, lang: str = "en") -> str:
    if lang == "vi":
        return _vi_key(s)
    s = unicodedata.normalize("NFKD", _MATH.sub("", s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def letter(s: str, lang: str = "en") -> str:
    """The letter of the group of an entry; "" for the group of symbols, which comes first."""
    if lang == "vi":
        first = _vi_letters(s)[:1]
        return unicodedata.normalize("NFC", first[0][0] + first[0][1]).upper() if first else ""
    k = sort_key(s)
    return k[:1].upper() if k[:1].isalpha() else ""


# The order of the Vietnamese alphabet (the letters f, j, w and z of foreign words where the Latin alphabet has them),
# and of the tones: none, grave (huyền), hook (hỏi), tilde (ngã), acute (sắc), dot below (nặng). A letter with a
# breve, a circumflex or a horn is a letter of its own; the tones only order words that are the same without them.
# This is the order of Vietnamese dictionaries and of the Vietnamese collation of Unicode CLDR.
_VI_ALPHABET = ["a", "a\u0306", "a\u0302", "b", "c", "d", "đ", "e", "e\u0302", "f", "g", "h", "i", "j", "k", "l", "m",
                "n", "o", "o\u0302", "o\u031b", "p", "q", "r", "s", "t", "u", "u\u031b", "v", "w", "x", "y", "z"]
_VI_RANK = {x: k for k, x in enumerate(_VI_ALPHABET)}
_VI_MARKS = "\u0306\u0302\u031b"
_VI_TONES = "\u0300\u0309\u0303\u0301\u0323"


def _vi_letters(s: str) -> list[tuple[str, str, int]]:
    """The letters and digits of a text, each as (base, letter mark, tone)."""
    s = unicodedata.normalize("NFD", text_only(_MATH.sub("", s)).lower())
    out: list[tuple[str, str, int]] = []
    for c in s:
        if unicodedata.combining(c):
            if out and c in _VI_MARKS:
                b, _, t = out[-1]
                out[-1] = (b, c, t)
            elif out and c in _VI_TONES:
                b, m, _ = out[-1]
                out[-1] = (b, m, _VI_TONES.index(c) + 1)
        elif c.isalnum() or c == " ":
            out.append((c, "", 0))
    while out and out[0][0] == " ":
        out.pop(0)
    return out


def _vi_key(s: str) -> str:
    """The key of a Vietnamese entry: the letters in the order of the alphabet, then the tones."""
    letters = _vi_letters(s)
    first = "".join(c if c == " " or c.isdigit() else chr(0x100 + _VI_RANK.get(c + m, 0x80 + ord(c) % 0x7000))
                    for c, m, _ in letters)
    return first.rstrip() + "\x01" + "".join(str(t) for c, _, t in letters if c != " ")


def preview(p: Place, places: list[Place]) -> bool:
    """A term in bold in the intro of a chapter that a section of the chapter defines again: the intro only
    announces it."""
    return p.kind == "term" and "." not in p.section and any(
        q.kind == "term" and q.section.startswith(p.section + ".") for q in places)


def _defs(e: Entry) -> list[Place]:
    return [p for p in e.places if p.kind == "name" or (p.kind == "term" and not preview(p, e.places))]


def _pdf_pages(e: Entry) -> str:
    if not e.places:
        return ""
    defs = ",".join(p.anchor for p in _defs(e))
    return f"\\mhbpages{{{defs}}}{{{','.join(p.anchor for p in e.places)}}}"


def _epub_refs(e: Entry) -> str:
    seen: dict[str, tuple[str, bool]] = {}
    defs = _defs(e)
    for p in e.places:
        a, d = seen.get(p.section, (p.anchor, False))
        seen[p.section] = (a, d or p in defs)
    out = []
    for sec, (a, d) in seen.items():
        link = f"[{sec}](#{a})"
        out.append(f"**{link}**" if d else link)
    return ", ".join(out)


def add_see(es: dict[str, Entry], see: dict[str, str]):
    """A "see" entry for each word to avoid whose term the volume has, when the volume does not have the word."""
    for word, term in see.items():
        k, t = key(word), key(term)
        forms = [t, t + "s", t + "es"] + ([t[:-1] + "ies"] if t.endswith("y") else [])
        hit = next((es[f] for f in forms if f in es), None)
        if k and hit and k not in es:
            es[k] = Entry(word, see=hit.text)


def appendix(places: list[Place], case: Counter, s, see: dict[str, str] | None = None) -> str:
    """The Markdown of the appendix Index: a LaTeX block with page numbers for the PDF and a block with links to
    sections for the EPUB. `s` gives the fixed words; `see` gives the words to avoid with the term that the book
    uses."""
    es = entries(places, case)
    if not es:
        return ""
    add_see(es, see or {})
    lang = getattr(s, "lang", "en")
    order = sorted(es.values(), key=lambda e: (letter(e.text, lang) != "", sort_key(e.text, lang), e.text))
    pdf = ["\\begin{mhbindex}"]
    epub = []
    head = None
    word = s("index.see")
    for e in order:
        g = letter(e.text, lang)
        if g != head:
            head = g
            g = g or s("index.symbols")
            pdf.append(f"\\mhbidxletter{{{g}}}")
            epub.append(f"[{g}]{{.idxletter}}")
        if e.see:
            pdf.append(f"\\mhbidx{{{tex(e.text)}}}{{\\emph{{{tex(word)}}} {tex(e.see)}}}")
            epub.append(f"{e.text}, *{word}* {e.see}")
            continue
        pdf.append(f"\\mhbidx{{{tex(e.text)}}}{{{_pdf_pages(e)}}}")
        epub.append(f"{e.text} {_epub_refs(e)}".rstrip())
        for sub in sorted(e.subs.values(), key=lambda x: (sort_key(x.text, lang), x.text)):
            pdf.append(f"\\mhbidxsub{{{tex(sub.text)}}}{{{_pdf_pages(sub)}}}")
            epub.append(f" {sub.text} {_epub_refs(sub)}".rstrip())
    pdf.append("\\end{mhbindex}")
    return "\n\n".join([
        f"# {s('index.title')} {{#index}}",
        "```{=latex}\n" + tex(s("index.intro")) + "\n\n" + "\n".join(pdf) + "\n```",
        "::: {.index .html-only}\n" + s("index.intro_epub") + "\n\n" + "\n\n".join(epub) + "\n:::",
    ])


# ---------------------------------------------------------------------- checks
def twice(places: list[Place]) -> list[list[Place]]:
    """The terms in bold in two sections of a volume: for each, its places in bold, one for each section. Two places
    in one section (the text, then the definition that states it), the intro of a chapter that announces a term of
    the chapter, and a line that refers to the chapter of the first definition (a reminder) are not two
    definitions."""
    keys = fold(places)
    by: dict[str, list[Place]] = {}
    for p in sorted(places, key=lambda p: p.order):
        if p.kind == "term":
            by.setdefault(keys[id(p)], []).append(p)
    out = []
    for ps in by.values():
        ps = [p for p in ps if not preview(p, ps)]
        ps = ps[:1] + [p for p in ps[1:] if not any(chapter(r) == chapter(ps[0].section) for r in p.refs)]
        one = list({p.section: p for p in reversed(ps)}.values())[::-1]
        if len(one) > 1:
            out.append(one)
    return out


@dataclass
class Prose:
    section: str
    order: int      # the order of the next place, to compare with the places
    path: str
    line: int
    words: list[str]
    refs: list[str] = field(default_factory=list)   # the numbers that its references name: "2", "2.7", "2.7"


def chapter(section: str) -> str:
    """The chapter of a section: 2 for 2.7 and for 2, A for A.1."""
    return section.split(".")[0]


def early(places: list[Place], prose: list[Prose], short: int = 2) -> list[tuple[Place, Prose]]:
    """The terms in bold that a section before the one of their definition already uses: (definition, first use).
    Terms of fewer than `short` words are left out: a single word ("edge", "closed") is in the text long before the
    section that makes it precise. The intro of the chapter of the definition may name the term, and so may a line
    with a reference to the chapter of the definition: it tells the reader where the term comes."""
    keys = fold(places)
    defs: dict[tuple, Place] = {}
    for p in sorted(places, key=lambda p: p.order):
        if p.kind != "term" or preview(p, places):
            continue
        w = tuple(keys[id(p)].split())
        if len(w) >= short and w not in defs:
            defs[w] = p
    by_first: dict[str, list[tuple]] = {}
    for w in defs:
        by_first.setdefault(w[0], []).append(w)
    found: dict[tuple, Prose] = {}
    for pr in prose:
        ws = [x.lower() for x in pr.words]
        for i, x in enumerate(ws):
            for w in by_first.get(x, ()):
                d = defs[w]
                if w in found or d.order < pr.order or d.section == pr.section or \
                        d.section.startswith(pr.section + ".") or \
                        any(chapter(r) == chapter(d.section) for r in pr.refs):
                    continue
                n = len(w)
                got = ws[i:i + n]
                if len(got) == n and got[:-1] == list(w[:-1]) and _same_word(got[-1], w[-1]):
                    found[w] = pr
    return [(defs[w], pr) for w, pr in found.items()]


def _same_word(a: str, b: str) -> bool:
    return a == b or a in (b + "s", b + "es") or b in (a + "s", a + "es") or \
        (a.endswith("ies") and b == a[:-3] + "y") or (b.endswith("ies") and a == b[:-3] + "y")
