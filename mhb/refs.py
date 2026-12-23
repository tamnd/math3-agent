"""The works cited: refs/<key>.yaml, one file for each work.

    key: axler2024
    type: book            # book | article | inproceedings | thesis | report | standard | software | web | chapter
    authors: [Sheldon Axler]
    last_names: []        # the last names, when they are not the last words of the authors
    title: Linear Algebra Done Right
    edition: 4
    publisher: Springer
    school: ""            # the university of a thesis
    year: 2024
    venue: ""             # the journal or the proceedings of an article; journal and booktitle are other names for it
    volume: ""
    number: ""            # the issue, printed after the volume
    pages: ""
    doi: ""
    url: ""
    isbn: ""
    note: ""              # one line on what the reader gets from the work

These fields are allowed and not printed: series (the series of a book), address (of the publisher), version and
commit (of software), accessed (the date a web page was read) and open (the work is free to read). `mhb check` warns
on any other field (R006).

A citation in the text is [@axler2024], [@axler2024, Chapter 3] or [@axler2024; @strang2023]. It prints as
"[Axler 2024, Chapter 3]" and links to the entry in the works cited at the end of the chapter.
"""

from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass, field

import yaml

from . import yamlio

CITE = re.compile(r"\[@([A-Za-z][A-Za-z0-9_+-]*)((?:\s*;\s*@[A-Za-z][A-Za-z0-9_+-]*)*)(?:,\s*([^\]]+))?\]")


def _ordinal(n, s=None) -> str:
    """4th, or in another language the form of its strings (cite.ordinal)."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return str(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return _strings(s)("cite.ordinal", number=n, suffix=suf)


def _strings(s=None):
    """The strings of the book, or English."""
    if s is not None:
        return s
    from .strings import Strings
    global _ENGLISH
    if _ENGLISH is None:
        _ENGLISH = Strings("en")
    return _ENGLISH


_ENGLISH = None


def _last(name: str) -> str:
    name = name.strip()
    if "," in name:
        return name.split(",")[0].strip()
    parts = name.split()
    # keep particles with the last name: de Bruijn, van der Waerden, do Carmo
    for i, p in enumerate(parts[:-1]):
        if p in ("de", "van", "von", "der", "do", "da", "di", "le", "la") and i > 0:
            return " ".join(parts[i:])
    return parts[-1] if parts else name


FIELDS = frozenset(("key", "type", "authors", "last_names", "title", "edition", "publisher", "school", "year",
                    "venue", "journal", "booktitle", "volume", "number", "pages", "doi", "url", "isbn", "note",
                    "series", "address", "version", "commit", "accessed", "open"))


@dataclass
class Ref:
    key: str
    data: dict = field(default_factory=dict)
    path: str = ""

    def get(self, k: str) -> str:
        v = self.data.get(k)
        return "" if v is None else str(v).strip()

    @property
    def authors(self) -> list[str]:
        a = self.data.get("authors") or []
        return [str(x) for x in (a if isinstance(a, list) else [a])]

    @property
    def short(self) -> str:
        """Axler 2024; Hardy and Wright 2008; Graham et al. 1994."""
        return self.short_in()

    def short_in(self, s=None) -> str:
        """The short form in the words of the strings `s` of a book (English when None)."""
        w = _strings(s)
        a = self.authors
        # an entry may give the last names when the rule of _last cannot find them
        last = [str(x) for x in (self.data.get("last_names") or [])]
        last += [_last(x) for x in a[len(last):]]
        if not a:
            who = self.get("publisher") or self.key
        elif len(a) == 1:
            who = last[0]
        elif len(a) == 2:
            who = w("cite.two", first=last[0], second=last[1])
        else:
            who = w("cite.many", first=last[0])
        y = self.get("year")
        return f"{who} {y}".strip()

    def cite(self, s=None) -> str:
        """The entry in a list of references, in Markdown, in the words of the strings `s` (English when None)."""
        w = _strings(s)
        d = self.get
        a = self.authors
        who = w("cite.two", first=", ".join(a[:-1]), second=a[-1]) if len(a) > 1 else (a[0] if a else "")
        title = d("title")
        t = d("type") or "article"
        parts = [who + "." if who else ""]
        if t in ("book", "thesis", "report", "standard", "software"):
            parts.append(f"*{title}*.")
            if d("edition"):
                parts.append(w("cite.edition", ordinal=_ordinal(d("edition"), w)))
            if t == "thesis" and d("school"):
                parts.append(w("cite.thesis", school=d("school")))
            pub = d("publisher")
            parts.append(", ".join(x for x in (pub, d("year")) if x) + ".")
        else:
            parts.append(f"{title}.")
            venue = d("venue") or d("journal") or d("booktitle")
            if venue:
                v = f"*{venue}*"
                if d("volume"):
                    v += f" {d('volume')}"
                    if d("number"):
                        v += f"({d('number')})"
                if d("pages"):
                    v += f", {d('pages')}"
                parts.append(v + f", {d('year')}." if d("year") else v + ".")
            elif d("year"):
                parts.append(d("year") + ".")
        if d("doi"):
            parts.append(f"[doi:{d('doi')}](https://doi.org/{d('doi')}).")
        elif d("url"):
            parts.append(f"<{d('url')}>.")
        if d("note"):
            parts.append(d("note") if d("note").endswith(".") else d("note") + ".")
        return " ".join(p for p in parts if p)


class Refs:
    def __init__(self, root: str):
        self.root = root
        self.refs: dict[str, Ref] = {}
        self.errors: list[str] = []
        for p in sorted(glob.glob(os.path.join(root, "*.yaml"))):
            key = os.path.basename(p)[:-5]
            try:
                data = yamlio.load(open(p, encoding="utf-8")) or {}
            except yaml.YAMLError as e:
                self.errors.append(f"{p}: {e}")
                continue
            if str(data.get("key") or key) != key:
                self.errors.append(f"{p}: the key {data.get('key')} is not the name of the file")
            self.refs[key] = Ref(key, data, p)

    def __contains__(self, k: str) -> bool:
        return k in self.refs

    def get(self, k: str) -> Ref | None:
        return self.refs.get(k)

    def check(self, r: Ref) -> list[tuple[int, str]]:
        """The problems of a record, each with its line in the file (1 when it has none)."""
        out = []
        for k in ("title", "year"):
            if not r.get(k):
                out.append((1, f"{r.key}: no {k}"))
        if not r.authors and r.get("type") not in ("standard", "software", "web"):
            out.append((1, f"{r.key}: no authors"))
        if not (r.get("doi") or r.get("url") or r.get("isbn") or r.get("publisher")):
            out.append((1, f"{r.key}: no doi, url, isbn or publisher"))
        lines = open(r.path, encoding="utf-8").read().split("\n") if r.path else []
        for k in r.data:
            if str(k) not in FIELDS:
                line = next((n for n, ln in enumerate(lines, 1) if ln.startswith(f"{k}:")), 1)
                out.append((line, f"{r.key}: the field {k} is not in the schema of refs/, so mhb does not print it"))
        return out
