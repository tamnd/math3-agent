#!/usr/bin/env python3
"""Check the reading paths and the list of volumes of the roadmap of a handbook checkout.

    uv run python scripts/roadmap_paths.py HANDBOOK [--write]

HANDBOOK is a checkout of math3-handbook. The script reads the volumes from roadmap.yaml, so run
`tools/roadmap_export.py check` of the handbook first. It compares two pages of docs/plan/roadmap/ with them:

- paths.md: each path has the volumes that its goals need, in the reading order, with the right count and pages.
  School volumes are left out when no goal is a school volume. A volume that no goal needs stays in the row, and the
  script names it;
- volumes.md: the prerequisites and the pages in the row of each volume, and the two tables of totals.

The reading order goes through the volumes by level, year, shelf and number, and takes a volume as soon as all its
prerequisites are there. So each volume comes after its prerequisites.

The script prints each row that is wrong and exits with code 1 when there is one; with --write it corrects the rows.
It also names the redundant prerequisites (a prerequisite that another one implies), which it never changes.
"""

from __future__ import annotations

import argparse
import heapq
import pathlib
import re
import sys

import yaml

VOLUME = re.compile(r"^\| \[(?P<code>[A-Z]\d+)\]\(")
PATH = re.compile(r"^\| \d+ \|")
TOTAL = re.compile(r"^\| (?:(?P<shelf>[A-Z]) [A-Z][^|]*|(?P<level>[a-z]+)) \| [\d,]+ \| [\d,]+ \|$")


class Roadmap:
    """The volumes of roadmap.yaml, with their closures and the reading order."""

    def __init__(self, data: dict):
        self.volumes = {v["code"]: v for v in data["volumes"]}
        self.prereqs = {c: list(v.get("prerequisites") or []) for c, v in self.volumes.items()}
        self.pages = {c: v["budget"] for c, v in self.volumes.items()}
        self.levels, self.shelves = list(data["levels"]), list(data["shelves"])
        self.order = self._order()
        self.place = {c: i for i, c in enumerate(self.order)}

    def _key(self, code: str) -> tuple:
        v = self.volumes[code]
        return self.levels.index(v["level"]), v.get("year") or 0, self.shelves.index(code[0]), int(code[1:])

    def _order(self) -> list[str]:
        left = {c: len(p) for c, p in self.prereqs.items()}
        after: dict[str, list[str]] = {}
        for c, ps in self.prereqs.items():
            for p in ps:
                after.setdefault(p, []).append(c)
        heap = [(self._key(c), c) for c, n in left.items() if n == 0]
        heapq.heapify(heap)
        out = []
        while heap:
            c = heapq.heappop(heap)[1]
            out.append(c)
            for d in after.get(c, []):
                left[d] -= 1
                if left[d] == 0:
                    heapq.heappush(heap, (self._key(d), d))
        if len(out) < len(left):
            raise ValueError("a cycle of prerequisites: " + ", ".join(sorted(set(left) - set(out))))
        return out

    def closure(self, codes: list[str]) -> set[str]:
        """The volumes `codes` and all that they need."""
        seen, todo = set(codes), list(codes)
        while todo:
            for p in self.prereqs[todo.pop()]:
                if p not in seen:
                    seen.add(p)
                    todo.append(p)
        return seen

    def redundant(self) -> list[tuple[str, str]]:
        """The pairs (volume, prerequisite) where another prerequisite of the volume needs that prerequisite."""
        return [(c, p) for c in self.order for p in self.prereqs[c]
                if p in self.closure([q for q in self.prereqs[c] if q != p])]


def cells(line: str) -> list[str]:
    return [x.strip() for x in line.strip().strip("|").split("|")]


def row(xs: list[str]) -> str:
    return "| " + " | ".join(xs) + " |"


def paths(text: str, r: Roadmap) -> tuple[str, list[str], list[str]]:
    """paths.md with the right rows, the wrong rows, and the notes on volumes that no goal needs."""
    out, wrong, notes = [], [], []
    for line in text.split("\n"):
        if PATH.match(line):
            number, reader, goals, codes, _, _ = cells(line)
            aims, have = goals.split(", "), codes.split(", ")
            need = r.closure(aims)
            if not any(c[0] == "S" for c in aims):
                need = {c for c in need if c[0] != "S"}
            extra = [c for c in have if c not in need]
            if extra:
                notes.append(f"path {number}: no goal needs {', '.join(extra)}")
            seq = sorted(need | set(extra), key=r.place.__getitem__)
            new = row([number, reader, goals, ", ".join(seq), str(len(seq)), f"{sum(r.pages[c] for c in seq):,}"])
            if new != line:
                wrong.append(f"path {number}:\n  is     {line}\n  should {new}")
            line = new
        out.append(line)
    return "\n".join(out), wrong, notes


def volumes(text: str, r: Roadmap) -> tuple[str, list[str]]:
    """volumes.md with the right rows, and the wrong rows."""
    out, wrong, seen = [], [], set()
    for line in text.split("\n"):
        new = line
        if m := VOLUME.match(line):
            c = m["code"]
            if c in r.volumes:
                seen.add(c)
                new = row([*cells(line)[:-2], ", ".join(r.prereqs[c]) or "none", f"{r.pages[c]:,}"])
            else:
                wrong.append(f"volumes.md: {c} is not in roadmap.yaml")
        elif m := TOTAL.match(line):
            level, shelf = m["level"], m["shelf"]
            of = [c for c in r.volumes if level == "total" or c[0] == shelf or r.volumes[c]["level"] == level]
            new = row([cells(line)[0], f"{len(of):,}", f"{sum(r.pages[c] for c in of):,}"])
        if new != line:
            wrong.append(f"volumes.md:\n  is     {line}\n  should {new}")
        out.append(new)
    wrong += [f"volumes.md: no row for {c}" for c in r.order if c not in seen]
    return "\n".join(out), wrong


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("handbook", type=pathlib.Path)
    ap.add_argument("--write", action="store_true", help="correct the rows of paths.md and volumes.md")
    a = ap.parse_args(argv)
    r = Roadmap(yaml.safe_load((a.handbook / "roadmap.yaml").read_text(encoding="utf-8")))
    d = a.handbook / "docs/plan/roadmap"
    wrong = []
    for name, check in (("paths.md", paths), ("volumes.md", volumes)):
        old = (d / name).read_text(encoding="utf-8")
        new, bad, *notes = check(old, r)
        wrong += bad
        for x in [*bad, *(n for ns in notes for n in ns)]:
            print(x)
        if a.write and new != old:
            (d / name).write_text(new, encoding="utf-8")
    for c, p in r.redundant():
        print(f"{c}: the prerequisite {p} is redundant")
    print(f"{len(wrong)} faults {'found, the rows are corrected' if a.write and wrong else 'found'}")
    return 1 if wrong and not a.write else 0


if __name__ == "__main__":
    sys.exit(main())
