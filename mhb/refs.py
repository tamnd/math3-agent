"""The works cited: refs/<key>.yaml, one file for each work.

    key: axler2024
    type: book            # book | article | inproceedings | thesis | report | standard | software | web | chapter
    authors: [Sheldon Axler]
    title: Linear Algebra Done Right
    edition: 4
    publisher: Springer
    year: 2024
    venue: ""             # the journal or the proceedings of an article
    volume: ""
    pages: ""
    doi: ""
    url: ""
    isbn: ""
    note: ""              # one line on what the reader gets from the work

A citation in the text is [@axler2024], [@axler2024, Chapter 3] or [@axler2024; @strang2023]. It prints as
"[Axler 2024, Chapter 3]" and links to the entry in the works cited at the end of the chapter.
"""

from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass, field

import yaml

CITE = re.compile(r"\[@([A-Za-z][A-Za-z0-9_+-]*)((?:\s*;\s*@[A-Za-z][A-Za-z0-9_+-]*)*)(?:,\s*([^\]]+))?\]")


def _ordinal(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return str(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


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
        a = self.authors
        # an entry may give the last names when the rule of _last cannot find them
        last = [str(x) for x in (self.data.get("last_names") or [])]
        last += [_last(x) for x in a[len(last):]]
        if not a:
            who = self.get("publisher") or self.key
        elif len(a) == 1:
            who = last[0]
        elif len(a) == 2:
            who = f"{last[0]} and {last[1]}"
        else:
            who = f"{last[0]} et al."
        y = self.get("year")
        return f"{who} {y}".strip()

    def cite(self) -> str:
        """The entry in a list of references, in Markdown."""
        d = self.get
        a = self.authors
        who = ", ".join(a[:-1]) + (" and " if len(a) > 1 else "") + (a[-1] if a else "")
        title = d("title")
        t = d("type") or "article"
        parts = [who + "." if who else ""]
        if t in ("book", "thesis", "report", "standard", "software"):
            parts.append(f"*{title}*.")
            if d("edition"):
                parts.append(f"{_ordinal(d('edition'))} edition.")
            if t == "thesis" and d("school"):
                parts.append(f"PhD thesis, {d('school')}.")
            pub = d("publisher")
            parts.append(", ".join(x for x in (pub, d("year")) if x) + ".")
        else:
            parts.append(f"{title}.")
            venue = d("venue")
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
                data = yaml.safe_load(open(p, encoding="utf-8")) or {}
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

    def check(self, r: Ref) -> list[str]:
        out = []
        for k in ("title", "year"):
            if not r.get(k):
                out.append(f"{r.key}: no {k}")
        if not r.authors and r.get("type") not in ("standard", "software", "web"):
            out.append(f"{r.key}: no authors")
        if not (r.get("doi") or r.get("url") or r.get("isbn") or r.get("publisher")):
            out.append(f"{r.key}: no doi, url, isbn or publisher")
        return out
