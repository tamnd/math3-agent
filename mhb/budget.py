"""The page budgets of the chapters and the volumes (B001, B002).

chapter.yaml and volume.yaml give a budget in pages. The check compares the pages with the budget: a warning at
more than 10 percent over, a fault at more than 25 percent over. Only pages that come from a build can give a fault:
an estimate from the words more than 10 percent over is a warning, because the words of a page vary from volume to
volume (a school chapter with many figures has fewer words on a page).

Each PDF build reads the page where each chapter starts from the table of contents and keeps the pages of each
chapter with a hash of its source and its size in words: in .cache/pages/<code>.json of the handbook, and in a store
of the user that all the clones of the handbook on the computer share ($MHB_PAGES_DIR, else
$XDG_CACHE_HOME/mhb/pages, else ~/.cache/mhb/pages). So a new clone, a new worktree and the clone of `mhb publish` know
the pages of the last build. The check takes the pages of a chapter:

1. counted in a build of the same source, when a build had the same hash of the chapter;
2. else scaled from the last count of the chapter, by its words now and its words at that count: a change of a
   chapter after its build keeps a count that follows the change;
3. else an estimate from the text: its words, with each display and each figure counted as some words, divided by
   the words of a page that the builds measured (of the volume, else pooled over the built volumes of its track,
   school or university, else over all built volumes, else PER_PAGE).

The words of a chapter count each ::: lean box by the lines that the PDF shows: its frame and the lines of the
statement from lean/book.json, at most md.LEAN_LINES and the line that gives the rest. So a scaled count sees a box
that comes or goes. A count of a build before 0.2.35 has no "lean" mark, and its words have no boxes: the check
scales it by the words without the boxes, as the build counted them.

The message of the check says which way it took. 1 and 2 can give a fault; 3 gives a warning.

B001 and B002 judge a chapter on its own material, without its ::: lean boxes: the budgets of docs/plan were set for
the prose, the displays, the figures and the exercises, and the boxes come later, when the volume gets its Lean ties.
A build keeps the words of the boxes of each chapter ("lean_units", a part of "units"), and the check takes off the
pages of the boxes: the pages times LEAN_PAGE times the share of the boxes in the words. A count with no "lean_units"
(a build before 0.2.44), a scaled count and an estimate take the share of the boxes from the source now. LEAN_PAGE is
above 1 because a box takes more of a page than prose of the same words: its frame and the space round it. In F3 the
201 boxes of handbook PR #2190 (16,116 words in 539 lines) added 46 pages to the chapters, 1.4 times their share of
the words; with 1.4 the chapters without their boxes come to 277 pages, and their last build before the boxes had 278.
The PDF, the EPUB and the site keep the boxes; only the check leaves them out.
"""

from __future__ import annotations

import json
import os
import re
import time

from .content import _line_of, source_hash
from .md import LEAN_BOX, lean_shown

WARN, FAIL = 1.10, 1.25
DISPLAY, FIGURE = 40, 200       # the words of a display and of a figure, for the estimate
PER_PAGE = 500                  # the words of a page before a build measures them (builds give 450 to 550)
KEEP = 20                       # the counts of each chapter that the store keeps
LEAN_LINE, LEAN_FRAME = 12, 4   # the words of a line of a Lean box, and the lines of its frame (name, rules, status)
LEAN_PAGE = 1.4                 # the page of a word of a Lean box, against a word of prose (measured on F3)

_ENTRY = re.compile(r"^\\contentsline \{chapter\}\{(.*)\}\{([^{}]*)\}\{[^{}]*\}%?\s*$")
_NUM = re.compile(r"\\numberline \{([^{}]*)\}")


def units(ch, lean: dict[str, str] | None = None) -> int:
    """The size of a chapter in words, with each display and each figure counted as some words. With `lean` (label:
    statement, from lean/book.json), each ::: lean box counts as the lines it shows."""
    n = 0
    for f in ch.files:
        n += len(re.findall(r"[^\W_]+", f.body))
        n += DISPLAY * (f.body.count("$$") // 2)
        n += FIGURE * len(re.findall(r"^:::+\s*figure\b", f.body, re.M))
    return n + (boxes(ch, lean) if lean is not None else 0)


def boxes(ch, lean: dict[str, str]) -> int:
    """The words of the ::: lean boxes of a chapter, the part of units(ch, lean) that the boxes give."""
    return sum(lean_units(lean.get(label)) for f in ch.files for label in LEAN_BOX.findall(f.body))


def lean_units(statement: str | None) -> int:
    """The words of a ::: lean box: its frame and the lines of the statement it shows."""
    if statement is None:
        return LEAN_LINE * LEAN_FRAME
    shown, cut = lean_shown(statement)
    return LEAN_LINE * (LEAN_FRAME + len(shown) + cut)


def lean_statements(root: str) -> dict[str, str]:
    """The statement of each tied label in lean/book.json, the text that a ::: lean box shows."""
    try:
        with open(os.path.join(root, "lean", "book.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    decls = data.get("decls", []) if isinstance(data, dict) else []
    return {str(d["label"]): str(d.get("statement", "")) for d in decls if isinstance(d, dict) and d.get("label")}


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


def store_dir() -> str:
    """The store of the pages that all the clones of the handbook share."""
    d = os.environ.get("MHB_PAGES_DIR")
    if d:
        return d
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "pages")


def _write(p: str, data: dict):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, p)


def record(root: str, vol, toc: str, total: int):
    """Write the pages of a volume after a build: to .cache/pages of the handbook and to the shared store."""
    pages = toc_pages(toc, total)
    now = int(time.time())
    lean = lean_statements(root)
    chapters = {}
    for ch in vol.chapters:
        n = str(ch.num)
        if n in pages:
            chapters[n] = {"pages": pages[n], "units": units(ch, lean), "lean": 1, "lean_units": boxes(ch, lean),
                           "hash": chapter_hash(ch), "at": now}
    data = {"pages": total, "hash": volume_hash(vol), "chapters": chapters}
    _write(path(root, vol.code), data)
    try:
        sp = os.path.join(store_dir(), f"{vol.code}.json")
        st = _load_file(sp)
        for n, c in chapters.items():
            old = [x for x in st.setdefault("chapters", {}).get(n, []) if x.get("hash") != c["hash"]]
            st["chapters"][n] = (old + [c])[-KEEP:]
        vols = [x for x in st.get("volumes", []) if x.get("hash") != data["hash"]]
        st["volumes"] = (vols + [{"pages": total, "hash": data["hash"], "at": now}])[-KEEP:]
        _write(sp, st)
    except OSError:
        pass        # the store is a help; the count in .cache/pages is enough for this clone


def volume_hash(vol) -> str:
    return source_hash("\0".join(chapter_hash(ch) for ch in vol.chapters))


def _load_file(p: str) -> dict:
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _load(root: str, code: str) -> dict:
    return _load_file(path(root, code))


def counts(root: str, code: str) -> tuple[dict[str, list[dict]], list[dict]]:
    """The counts of the chapters (number: counts, the last one last) and of the volume, from .cache/pages and the
    store."""
    local, st = _load(root, code), _load_file(os.path.join(store_dir(), f"{code}.json"))
    chs: dict[str, list[dict]] = {}
    for n, xs in (st.get("chapters") or {}).items():
        chs[n] = [x for x in xs if isinstance(x, dict) and x.get("pages") and x.get("hash")]
    for n, x in (local.get("chapters") or {}).items():
        if isinstance(x, dict) and x.get("pages") and x.get("hash"):
            xs = chs.setdefault(n, [])
            if not any(y.get("hash") == x["hash"] for y in xs):
                xs.append(x)
    for xs in chs.values():
        xs.sort(key=lambda x: x.get("at", 0))
    vols = [x for x in st.get("volumes") or [] if isinstance(x, dict)]
    if local.get("pages") and local.get("hash"):
        vols.append({"pages": local["pages"], "hash": local["hash"]})
    return chs, vols


def _school(code: str) -> bool:
    """A volume of the school track (S1 to S24): big type and many pictures, so fewer words on a page."""
    return re.fullmatch(r"S\d+", code) is not None


def per_page(root: str, code: str, codes: list[str]) -> float:
    """The words of a page measured by the builds of the volume, else pooled over the built volumes of the same
    track (school or university), else over all built volumes, else the default."""
    def rate(cs: list[str]) -> float:
        u = p = 0
        for c in cs:
            chs, _ = counts(root, c)
            last = [xs[-1] for xs in chs.values() if xs]
            u += sum(x.get("units", 0) for x in last)
            p += sum(x.get("pages", 0) for x in last)
        return u / p if u and p else 0.0
    others = [x for x in codes if x != code]
    return (rate([code]) or rate([x for x in others if _school(x) == _school(code)]) or rate(others)
            or PER_PAGE)


def pages_of(ch, known: list[dict], wpp: float, lean: dict[str, str] | None = None) -> tuple[float, str, bool]:
    """The pages of a chapter, how the check knows them, and whether they come from a build. `lean` gives the
    statements that the ::: lean boxes show (lean_statements)."""
    h = chapter_hash(ch)
    for k in reversed(known):
        if k.get("hash") == h:
            return float(k["pages"]), "counted in the last build", True
    last = known[-1] if known else None
    if last and last.get("units"):
        u = units(ch, (lean or {}) if last.get("lean") else None)   # the words as the build counted them
        return (last["pages"] * u / last["units"],
                f"scaled from the {last['pages']} pages of its last build by its words", True)
    return units(ch, lean or {}) / wpp, "estimated from the words", False


def box_share(ch, known: list[dict], lean: dict[str, str] | None = None) -> float:
    """The share of the ::: lean boxes in the words of a chapter: from the count of a build of the same source when
    it has "lean_units", else from the source now."""
    h = chapter_hash(ch)
    k = next((k for k in reversed(known) if k.get("hash") == h), None)
    if k and k.get("units") and isinstance(k.get("lean_units"), int):
        return k["lean_units"] / k["units"]
    if not lean:
        return 0.0
    b = boxes(ch, lean)
    total = units(ch, None) + b
    return b / total if total else 0.0


def without_boxes(pages: float, share: float) -> float:
    """The pages of a chapter without its ::: lean boxes: a box takes LEAN_PAGE times its share of the words."""
    return pages * max(1 - LEAN_PAGE * share, 0.0)


def _judge(diags, rel: str, line: int, code: str, what: str, pages: float, budget: int, how: str,
           built: bool):
    if budget <= 0:
        return
    over = pages / budget
    n = round(pages)
    msg = f"{what} has {n} pages ({how}), {round(100 * (over - 1))}% over its budget of {budget}"
    if over > FAIL and built:
        diags.fault(rel, line, 1, code, msg, "cut, or split the chapter")
    elif over > FAIL:
        diags.warn(rel, line, 1, code, msg, "build the volume to count the pages")
    elif over > WARN:
        diags.warn(rel, line, 1, code, msg)


def check(root: str, vol, codes: list[str], diags):
    """B001 for each chapter of the volume and B002 for the volume."""
    chs, vols = counts(root, vol.code)
    wpp = per_page(root, vol.code, codes)
    lean = lean_statements(root)
    total, cut, all_counted = 0.0, 0.0, bool(vol.chapters)
    for ch in vol.chapters:
        known = chs.get(str(ch.num), [])
        pages, how, built = pages_of(ch, known, wpp, lean)
        all_counted = all_counted and how.startswith("counted")
        bare = without_boxes(pages, box_share(ch, known, lean))
        if bare < pages:
            how += f", {round(pages)} with its Lean boxes"
        total += bare
        cut += pages - bare
        _judge(diags, ch.yaml_rel, _line_of(root, ch.yaml_rel, "budget"), "B001", f"chapter {ch.num}", bare,
               ch.budget, how, built)
    h = volume_hash(vol)
    whole = next((x for x in reversed(vols) if x.get("hash") == h), None) if all_counted else None
    if whole:
        total, how, built = float(whole["pages"]) - cut, "counted in the last build", True
        if cut:
            how += f", {whole['pages']} with its Lean boxes"
    else:
        how, built = "estimated from the words", False
    _judge(diags, vol.yaml_rel, _line_of(root, vol.yaml_rel, "budget"), "B002", f"the volume {vol.code}", total,
           vol.budget, how, built)
