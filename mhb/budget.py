"""The page budgets of the chapters and the volumes (B001, B002).

chapter.yaml and volume.yaml give a budget in pages. The check compares the pages with the budget: a warning at
more than 10 percent over, a fault at more than 25 percent over. Only pages counted in a build can give a fault: an
estimate more than 10 percent over is a warning, because the words of a page vary from volume to volume (a school
chapter with many figures has fewer words on a page).

The pages come from the last PDF build when the source has not changed since: the build reads the page where each
chapter starts from the table of contents and writes .cache/pages/<code>.json, with a hash of the source of each
chapter. Otherwise the pages are an estimate from the text: its words, with each display and each figure counted as
some words, divided by the words of a page. Each build measures the words of a page anew, so the estimate follows
the real pages. The message of the check says which count it used.
"""

from __future__ import annotations

import json
import os
import re

from .content import _line_of, source_hash

WARN, FAIL = 1.10, 1.25
DISPLAY, FIGURE = 40, 200       # the words of a display and of a figure, for the estimate
PER_PAGE = 320                  # the words of a page before the first build measures them

_ENTRY = re.compile(r"^\\contentsline \{chapter\}\{(.*)\}\{([^{}]*)\}\{[^{}]*\}%?\s*$")
_NUM = re.compile(r"\\numberline \{([^{}]*)\}")


def units(ch) -> int:
    """The size of a chapter in words, with each display and each figure counted as some words."""
    n = 0
    for f in ch.files:
        n += len(re.findall(r"[^\W_]+", f.body))
        n += DISPLAY * (f.body.count("$$") // 2)
        n += FIGURE * len(re.findall(r"^:::+\s*figure\b", f.body, re.M))
    return n


def chapter_hash(ch) -> str:
    return source_hash("\0".join(f.text for f in ch.files))


def toc_pages(toc: str, total: int) -> dict[str, int]:
    """The pages of each numbered chapter from main.toc: from its first page to the first page of the next entry
    of the contents at the level of chapters, or to the last page of the book."""
    entries = []
    for ln in toc.split("\n"):
        m = _ENTRY.match(ln.strip())
        if m:
            num = _NUM.search(m.group(1))
            entries.append((num.group(1).strip() if num else "", m.group(2).strip()))
    out = {}
    for k, (num, page) in enumerate(entries):
        if not num.isdigit() or not page.isdigit():
            continue
        nxt = next((int(p) for _, p in entries[k + 1:] if p.isdigit()), total + 1)
        out[num] = max(nxt - int(page), 1)
    return out


def path(root: str, code: str) -> str:
    return os.path.join(root, ".cache", "pages", f"{code}.json")


def record(root: str, vol, toc: str, total: int):
    """Write the pages of a volume after a build."""
    pages = toc_pages(toc, total)
    chapters = {}
    for ch in vol.chapters:
        n = str(ch.num)
        if n in pages:
            chapters[n] = {"pages": pages[n], "units": units(ch), "hash": chapter_hash(ch)}
    data = {"pages": total, "hash": source_hash("\0".join(c["hash"] for c in chapters.values())),
            "chapters": chapters}
    os.makedirs(os.path.dirname(path(root, vol.code)), exist_ok=True)
    with open(path(root, vol.code), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def _load(root: str, code: str) -> dict:
    try:
        return json.load(open(path(root, code), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def per_page(root: str, code: str, codes: list[str]) -> float:
    """The words of a page measured by the last build of the volume, else of any volume, else the default."""
    for c in [code] + [x for x in codes if x != code]:
        chs = _load(root, c).get("chapters") or {}
        u = sum(x.get("units", 0) for x in chs.values())
        p = sum(x.get("pages", 0) for x in chs.values())
        if u and p:
            return u / p
    return PER_PAGE


def _judge(diags, rel: str, line: int, code: str, what: str, pages: float, budget: int, how: str):
    if budget <= 0:
        return
    over = pages / budget
    n = round(pages)
    msg = f"{what} has {n} pages ({how}), {round(100 * (over - 1))}% over its budget of {budget}"
    if over > FAIL and how.startswith("counted"):
        diags.fault(rel, line, 1, code, msg, "cut, or split the chapter")
    elif over > FAIL:
        diags.warn(rel, line, 1, code, msg, "build the volume to count the pages")
    elif over > WARN:
        diags.warn(rel, line, 1, code, msg)


def check(root: str, vol, codes: list[str], diags):
    """B001 for each chapter of the volume and B002 for the volume."""
    data = _load(root, vol.code)
    known = data.get("chapters") or {}
    wpp = per_page(root, vol.code, codes)
    total, all_counted = 0.0, bool(vol.chapters)
    for ch in vol.chapters:
        k = known.get(str(ch.num)) or {}
        if k.get("hash") == chapter_hash(ch):
            pages, how = float(k["pages"]), "counted in the last build"
        else:
            pages, how = units(ch) / wpp, "estimated from the words"
            all_counted = False
        total += pages
        _judge(diags, ch.yaml_rel, _line_of(root, ch.yaml_rel, "budget"), "B001", f"chapter {ch.num}", pages,
               ch.budget, how)
    if all_counted and data.get("pages"):
        total, how = float(data["pages"]), "counted in the last build"
    else:
        how = "estimated from the words"
    _judge(diags, vol.yaml_rel, _line_of(root, vol.yaml_rel, "budget"), "B002", f"the volume {vol.code}", total,
           vol.budget, how)
