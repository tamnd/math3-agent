#!/usr/bin/env python3
"""The quick part of `mhb check` for one volume: run it on a draft before the full check is queued.

    uv run python scripts/precheck.py HANDBOOK VOLUME [CHAPTER]     # as: ... ~/math3-handbook C8 11

It takes 10 to 90 seconds with one thread, draws nothing, writes nothing in the handbook and needs no pandoc and no
LaTeX. It reads the text once, as the full check does, and prints the faults and warnings of

- labels, references, citations and links (R codes), listings against their Go regions (X001),
- concepts and their bold terms (C001 to C006), tables of symbols against notation/registry.yaml (C007, C008),
- the parts of a chapter, the records, the size and the colors of the pictures (F and M codes),
- the style of the Markdown and YAML files of the volume (S and W codes).

It does not run the formulas through pandoc, KaTeX or LaTeX, and it checks no page count and no web page. So the full
`mhb check` is still needed before a merge. The exit code is 1 when a fault is left. A warning, and a reference to a
label of a chapter that is not in the tree yet (R010), does not count.

With CHAPTER, the number of a chapter, only the lines of that chapter and of the concept files are printed. In a sparse
checkout a volume that is not on the disk gives lines about missing labels, so check out the prerequisites as well.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mhb import check, letters, lists, notation, prose, style  # noqa: E402
from mhb.check import Book  # noqa: E402
from mhb.diag import FAULT, Diag  # noqa: E402

QUIET = {"L001", "L002", "B001"}         # long lines and page counts: the full check reports them


def precheck(root: str, code: str) -> list[Diag]:
    """The diagnostics of the volume `code` in the handbook at `root`, each one once."""
    book = Book(root)
    book.collect()
    v = next((v for v in book.volumes if v.code == code), None)
    if v is None:
        raise SystemExit(f"precheck: no volume {code} in {root}")
    diags = book.diags
    conv = book.markdown(v)[2]
    check._concepts(book, v, conv, diags)
    check._anatomy(v, diags)
    check._pictures(book, code, diags)
    check._heavy(book, code, diags)
    check._colours(book, code, diags)
    # a registry entry whose LaTeX holds its own macro (`. \\leftarrow .` with `\\leftarrow`) rewrites that command in
    # every book: 480 P003 faults in the release check of Dec 22. No volume check sees it, so stop here.
    loops = [s for s in book.notation.symbols if s.defines and s.macro in (s.body or s.latex)]
    if loops:
        raise SystemExit("precheck: FAULT in notation/registry.yaml: " + "; ".join(
            f"line {s.line}: {s.latex} has the macro {s.macro}, a command of LaTeX: delete its `macro:` line"
            for s in loops))
    twice = double_concepts(root) + double_keys(root)
    if twice:
        raise SystemExit("precheck: FAULT S003, a concept is defined twice (keep the one that is on main): "
                         + "; ".join(twice))
    homes: dict[str, list[str]] = {}
    for c in book.concepts.concepts.values():
        if c.home and c.home.volume == code:
            homes.setdefault(str(c.home.chapter), []).append(c.id)
    notation.check_tables(v, notation.collect(v), book.notation, homes, diags)
    words = prose.load_words(book.root, book.s.lang)
    for path, rel in check._files(book):
        if not rel.startswith(f"content/{code}-"):
            continue
        text = pathlib.Path(path).read_text(encoding="utf-8")
        md = rel.endswith(".md")
        of_md = lists.check(text) + prose.check(text, words) if md else []
        for f in style.check_text(text, md) + letters.check(text) + of_md:
            add = diags.warn if f.code in check.WARNINGS else diags.fault
            add(rel, f.line, f.col, f.code, f.message, f.hint)
    concepts = {c.path for c in book.concepts.concepts.values() if c.home and c.home.volume == code}
    codes = committed_volumes(root)
    return [d for d in dict.fromkeys(diags) if d.code not in QUIET and
            (f"/{code}/" in d.path or f"/{code}-" in d.path or d.path in concepts
             or (d.path == "notation/registry.yaml" and d.level == FAULT))
            and not of_absent_volume(d, codes)]


def double_concepts(root) -> list[str]:
    """The ids that two files of concepts/ define: files of the worktree, and the files of origin/main beside them, so
    that a branch behind main shows it too. N13 Chapter 10 defined an id of T3, and only the full check saw it."""
    pat = re.compile(r"^- id: *([\w-]+)", re.M)
    where: dict[str, set[str]] = {}
    twice = []
    for f in sorted(pathlib.Path(root, "concepts").glob("*.yaml")):
        ids = pat.findall(f.read_text(encoding="utf-8"))
        twice += [f"{i} two times in concepts/{f.name}" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for i in ids:
            where.setdefault(i, set()).add(f.name)
    ls = subprocess.run(["git", "-C", str(root), "ls-tree", "--name-only", "origin/main", "concepts/"],
                        capture_output=True, text=True).stdout.split()
    for name in ls:
        if name.endswith(".yaml"):
            text = subprocess.run(["git", "-C", str(root), "show", f"origin/main:{name}"],
                                  capture_output=True, text=True).stdout
            for i in pat.findall(text):
                where.setdefault(i, set()).add(name.split("/")[-1])
    return twice + [f"{i} in {', '.join(sorted(w))}" for i, w in sorted(where.items()) if len(w) > 1]


def double_keys(root) -> list[str]:
    """Keys that one entry of concepts/ or notation/registry.yaml has two times. YAML takes the last value without a
    word; a rebase of T5 left the old and the new Vietnamese term in one entry (#3108)."""
    import yaml
    out: list[str] = []

    def walk(node, name):
        if isinstance(node, yaml.MappingNode):
            seen = set()
            for k, v in node.value:
                if k.value in seen:
                    out.append(f"key {k.value} two times in one entry, {name}:{k.start_mark.line + 1}")
                seen.add(k.value)
                walk(v, name)
        elif isinstance(node, yaml.SequenceNode):
            for v in node.value:
                walk(v, name)

    for f in [*sorted(pathlib.Path(root, "concepts").glob("*.yaml")), pathlib.Path(root, "notation/registry.yaml")]:
        if f.is_file():
            with open(f, encoding="utf-8") as fh:
                walk(yaml.compose(fh, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)),
                     f"{f.parent.name}/{f.name}")
    return out


def committed_volumes(root) -> set[str]:
    """Codes of the volumes in HEAD, also those that a sparse worktree does not check out."""
    r = subprocess.run(["git", "-C", str(root), "ls-tree", "--name-only", "HEAD", "content/"],
                       capture_output=True, text=True)
    return {line.split("/")[1].split("-")[0] for line in r.stdout.splitlines() if "/" in line}


def of_absent_volume(d: Diag, codes: set[str]) -> bool:
    """Is it the S003 of a symbol whose volume is only absent from this sparse worktree?"""
    m = re.search(r"must be the code of a volume of the series, not (\w+)", d.msg)
    return d.code == "S003" and m is not None and m.group(1) in codes


def of_chapter(d: Diag, number: int) -> bool:
    """Is the diagnostic in the chapter with this number, or outside the text of the volume?"""
    parts = d.path.split("/")
    return parts[0] != "content" or len(parts) < 4 or parts[2].startswith(f"{number:02d}-")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("handbook")
    ap.add_argument("volume")
    ap.add_argument("chapter", nargs="?", type=int)
    a = ap.parse_args(argv)
    found = [d for d in precheck(a.handbook, a.volume) if a.chapter is None or of_chapter(d, a.chapter)]
    for d in found:
        print(f"{d.path}:{d.line}: {d.code} {d.level}: {d.msg}")
    faults = sum(d.level == FAULT and d.code != "R010" for d in found)
    print(f"precheck: {faults} faults, {len(found) - faults} other lines")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
