#!/usr/bin/env python3
"""The tables of symbols of every volume against notation/registry.yaml, and the faults of loading the series.

    uv run python scripts/tabcheck.py HANDBOOK                  # as: ... ~/math3-handbook
    uv run python scripts/tabcheck.py HANDBOOK --volume N11     # one volume, also in a sparse checkout

A new entry of the registry can clash with a table of symbols in any other volume (C007, C008), and a new chapter can
take a label that another volume has (R001). scripts/precheck.py prints the lines of one volume only, so run this script
too before the full check, when a branch adds a symbol, a label or a folder. It takes about one minute with one thread,
draws nothing and writes nothing.

The checkout must have all of content/ on the disk: in a sparse checkout the other volumes are not read. With --volume
the script reads the tables of that volume only and prints only their faults, C007 and C008. This also works in a sparse
checkout that has the volume, concepts/ and notation/. It takes a few seconds and finds, for example, a symbol that one
chapter introduces and whose concept has its home in another chapter (C007), which precheck.py does not see.

The script reads no style rule and draws no picture, so it does not take the place of precheck.py or of the full
`mhb check`. The exit code is 1 when a fault is left.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mhb import notation  # noqa: E402
from mhb.check import Book  # noqa: E402
from mhb.diag import FAULT, Diag  # noqa: E402


def tabcheck(root: str, volume: str | None = None) -> tuple[list[Diag], int]:
    """The faults of the handbook at `root`, each one once, and the number of the volumes that were read.

    With `volume`, only the faults of the tables of this volume.
    """
    book = Book(root)
    book.collect()
    volumes = [v for v in book.volumes if volume in (None, v.code)]
    if volume:
        book.diags.clear()   # in a sparse checkout, loading gives faults for all that is not on the disk
    for v in volumes:
        homes: dict[str, list[str]] = {}
        for c in book.concepts.concepts.values():
            if c.home and c.home.volume == v.code:
                homes.setdefault(str(c.home.chapter), []).append(c.id)
        notation.check_tables(v, notation.collect(v), book.notation, homes, book.diags)
    return [d for d in dict.fromkeys(book.diags) if d.level == FAULT], len(volumes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("handbook")
    ap.add_argument("--volume", metavar="CODE", help="only the tables of this volume")
    args = ap.parse_args(argv)
    faults, volumes = tabcheck(args.handbook, args.volume)
    if args.volume and not volumes:
        ap.error(f"no volume {args.volume} in {args.handbook}")
    for d in faults:
        print(d)
    print(f"tabcheck: {len(faults)} faults in {volumes} volumes")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
