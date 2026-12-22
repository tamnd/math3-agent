#!/usr/bin/env python3
"""Merge notation/registry.yaml of the handbook entry by entry, in place of a merge of its lines by hand.

    git merge origin/main                                       # in a branch; stops at a conflict in the registry
    uv run python scripts/registry_merge.py HANDBOOK            # writes the merged registry
    git add notation/registry.yaml                              # then go on with the merge
    uv run python scripts/registry_merge.py HANDBOOK --check    # after any merge: nothing of main is lost

HANDBOOK is a checkout of math3-handbook. The script reads the registry of HEAD, of the ref that is merged in
(`--theirs REF`, by default MERGE_HEAD, or origin/main when no merge is open) and of their merge base with git, not
from the file with the conflict marks. It works before, during or without a merge, and it writes only the registry.

The file of the other ref is the base of the result, with its order and its comments. For each entry, each field
and each `local` scope, the side that changed it since the merge base wins. The new entries of the branch go to the end.
The script writes nothing and exits with code 1 when

- both sides changed the same field, or added the same symbol with two meanings (the branch then needs a `local` entry);
- the branch lost an entry, a field or a scope that the merge base has, as a `volume:` line that an earlier merge
  by hand dropped; `--allow-removed` accepts it when the branch removed it on purpose;
- an entry of the result has no `meaning` or no `volume`, or a symbol comes twice.

`--check` compares the registry on disk with the other ref in the same way and writes nothing.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

import yaml

REG = "notation/registry.yaml"
type Piece = tuple[str, object]          # the text of a field or a scope, and its value
type Entry = dict[str, Piece]            # "meaning" -> piece, "local C8/01-x" -> piece, in the order of the file


class Stop(Exception):
    """The merge needs a person: the message says why."""


def git(root: str, *args: str) -> str:
    """The output of a git command in the handbook."""
    p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    if p.returncode:
        raise Stop(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def pieces(block: list[str]) -> Entry:
    """The fields and the local scopes of the lines of one entry."""
    raw: list[tuple[str, list[str]]] = []
    in_local = False
    for x in block:
        depth = len(x) - len(x.lstrip())
        if x.startswith("  - latex:"):
            raw.append(("latex", [x]))
        elif depth == 4 and x.rstrip() == "    local:":
            in_local = True
        elif depth == 4 and not x.startswith("    #"):
            in_local = False
            raw.append((x.split(":")[0].strip(), [x]))
        elif in_local and x.startswith("      - "):
            raw.append(("local", [x]))
        else:
            raw[-1][1].append(x)
    out: Entry = {}
    for name, lines in raw:
        text = "\n".join(lines)
        value = yaml.safe_load(text)
        if name in ("latex", "local"):
            value = value[0]
        if name == "local":
            name = f"local {value.get('scope')}"
        if name in out:
            raise Stop(f"{block[0].strip()}: {name} comes twice")
        out[name] = (text, value)
    return out


def parse(text: str, where: str) -> tuple[list[str], dict[str, tuple[list[str], Entry]], list[str]]:
    """The head of a registry, its entries by symbol with the comments above each, and the lines after the last."""
    lines = text.rstrip("\n").split("\n")
    head: list[str] = []
    out: dict[str, tuple[list[str], Entry]] = {}
    pending: list[str] = []
    i = 0
    while i < len(lines):
        if not lines[i].startswith("  - latex:"):
            pending.append(lines[i])
            i += 1
            continue
        j = i + 1
        while True:
            k = j                                                   # a comment inside an entry is part of it
            while k < len(lines) and lines[k].startswith("  #"):
                k += 1
            if k == len(lines) or not lines[k].startswith("    "):
                break
            j = k + 1
        entry = pieces(lines[i:j])
        latex = str(entry["latex"][1]["latex"])
        if latex in out:
            raise Stop(f"{where}: the symbol {latex} comes twice")
        if not out:
            k = pending.index("symbols:") + 1 if "symbols:" in pending else len(pending)
            head, pending = pending[:k], pending[k:]
        out[latex] = (pending, entry)
        pending, i = [], j
    data = yaml.safe_load(text)["symbols"]
    for d in data:
        got = {f for f in out[str(d["latex"])][1] if not f.startswith("local ")}
        got |= {f"local {x['scope']}" for x in d.get("local") or []}
        if got != set(out[str(d["latex"])][1]) or set(d) - {"local"} - got:
            raise Stop(f"{where}: a part of the symbol {d['latex']} was not read")
    if [str(d["latex"]) for d in data] != list(out):
        raise Stop(f"{where}: the layout of the registry is not the usual one")
    return head, out, pending


def lost(old: dict, new: dict) -> list[str]:
    """What `old` has and `new` does not: symbols, fields and scopes."""
    out = []
    for s, (_, e) in old.items():
        if s not in new:
            out.append(f"the symbol {s}")
        else:
            out += [f"{f} of the symbol {s}" for f in e if f not in new[s][1]]
    return out


def merge_entry(sym: str, base: Entry, ours: Entry, theirs: Entry) -> Entry:
    """The three-way merge of one symbol, field by field, in the order of `theirs`."""
    out: Entry = {}
    for f in [*theirs, *(f for f in ours if f not in theirs)]:
        b, o, t = (e[f] if f in e else None for e in (base, ours, theirs))
        vb, vo, vt = (p and p[1] for p in (b, o, t))
        if vo == vt or vo == vb:
            pick = t
        elif vt == vb:
            pick = o
        else:
            hint = "" if f.startswith("local") else f"; give the meaning of the branch a `local` entry of {sym}"
            raise Stop(f"both sides changed {f} of the symbol {sym}: {vo!r} here, {vt!r} there{hint}")
        if pick:
            out[f] = pick
    return out


def render(entry: Entry) -> list[str]:
    """The lines of an entry: the fields, then `local` with its scopes."""
    scopes = [p[0] for f, p in entry.items() if f.startswith("local ")]
    out = [p[0] for f, p in entry.items() if not f.startswith("local ")]
    return out + (["    local:", *scopes] if scopes else [])


def merge(base: str, ours: str, theirs: str, allow_removed: bool = False) -> str:
    """The merged text of the registry; raises Stop when a person must decide."""
    _, b, _ = parse(base, "merge base")
    _, o, _ = parse(ours, "HEAD")
    head, t, tail = parse(theirs, "the other ref")
    gone = lost(b, o)
    if gone and not allow_removed:
        raise Stop("the branch lost, against the merge base: " + "; ".join(gone)
                   + "\nput it back, or run again with --allow-removed if this is on purpose")
    lines = list(head)
    seen = {x for c, _ in t.values() for x in c} | set(tail)
    for s, (comments, e) in t.items():
        if s in b and s not in o:                                   # removed in the branch on purpose
            if any(e[f][1] != b[s][1].get(f, (0, None))[1] for f in e):
                raise Stop(f"the branch removed the symbol {s}, and the other side changed it")
            lines += comments
            continue
        lines += comments + render(merge_entry(s, b[s][1] if s in b else {}, o[s][1], e) if s in o else e)
    lines += tail
    for s, (comments, e) in o.items():
        if s in t:
            continue
        if s in b:                                                  # removed on the other side
            if any(e[f][1] != b[s][1].get(f, (0, None))[1] for f in e):
                raise Stop(f"the other side removed the symbol {s}, and the branch changed it")
            continue
        lines += [x for x in comments if x not in seen] + render(e)
        seen |= set(comments)
    text = "\n".join(lines) + "\n"
    _, r, _ = parse(text, "the result")
    fields(r)
    return text


def fields(reg: dict) -> None:
    """Each entry has a meaning and a volume."""
    bad = [f"{s} has no {f}" for s, (_, e) in reg.items() for f in ("meaning", "volume")
           if f not in e or not e[f][1].get(f)]
    if bad:
        raise Stop("; ".join(bad))


def main(argv: list[str] | None = None) -> int:
    """Merge the registry or, with --check, compare it with the other ref."""
    p = argparse.ArgumentParser(description="Merge notation/registry.yaml of the handbook entry by entry.")
    p.add_argument("handbook")
    p.add_argument("--theirs", help="the ref that is merged in (default: MERGE_HEAD, else origin/main)")
    p.add_argument("--check", action="store_true", help="only look for lost entries, fields and scopes on disk")
    p.add_argument("--allow-removed", action="store_true", help="the branch removed entries or fields on purpose")
    a = p.parse_args(argv)
    path = pathlib.Path(a.handbook) / REG
    try:
        theirs = a.theirs
        if not theirs:
            q = subprocess.run(["git", "-C", a.handbook, "rev-parse", "-q", "--verify", "MERGE_HEAD"],
                               capture_output=True)
            theirs = "origin/main" if q.returncode else "MERGE_HEAD"
        there = git(a.handbook, "show", f"{theirs}:{REG}")
        t = parse(there, theirs)[1]
        if a.check:
            text = path.read_text(encoding="utf-8")
            if any(x.startswith(("<<<<<<< ", ">>>>>>> ")) for x in text.split("\n")):
                raise Stop(f"{REG} has conflict marks")
            r = parse(text, REG)[1]
            fields(r)
            gone = lost(t, r)
            if gone and not a.allow_removed:
                raise Stop(f"lost against {theirs}: " + "; ".join(gone))
        else:
            base = git(a.handbook, "merge-base", "HEAD", theirs).strip()
            text = merge(git(a.handbook, "show", f"{base}:{REG}"), git(a.handbook, "show", f"HEAD:{REG}"), there,
                         a.allow_removed)
            path.write_text(text, encoding="utf-8")
            r = parse(text, REG)[1]
    except Stop as e:
        print(f"registry_merge: {e}", file=sys.stderr)
        return 1
    n = sum(f.startswith("local ") for _, e in r.values() for f in e)
    m = sum(f.startswith("local ") for _, e in t.values() for f in e)
    print(f"{len(r)} symbols ({len(r) - len(t):+d} against {theirs}), {n} local meanings ({n - m:+d})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
