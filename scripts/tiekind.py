#!/usr/bin/env python3
"""Check the kinds of the Lean ties in a checkout of math3-lean before its build, as the check L002 of `mhb check`.

    uv run python scripts/tiekind.py LEAN_ROOT [PATH ...]

LEAN_ROOT is a checkout of math3-lean. Each PATH is a folder or a .lean file under it, as Math3/C5; without a PATH
the script reads all of Math3/. The script reads the source only and runs no Lean, so it runs on any host.

For each `@[book "label"]` it finds the declaration that carries the attribute and gives it the kind that
scripts/BookExport.lean of math3-lean writes to book.json: a theorem or a lemma is a theorem (a solution in the
library Solutions); a def, an abbrev or an instance whose type ends in `Prop` (as `: Prop` or `→ Prop`) is a
statement (an exercise in the library Exercises); another def or abbrev is a definition, another instance is an
instance, a structure or a class is a structure, an inductive is an inductive and an opaque is an opaque. The label
takes the kinds of the table MATCH of mhb/lean.py: a def: label takes a definition, a structure, an inductive, an
instance, an opaque or a statement, and a thm:, prop:, lem: or cor: label takes a theorem or a statement.

The script skips the comments and the docstrings, so the examples of `@[book]` in the docs of Math3/Core/Book.lean
give no fault. It reads the type of a def from its source only: a def with no written type, or with a type that
reduces to Prop, may get the wrong kind. The check L002 of `mhb check` on the book.json of the build is the final
word.

Prints each fault and exits with code 1 when it finds one.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from mhb.lean import MATCH  # noqa: E402
from mhb.md import PREFIXES  # noqa: E402

ATTR = re.compile(r"@\[([^\]]*)\]")
BOOK = re.compile(r'\bbook\s+"([^"]*)"')
DECL = re.compile(r"\s*(?:@\[[^\]]*\]\s*)*"
                  r"(?:(?:private|protected|noncomputable|nonrec|partial|unsafe|scoped|local)\s+)*"
                  r"(theorem|lemma|def|abbrev|instance|structure|class|inductive|opaque|example|axiom)\b"
                  r"\s*([^\s:({\[]*)")
HEAD_END = re.compile(r":=|\bwhere\b|\n\s*\|")
PROP = re.compile(r"(?::|→|->)\s*Prop$")   # the type ends in Prop, after its binders and arrows


def strip_comments(src: str) -> str:
    """The source with each comment and docstring replaced by spaces; the newlines stay, so the lines keep their
    numbers. Block comments nest, as in Lean."""
    out = list(src)
    i, n, depth, string = 0, len(src), 0, False
    while i < n:
        c, two = src[i], src[i:i + 2]
        if string:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                string = False
        elif depth:
            if two == "/-":
                depth += 1
            elif two == "-/":
                depth -= 1
            if two in ("/-", "-/"):
                out[i] = out[i + 1] = " "
                i += 2
                continue
            if c != "\n":
                out[i] = " "
        elif two == "/-":
            depth = 1
            out[i] = out[i + 1] = " "
            i += 2
            continue
        elif two == "--":
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
            continue
        elif c == '"':
            string = True
        i += 1
    return "".join(out)


def lean_kind(keyword: str, head: str, lib: str) -> str:
    """The kind that BookExport.lean gives a declaration, from its keyword and its header."""
    if keyword in ("theorem", "lemma"):
        return "solution" if lib == "Solutions" else "theorem"
    if keyword in ("def", "abbrev", "instance"):
        if PROP.search(" ".join(head.split())):
            return "exercise" if lib == "Exercises" else "statement"
        return "instance" if keyword == "instance" else "definition"
    return {"structure": "structure", "class": "structure", "inductive": "inductive", "opaque": "opaque",
            "axiom": "axiom"}.get(keyword, "other")


def check_file(path: pathlib.Path, rel: str) -> list[str]:
    parts = pathlib.PurePosixPath(rel).parts
    lib = parts[1] if len(parts) > 2 and parts[0] == "Math3" else ""
    text = strip_comments(path.read_text(encoding="utf-8"))
    faults = []
    for a in ATTR.finditer(text):
        b = BOOK.search(a.group(1))
        if b is None:
            continue
        label = b.group(1)
        line = text.count("\n", 0, a.start()) + 1
        where = f"{rel}:{line}"
        prefix = label.split(":", 1)[0] if ":" in label else ""
        allowed = MATCH.get(PREFIXES.get(prefix, ""))
        if allowed is None:
            faults.append(f"{where}: {label} is a label that takes no Lean tie")
            continue
        d = DECL.match(text, a.end())
        if d is None:
            faults.append(f"{where}: {label} is on no declaration that the script can read")
            continue
        keyword, name = d.group(1), d.group(2) or "(no name)"
        end = HEAD_END.search(text, d.end())
        kind = lean_kind(keyword, text[d.end():end.start() if end else len(text)], lib)
        if kind not in allowed:
            faults.append(f"{where}: {name} is a Lean {kind} ({keyword}), but {label} is a {PREFIXES[prefix]}, "
                          f"which takes a Lean {' or '.join(sorted(allowed))}")
    return faults


def check(root: str, paths: list[str] | None = None) -> list[str]:
    base = pathlib.Path(root)
    files: list[pathlib.Path] = []
    for p in paths or ["Math3"]:
        q = base / p
        if q.is_file():
            files.append(q)
        elif q.is_dir():
            files += sorted(q.rglob("*.lean"))
        else:
            return [f"{p} is no file or folder under {root}"]
    faults = []
    for f in files:
        faults += check_file(f, f.relative_to(base).as_posix())
    return faults


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check the kinds of the Lean ties of math3-lean (L002).")
    ap.add_argument("root", help="a checkout of math3-lean")
    ap.add_argument("paths", nargs="*", help="folders or .lean files under the root (default: Math3)")
    args = ap.parse_args(argv)
    faults = check(args.root, args.paths)
    for f in faults:
        print(f)
    print(f"tiekind: {len(faults)} fault{'' if len(faults) == 1 else 's'}")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
