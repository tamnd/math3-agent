"""Check the pages of the roadmap and the volume.yaml files of a handbook checkout against roadmap.yaml.

    uv run python scripts/roadmap_paths.py HANDBOOK [--write]

HANDBOOK is a checkout of math3-handbook. The script reads the volumes from roadmap.yaml, so run
`tools/roadmap_export.py check` of the handbook first. It compares these files with them:

- content/*/volume.yaml: the budget and the prerequisites. A volume without a folder keeps its planned budget. The
  script never changes these files: decide which side is right, and correct volume.yaml or the shelf file;
- docs/plan/roadmap/paths.md: each path has the volumes that its goals need, in the reading order, with the right count
  and pages. School volumes are left out when no goal is a school volume. A volume that no goal needs stays in the row
  with all that it needs, and the script names it;
- docs/plan/roadmap/volumes.md: the prerequisites and the pages in the row of each volume, and the tables of totals;
- the shelf files (docs/plan/roadmap/A-algebra.md and so on): the prerequisites and the pages in the summary table, and
  the line of totals below it;
- docs/roadmap.md: the table of totals and the sentence before it.

The reading order goes through the volumes by level, year, shelf and number, and takes a volume as soon as all its
prerequisites are there. So each volume comes after its prerequisites.

The script prints each fault and exits with code 1 when there is one. With --write it corrects the rows; the exit code
is then 1 only when a fault is left that it cannot correct, such as a missing row. It also names the redundant
prerequisites (a prerequisite that another one implies); they are no fault here, because A6 keeps A2 on purpose. The
page sums in the text of phases.md and graph.md are not checked.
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
LEVEL = "elementary|middle|high|undergraduate|graduate|research"
SHELF_ROW = re.compile(rf"^\| (?P<code>[A-Z]\d+) \| [^|]+ \| (?:{LEVEL}) \|")
PART = re.compile(rf"(?P<of>{LEVEL}|year \d)(?P<gap>:? )"
                  r"[\d,]+(?P<unit> volumes?(?:,| and) )[\d,]+(?= pages)")
TOTAL = re.compile(r"^\| (?:(?P<shelf>[A-Z]) [A-Z][^|]*|(?P<level>[a-z]+)) \| [\d,]+ \| [\d,]+ \|$")


class Roadmap:
    """The volumes of roadmap.yaml, with their closures and the reading order."""

    def __init__(self, data: dict):
        self.volumes = {v["code"]: v for v in data["volumes"]}
        self.prereqs = {c: list(v.get("prerequisites") or []) for c, v in self.volumes.items()}
        self.pages = {c: v["budget"] for c, v in self.volumes.items()}
        if bad := [f"{p} in {c}" for c, ps in self.prereqs.items() for p in ps if p not in self.volumes]:
            raise ValueError("unknown prerequisites: " + ", ".join(bad))
        self.levels, self.shelves = list(data["levels"]), list(data["shelves"])
        self.order = self._order()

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
    return "|" + "".join(f" {x} |" if x else " |" for x in xs)


def paths(text: str, r: Roadmap) -> tuple[str, list[str], list[str], list[str]]:
    """paths.md with the right rows, the wrong rows, the faults that stay, and the volumes that no goal needs."""
    out, wrong, stay, notes, rows = [], [], [], [], []
    for line in text.split("\n"):
        if PATH.match(line):
            number, reader, goals, codes, _, _ = cells(line)
            rows.append(int(number))
            aims, have = re.split(r",\s*", goals), re.split(r",\s*", codes)
            if bad := [c for c in dict.fromkeys(aims + have) if c not in r.volumes]:
                stay.append(f"path {number}: not in roadmap.yaml: {', '.join(bad)}")
            else:
                school = any(c[0] == "S" for c in aims)
                need = r.closure(aims)
                if extra := [c for c in have if c not in need or (c[0] == "S" and not school)]:
                    notes.append(f"path {number}: no goal needs {', '.join(extra)}")
                seq = [c for c in r.order if c in r.closure(aims + extra) and (school or c[0] != "S" or c in extra)]
                new = row([number, reader, goals, ", ".join(seq), str(len(seq)), f"{sum(r.pages[c] for c in seq):,}"])
                if new != line:
                    wrong.append(f"path {number}:\n  is     {line}\n  should {new}")
                line = new
        out.append(line)
    if not rows:
        stay.append("paths.md: no row of a path")
    elif rows != list(range(rows[0], rows[0] + len(rows))):
        stay.append(f"paths.md: the numbers of the paths are {', '.join(map(str, rows))}")
    return "\n".join(out), wrong, stay, notes


def totals(text: str, r: Roadmap, name: str, keys: list[str]) -> tuple[str, list[str], list[str]]:
    """A page with the right rows of totals, the wrong rows, and the rows of `keys` (levels, shelves) that miss."""
    out, wrong, seen = [], [], set()
    for line in text.split("\n"):
        new = line
        if m := TOTAL.match(line):
            level, shelf = m["level"], m["shelf"]
            of = [c for c in r.volumes if level == "total" or c[0] == shelf or r.volumes[c]["level"] == level]
            new = row([cells(line)[0], f"{len(of):,}", f"{sum(r.pages[c] for c in of):,}"])
            seen.add(level or shelf)
        if new != line:
            wrong.append(f"{name}:\n  is     {line}\n  should {new}")
        out.append(new)
    return "\n".join(out), wrong, [f"{name}: no row of totals for {k}" for k in keys if k not in seen]


def listed(text: str, r: Roadmap, name: str, pattern: re.Pattern, codes: list[str]) -> tuple[str, list[str], list[str]]:
    """A page with the right prerequisites and pages in the rows of the volumes `codes`, as totals()."""
    out, wrong, stay, seen = [], [], [], []
    for line in text.split("\n"):
        new = line
        if m := pattern.match(line):
            c = m["code"]
            seen.append(c)
            if c in r.volumes:
                new = row([*cells(line)[:-2], ", ".join(r.prereqs[c]) or "none", f"{r.pages[c]:,}"])
            else:
                stay.append(f"{name}: {c} is not in roadmap.yaml")
        if new != line:
            wrong.append(f"{name}:\n  is     {line}\n  should {new}")
        out.append(new)
    stay += [f"{name}: {seen.count(c) or 'no'} rows for {c}" for c in codes if seen.count(c) != 1]
    return "\n".join(out), wrong, stay


def volumes(text: str, r: Roadmap) -> tuple[str, list[str], list[str]]:
    """volumes.md with the right rows, the wrong rows, and the faults that stay."""
    text, wrong, stay = listed(text, r, "volumes.md", VOLUME, r.order)
    text, more, left = totals(text, r, "volumes.md", [*r.levels, *r.shelves, "total"])
    return text, wrong + more, stay + left


def shelf(text: str, r: Roadmap, name: str) -> tuple[str, list[str], list[str]]:
    """The file `name` of a shelf with the right summary table and line of totals, as volumes()."""
    codes = [c for c in r.order if c[0] == name[0]]
    text, wrong, stay = listed(text, r, name, SHELF_ROW, codes)
    lines = text.split("\n")
    at = [i for i, x in enumerate(lines) if x.startswith("Totals: ")]
    if len(at) != 1:
        return text, wrong, [*stay, f"{name}: {len(at) or 'no'} lines of totals"]

    def part(m: re.Match) -> str:
        k = m["of"]
        of = [c for c in codes if k in (r.volumes[c]["level"], f"year {r.volumes[c].get('year')}")]
        return f"{k}{m['gap']}{len(of)}{m['unit']}{sum(r.pages[c] for c in of):,}"

    old = lines[at[0]]
    whole = f"Totals: {len(codes)} volumes, {sum(r.pages[c] for c in codes):,}"
    new = re.sub(r"^Totals: \d+ volumes, [\d,]+", whole, old)
    lines[at[0]] = new = PART.sub(part, new)
    found = {m["of"] for m in PART.finditer(new)}
    parts = dict.fromkeys(k for c in codes for k in (r.volumes[c]["level"], f"year {r.volumes[c].get('year')}"))
    stay += [f"{name}: {k} misses in the line of totals" for k in parts if k not in found and k != "year None"]
    if new != old:
        wrong.append(f"{name}:\n  is     {old}\n  should {new}")
    return "\n".join(lines), wrong, stay


def front(text: str, r: Roadmap) -> tuple[str, list[str], list[str]]:
    """docs/roadmap.md with the right totals in the table and in the sentence before it, as volumes()."""
    name = "docs/roadmap.md"
    text, wrong, stay = totals(text, r, name, [*r.levels, "total"])
    should = f"The roadmap has {len(r.volumes)} volumes and {sum(r.pages.values()):,} pages of budget."
    if not (m := re.search(r"The roadmap has [\d,]+ volumes and [\d,]+ pages of budget\.", text)):
        return text, wrong, [*stay, f"{name}: no sentence with the totals"]
    if m[0] != should:
        wrong.append(f"{name}:\n  is     {m[0]}\n  should {should}")
    return text.replace(m[0], should), wrong, stay


def folders(handbook: pathlib.Path, r: Roadmap) -> list[str]:
    """The differences between roadmap.yaml and the volume.yaml of each volume that has a folder in content/."""
    out, files = [], sorted(handbook.glob("content/*/volume.yaml"))
    if not files:
        out.append("content/: no volume.yaml (is this a sparse checkout?)")
    for f in files:
        v = yaml.safe_load(f.read_text(encoding="utf-8"))
        c, name = v.get("code"), f.relative_to(handbook)
        if c not in r.volumes:
            out.append(f"{name}: {c} is not in roadmap.yaml")
            continue
        for key, is_, should in (("budget", v.get("budget"), r.pages[c]),
                                 ("prerequisites", v.get("prerequisites") or [], r.prereqs[c])):
            if (sorted(is_) != sorted(should)) if key == "prerequisites" else (is_ != should):
                out.append(f"{name}: {key} is {is_}, and the roadmap has {should}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("handbook", type=pathlib.Path)
    ap.add_argument("--write", action="store_true", help="correct the rows of the pages of the roadmap")
    a = ap.parse_args(argv)
    r = Roadmap(yaml.safe_load((a.handbook / "roadmap.yaml").read_text(encoding="utf-8")))
    d = a.handbook / "docs/plan/roadmap"
    wrong, stay = [], folders(a.handbook, r)
    checks = [(d / "paths.md", lambda t: paths(t, r)), (d / "volumes.md", lambda t: volumes(t, r))]
    for s in r.shelves:
        files = sorted(d.glob(f"{s}-*.md"))
        checks += [(f, lambda t, n=f.name: shelf(t, r, n)) for f in files]
        if len(files) != 1:
            stay.append(f"docs/plan/roadmap: {len(files) or 'no'} files for the shelf {s}")
    checks.append((a.handbook / "docs/roadmap.md", lambda t: front(t, r)))
    for f, check in checks:
        old = f.read_text(encoding="utf-8")
        new, bad, left, *notes = check(old)
        wrong += bad
        stay += left
        for x in [*bad, *(n for ns in notes for n in ns)]:
            print(x)
        if a.write and new != old:
            f.write_text(new, encoding="utf-8")
    for x in stay:
        print(x)
    for c, p in r.redundant():
        print(f"{c}: the prerequisite {p} is redundant")
    if a.write:
        print(f"corrected: {len(wrong)}, left: {len(stay)}")
        return 1 if stay else 0
    print(f"faults: {len(wrong) + len(stay)}")
    return 1 if wrong or stay else 0


if __name__ == "__main__":
    sys.exit(main())
