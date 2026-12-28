"""The concept registry: the files concepts/<shelf>.yaml, one for each shelf.

Each file is a list of concepts:

    - id: basis
      term: {en: basis, vi: cơ sở, zh-CN: 基, ja: 基底}
      reading: {ja: きてい}
      forms: {en: [bases]}
      home: A1/03-bases/02-basis
      prerequisites: [span, linear-independence]
      lean: Basis
      mathlib: Mathlib.LinearAlgebra.Basis.Defs
      first_met: P2

`home` is the section where the term is defined and printed in bold: the volume code, the chapter folder and the
section file without `.md`. A home with only a chapter folder, or with `index`, is the opening of the chapter. A
concept with no home yet is a promise: the text can name it only with a forward reference `[[id>]]` (C009).

The registry gives the reading order of the homes: the order of the volumes in series.yaml, then the chapters of the
volume, then the sections, with the opening (index.md) before the first section. The checks of the text (md.py) compare
the place of each `[[id]]` with the place of its home in the same volume (C003), and each bold term with the concepts
homed in its section (C001). A concept of another volume is fine when that volume is in the prerequisite closure of the
volume of the text, wherever it stands in series.yaml (series.yaml is in shelf order, and F6 needs A4 and G1, which come
after it); otherwise it is C006. This module checks the registry itself: the fields (S003), the ids that `prerequisites`
names and the cycles of the graph (C005), and that each home is a section of the book (C002). The older name `requires`
is read as `prerequisites`. `first_met` names the school volume where the reader meets the idea first, when the home is
in a university volume.
"""

from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass, field

import yaml

from . import yamlio
from .diag import Diags

ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HOME = re.compile(r"^([A-Z][0-9]+)/([0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*)(?:/([0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*|index))?$")
FIELDS = {"id", "term", "reading", "forms", "home", "prerequisites", "requires", "lean", "mathlib", "first_met"}
INDEX = 0          # the place of the opening of a chapter among its sections
PARTS = 1000       # the place of notes, summary, exercises and solutions: after all sections


@dataclass
class Home:
    """Where a concept is defined."""
    volume: str        # A1
    vindex: int        # the place of the volume in series.yaml
    chapter: int       # the number of the chapter in the volume
    section: int       # 0 for the opening, k for the k-th section file
    file: str          # the path of the file, relative to the root
    label: str         # the label of the section: sec:basis
    key: str           # the home as written, normalized: A1/03-bases/02-basis

    @property
    def place(self) -> tuple[int, int, int]:
        return self.vindex, self.chapter, self.section


@dataclass
class Concept:
    id: str
    term: dict[str, str]
    forms: dict[str, list[str]]
    home_key: str                  # as written in the registry
    requires: list[str]
    path: str                      # the registry file, relative to the root
    line: int
    lean: str = ""
    mathlib: str = ""
    home: Home | None = None       # None for a promise, or when the home is not in the book
    first_met: str = ""            # the school volume where the reader meets the idea first

    def term_of(self, lang: str = "en") -> str:
        return self.term.get(lang) or self.term.get("en", self.id)

    def names(self, lang: str = "en") -> list[str]:
        """The term and its other forms (plurals), as they may be printed in bold."""
        return [self.term_of(lang)] + list(self.forms.get(lang) or [])


def norm(text: str) -> str:
    """The key of a term for the comparison with bold text: lower case, one space, no article."""
    s = re.sub(r"\s+", " ", text.replace("*", "")).strip().lower()
    return re.sub(r"^(?:the|a|an) ", "", s)


def file_key(volume: str, chapter_folder: str, name: str) -> str:
    """The home key of a file of a chapter: A1/03-bases/02-basis, or A1/03-bases for the opening."""
    stem = os.path.basename(name)[:-3] if name.endswith(".md") else name
    return f"{volume}/{chapter_folder}" if stem in ("index", "") else f"{volume}/{chapter_folder}/{stem}"


@dataclass
class Registry:
    concepts: dict[str, Concept] = field(default_factory=dict)
    by_term: dict[str, list[Concept]] = field(default_factory=dict)    # norm(name): concepts
    homes: dict[str, Home] = field(default_factory=dict)              # home key: Home, for every file of the book
    series: set[str] = field(default_factory=set)                     # the volume codes of series.yaml
    listed: dict[str, set[str]] = field(default_factory=dict)         # code: the chapter folders of volume.yaml
    started: dict[str, bool] = field(default_factory=dict)            # code: the volume has a written chapter

    def get(self, cid: str) -> Concept | None:
        return self.concepts.get(cid)

    def find(self, text: str) -> list[Concept]:
        """The concepts whose term or form is the text, with a plural "s" or "es" read as the singular."""
        k = norm(text)
        for cand in (k, k[:-1] if k.endswith("s") else "", k[:-2] if k.endswith("es") else ""):
            if cand and cand in self.by_term:
                return self.by_term[cand]
        return []

    def homed_in(self, key: str) -> list[Concept]:
        return [c for c in self.concepts.values() if c.home and c.home.key == key]


def _homes(book) -> dict[str, Home]:
    """The home key of every file of every chapter: the opening and the sections."""
    out = {}
    for vi, v in enumerate(book.volumes):
        for ch in v.chapters:
            if ch.index:
                k = file_key(v.code, ch.folder, "index.md")
                out[k] = Home(v.code, vi, ch.num, INDEX, ch.index.rel, ch.label, k)
            for si, f in enumerate(ch.sections, 1):
                k = file_key(v.code, ch.folder, os.path.basename(f.path))
                out[k] = Home(v.code, vi, ch.num, si, f.rel, f"sec:{f.slug}", k)
    return out


_ID_LINE = re.compile(r"^\s*-?\s*id:\s*['\"]?(.*?)['\"]?\s*$")


def id_lines(lines: list[str]) -> dict[str, int]:
    """The line of each `id:` of a concept file, the first when an id is there twice. One pass over the file: a
    search of the file for each of its concepts took 15 s of each `mhb check` with 2000 concepts."""
    out: dict[str, int] = {}
    for i, ln in enumerate(lines, 1):
        m = _ID_LINE.match(ln)
        if m:
            out.setdefault(m.group(1), i)
    return out


def _lang_map(v, what: str, ok) -> dict | None:
    if isinstance(v, str) and what == "term":
        return {"en": v}
    if isinstance(v, dict) and all(isinstance(k, str) and ok(x) for k, x in v.items()):
        return v
    return None


# a key that one entry of concepts/*.yaml or notation/registry.yaml has two times (yamlio.load_keys): YAML keeps the
# last value without a word, as a rebase that left the old and the new term of a language in one entry (#3108)
DOUBLE = "the key `{key}` is two times in one entry: YAML keeps the last value and drops the first"
DOUBLE_HINT = "keep one of the two lines (the one that is on main), and delete the other"


def load(root: str, book, diags: Diags) -> Registry:
    """Read concepts/*.yaml, resolve the homes against the book and check the graph."""
    reg = Registry(homes=_homes(book), series=set(book.series.volumes),
                   listed={v.code: {ch.folder for ch in v.chapters} | set(v.planned) for v in book.volumes},
                   started={v.code: bool(v.chapters) for v in book.volumes})
    for p in sorted(glob.glob(os.path.join(root, "concepts", "*.yaml"))):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        text = open(p, encoding="utf-8").read()
        lines = id_lines(text.split("\n"))
        try:
            data, doubles = yamlio.load_keys(text)
            data = data or []
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            diags.fault(rel, mark.line + 1 if mark else 1, 1, "S003", f"the YAML does not parse: {e}")
            continue
        for line, key in doubles:
            diags.fault(rel, line, 1, "S003", DOUBLE.format(key=key), DOUBLE_HINT)
        if not isinstance(data, list):
            diags.fault(rel, 1, 1, "S003", "a concept file is a list of concepts")
            continue
        for d in data:
            _entry(reg, d, rel, lines, diags)
    _graph(reg, diags)
    return reg


def _entry(reg: Registry, d, rel: str, lines: dict[str, int], diags: Diags):
    if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not ID.match(d["id"]):
        diags.fault(rel, 1, 1, "S003", f"a concept needs an id of small letters, digits and hyphens: {d!r:.60}")
        return
    cid = d["id"]
    line = lines.get(cid, 1)

    def bad(msg: str):
        diags.fault(rel, line, 1, "S003", f"concept {cid}: {msg}")

    for k in sorted(set(d) - FIELDS):
        bad(f"`{k}` is not a field of a concept")
    if cid in reg.concepts:
        old = reg.concepts[cid]
        bad(f"the id is defined twice; the first is at {old.path}:{old.line}")
        return
    term = _lang_map(d.get("term"), "term", lambda x: isinstance(x, str) and x.strip())
    if not term or "en" not in term:
        bad("`term` must be a text or a map of languages with en")
        term = {"en": cid}
    forms = _lang_map(d.get("forms") or {}, "forms", lambda x: isinstance(x, list) and
                      all(isinstance(y, str) for y in x))
    if forms is None:
        bad("`forms` must be a map of languages to lists of texts")
        forms = {}
    if "prerequisites" in d and "requires" in d:
        bad("give the prerequisites once, in `prerequisites`")
    key = "requires" if "requires" in d else "prerequisites"
    req = d.get(key) or []
    if not isinstance(req, list) or not all(isinstance(x, str) for x in req):
        bad(f"`{key}` must be a list of concept ids")
        req = []
    home = d.get("home") or ""
    if home and (not isinstance(home, str) or not HOME.match(home)):
        bad(f"`home` must be CODE/NN-chapter/NN-section, not {home}")
        home = ""
    c = Concept(cid, term, forms, home, list(req), rel, line, str(d.get("lean") or ""), str(d.get("mathlib") or ""),
                first_met=str(d.get("first_met") or ""))
    if home:
        key = home[:-len("/index")] if home.endswith("/index") else home
        c.home = reg.homes.get(key)
        if c.home is None:
            _unwritten(reg, key, home, cid, rel, line, diags)
    reg.concepts[cid] = c
    for name in c.names("en"):
        reg.by_term.setdefault(norm(name), []).append(c)


def _unwritten(reg: Registry, key: str, home: str, cid: str, rel: str, line: int, diags: Diags):
    """C002 for a home that is no file of the book. The writers register the concepts of a volume before they write
    its chapters, so a home in a chapter of volume.yaml that is not written yet, or in a section file that a written
    chapter does not have yet, is a warning; a volume that is not started gives nothing. A home in a volume that is
    not in series.yaml, or in a chapter that volume.yaml does not list, is a fault."""
    code, folder = key.split("/")[:2]
    if code not in reg.series:
        diags.fault(rel, line, 1, "C002", f"the home {home} of concept {cid} is in {code}, which is not a volume of "
                    "series.yaml")
    elif code not in reg.listed:
        return
    elif folder not in reg.listed[code]:
        diags.fault(rel, line, 1, "C002", f"the home {home} of concept {cid} is in the chapter {folder}, which "
                    f"the volume.yaml of {code} does not list")
    elif reg.started.get(code):
        diags.warn(rel, line, 1, "C002", f"the home {home} of concept {cid} is not written yet",
                   "the check of its bold term waits for the section")


def _graph(reg: Registry, diags: Diags):
    """C005: each required concept exists, and the graph has no cycle."""
    for c in reg.concepts.values():
        for r in c.requires:
            if r not in reg.concepts:
                diags.fault(c.path, c.line, 1, "C005", f"concept {c.id} requires {r}, which is no concept")
    state: dict[str, int] = {}    # 1 on the path, 2 done

    def visit(cid: str, path: list[str]):
        state[cid] = 1
        for r in reg.concepts[cid].requires:
            if r not in reg.concepts:
                continue
            if state.get(r) == 1:
                cyc = path[path.index(r):] + [r] if r in path else [cid, r]
                c = reg.concepts[r]
                diags.fault(c.path, c.line, 1, "C005", "the concept graph has a cycle: " + " → ".join(cyc))
            elif r not in state:
                visit(r, path + [r])
        state[cid] = 2

    for cid in reg.concepts:
        if cid not in state:
            visit(cid, [cid])


def closure(volumes, code: str) -> set[str]:
    """The volume and all volumes it needs, through the prerequisites of volume.yaml."""
    by = {v.code: v for v in volumes}
    out, todo = set(), [code]
    while todo:
        c = todo.pop()
        if c in out:
            continue
        out.add(c)
        if c in by:
            todo += by[c].prerequisites
    return out
