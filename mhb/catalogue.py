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
