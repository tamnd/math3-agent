"""`mhb pack`: the text of the handbook as one file that learn3 installs.

learn3 (github.com/tamnd/learn3) is a place to learn with other people, and its reader shows the handbook next to the
posts, the notes and the exercises of a learner. It does not read Markdown. It reads a pack: a zip file with tables in
JSON (volumes, concepts, items, Lean statements) and one piece of HTML for each section. docs/pack.md of learn3
describes the format, and `learn3 pack check <file>` checks a pack against it.

The way of a volume into a pack is the way of the web reader, with three differences:

    PackBook, PackConverter   the Markdown of the volume, where a reference keeps its label (`[Theorem 4.2](thm:x)`)
                              and a concept keeps its id (`[basis](concept:basis)`), also into another volume. The
                              converter records each item with what it uses. Solutions, the index and the notation
                              are not in the text.
    reader.pandoc             the HTML of the site
    Fragment                  that HTML in the few tags and classes of the format, with no color and no script

Each volume and language is one piece of work in a process of its own (pool.py). It writes its files into a folder,
and the main process joins the tables and makes the zip file. The same commit gives the same bytes.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser

import yaml

from . import __version__, catalogue, languages, pool, reader, yamlio
from .book import Book
from .content import Volume
from .md import _SPEC, _XREF, KINDS, NOTES, Converter, label_id

FORMAT = 1
SUBJECT = "math"
LICENSES = {
    "CC BY-NC-SA 4.0": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
}
PROVED = ("theorem", "proposition", "lemma", "corollary", "algorithm")     # what a proof after it belongs to
ANSWERS = ("hint", "solution", "answer")
PARTS = ("notes", "summary", "exercises")
# how learn3 treats a kind: a statement or an exercise has a label, and a box has none
IS = {"proof": "box", "informal": "box", **dict.fromkeys(NOTES, "box"), "exercise": "exercise", "check": "exercise"}
EDITION = re.compile(r"^[0-9]+(?:\.[0-9]+)*$")
_LINKED = re.compile(r"^\[(.*)\]\(#[^)\s]*\)$", re.S)


# ------------------------------------------------------------------ the Markdown
@dataclass
class Item:
    """A thing with a label: a statement, an exercise, a check, a figure or an equation."""
    label: str
    kind: str
    number: str
    section: str
    title: str = ""
    level: int = 0
    lean: bool = False
    compute: bool = False
    concepts: list[str] = field(default_factory=list)


def path_of(rel: str) -> str:
    """The path of a file in the pack: content/A1-linear-algebra/02-systems/03-row-reduction.md gives
    A1/02-systems/03-row-reduction, and the index.md of a chapter gives A1/02-systems."""
    _, volume, folder, name = rel.split("/")
    code, stem = volume.split("-")[0], name.rsplit(".", 1)[0]
    return f"{code}/{folder}" if stem in ("index", "chapter") else f"{code}/{folder}/{stem}"


class PackConverter(Converter):
    """The converter of a volume for a pack: references by label, concepts by id, and the items with what they use."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.path = ""                                  # the section of the file being converted
        self.items: dict[str, Item] = {}
        self.uses: dict[str, dict[str, None]] = {}      # label: the labels and concepts it names, in order
        self.taken: dict[str, tuple[str, str]] = {}     # anchor of a solution, a hint or an answer: label, kind
        self._for = ""          # the label that a text outside the page belongs to
        self._proof = ""        # the statement that a proof belongs to: the last one, or the one the proof names
        self._english = False   # an English file in a translated book: the pack leaves it out

    def file(self, f, role: str = "section") -> str:
        self.path = path_of(f.source or f.rel)
        self._english = f.fallback
        self._proof = ""
        return super().file(f, role)

    def title(self, md: str, expand) -> str:
        """A title or a name as plain text with formulas between dollar signs."""
        return plain(expand(self.inline(md, plain=True)))

    # ------------------------------------------------------------------ what an item uses
    def _use(self, ref: str):
        to = [o.label for o in self._stack if o.label and o.kind in KINDS and not KINDS[o.kind].refers]
        if self._for:
            to.append(self._for)
        if self._proof and any(o.kind == "proof" for o in self._stack):
            to.append(self._proof)
        for label in to:
            if label != ref:
                self.uses.setdefault(label, {})[ref] = None

    def _record(self, label: str, kind: str, name: str = "", ex=None):
        """An item of the page. A thing with a label in a solution is no item: the page does not have it."""
        lab = self.labels.get(label)
        if self.collect or lab is None or self._taken or self._english or self.role == "solutions":
            return
        it = Item(label, kind, lab.number, self.path, name)
        if ex is not None:
            it.level, it.lean, it.compute, it.concepts = ex.level, ex.lean, ex.compute, list(ex.concepts)
            for c in ex.concepts:
                self.uses.setdefault(label, {})[f"concept:{c}"] = None
        self.items[label] = it

    # ------------------------------------------------------------------ inline
    def _xref(self, m: re.Match, i: int) -> str:
        out, key = super()._xref(m, i), m[1]
        if self.collect or key not in self.labels:
            return out
        self._use(key)
        return f"[{_LINKED.sub(r'\1', out)}]({key})"

    def _concept(self, m: re.Match, i: int, plain: bool) -> str:
        cid = m[1]
        if self.collect or self.concepts is None or self.concepts.get(cid) is None:
            return super()._concept(m, i, plain)
        self.used.add(cid)          # no note with the home: the link leads to the page of the concept
        self._use(f"concept:{cid}")
        text = _LINKED.sub(r"\1", super()._concept(m, i, plain))
        return text if plain else f"[{text}](concept:{cid})"

    def cite_anchor(self, key: str) -> str:
        return "ref-" + key.replace("+", "-")

    def _terms(self, ln: str, i: int) -> str:
        return ln

    # ------------------------------------------------------------------ blocks
    def _open(self, m: re.Match, i: int):
        s = _SPEC.match(m.group(2))
        kind, name = (s.group(1), s.group(3) or "") if s else ("", "")
        if kind == "proof" and (x := _XREF.search(name)) and x[1] in self.labels:
            self._proof = x[1]
        super()._open(m, i)
        o = self._stack[-1]
        if o.kind == "proof":           # `proof thm:x` and `proof {of=thm:x}` name the statement, and are no item
            if (of := o.attrs.get("of") or o.label) in self.labels:
                self._proof = of
        elif o.label and o.kind in KINDS and not KINDS[o.kind].refers:
            if o.kind in PROVED:
                self._proof = o.label
            self._record(o.label, o.kind, name, self.exercises[-1] if o.kind == "exercise" and self.exercises else None)

    def _box(self, o, kind: str, title: str):
        """A note is of the kind of its reader: parents, teachers or history."""
        if kind != "note":
            super()._box(o, kind, title)
            return
        who = o.attrs.get("for", "")
        title = title.replace('"', "&quot;")
        self._emit(f"{o.close} {{.box .{who if who in NOTES else 'history'} title=\"{title}\"}}")

    def _equation(self, m: re.Match, i: int):
        super()._equation(m, i)
        self._record(m.group(2), "equation")

    def _close(self, i: int):
        o = self._stack[-1]
        super()._close(i)
        if o.kind == "lean":            # the page of learn3 takes it from lean.json
            del self._out[o.out_at:]

    def _links(self, targets, have):
        pass                            # the page of learn3 knows the answers from items.json

    def _algorithm(self, o):
        keep, self._for = self._for, o.label
        super()._algorithm(o)
        self._for = keep

    def _take_out(self, o, i: int):
        self._for = o.label
        super()._take_out(o, i)
        self._for = ""
        if not self.collect and not self._english:
            prefix = {"answer": "ans", "solution": "sol", "hint": "hint"}[o.kind]
            self.taken[f"{prefix}-{label_id(o.label)}"] = (o.label, o.kind)


class PackBook(Book):
    """The handbook in one language, with the converter of the pack and without the appendices that a build makes."""

    converts = PackConverter

    def _solutions(self, v, conv) -> str:
        return ""

    def _notation(self, v, conv) -> str:
        return ""

    def _index(self, conv) -> str:
        return ""


_HOLD = re.compile(r"(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$|`[^`\n]*`")


def plain(md: str) -> str:
    """The text of a line of Markdown: no emphasis, no links, the signs of pandoc (’ “ ” – …), the formulas as they
    are."""
    keep: list[str] = []

    def hold(m: re.Match) -> str:
        t = m.group(0)
        keep.append(t[1:-1] if t[0] == "`" else t)
        return f"\x00{len(keep) - 1}\x00"

    s = _HOLD.sub(hold, " ".join(md.split()))
    s = re.sub(r"\[([^\[\]]*)\]\([^()\s]*\)", r"\1", s)
    s = re.sub(r"\\([^\w\s])", lambda m: f"\x01{ord(m[1])}\x01", s)
    s = re.sub(r"(\*{1,3})(?=\S)(.+?)(?<=\S)\1", r"\2", s)
    s = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", s)
    s = re.sub(r"(?<=\w)'|'(?=\d\ds?\b)", "’", s)
    s = re.sub(r"'([^']*)'", r"‘\1’", re.sub(r'"([^"]*)"', r"“\1”", s))
    s = s.replace("---", "—").replace("--", "–").replace("...", "…")
    s = re.sub(r"\x01(\d+)\x01", lambda m: chr(int(m[1])), s)
    return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m[1])], s)


# ------------------------------------------------------------------ the HTML
VOID = frozenset(("br", "img", "hr", "col", "input"))


class Node:
    __slots__ = ("tag", "attrs", "kids")

    def __init__(self, tag: str, attrs: dict | None = None, kids: list | None = None):
        self.tag, self.attrs, self.kids = tag, attrs or {}, kids if kids is not None else []

    @property
    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    @property
    def id(self) -> str:
        return self.attrs.get("id") or ""


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [Node("")]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, dict(attrs))
        self.stack[-1].kids.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, 0, -1):
            if self.stack[k].tag == tag:
                del self.stack[k:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def tree(text: str) -> Node:
    p = _Tree()
    p.feed(text)
    p.close()
    return p.stack[0]


def text_of(n) -> str:
    return n if isinstance(n, str) else "".join(text_of(k) for k in n.kids)


def write(kids: list) -> str:
    out = []
    for n in kids:
        if isinstance(n, str):
            out.append(html.escape(n, quote=False))
            continue
        attrs = "".join(f" {k}" if v is None else f' {k}="{html.escape(str(v))}"' for k, v in n.attrs.items())
        out.append(f"<{n.tag}{attrs}>")
        if n.tag not in VOID:
            out += [write(n.kids), f"</{n.tag}>"]
    return "".join(out)


def _blank(n) -> bool:
    return isinstance(n, str) and not n.strip()


def _anchor(n) -> bool:
    return isinstance(n, Node) and n.tag == "span" and bool(n.id) and not n.kids


TAG = re.compile(r"\\tag\*?\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
NUMBER = re.compile(r"^[0-9A-Za-z.*†‡′]{1,12}$")
SIGNS = {r"\ast": "*", r"\star": "*", r"\dagger": "†", r"\ddagger": "‡", r"\prime": "′", "'": "′"}
SAME = frozenset(("ul", "li", "blockquote", "thead", "tbody", "tr", "em", "strong", "sup", "sub", "br", "figcaption"))
ALIGN = {"al-l": "left", "al-r": "right", "al-c": "center"}
HEADS = frozenset(("head", "prooftitle", "box-title", "fig-n"))
BLOCKS = frozenset(k for k in KINDS if k not in ("figure", "algorithm", "note", "lean")) | frozenset(NOTES)


@dataclass
class Links:
    """Where the labels of the English book lead in the pack."""
    labels: dict                                # label: md.Label
    anchors: dict[str, str]                     # anchor: label
    sections: dict[str, str]                    # the label of a section of volumes.json: its path
    volumes: set[str]
    concepts: set[str]

    def item_at(self, label: str) -> str:
        """The section that has the item, or "" for a label that is no item of the pack."""
        lab = self.labels.get(label)
        if lab is None or lab.kind == "section" or lab.volume not in self.volumes \
                or os.path.basename(lab.path) == "solutions.md":        # 07-proj-resolutions.md is a section
            return ""
        return path_of(lab.path)

    def use(self, ref: str) -> str:
        """What a text names, as items.json has it: an item, a concept, or the section around a heading."""
        if ref.startswith("concept:"):
            return ref if ref[8:] in self.concepts else ""
        if ref in self.sections or self.item_at(ref):
            return ref
        lab = self.labels.get(ref)
        if lab is None or lab.kind != "section" or lab.volume not in self.volumes:
            return ""
        path = path_of(lab.path)
        return next((k for k, p in self.sections.items() if p == path), "")


class Fragment:
    """The HTML of a section, a hint, a solution or an answer in the tags and classes of the format."""

    def __init__(self, links: Links, path: str, figure, works: str = "", answer: bool = False,
                 cite=lambda key: ("", "")):
        self.links = links
        self.path = path
        self.figure_of = figure         # the name of a figure program: (file in the pack, width, height)
        self.works = works              # the section with the works that the chapter cites
        self.answer = answer
        self.cite = cite                # the key of a work: (its short form, its anchor in the section of the works)
        self.faults: list[str] = []
        self.kinds: set[str] = set()
        self.ids: set[str] = set()      # the ids of the result
        self._old: set[str] = set()     # the ids of the HTML of pandoc
        self._level = 1
        self._in_a = False

    def convert(self, text: str, titled: bool) -> str:
        root = tree(text)
        if titled:              # the page writes the title
            at = next((k for k, n in enumerate(root.kids) if isinstance(n, Node) and n.tag in ("h1", "h2")), None)
            if at is not None:
                del root.kids[at]
        self._collect(root)
        return re.sub(r"\n{2,}", "\n", write(self.many(root.kids))).strip("\n") + "\n"

    def _collect(self, n: Node):
        for k in n.kids:
            if isinstance(k, Node):
                if k.id:
                    self._old.add(k.id)
                self._collect(k)

    def fault(self, msg: str):
        self.faults.append(msg)

    # ------------------------------------------------------------------ ids and links
    def new_id(self, old: str) -> str:
        """The label of an item of this section, else the id as it is."""
        label = self.links.anchors.get(old, "")
        here = bool(label) and not self.answer and self.links.item_at(label) == self.path
        return label if here else old

    def ident(self, n: Node, labelled: bool = False) -> dict:
        """The id of a tag as an attribute. A block without a label has an id that the converter made, and nothing
        refers to it."""
        if not n.id or labelled and n.id not in self.links.anchors:
            return {}
        new = self.new_id(n.id)
        if new in self.ids:
            self.fault(f"the id {new} is there two times")
            return {}
        self.ids.add(new)
        return {"id": new}

    def target(self, href: str) -> str:
        """The address of a link in the pack, or "" when it leads to nothing that the pack has."""
        if re.match(r"https?://", href):
            return href
        if href.startswith("concept:"):
            return href if href[8:] in self.links.concepts else ""
        if href.startswith("#"):
            a = href[1:]
            if a in self._old:
                new = self.new_id(a)
                return new if new != a else href
            if a.startswith("ref-") and self.works:
                return f"/{self.works}#{a}"
            href = self.links.anchors.get(a, href)
        lab = self.links.labels.get(href)
        if lab is None:
            self.fault(f"the link {href} leads to nothing")
            return ""
        if lab.volume not in self.links.volumes:
            return ""
        if href in self.links.sections or self.links.item_at(href):
            return href
        if lab.anchor in self._old:
            return "#" + lab.anchor
        return f"/{path_of(lab.path)}#{lab.anchor}" if lab.kind == "section" else ""

    # ------------------------------------------------------------------ nodes
    def many(self, kids: list) -> list:
        return [x for k in self.settle(kids) for x in self.one(k)]

    def settle(self, kids: list) -> list:
        """The nodes with the anchor of an equation on its formula, and with the head of an algorithm in its block."""
        out: list = []
        for k in kids:
            if isinstance(k, Node) and "tex-d" in k.classes and (a := self._take_anchor(out, "eq-")):
                k.attrs["id"] = a
            elif isinstance(k, Node) and "algorithm" in k.classes:
                at = next((j for j in range(len(out) - 1, -1, -1) if not _blank(out[j])), -1)
                p = out[at] if at >= 0 else None
                span = next((x for x in p.kids if isinstance(x, Node) and "algohead" in x.classes), None) \
                    if isinstance(p, Node) and p.tag == "p" else None
                if span is not None:
                    del out[at:]
                    k.attrs["id"] = next((x.id for x in span.kids if _anchor(x)), "")
                    span.kids = [x for x in span.kids if not _anchor(x)]
                    k.kids.insert(0, p)
            out.append(k)
        return out

    def _take_anchor(self, out: list, prefix: str) -> str:
        """Take the empty anchor at the end of the nodes, also when a paragraph ends with it."""
        at = next((j for j in range(len(out) - 1, -1, -1) if not _blank(out[j])), -1)
        if at < 0 or isinstance(out[at], str):
            return ""
        n = out[at]
        if _anchor(n):
            if not n.id.startswith(prefix):
                return ""
            del out[at:]
            return n.id
        if n.tag == "p" or "cont" in n.classes:
            got = self._take_anchor(n.kids, prefix)
            if got and all(_blank(x) for x in n.kids):
                del out[at:]
            return got
        return ""

    def one(self, n) -> list:
        if isinstance(n, str):
            return [n]
        if re.fullmatch(r"h[1-6]", n.tag):
            self._level = max(2, min(int(n.tag[1]) - 1, self._level + 1))
            return [Node(f"h{self._level}", self.ident(n), self.many(n.kids))]
        make = getattr(self, "on_" + n.tag, None)
        if make is not None:
            return make(n)
        if n.tag in SAME:
            return [Node(n.tag, self.ident(n), self.many(n.kids))]
        self.fault(f"<{n.tag}> is not a tag of the format: {text_of(n).strip()[:60]!r}")
        return self.many(n.kids)

    def on_p(self, n: Node, attrs: dict | None = None) -> list:
        kids = self.settle(n.kids)
        first = next((k for k, x in enumerate(kids) if not _blank(x)), None)
        if first is None:
            return []
        attrs = dict(attrs or {})
        if _anchor(kids[first]):
            attrs |= self.ident(kids.pop(first))
        kids = [x for k in kids for x in self.one(k)]
        if all(_blank(x) for x in kids) and not attrs.get("id"):
            return []
        return [Node("p", attrs, kids)]

    def on_ol(self, n: Node) -> list:
        keep = {k: n.attrs[k] for k in ("start", "type") if n.attrs.get(k)}
        return [Node("ol", self.ident(n) | keep, self.many(n.kids))]

    def on_a(self, n: Node) -> list:
        if self._in_a:
            return self.many(n.kids)
        self._in_a = True
        kids = self.many(n.kids)
        self._in_a = False
        href = self.target(n.attrs.get("href") or "")
        return [Node("a", {"href": href}, kids)] if href else kids

    def on_code(self, n: Node) -> list:
        return [Node("code", {}, [text_of(n)])]

    def on_pre(self, n: Node) -> list:
        names = n.classes + [c for k in n.kids if isinstance(k, Node) for c in k.classes]
        lang = next((c for c in names if c not in ("sourceCode", "numberSource", "numberLines")), "text").lower()
        return [Node("pre", {"data-lang": lang}, [Node("code", {}, [text_of(n).rstrip("\n") + "\n"])])]

    def on_span(self, n: Node) -> list:
        cs = n.classes
        if "tex" in cs:
            return [self.formula(n, False)]
        if "ln" in cs:
            return []
        if "citation" in cs:
            return self.citation(text_of(n))
        name = "head" if HEADS & set(cs) else "qed" if "qed" in cs else "note" if "cm" in cs else ""
        if not name and set(cs) - {"num", "idx"}:       # idx: the index has no page here
            self.fault(f"the class {' '.join(cs)} of a <span> is not known: {text_of(n)[:60]!r}")
        kids = self.many(n.kids)
        if name == "note" and kids and isinstance(kids[0], str):
            kids[0] = kids[0].removeprefix("▷ ")
        attrs = self.ident(n) | ({"class": name} if name else {})
        return [Node("span", attrs, kids)] if attrs else kids

    def citation(self, text: str) -> list:
        """A citation that the converter left to pandoc, as `a theorem of @hopf1942`: the site prints the key, and a
        pack has the short form of the work, with a link when the chapter lists the work."""
        out = []
        for k, piece in enumerate(re.split(r"@([A-Za-z][A-Za-z0-9_+-]*)", text)):
            if k % 2 == 0:
                out.append(piece)
                continue
            short, anchor = self.cite(piece)
            if not short:
                self.fault(f"the work {piece} is not in refs/")
            href = self.target("#" + anchor) if anchor and not self._in_a else ""
            out.append(Node("a", {"href": href}, [short]) if href else short or piece)
        return [x for x in out if x != ""]

    def formula(self, n: Node, display: bool) -> Node:
        tex = text_of(n)
        attrs = ({"display": None} if display else {}) | self.ident(n)
        tags = TAG.findall(tex)
        if tags == ["?"]:       # a label in a solution has no number, and no text refers to it
            tex, tags = TAG.sub("", tex), []
        if display and tags:
            number = tags[0]
            for sign, c in SIGNS.items():
                number = number.replace(sign, c)
            number = re.sub(r"[${}\s()]", "", re.sub(r"\\(?:text|mathrm|rm)\b", "", number))
            if len(tags) > 1 or not NUMBER.match(number):
                self.fault(f"a formula needs one number of letters and digits: {', '.join(tags)}")
            else:
                attrs["data-number"] = number
            tex = TAG.sub("", tex)
        return Node("l3-math", attrs, [tex.strip()])

    def on_div(self, n: Node) -> list:
        cs = n.classes
        if "tex-d" in cs:
            return [self.formula(n, True)]
        if "cont" in cs:
            out = []
            for k in self.settle(n.kids):
                if isinstance(k, Node) and k.tag == "p":
                    out += self.on_p(k, {"class": "cont"})
                else:
                    out += self.one(k)
            if any(isinstance(x, Node) and x.tag == "p" for x in out) or all(_blank(x) for x in out):
                return out
            return [Node("p", {"class": "cont"}, out)]
        if "mhbrefs" in cs:
            return [Node("div", {"class": "works"}, self.many(n.kids))]
        if "algorithm" in cs:
            self.kinds.add("algorithm")
            return [Node("div", {"data-kind": "algorithm"} | self.ident(n, True), self.many(n.kids))]
        if "algline" in cs:
            ln = next((k for k in n.kids if isinstance(k, Node) and "ln" in k.classes), None)
            depth = next((c[1:] for c in cs if re.fullmatch(r"d\d+", c)), "0")
            attrs = {"class": "line", "data-depth": depth}
            if ln is not None:
                attrs["data-number"] = text_of(ln).strip()
            return [Node("div", attrs, self.many(n.kids))]
        kind = next((c for c in cs if c in BLOCKS), "")
        if kind:
            self.kinds.add(kind)
            return [Node("div", {"data-kind": kind} | self.ident(n, True), self.many(n.kids))]
        if cs and not {"sourceCode", "codesrc"} & set(cs):
            self.fault(f"the class {' '.join(cs)} of a <div> is not known: {text_of(n).strip()[:60]!r}")
        return self.many(n.kids)

    def on_figure(self, n: Node) -> list:
        img = next((k for k in n.kids if isinstance(k, Node) and k.tag == "img"), None)
        if img is None:
            self.fault("a figure has no picture")
            return self.many(n.kids)
        name = img.attrs.get("data-fig") or ""
        got = self.figure_of(name)
        kids = [k for k in n.kids if k is not img]
        if got is None:
            self.fault(f"the figure {name} has no picture: draw it with mhb figs")
        else:
            src, w, h = got
            attrs = {"src": src, "alt": img.attrs.get("alt") or name} | ({"width": w, "height": h} if w else {})
            kids.insert(0, Node("img", attrs))
        done = [k if isinstance(k, Node) and k.tag == "img" else x for k in self.settle(kids)
                for x in ([k] if isinstance(k, Node) and k.tag == "img" else self.one(k))]
        return [Node("figure", {"data-kind": "figure"} | self.ident(n, True), done)]

    def on_table(self, n: Node) -> list:
        kids = []
        for k in self.settle(n.kids):
            if isinstance(k, Node) and k.tag == "colgroup" or isinstance(k, str):
                continue
            if isinstance(k, Node) and k.tag == "tfoot":
                k.tag = "tbody"
            kids += self.one(k)
        return [Node("table", self.ident(n), kids)]

    def on_td(self, n: Node) -> list:
        keep = {k: n.attrs[k] for k in ("colspan", "rowspan") if n.attrs.get(k)}
        side = next((ALIGN[c] for c in n.classes if c in ALIGN), "")
        return [Node(n.tag, ({"class": side} if side else {}) | keep, self.many(n.kids))]

    on_th = on_td


_SVG_DROP = re.compile(r"<!--.*?-->|<!DOCTYPE[^>\[]*(?:\[[^\]]*\])?[^>]*>|<metadata\b.*?</metadata>", re.S)


def svg_clean(svg: str) -> str:
    """The picture without its comments and the data of the program that drew it."""
    return re.sub(r"\n\s*\n+", "\n", _SVG_DROP.sub("", svg))


# ------------------------------------------------------------------ the plan of a pack
@dataclass
class Section:
    ident: str          # the part of the reader (reader.plan)
    path: str
    kind: str
    title: str          # Markdown
    label: str = ""
    number: str = ""


@dataclass
class Unit:
    """A chapter, or the front or the back matter of a volume, which has no number."""
    number: str
    title: str          # Markdown
    sections: list[Section]


def plan(v: Volume, s) -> list[Unit]:
    """The chapters and sections of a volume in the order of the book."""
    out = []

    def matter(files, kind: str, title: str):
        rows = [Section(label_id(f"sec:{f.slug}"), path_of(f.source or f.rel), kind, f.title, f"sec:{f.slug}",
                        chr(ord("A") + k) if kind == "back" else "") for k, f in enumerate(files)]
        if rows:
            out.append(Unit("", title, rows))

    matter(v.front, "front", s("pack.front"))
    for ch in v.chapters:
        n, base = str(ch.num), f"{v.code}/{ch.folder}"
        rows = [Section(label_id(ch.label), base, "opening", ch.title, ch.label)]
        rows += [Section(label_id(f"sec:{f.slug}"), path_of(f.source or f.rel), "section", f.title, f"sec:{f.slug}",
                         f"{n}.{k}") for k, f in enumerate(ch.sections, 1)]
        rows += [Section(f"{x}-{n}", f"{base}/{x}", x, f.title) for x in PARTS if (f := getattr(ch, x)) is not None]
        rows.append(Section(f"works-{n}", f"{base}/works", "works", s("works_cited")))
        out.append(Unit(n, ch.title, rows))
    matter(v.back, "back", s("pack.back"))
    return out


@dataclass
class Done:
    """What the work on a volume in one language gives the main process."""
    title: str = ""
    units: dict[int, str] = field(default_factory=dict)             # the title of each chapter that has one
    sections: dict[str, tuple[str, str]] = field(default_factory=dict)      # path: title, state
    items: list[Item] = field(default_factory=list)
    uses: dict[str, list[str]] = field(default_factory=dict)
    answers: dict[str, list[str]] = field(default_factory=dict)
    kinds: set[str] = field(default_factory=set)
    faults: list[str] = field(default_factory=list)


class Packer:
    def __init__(self, books: dict[str, PackBook], volumes: list[str], out: str):
        self.books = books              # the source language comes first
        self.source = next(iter(books))
        self.en = books[self.source]
        self.codes = volumes
        self.out = out                  # the folder with the files of the pack
        self.en.collect()
        self.units = {c: plan(self.en.volume(c), self.en.s) for c in volumes}
        labels = self.en.state.labels
        self.links = Links(labels, {lab.anchor: k for k, lab in labels.items()},
                           {x.label: x.path for us in self.units.values() for u in us for x in u.sections if x.label},
                           set(volumes), set(self.en.concepts.concepts))

    # ------------------------------------------------------------------ one volume in one language
    def work(self, job: tuple[str, str]) -> Done:
        code, lang = job
        book, done = self.books[lang], Done()
        v = book.volume(code)
        source = lang == self.source
        expand = book.notation.expand
        if source or any(not f.fallback for f in v.files):
            md, _, conv = book.markdown(v)
            md, parts = reader.mark(md, reader.plan(v, book.root))
            blocks = reader.split(reader.pandoc(md + "\n\n" + reader.blocks_md(conv, expand)), parts)
        else:
            conv, parts, blocks = book.converter(v), [], {}
        by = {p.ident: p for p in parts}
        done.title = conv.title(v.title, expand)

        def fault(path: str, faults: list[str]):
            done.faults.extend(f"{lang}/{path}: {x}" for x in faults)

        def figure(name: str) -> tuple[str, int, int] | None:
            return self.figure(book, v, name)

        def cite(works: str):
            page = by[works].html if works in by else ""

            def one(key: str) -> tuple[str, str]:
                r, anchor = book.refs.get(key), f"ref-{works.removeprefix('works-')}-{key}"
                return r.short_in(book.s) if r else "", anchor if f'id="{anchor}"' in page else ""
            return one

        ids: dict[str, set[str]] = {}
        for k, u in enumerate(plan(v, book.s)):
            opening = by.get(u.sections[0].ident)
            ch = opening.chapter if opening is not None else None
            if source or not u.number or ch is not None and not ch.english:
                done.units[k] = conv.title(u.title, expand)
            for x in u.sections:
                p = by.get(x.ident)
                if p is None:
                    continue
                mark = opening if x.kind == "works" else p
                if not source and (mark.english or mark.chapter is not None and x.kind in ("opening", "works")
                                   and mark.chapter.index is None):
                    continue
                base = f"{v.code}/{p.chapter.folder}/works" if p.chapter is not None else ""
                fr = Fragment(self.links, x.path, figure, base, cite=cite(f"works-{u.number}"))
                self.file(f"sections/{lang}/{x.path}.html", fr.convert(reader.describe(p.html), True))
                title = "" if not source and x.kind == "opening" and p.chapter.english else conv.title(x.title, expand)
                done.sections[x.path] = title, "" if source else "draft" if mark.draft else "reviewed"
                done.kinds |= fr.kinds
                ids[x.path] = fr.ids
                fault(x.path, fr.faults)
        for it in conv.items.values():
            if it.label not in ids.get(it.section, ()):
                fault(it.section, [f"the {it.kind} {it.label} is not on the page"])
            it.title = conv.title(it.title, expand) if it.title else ""
            done.items.append(it)
        for anchor, (label, kind) in conv.taken.items():
            if anchor not in blocks or label not in self.links.labels:
                continue
            chapter = path_of(self.links.labels[label].path).rsplit("/", 1)[0]
            works = f"works-{self.links.labels[label].number.split('.')[0]}"
            fr = Fragment(self.links, chapter, figure, f"{chapter}/works", answer=True, cite=cite(works))
            name = f"{label.replace(':', '/')}.{kind}.html"
            self.file(f"answers/{lang}/{name}", fr.convert(reader.describe(blocks[anchor]), False))
            done.answers.setdefault(label, []).append(kind)
            done.kinds |= fr.kinds
            fault(name, fr.faults)
        if source:
            done.uses = {k: list(us) for k, us in conv.uses.items()}
        return done

    def file(self, name: str, data: str | bytes):
        path = os.path.join(self.out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data.encode() if isinstance(data, str) else data)

    def figure(self, book, v: Volume, name: str) -> tuple[str, int, int] | None:
        """The picture of a figure as a file of the pack, with its size in pixels. Two volumes with the same picture
        share the file, because its name comes from its content."""
        path = reader.figure_file(book, v, name, "." + book.lang.folder if book.lang is not None else "")
        if path is None:
            return None
        with open(path, "rb") as f:
            data = f.read()
        ext = os.path.splitext(path)[1]
        if ext == ".svg":
            data = svg_clean(data.decode()).encode()
            size = reader.svg_size(data.decode())
        else:
            size = reader.png_size(path)
        file = f"figures/{hashlib.sha256(data).hexdigest()[:16]}{ext}"
        if not os.path.exists(os.path.join(self.out, file)):
            self.file(file, data)
        return file, *(size or (0, 0))

    # ------------------------------------------------------------------ the tables
    def tables(self, done: dict[tuple[str, str], Done], edition: str) -> dict:
        langs = [x for x in self.books if x == self.source or any(done[c, x].sections for c in self.codes)]

        def words(get) -> dict[str, str]:
            """A text in each language that has it. A language with the English text is left out."""
            all_ = {x: get(x) for x in langs}
            en = all_[self.source] or ""
            return {x: t for x, t in all_.items() if x == self.source or t and t != en}

        def each(code: str, get) -> dict[str, str]:
            return words(lambda x: get(done[code, x]))

        volumes, items, n_sections = [], [], 0
        for code in self.codes:
            v, chapters = self.en.volume(code), []
            for k, u in enumerate(self.units[code]):
                rows = []
                for x in u.sections:
                    if x.path not in done[code, self.source].sections:
                        continue
                    row = {"path": x.path, "kind": x.kind}
                    row |= {k: t for k, t in (("label", x.label), ("number", x.number)) if t}
                    row["title"] = each(code, lambda d, x=x: d.sections.get(x.path, ("", ""))[0])
                    state = {y: done[code, y].sections[x.path][1] for y in langs[1:]
                             if x.path in done[code, y].sections}
                    rows.append(row | ({"state": state} if state else {}))
                n_sections += len(rows)
                chapters.append({"number": u.number, "title": each(code, lambda d, k=k: d.units.get(k, "")),
                                 "sections": rows})
            volumes.append({"code": code, "title": each(code, lambda d: d.title), "level": v.level, "year": v.year or 0,
                            "needs": list(v.prerequisites), "chapters": chapters})
            items += self.items(done, code, langs, each)
        concepts = self.concepts(langs)
        kinds = {i["kind"] for i in items}.union(*(d.kinds for d in done.values())) - {"figure", "equation"}
        figures = os.path.join(self.out, "figures")
        repo = self.lean_repository()
        series = self.en.series
        names = {x: self.books[x].s for x in langs}
        pack = {
            "format": FORMAT, "subject": SUBJECT, "title": {self.source: series.title}, "edition": edition,
            "languages": langs,
            "license": {"name": series.license, "url": LICENSES.get(series.license, ""), "holder": series.author},
            "source": {"url": reader.REPO_URL, "commit": reader.commit_of(self.en.root)[0]},
            "lean": repo, "made_by": f"mhb {__version__}",
            "kinds": {k: {"is": IS.get(k, "statement"), "name": words(
                lambda x, k=k: names[x](f"note.{k}" if k in NOTES else f"kind.{k}"))} for k in sorted(kinds)},
            "counts": {"volumes": len(volumes), "sections": n_sections, "items": len(items),
                       "concepts": len(concepts), "figures": len(os.listdir(figures)) if os.path.isdir(figures) else 0},
        }
        return {"pack.json": pack, "shelves.json": self.shelves(words, names), "volumes.json": volumes,
                "concepts.json": concepts, "items.json": items, "notation.json": self.notation(),
                "lean.json": self.lean({i["label"] for i in items})}

    def items(self, done, code: str, langs: list[str], each) -> list[dict]:
        en = done[code, self.source]
        titles = {x: {i.label: i.title for i in done[code, x].items} for x in langs}
        out = []
        for it in en.items:
            row = {"label": it.label, "kind": it.kind, "number": it.number, "section": it.section}
            if it.title:
                row["title"] = {x: t for x in langs if (t := titles[x].get(it.label))
                                and (x == self.source or t != it.title)}
            if it.level:
                row["level"] = it.level
            if got := en.answers.get(it.label):
                row["answers"] = sorted(set(got), key=ANSWERS.index)
            if it.concepts:
                row["concepts"] = [c for c in it.concepts if c in self.links.concepts]
            uses = dict.fromkeys(u for x in en.uses.get(it.label, ()) if (u := self.links.use(x)) and u != it.label)
            if uses:
                row["uses"] = list(uses)
            row |= {k: True for k in ("lean", "compute") if getattr(it, k)}
            out.append(row)
        return out

    def concepts(self, langs: list[str]) -> list[dict]:
        """All concepts of the registry. One whose home is in a volume that the pack does not have, or that is not
        written yet, has no home."""
        out, reg = [], self.en.concepts.concepts
        for c in reg.values():
            home = c.home.key if c.home is not None and c.home.volume in self.links.volumes else ""
            row = {"id": c.id, "term": {x: plain(c.term[x]) for x in langs if c.term.get(x)}}
            if forms := {x: list(c.forms[x]) for x in langs if c.forms.get(x)}:
                row["forms"] = forms
            row["home"] = home
            if needs := [r for r in dict.fromkeys(c.requires) if r in reg]:
                row["needs"] = needs
            if c.first_met:
                row["first_met"] = c.first_met
            out.append(row)
        return out

    def shelves(self, words, names) -> list[dict]:
        known = catalogue.shelves(self.en.root)
        by: dict[str, list[str]] = {}
        for code in self.codes:
            by.setdefault(self.en.volume(code).shelf, []).append(code)
        order = [k for k in known if k in by] + [k for k in by if k not in known]
        return [{"code": k, "title": words(lambda x, k=k: names[x].msgs.get(f"shelf.{k}") or known.get(k) or k),
                 "volumes": by[k]} for k in order]

    def notation(self) -> list[dict]:
        out = []
        for x in self.en.notation.symbols:
            row = {"latex": x.latex, "meaning": {self.source: x.meaning}}
            if x.concept in self.links.concepts:
                row["concept"] = x.concept
            out.append(row | ({"volume": x.volume} if x.volume else {}))
        return out

    def lean_repository(self) -> dict:
        d = self.en.lean_file or {}
        name = str(d.get("repository") or "")
        return {"url": f"https://github.com/{name}" if name else "", "commit": str(d.get("commit") or "")}

    def lean(self, items: set[str]) -> list[dict]:
        out = []
        for d in (self.en.lean_file or {}).get("decls", []):
            if not isinstance(d, dict) or d.get("label") not in items or not d.get("name"):
                continue
            is_open = d.get("sorry") or "sorryAx" in (d.get("axioms") or [])
            state = "open" if is_open else "stated" if d.get("status") == "stated" else "complete"
            row = {"label": d["label"], "name": str(d["name"]), "kind": str(d.get("kind") or ""), "state": state,
                   "statement": str(d.get("statement") or "")}
            if d.get("file"):
                row["file"] = str(d["file"])
            if isinstance(d.get("lines"), list) and d["lines"]:
                row["line"] = int(d["lines"][0])
            out.append(row)
        return out


# ------------------------------------------------------------------ old names
class Names:
    """The names of a pack that people can refer to: labels, paths of sections and concepts."""

    def __init__(self, tables: dict):
        sections = [x for v in tables["volumes.json"] for c in v["chapters"] for x in c["sections"]]
        labels = [i["label"] for i in tables["items.json"]] + [x["label"] for x in sections if x.get("label")]
        self.now = {"labels": set(labels),
                    "sections": {x["path"] for x in sections},
                    "concepts": {c["id"] for c in tables["concepts.json"]}}

    def redirects(self, old: dict, part: bool, faults: list[str]) -> dict:
        """The table of old names from redirects.yaml of the handbook. An old name can lead to another old name, and
        the pack has the last one. With `part`, a pack of some volumes, a name can lead to a volume it leaves out."""
        out: dict[str, dict[str, str]] = {}
        for what, now in self.now.items():
            rows = old.get(what) or {}
            for a, b in rows.items():
                seen = {a}
                while b in rows and b not in now and b not in seen:
                    seen.add(b)
                    b = rows[b]
                if a in now:
                    faults.append(f"redirects.yaml: {a} of {what} is a name of this pack, so it cannot lead to {b}")
                elif b in now:
                    out.setdefault(what, {})[a] = b
                elif not part:
                    faults.append(f"redirects.yaml: {a} of {what} leads to {b}, which the pack does not have")
        return out

    def gone(self, path: str, redirects: dict) -> list[str]:
        """The names of an older pack that this one does not know."""
        with zipfile.ZipFile(path) as z:
            old = {n: json.loads(z.read(n)) for n in ("volumes.json", "items.json", "concepts.json")}
            was = Names(old).now
            if "redirects.json" in z.namelist():
                for what, rows in json.loads(z.read("redirects.json")).items():
                    was[what] |= set(rows)
        return [f"{what}: {x}" for what, names in was.items()
                for x in sorted(names - self.now[what] - set(redirects.get(what, {})))]


def load_redirects(root: str) -> dict:
    path = os.path.join(root, "redirects.yaml")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = yamlio.load(f) or {}
    except yaml.YAMLError as e:
        raise SystemExit(f"mhb pack: redirects.yaml does not parse: {e}") from None
    maps = isinstance(data, dict) and all(isinstance(m, dict) for m in data.values())
    if not maps or set(data) - {"labels", "sections", "concepts"}:
        raise SystemExit("mhb pack: redirects.yaml has the maps labels, sections and concepts, from an old name to "
                         "a new one")
    return data


# ------------------------------------------------------------------ the file
def dump(data) -> str:
    """JSON with one entry on a line for a list, so that a person can read a difference between two packs."""
    if isinstance(data, list):
        rows = [json.dumps(x, ensure_ascii=False) for x in data]
        return "[\n" + ",\n".join(rows) + "\n]\n" if rows else "[]\n"
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def make_zip(folder: str, path: str):
    """The zip file of a folder, with the names in order and one fixed time: the same files give the same bytes."""
    names = sorted(os.path.relpath(os.path.join(d, f), folder).replace(os.sep, "/")
                   for d, _, fs in os.walk(folder) for f in fs)
    names.sort(key=lambda n: (n != "pack.json", "/" in n))
    with zipfile.ZipFile(path + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in names:
            info = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(folder, n), "rb") as f:
                z.writestr(info, f.read())
    os.replace(path + ".part", path)


def add_parser(sub, common) -> None:
    p = sub.add_parser("pack", parents=[common], help="write the text, the figures and the tables as one file for "
                       "learn3")
    p.add_argument("--volume", default="all", help="a list of volumes (default all that have a chapter)")
    p.add_argument("--lang", default="all", help="a list of languages besides English (default all that have a "
                   "translated file), or en for English alone")
    p.add_argument("--out", default="build", help="the output folder, relative to the root (default build/)")
    p.add_argument("--edition", default="", help="the edition, digits and points (default the date of the commit, as "
                   "2026.12.28); a later edition needs a larger one")
    p.add_argument("--after", default="", metavar="PACK", help="the pack of the edition before: fail when a label, a "
                   "section or a concept of it is gone and redirects.yaml does not name it")
    p.add_argument("--jobs", type=int, default=0, help="the volumes converted at once (default $MHB_CHECK_JOBS, else "
                   "$MHB_JOBS, else the cores less two)")


def cmd_pack(args) -> int:
    from .__main__ import load, pick
    t0 = time.time()
    en = load(args, "en", PackBook)
    volumes = [v for v in pick(en, args.volume) if v.chapters]
    if not volumes:
        raise SystemExit("mhb pack: no volume has a chapter")
    codes = [v.code for v in volumes]
    edition = args.edition or reader.commit_of(en.root)[1].replace("-", ".")
    if not EDITION.match(edition):
        raise SystemExit(f"mhb pack: the edition {edition} must have only digits and points")
    want = [x.tag for x in languages.load(en.root)[1:]]
    if args.lang != "all":
        ask = [t.strip() for t in args.lang.split(",") if t.strip() and t.strip() != "en"]
        if bad := [t for t in ask if t not in want]:
            raise SystemExit(f"mhb pack: no language {', '.join(bad)} in i18n/languages.yaml")
        want = ask
    books = {"en": en}
    for tag in want:
        book = load(args, tag, PackBook)
        if any(not f.fallback for c in codes for f in book.volume(c).files):
            book.collect()
            books[tag] = book
    reader.pandoc_version()         # once, before the processes start
    redirects = load_redirects(en.root)
    out = os.path.join(en.root, args.out)
    os.makedirs(out, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="pack-", dir=out)
    try:
        packer = Packer(books, codes, folder)
        work = [(c, x) for c in codes for x in books]
        done = dict(zip(work, pool.run(packer.work, work, args.jobs or None), strict=True))
        faults = [x for d in done.values() for x in d.faults]
        tables = packer.tables(done, edition)
        names = Names(tables)
        old = names.redirects(redirects, args.volume != "all", faults)
        if old:
            tables["redirects.json"] = old
        if args.after:
            faults += [f"{x} is in {os.path.basename(args.after)} and not in this pack: name what it is now in "
                       "redirects.yaml" for x in names.gone(args.after, old)]
        if faults:
            print("\n".join(faults))
            print(f"mhb pack: {len(faults)} faults, no pack written", file=sys.stderr)
            return 1
        for name, data in tables.items():
            if data or name not in ("notation.json", "lean.json"):
                packer.file(name, dump(data))
        path = os.path.join(out, f"{SUBJECT}-{edition}.pack")
        make_zip(folder, path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    n = tables["pack.json"]["counts"]
    print(f"{path}: {n['volumes']} volumes, {n['sections']} sections, {n['items']} items, {n['concepts']} concepts, "
          f"{n['figures']} figures, {', '.join(tables['pack.json']['languages'])}, "
          f"{os.path.getsize(path) / 1e6:.1f} MB, {time.time() - t0:.0f} s")
    return 0
