#!/usr/bin/env python3
"""Check the bold terms of a translated chapter before `mhb check` runs on the whole book.

    uv run python scripts/termcheck.py ROOT CHAPTER [--volume A3] [--lang vi]

ROOT is the checkout of the handbook and CHAPTER is a chapter folder, as 09-composition-series. The volume is a code
(A3) or a folder (A3-groups); without --volume the script reads $VOL. Each concept of concepts/*.yaml that has its
home in the chapter and a term in the language must have a bold term at its home in i18n/<lang>/. The bold term is
the term of the language or one of its forms (`forms: vi: [...]`), as in the check I002 of `mhb check`. A concept
with no term in the language takes any bold text, and a home with no translation is not a fault, as in mhb.

Prints each fault and exits with code 1 when it finds one.
"""

from __future__ import annotations

import argparse
import glob
import os
import pathlib
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from mhb.concepts import Concept, _lang_map, norm  # noqa: E402
from mhb.index import _BOLD, mask  # noqa: E402


def concepts(root: str) -> list[Concept]:
    """The concepts of the registry, with their terms and forms read as mhb reads them."""
    out = []
    for p in sorted(glob.glob(os.path.join(root, "concepts", "*.yaml"))):
        for d in yaml.safe_load(open(p, encoding="utf-8")) or []:
            if not isinstance(d, dict) or not isinstance(d.get("id"), str):
                continue
            term = _lang_map(d.get("term"), "term", lambda x: isinstance(x, str) and x.strip()) or {}
            forms = _lang_map(d.get("forms") or {}, "forms", lambda x: isinstance(x, list)) or {}
            out.append(Concept(d["id"], term, forms, str(d.get("home") or ""), [], p, 0))
    return out


def bolds(path: str) -> list[str]:
    """The bold texts of a Markdown file, outside the front matter, code and math, and not marked {.noidx}. The index
    of mhb takes a bold text of at most 6 words as a term; a Vietnamese term can be longer, so this takes them all."""
    out, fence, lines = [], False, open(path, encoding="utf-8").read().split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)
    for ln in lines[start:]:
        if ln.lstrip().startswith(("```", "~~~")):
            fence = not fence
        if not fence and "**" in ln:
            out += [ln[x.start(1):x.end(1)] for x in _BOLD.finditer(mask(ln)) if not x.group(2)]
    return out


def volume_folder(root: str, folder: str, vol: str) -> str | None:
    if os.path.isdir(os.path.join(root, "i18n", folder, vol)):
        return vol
    found = sorted(glob.glob(os.path.join(root, "i18n", folder, vol.split("-")[0] + "-*")))
    return os.path.basename(found[0]) if found else None


def check(root: str, vol: str, chapter: str, lang: str = "vi") -> list[str]:
    folder = lang.lower()
    code = vol.split("-")[0]
    vdir = volume_folder(root, folder, vol)
    if vdir is None:
        return [f"i18n/{folder}/ has no folder of the volume {vol}"]
    faults = []
    for c in concepts(root):
        home = c.home_key[:-len("/index")] if c.home_key.endswith("/index") else c.home_key
        if lang not in c.term or not (home == f"{code}/{chapter}" or home.startswith(f"{code}/{chapter}/")):
            continue
        name = "index" if home == f"{code}/{chapter}" else home.rsplit("/", 1)[1]
        rel = f"i18n/{folder}/{vdir}/{chapter}/{name}.md"
        if not os.path.exists(os.path.join(root, rel)):
            continue
        want = {norm(x) for x in c.names(lang)}
        got = bolds(os.path.join(root, rel))
        if not want & {norm(b) for b in got}:
            names = ", ".join(f"**{x}**" for x in c.names(lang))
            faults.append(f"{rel}: the concept {c.id} has no bold term {names}; the bold terms are {got}")
    return faults


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("chapter")
    ap.add_argument("--volume", default=os.environ.get("VOL", ""))
    ap.add_argument("--lang", default="vi")
    a = ap.parse_args(argv)
    if not a.volume:
        ap.error("give the volume with --volume or $VOL")
    faults = check(a.root, a.volume, a.chapter.strip("/"), a.lang)
    for f in faults:
        print(f)
    print(len(faults), "term faults")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
