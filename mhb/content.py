"""The content of the handbook: the folders and YAML files of the content format.

    content/series.yaml                the series: title, author, license, the codes of the volumes in order
    content/<code>-<slug>/volume.yaml  code, title, slug, level, year, budget, prerequisites, lean_lib, chapters,
                                       and an optional description
    content/<code>-<slug>/00-front/    the front matter of the volume, one Markdown file for each part
    content/<code>-<slug>/NN-<slug>/   a chapter: chapter.yaml, index.md, the sections NN-<slug>.md, notes.md,
                                       summary.md, exercises.md and solutions.md
    content/<code>-<slug>/99-back/     the appendices written by hand

A volume of series.yaml with no folder is not started, and a chapter of volume.yaml with no folder is not written
yet: the loader skips both, and a chapter keeps the number of its place in volume.yaml.

Each Markdown file starts with a YAML front matter block with at least a title. The loader keeps the faults that
it finds (S001 for the tree, S003 for the YAML) in `Book.diags`, so that `mhb check` prints them with the others.
"""

from __future__ import annotations

import glob
import hashlib
import os
import re
from dataclasses import dataclass, field

import yaml

from . import yamlio
from .diag import Diags

LEVELS = ("elementary", "middle", "high", "undergraduate", "graduate", "research")
PARTS = ("index.md", "notes.md", "summary.md", "exercises.md", "solutions.md")
CODE = re.compile(r"^[A-Z][0-9]+$")
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SECTION_FILE = re.compile(r"^([0-9]{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def front(text: str) -> tuple[dict, str, int]:
    """Split a Markdown file into its YAML front matter, its body, and the line where the body starts (from 1)."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 3)
        if end < 0 and text.endswith("\n---"):
            end = len(text) - 4
        if end >= 0:
            data = yamlio.load(text[4:end]) or {}
            return (data if isinstance(data, dict) else {}), text[end + 5:], text[:end + 5].count("\n") + 1
    return {}, text, 1


_SLUG = re.compile(r"[^a-z0-9 -]")


def anchor(heading: str) -> str:
    """The anchor of a heading: lower case, spaces become hyphens, other punctuation goes."""
    s = _SLUG.sub("", heading.strip().lower())
    return re.sub(r" +", "-", s).strip("-")


def source_hash(text: str | bytes) -> str:
    """The first 8 hexadecimal digits of the sha256 of a file: the hash that a translation records."""
    data = text.encode("utf-8") if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()[:8]


@dataclass
class File:
    path: str        # absolute
    rel: str         # relative to the root, slash separated
    fm: dict
    body: str
    line0: int       # the line of the file where the body starts
    text: str        # the whole file
    source: str = ""        # in a translated book: the English file that this file translates
    fallback: bool = False  # in a translated book: the English file, because the translation is missing

    @property
    def title(self) -> str:
        return str(self.fm.get("title") or "")

    @property
    def slug(self) -> str:
        """The slug of a section file: 03-row-reduction.md gives row-reduction."""
        m = SECTION_FILE.match(os.path.basename(self.path))
        return m.group(2) if m else os.path.basename(self.path)[:-3]


@dataclass
class Chapter:
    num: int                  # 1 to N, in the order of volume.yaml
    folder: str               # 02-systems
    dir: str
    title: str
    budget: int
    concepts: list[str]
    figures: list[str]
    sources: list[str]
    yaml_rel: str
    index: File | None = None
    sections: list[File] = field(default_factory=list)
    notes: File | None = None
    summary: File | None = None
    exercises: File | None = None
    solutions: File | None = None

    @property
    def slug(self) -> str:
        return self.folder[3:]

    @property
    def label(self) -> str:
        """The label of the chapter: sec:<slug of its folder>."""
        return f"sec:{self.slug}"

    @property
    def files(self) -> list[File]:
        """The Markdown files of the chapter in the order of the book."""
        return [f for f in [self.index, *self.sections, self.notes, self.summary, self.exercises] if f]


@dataclass
class Volume:
    code: str
    slug: str
    title: str
    level: str
    year: int
    budget: int
    prerequisites: list[str]
    lean_lib: str
    dir: str
    yaml_rel: str
    chapters: list[Chapter] = field(default_factory=list)
    planned: list[str] = field(default_factory=list)     # the chapter folders of volume.yaml not written yet
    front: list[File] = field(default_factory=list)
    back: list[File] = field(default_factory=list)
    lang: str = "en"         # the language of the text (translation.py swaps in the translated files)
    translation: dict = field(default_factory=dict)   # in a translated book: the count of files in each state
    description: str = ""    # optional: one paragraph on what the volume gives the reader, for its page on the site

    @property
    def dirname(self) -> str:
        return f"{self.code}-{self.slug}"

    @property
    def shelf(self) -> str:
        return self.code[0]

    @property
    def files(self) -> list[File]:
        out = list(self.front)
        for ch in self.chapters:
            out += ch.files + ([ch.solutions] if ch.solutions else [])
        return out + list(self.back)


@dataclass
class Series:
    title: str
    author: str
    license: str
    volumes: list[str]


@dataclass
class Book:
    root: str
    series: Series
    volumes: list[Volume]
    diags: Diags

    def volume(self, code: str) -> Volume | None:
        return next((v for v in self.volumes if v.code == code), None)


class Loader:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.diags = Diags()

    def rel(self, path: str) -> str:
        return os.path.relpath(path, self.root).replace(os.sep, "/")

    def yaml(self, path: str) -> dict:
        try:
            data = yamlio.load(read(path))
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            self.diags.fault(self.rel(path), (mark.line + 1) if mark else 1, (mark.column + 1) if mark else 1, "S003",
                             f"the YAML does not parse: {getattr(e, 'problem', e)}")
            return {}
        except OSError:
            self.diags.fault(self.rel(path), 0, 0, "S001", "the file is missing")
            return {}
        if not isinstance(data, dict):
            self.diags.fault(self.rel(path), 1, 1, "S003", "the file is not a YAML mapping")
            return {}
        return data

    def need(self, data: dict, rel: str, key: str, typ, what: str, default=None):
        """The value of a required field of a YAML file; S003 when it is missing or of another type."""
        v = data.get(key)
        if v is None or not isinstance(v, typ) or isinstance(v, bool) and typ is int:
            self.diags.fault(rel, _line_of(self.root, rel, key), 1, "S003", f"`{key}` must be {what}")
            return default
        return v

    def file(self, path: str) -> File:
        text = read(path)
        try:
            fm, body, line0 = front(text)
        except yaml.YAMLError as e:
            self.diags.fault(self.rel(path), 1, 1, "S003", f"the front matter does not parse: {e}")
            fm, body, line0 = {}, text, 1
        rel = self.rel(path)
        if not text.startswith("---\n"):
            self.diags.fault(rel, 1, 1, "S003", "the file has no front matter")
        elif not isinstance(fm.get("title"), str) or not fm.get("title").strip():
            self.diags.fault(rel, 2, 1, "S003", "the front matter has no title")
        return File(path, rel, fm, body, line0, text)

    def series(self) -> Series:
        path = os.path.join(self.root, "content", "series.yaml")
        rel = self.rel(path)
        d = self.yaml(path)
        if not d:
            return Series("", "", "", [])
        vols = self.need(d, rel, "volumes", list, "a list of volume codes", [])
        for c in vols:
            if not isinstance(c, str) or not CODE.match(c):
                self.diags.fault(rel, _line_of(self.root, rel, "volumes"), 1, "S003", f"`{c}` is not a volume code")
        return Series(str(self.need(d, rel, "title", str, "a string", "")), str(self.need(d, rel, "author", str,
                      "a string", "")), str(d.get("license") or ""), [str(c) for c in vols])

    def volume(self, d: str) -> Volume | None:
        ypath = os.path.join(d, "volume.yaml")
        rel = self.rel(ypath)
        if not os.path.exists(ypath):
            self.diags.fault(self.rel(d), 0, 0, "S001", "the volume folder has no volume.yaml")
            return None
        y = self.yaml(ypath)
        code = self.need(y, rel, "code", str, "a volume code such as A1", "")
        slug = self.need(y, rel, "slug", str, "the slug of the folder", "")
        if os.path.basename(d) != f"{code}-{slug}":
            self.diags.fault(rel, _line_of(self.root, rel, "slug"), 1, "S001",
                             f"the folder is {os.path.basename(d)}, but code and slug give {code}-{slug}")
        level = self.need(y, rel, "level", str, f"one of {', '.join(LEVELS)}", "")
        if level and level not in LEVELS:
            self.diags.fault(rel, _line_of(self.root, rel, "level"), 1, "S003",
                             f"`level` must be one of {', '.join(LEVELS)}")
        year = y.get("year") or 0
        if level == "undergraduate" and (not isinstance(year, int) or not 1 <= year <= 4):
            self.diags.fault(rel, _line_of(self.root, rel, "year"), 1, "S003",
                             "`year` must be 1 to 4 at the undergraduate level")
        prereq = y.get("prerequisites") or []
        if not isinstance(prereq, list) or not all(isinstance(p, str) and CODE.match(p) for p in prereq):
            self.diags.fault(rel, _line_of(self.root, rel, "prerequisites"), 1, "S003",
                             "`prerequisites` must be a list of volume codes")
            prereq = []
        vol = Volume(code, slug, str(self.need(y, rel, "title", str, "a string", "")), level,
                     year if isinstance(year, int) else 0, self.need(y, rel, "budget", int, "a number of pages", 0),
                     list(prereq), str(y.get("lean_lib") or ""), d, rel)
        desc = y.get("description")
        if desc is not None and not isinstance(desc, str):
            self.diags.fault(rel, _line_of(self.root, rel, "description"), 1, "S003", "`description` must be a string")
        vol.description = " ".join(desc.split()) if isinstance(desc, str) else ""
        chapters = self.need(y, rel, "chapters", list, "a list of chapter folders", [])
        listed = set()
        for n, name in enumerate(chapters, 1):
            name = str(name)
            listed.add(name)
            cdir = os.path.join(d, name)
            if not re.match(r"^[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*$", name) or name[:2] in ("00", "99"):
                self.diags.fault(rel, _line_of(self.root, rel, name), 1, "S003", f"`{name}` is not a chapter folder")
                continue
            if not os.path.isdir(cdir):
                vol.planned.append(name)       # a chapter that is not written yet keeps its number
                continue
            ch = self.chapter(n, cdir)
            if ch:
                vol.chapters.append(ch)
        for sub in sorted(os.listdir(d)):
            p = os.path.join(d, sub)
            if sub in ("volume.yaml", "00-front", "99-back", "img") or sub in listed or sub.startswith("."):
                continue
            self.diags.fault(self.rel(p), 0, 0, "S001", "volume.yaml does not list this entry")
        for part, dest in (("00-front", vol.front), ("99-back", vol.back)):
            for f in sorted(glob.glob(os.path.join(d, part, "*.md"))):
                dest.append(self.file(f))
        return vol

    def chapter(self, n: int, cdir: str) -> Chapter | None:
        ypath = os.path.join(cdir, "chapter.yaml")
        rel = self.rel(ypath)
        if not os.path.exists(ypath):
            self.diags.fault(self.rel(cdir), 0, 0, "S001", "the chapter folder has no chapter.yaml")
            return None
        y = self.yaml(ypath)

        def names(key: str) -> list[str]:
            v = y.get(key) or []
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                self.diags.fault(rel, _line_of(self.root, rel, key), 1, "S003", f"`{key}` must be a list of names")
                return []
            return list(v)

        ch = Chapter(n, os.path.basename(cdir), cdir, str(self.need(y, rel, "title", str, "a string", "")),
                     self.need(y, rel, "budget", int, "a number of pages", 0), names("concepts"), names("figures"),
                     names("sources"), rel)
        for entry in sorted(os.listdir(cdir)):
            p = os.path.join(cdir, entry)
            if entry == "chapter.yaml" or entry.startswith("."):
                continue
            if entry in PARTS:
                setattr(ch, entry[:-3], self.file(p))
            elif SECTION_FILE.match(entry):
                ch.sections.append(self.file(p))
            else:
                self.diags.fault(self.rel(p), 0, 0, "S001", "this file is not part of the chapter format")
        return ch

    def load(self) -> Book:
        series = self.series()
        cdir = os.path.join(self.root, "content")
        found: dict[str, str] = {}
        if os.path.isdir(cdir):
            for d in sorted(os.listdir(cdir)):
                p = os.path.join(cdir, d)
                if d == "series.yaml" or d.startswith("."):
                    continue
                m = re.match(r"^([A-Z][0-9]+)-[a-z0-9-]+$", d)
                if not m or not os.path.isdir(p):
                    self.diags.fault(self.rel(p), 0, 0, "S001", "this entry is not a volume folder")
                    continue
                found[m.group(1)] = p
        vols = []
        for code in series.volumes:
            if code not in found:
                continue                       # a volume of the edition that is not started yet

            v = self.volume(found.pop(code))
            if v:
                vols.append(v)
        for code, p in found.items():
            self.diags.fault(self.rel(p), 0, 0, "S001", f"series.yaml does not list the volume {code}")
        return Book(self.root, series, vols, self.diags)


def _line_of(root: str, rel: str, key: str) -> int:
    """The first line of a YAML file that names the key or the value, for a diagnostic; 1 when none does."""
    try:
        for i, ln in enumerate(read(os.path.join(root, rel)).split("\n"), 1):
            if re.search(r"(^|[\s\[,-])" + re.escape(key) + r"([\s:\],]|$)", ln):
                return i
    except OSError:
        pass
    return 1


def load(root: str) -> Book:
    return Loader(root).load()
