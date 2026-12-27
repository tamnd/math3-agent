"""List the committed pictures of a handbook that are behind their programs (F003 and I006), with no draw and no book.

    uv run python scripts/f003.py HANDBOOK [VOLUME ...]

For each figure the hash in the record of its picture, in English and in each language that has a picture, is compared
with the hash of its program and of the helpers it imports. A run over a shelf takes seconds, so run it after each
change of a program: when one program holds several figures, all of them need a new draw, also those that look the same.

With no volume it reads each folder of figs/ that is in the checkout. In a sparse checkout, take all of figs/VOLUME.
The exit status is 1 when a picture is behind or missing, or when a volume has no figure.
"""

from __future__ import annotations

import argparse
import glob
import os

from mhb import figs


def suffixes(p: figs.Program) -> list[str]:
    """"" for English, and one suffix such as ".vi" for each other picture of the figure."""
    found = {os.path.basename(f)[len(p.name):-4]
             for e in ("svg", "png") for f in glob.glob(os.path.join(glob.escape(p.folder), f"{p.name}.*.{e}"))}
    return ["", *sorted(found)]


def behind(root: str, code: str) -> tuple[int, list[str]]:
    """The number of figures of a volume, and a line for each picture that is not current."""
    programs = figs.programs(root, code)
    found = [(p, figs.stale(root, p, s)) for p in programs for s in suffixes(p)]
    return len(programs), [f"{p.name} ({os.path.basename(p.path)}): {why}" for p, why in found if why]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="List the pictures that are behind their programs.")
    ap.add_argument("handbook")
    ap.add_argument("volume", nargs="*", help="short codes such as T1; the default is each folder of figs/")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.handbook)
    codes = a.volume or sorted(os.path.basename(d) for d in glob.glob(os.path.join(glob.escape(root), "figs", "*"))
                               if os.path.isdir(d))
    total = bad = empty = 0
    for code in codes:
        n, lines = behind(root, code)
        total, bad, empty = total + n, bad + len(lines), empty + (n == 0)
        print(f"{code}: {n} figures, {len(lines)} pictures behind")
        for line in lines:
            print("  " + line)
    print(f"all: {total} figures, {bad} pictures behind" + (f", {empty} volumes with no figure" if empty else ""))
    return 1 if bad or empty or not codes else 0


if __name__ == "__main__":
    raise SystemExit(main())
