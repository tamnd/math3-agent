"""The catalogue of the series, for the shelf of the website: what the plan of the handbook says of each volume.

    roadmap.yaml                     the 302 volumes: code, title, slug, shelf, level (made by tools/roadmap_export.py)
    docs/plan/roadmap/<shelf>-*.md   a block for each volume, with a paragraph "**Why read it.** ..."

The reader takes from here the titles of the volumes not started yet and the short text on the page of a volume. A
handbook without these files gives an empty catalogue, and the pages leave the text out.
"""

from __future__ import annotations

import glob
import os
import re

import yaml

WHY = re.compile(r"^\*\*Why read it\.\*\*\s*(.+)$")
HEAD = re.compile(r"^### ([A-Z][0-9]+) ")


def roadmap(root: str) -> dict[str, dict]:
    """The volumes of roadmap.yaml by code; empty when the file is not there."""
    path = os.path.join(root, "roadmap.yaml")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {str(x["code"]): x for x in data.get("volumes") or [] if isinstance(x, dict) and x.get("code")}


def shelves(root: str) -> dict[str, str]:
    """The names of the shelves by letter, from roadmap.yaml."""
    path = os.path.join(root, "roadmap.yaml")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {str(k): str(v) for k, v in ((yaml.safe_load(f) or {}).get("shelves") or {}).items()}


def blurbs(root: str) -> dict[str, str]:
    """The paragraph "Why read it." of each volume in the shelf files of the plan, in English, by code."""
    out: dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(root, "docs", "plan", "roadmap", "[A-Z]-*.md"))):
        code = ""
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = HEAD.match(line)
                if m:
                    code = m.group(1)
                    continue
                m = WHY.match(line.strip())
                if m and code and code not in out:
                    out[code] = m.group(1).strip()
    return out


def first_sentence(text: str) -> str:
    """The first sentence of a paragraph: up to the first full stop that ends a word and is followed by a space."""
    m = re.search(r"(?<=[a-z0-9)])\.\s", text)
    return text[:m.start() + 1] if m else text


CODE = re.compile(r"\b([A-Z])(\d+)(?: to \1(\d+))?\b")


def _codes(text: str, known: dict) -> list[str]:
    """The volume codes in a piece of text, in order, with a range "S15 to S24" spelt out; only codes of the
    roadmap, when there is one."""
    out = []
    for m in CODE.finditer(text):
        a = int(m.group(2))
        b = int(m.group(3)) if m.group(3) else a
        for k in range(a, b + 1):
            code = f"{m.group(1)}{k}"
            if not known or code in known:
                out.append(code)
    return out


def writing_order(root: str) -> tuple[list[str], list[str]]:
    """The order of writing of docs/plan/roadmap/phases.md: the university track (phases 1 and 2 of the table of
    phases, then the tables and the waves of phase 4 and after) and the school track, which runs beside it. A code
    is in a list once. Two empty lists when the file is not there."""
    path = os.path.join(root, "docs", "plan", "roadmap", "phases.md")
    if not os.path.exists(path):
        return [], []
    known = roadmap(root)
    uni: list[str] = []
    school: list[str] = []
    section = ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                section = line[3:].strip().lower()
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
            if section == "the phases" and len(cells) > 2 and re.match(r"[1-9]\.", cells[0]) \
                    and not cells[0].startswith(("3.", "4.", "5.", "6.", "7.", "8.")):
                found, into = _codes(cells[2], known), uni          # the volumes of phases 1 and 2 by name
            elif section.startswith("phase ") and len(cells) > 1 and cells[0].isdigit():
                found, into = _codes(cells[1], known)[:1], uni      # a row of a table: | 1 | A3 Groups | ...
            elif section.startswith("phase "):
                m = re.match(r"\d+\. \*\*[^*]*\*\*\s*(.*)", line.strip())
                found, into = (_codes(m.group(1), known) if m else []), uni
            elif section == "the school track" and len(cells) > 1 and cells[0].isdigit():
                found, into = _codes(cells[1], known), school
            else:
                continue
            into.extend(c for c in found if c not in into)
    return uni, school


def next_volumes(root: str, series: list[str], started: set[str], count: int = 12) -> list[str]:
    """The volumes that come next, not on the shelf yet: those of the series first, then the university and the
    school tracks of the order of writing, one of each in turn, then the roadmap in shelf order. At most `count`."""
    uni, school = (([c for c in xs if c not in started]) for xs in writing_order(root))
    turns = [c for pair in zip(uni, school, strict=False) for c in pair] + uni[len(school):] + school[len(uni):]
    out: list[str] = []
    for code in [*series, *turns, *roadmap(root)]:
        if code not in started and code not in out:
            out.append(code)
        if len(out) >= count:
            break
    return out
