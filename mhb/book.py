"""The series and the Markdown of each volume.

The Markdown of a volume is, in order: the files of 00-front/ as unnumbered chapters; each chapter, with its heading,
index.md, the section files with numbered headings, notes.md, summary.md and exercises.md as unnumbered sections, the
answers to its checks, and the works it cites; the files of 99-back/ as lettered appendices; and the appendices that
the build makes: the Solutions (solutions.py), the Notation (notation.py) and the Index (index.py).

The book is read twice. The first pass collects every label of every volume, so that a reference in A2 to a theorem
of A1 can print "A1, Theorem 4.2", and records which exercises have a solution or a hint and which checks have an
answer. The second pass writes the Markdown and reports the faults.
"""

from __future__ import annotations

import json
import os
import re

from . import concepts, content, index, notation, solutions
from .content import Chapter, File, Volume
from .diag import Diags
from .md import Converter, State
from .refs import Refs
from .strings import Strings


class Book:
    converts = Converter        # the converter of the second pass; a pack has its own (learnpack.py)

    def __init__(self, root: str, lang: str = "en"):
        self.root = os.path.abspath(root)
        self.content = content.load(self.root)
        self.diags: Diags = self.content.diags
        self.series = self.content.series
        self.volumes = self.content.volumes
        self.s = Strings(lang, root=self.root)
        self.lang = None              # languages.Language of a translated book, None for English
        if lang != "en":
            from . import languages, translation
            self.lang = languages.language(lang, self.root)
            if self.lang is None or self.lang.state == "source":
                raise ValueError(f"no language {lang} to translate into in i18n/languages.yaml")
            translation.overlay(self.content, self.lang, self.diags)
        self.refs = Refs(os.path.join(self.root, "refs"))
        self.state = State()
        self.lean_file: dict | None = None   # lean/book.json as it is, or None when there is none
        self.state.lean = self._lean()
        self.codes = {v.code for v in self.volumes}
        self.concepts = concepts.load(self.root, self.content, self.diags)
        self.notation = notation.load_registry(self.root, self.codes, set(self.concepts.concepts), self.diags)
        self._collected = False

    def _lean(self) -> dict[str, dict]:
        """The declarations of lean/book.json by the label they are tied to."""
        p = os.path.join(self.root, "lean", "book.json")
        if not os.path.exists(p):
            return {}
        try:
            data = json.load(open(p, encoding="utf-8"))
        except (OSError, ValueError) as e:
            self.diags.fault("lean/book.json", 1, 1, "S003", f"lean/book.json cannot be read: {e}")
            return {}
        if not isinstance(data, dict):
            self.diags.fault("lean/book.json", 1, 1, "S003", "lean/book.json must be an object with a list decls")
            return {}
        self.lean_file = data
        self.state.lean_at = (str(data.get("repository") or "tamnd/math3-lean"), str(data.get("commit") or "main"))
        return {str(d["label"]): d for d in data.get("decls", []) if isinstance(d, dict) and d.get("label")}

    def volume(self, code: str) -> Volume | None:
        return self.content.volume(code)

    def figdir(self, v: Volume) -> str:
        return os.path.join(self.root, ".cache", "figs", v.code)

    def converter(self, v: Volume, collect: bool = False) -> Converter:
        make = Converter if collect else self.converts
        conv = make(v, self.s, self.state, self.refs, self.root, self.figdir(v), collect=collect, diags=self.diags,
                    concepts=self.concepts, allowed=concepts.closure(self.volumes, v.code), codes=self.codes,
                    drafts={x.code for x in self.volumes if x.planned})
        if self.lang is not None:
            conv.fig_variant = "." + self.lang.folder
        return conv

    def collect(self):
        """The first pass: the labels of the whole series."""
        if self._collected:
            return
        for v in self.volumes:
            self._volume(v, self.converter(v, collect=True))
        self._collected = True

    def markdown(self, v: Volume) -> tuple[str, dict, Converter]:
        """The Markdown of a volume, its counts, and the converter that holds what the text gave (exercises,
        figures, index places)."""
        self.collect()
        conv = self.converter(v)
        md = self._volume(v, conv)
        stats = {"words": len(re.findall(r"\b\w+\b", md)), "chapters": len(v.chapters), "figures": len(conv.figures),
                 "exercises": len(conv.exercises)}
        return md, stats, conv

    # ------------------------------------------------------------------ the parts of a volume
    def _volume(self, v: Volume, conv: Converter) -> str:
        out = []
        vi = self.volumes.index(v)
        for f in v.front:
            conv.start_chapter("", f"front-{f.slug}")
            conv.at("", (vi, 0, 0))
            out.append(conv.heading(1, f, "", f"sec:{f.slug}"))
            out.append(self._untranslated(f) + conv.file(f, "front"))
            if not conv.collect:
                out.append(self._works_list(self._works(conv.cited, conv, f.rel), f"works-{f.slug}"))
        for ch in v.chapters:
            out.append(self._chapter(v, ch, conv))
        for i, f in enumerate(v.back):
            letter = chr(ord("A") + i)
            conv.start_chapter(letter)
            title = self.s("appendix.title", letter=letter, title=f.title)
            conv.at(concepts.file_key(v.code, "99-back", os.path.basename(f.path)), (vi, 10**6, i))
            out.append(conv.heading(1, File(f.path, f.rel, {**f.fm, "title": title}, f.body, f.line0, f.text), "",
                                    f"sec:{f.slug}"))
            out.append(self._untranslated(f) + conv.file(f, "back"))
            if not conv.collect:
                out.append(self._works_list(self._works(conv.cited, conv, f.rel), f"works-{letter}"))
        if not conv.collect:
            out += [a for a in (self._solutions(v, conv), self._notation(v, conv), self._index(conv)) if a]
        md = "\n\n".join(x.strip("\n") + "\n" for x in out if x.strip())
        return md if conv.collect else self.notation.expand(md)   # the macros of the registry, for LaTeX and MathML

    def _chapter(self, v: Volume, ch: Chapter, conv: Converter) -> str:
        n = str(ch.num)
        conv.start_chapter(n)
        vi = self.volumes.index(v)
        head = File(os.path.join(ch.dir, "chapter.yaml"), ch.yaml_rel, {"title": ch.title}, "", 1, "")
        out = [conv.heading(1, head, n, ch.label)]
        if ch.index:
            conv.at(concepts.file_key(v.code, ch.folder, "index.md"), (vi, ch.num, concepts.INDEX))
            out.append(self._untranslated(ch.index) + conv.file(ch.index, "index"))
        for k, f in enumerate(ch.sections, 1):
            conv.at(concepts.file_key(v.code, ch.folder, os.path.basename(f.path)), (vi, ch.num, k))
            out.append(conv.heading(2, f, f"{n}.{k}", f"sec:{f.slug}"))
            out.append(self._untranslated(f) + conv.file(f, "section"))
        conv.sec = n
        conv.at(f"{v.code}/{ch.folder}/parts", (vi, ch.num, concepts.PARTS))
        for f, part in ((ch.notes, "notes"), (ch.summary, "summary"), (ch.exercises, "exercises")):
            if f is None:
                continue
            out.append(conv.heading(2, f, "", ident=f"{part}-{n}"))
            out.append(self._untranslated(f) + conv.file(f, "part"))
        if ch.solutions:
            conv.file(ch.solutions, "solutions")   # the blocks go to the appendix and the answers below
        if not conv.collect:
            got = [b for b in conv.answers if b.chapter == n]
            if got:
                out.append(solutions.answers(got, n, self.s))
            keys = list(conv.cited) + [k for k in ch.sources if k not in conv.cited]
            out.append(self._works_list(self._works(keys, conv, ch.yaml_rel), f"works-{n}"))
        return "\n\n".join(x for x in out if x.strip())

    def _untranslated(self, f: File) -> str:
        """The note before a file that stays English in a translated book: "not translated yet", with a mark in the
        margin of the PDF."""
        if not f.fallback or self.lang is None:
            return ""
        return ("::: {.untranslated latex-env=\"mhbuntranslated\"}\n"
                f"[{self.s('i18n.untranslated_mark')}]{{.untranslatedmark latex-cmd=\"mhbuntranslatedmark\"}} "
                f"{self.s('i18n.untranslated')}\n:::\n\n")

    def _works(self, keys: list[str], conv: Converter, rel: str) -> list[str]:
        """The entries of the works with these keys (for a chapter: those it cites, in the order of the text, then
        the other sources of chapter.yaml), each with the anchor its citations point at."""
        out = []
        for k in keys:
            r = self.refs.get(k)
            if r is None:
                conv.diags.fault(rel, 1, 1, "R005", f"the source {k} is not in refs/")
                continue
            out.append(f"[]{{#{conv.cite_anchor(k)}}}{r.cite(self.s)}")
        return out

    def _works_list(self, works: list[str], ident: str) -> str:
        """The section "Works cited" of a chapter or of a file of the front or back matter, or nothing."""
        if not works:
            return ""
        return (f"## {self.s('works_cited')} {{#{ident} .unnumbered}}\n\n"
                "::: {.mhbrefs latex-env=\"mhbrefs\"}\n" + "\n\n".join(works) + "\n:::\n")

    def _solutions(self, v: Volume, conv: Converter) -> str:
        heads = {str(ch.num): f"{ch.num} {conv.inline(ch.title)}" for ch in v.chapters}
        conv.start_chapter("")
        return solutions.appendix(conv.solutions, heads, self.s)

    def _notation(self, v: Volume, conv: Converter) -> str:
        def link(r: notation.Row) -> str:
            lab = self.state.labels.get(r.refs[0]) if r.refs else None
            return lab.anchor if lab and lab.volume == v.code else r.anchor

        conv.start_chapter("")
        return notation.appendix(notation.collect(v), None, conv.inline, link, self.s)

    def _index(self, conv: Converter) -> str:
        places = conv.index
        conv.start_chapter("")
        return index.appendix(places, conv.case, self.s)


def out_name(v: Volume, version: str) -> str:
    """The file name of a volume without its extension: A1-linear-algebra-0.4.0, and A1-linear-algebra-0.4.0-vi in
    another language."""
    return f"{v.code}-{v.slug}-{version}" + ("" if v.lang == "en" else f"-{v.lang.lower()}")
