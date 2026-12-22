#!/usr/bin/env python3
"""The tables of symbols of every volume against notation/registry.yaml, and the faults of loading the series.

    uv run python scripts/tabcheck.py HANDBOOK     # as: ... ~/math3-handbook

A new entry of the registry can clash with a table of symbols in any other volume (C007, C008), and a new chapter can
take a label that another volume has (R001). scripts/precheck.py prints the lines of one volume only, so run this script
too before the full check, when a branch adds a symbol, a label or a folder. It takes about one minute with one thread,
draws nothing and writes nothing.

The checkout must have all of content/ on the disk: in a sparse checkout the other volumes are not read. The script
reads no style rule and draws no picture, so it does not take the place of precheck.py or of the full `mhb check`.
The exit code is 1 when a fault is left.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mhb import notation  # noqa: E402
from mhb.check import Book  # noqa: E402
from mhb.diag import FAULT, Diag  # noqa: E402


def tabcheck(root: str) -> tuple[list[Diag], int]:
    """The faults of the whole handbook at `root`, each one once, and the number of the volumes that were read."""
    book = Book(root)
    book.collect()
    for v in book.volumes:
        homes: dict[str, list[str]] = {}
        for c in book.concepts.concepts.values():
            if c.home and c.home.volume == v.code:
                homes.setdefault(str(c.home.chapter), []).append(c.id)
        notation.check_tables(v, notation.collect(v), book.notation, homes, book.diags)
    return [d for d in dict.fromkeys(book.diags) if d.level == FAULT], len(book.volumes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("handbook")
    faults, volumes = tabcheck(ap.parse_args(argv).handbook)
    for d in faults:
        print(d)
    print(f"tabcheck: {len(faults)} faults in {volumes} volumes")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
