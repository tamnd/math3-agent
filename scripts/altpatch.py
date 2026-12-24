"""Correct the English alt texts of figures without a draw.

    uv run python scripts/altpatch.py HANDBOOK EDITS.tsv [--svg-only COMMIT]

Each line of EDITS.tsv has four fields with tabs between them: the volume, the name of the figure, the old piece of the
alt text (it stands there exactly once) and the new piece. A figure can have more than one line.

The script edits the program only in the string of its alt: the rest of the syntax tree must stay the same. Then the
record of each committed picture of that program, in English and in each language, gets the new alt and the new hash of
the source, with figs.stamp_svg as a draw does. A picture of a language keeps the alt of its sidecar when that has one.

It stops with a line STOP and changes no more figures when a picture was not current before, when it is a PNG, when the
alt is no plain string, when another program imports the file, or when something outside the record would change. Draw
such a figure with mhb figs.

--svg-only: the programs are already edited by hand, and COMMIT has the programs before the edit.

In a sparse checkout, take all of figs/VOLUME/*.py, since the hash of a figure reads the helpers beside it.
"""

from __future__ import annotations

import argparse
import ast
import glob
import os
import re
import subprocess
import sys

from mhb import figs
from mhb.figlib import i18n


class Stop(Exception):
    """A figure that needs a draw or an edit by hand."""


def alt_node(tree: ast.Module, p: figs.Program) -> ast.Constant | None:
    """The string of the alt in the decorator of the figure, or in the constant that it names."""
    for f in ast.walk(tree):
        if not isinstance(f, ast.FunctionDef) or f.name != p.function:
            continue
        for d in f.decorator_list:
            if not (isinstance(d, ast.Call) and d.args and getattr(d.args[0], "value", None) == p.name):
                continue
            v = next((k.value for k in d.keywords if k.arg == "alt"), None)
            if isinstance(v, ast.Name):
                hits = [a.value for a in tree.body if isinstance(a, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == v.id for t in a.targets)]
                v = hits[0] if len(hits) == 1 else None
            return v if isinstance(v, ast.Constant) and isinstance(v.value, str) else None
    return None


def split_alt(src: bytes, p: figs.Program) -> tuple[str, str]:
    """The syntax tree of a program without its alt, and the alt."""
    tree = ast.parse(src)
    node = alt_node(tree, p)
    if node is None:
        raise Stop(f"{p.name}: the alt is no plain string, edit it by hand and use --svg-only")
    alt, node.value = node.value, ""
    return ast.dump(tree), alt


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def lines_of(s: str, col: int) -> list[str]:
    """The text in pieces that fit into lines of 119 characters from the column col."""
    out, cur = [], ""
    for w in re.findall(r"^\s+|\S+\s*", s):
        if cur and col + len(quote(cur + w)) + 1 > 119:
            out.append(cur)
            cur = ""
        cur += w
    return [*out, cur]


def edit(src: bytes, p: figs.Program, old: str, new: str) -> bytes:
    """The program with old replaced by new in its alt."""
    node = alt_node(ast.parse(src), p)
    if node is None:
        raise Stop(f"{p.name}: the alt is no plain string, edit it by hand and use --svg-only")
    if node.value.count(old) != 1:
        raise Stop(f"{p.name}: the old piece stands {node.value.count(old)} times in the alt")
    alt = node.value.replace(old, new)
    lines = src.split(b"\n")

    def offset(line: int, col: int) -> int:
        return sum(len(t) + 1 for t in lines[:line - 1]) + col

    a, b = offset(node.lineno, node.col_offset), offset(node.end_lineno, node.end_col_offset)
    parts = [alt] if node.lineno == node.end_lineno else lines_of(alt, node.col_offset)
    text = ("\n" + " " * node.col_offset).join(quote(t) for t in parts)
    return src[:a] + text.encode() + src[b:]


def git(root: str, *args: str) -> bytes:
    return subprocess.run(["git", "-C", root, *args], capture_output=True).stdout


def pictures(root: str, programs: list[figs.Program]) -> list[tuple[figs.Program, str, str]]:
    """The committed pictures of the programs with their suffixes ("" or ".vi"); each one must be current."""
    out = []
    for x in programs:
        for f in sorted(glob.glob(os.path.join(glob.escape(x.folder), glob.escape(x.name) + ".*"))):
            m = re.fullmatch(re.escape(x.name) + r"(\.[A-Za-z-]+)?\.(svg|png)", os.path.basename(f))
            if not m:
                continue
            if m[2] == "png":
                raise Stop(f"{x.name}: a PNG picture, draw it")
            if why := figs.stale(root, x, m[1] or ""):
                raise Stop(why)
            out.append((x, f, m[1] or ""))
    return out


def write(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


def read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def patch(root: str, vol: str, name: str, old: str = "", new: str = "", base: str = "") -> int:
    """Correct the alt of one figure and give the number of its pictures. With base, only the pictures change."""
    programs = figs.programs(root, vol)
    p = next((x for x in programs if x.name == name), None)
    if p is None:
        raise Stop(f"{name}: no program in figs/{vol}")
    rel = os.path.relpath(p.path, root)
    same = [x for x in programs if x.path == p.path or p.path in figs.helpers(x)]
    module = os.path.basename(p.path)[:-3]
    if module.isidentifier():        # a file of a sparse checkout that imports this one may be missing on the disk
        users = git(root, "grep", "--name-only", "-E", rf"(import|from) +{module}\b", "HEAD", "--", f"figs/{vol}/*.py")
        gone = [u for u in users.decode().split() if not os.path.exists(os.path.join(root, u.split(":", 1)[1]))]
        if gone:
            raise Stop(f"{name}: {gone[0]} imports {module} and is not checked out")
    now = read(p.path)
    before = git(root, "show", f"{base}:{rel}") if base else now
    if not before:
        raise Stop(f"{name}: no {rel} in {base}")
    write(p.path, before)            # the pictures must be current for the program before the edit
    try:
        pics = pictures(root, same)
        tree, _ = split_alt(before, p)
        after = now if base else edit(before, p, old, new)
        tree_after, alt = split_alt(after, p)
    finally:
        write(p.path, now)
    if tree_after != tree:
        raise Stop(f"{name}: the program changes outside its alt")
    write(p.path, after)
    for x, f, suffix in pics:
        rec = figs.read_record(f)
        text = rec.get("alt", "")
        if x.name == name:
            side = i18n.sidecar(root, suffix[1:], p.path) if suffix else ""
            text = (i18n.alts(side).get(name, "") if side and os.path.exists(side) else "") or alt
        svg = read(f).decode()
        out = figs.stamp_svg(svg, figs.Record(rec["name"], rec["source"], rec["function"], rec["labels"],
                                              figs.source_hash(x), text))
        if not figs.METAEL.search(svg) or figs.METAEL.sub("", out) != figs.METAEL.sub("", svg):
            raise Stop(f"{f}: the picture changes outside its record")
        write(f, out.encode())
        if why := figs.stale(root, x, suffix):
            raise Stop(why)
    return len(pics)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Correct the English alt texts of figures without a draw.")
    ap.add_argument("handbook")
    ap.add_argument("edits", help="lines of volume, figure, old piece, new piece, with tabs")
    ap.add_argument("--svg-only", metavar="COMMIT", default="", help="the programs are edited; COMMIT has the old ones")
    args = ap.parse_args(argv)
    root, done = os.path.abspath(args.handbook), 0
    with open(args.edits, encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#")]
    try:
        for row in rows:
            if len(row) < (2 if args.svg_only else 4):
                raise Stop(f"{row}: too few fields")
            n = patch(root, *row[:4], base=args.svg_only)
            done += 1
            print("ok", row[0], row[1], n, "pictures", flush=True)
    except Stop as e:
        print("STOP", e)
        return 1
    finally:
        print(done, "of", len(rows), "edits written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
