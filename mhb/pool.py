"""The work of a check for each volume, in a pool of processes (`mhb check --jobs N`).

The steps of check.py that take the time run once for each volume and depend only on the state of the book after the
first pass (Book.collect): the converter and the checks of a volume, the dry run of the reader and KaTeX (P001,
P003), and the figure programs of a translation (I006). `run` gives each volume to a process that is a fork of the
check, so a process has the book as the check has it and reads nothing again. The results come back in the order
of the volumes, with the text that the work printed, and the check adds them in that order. So the diagnostics and
the messages are the same as with one process; only the time changes. Each process does one volume and ends
(maxtasksperchild=1), so the memory of the figure programs of a volume goes back to the system after the volume: in
one process the programs of all the volumes of `mhb check --lang vi` grew to 4.9 GB.

The count of processes is `--jobs`, else $MHB_CHECK_JOBS, else JOBS (and not more than the cores). With 1, or where
the system has no fork, the volumes run one after another in the check itself, as before mhb 0.2.47.
"""

from __future__ import annotations

import contextlib
import io
import multiprocessing
import os
import sys
from collections.abc import Callable, Iterable

JOBS = 6

_work: Callable | None = None       # the function of the running pool: the forked processes take it from here


def jobs() -> int:
    """The processes of a check: $MHB_CHECK_JOBS (`mhb check --jobs` sets it), else JOBS, at most the cores."""
    try:
        n = int(os.environ.get("MHB_CHECK_JOBS") or 0)
    except ValueError:
        n = 0
    return max(1, min(n or JOBS, os.cpu_count() or 1))


def run(work: Callable, items: Iterable, n: int | None = None) -> list:
    """work(item) for each item, in the order of the items. With more than one process, each call runs in a fork
    of this process, and what it prints to stdout and stderr is printed here after the output of the items before
    it. A call that raises raises here, as it would with one process."""
    global _work
    items = list(items)
    n = jobs() if n is None else n
    if n <= 1 or len(items) <= 1 or "fork" not in multiprocessing.get_all_start_methods():
        return [work(x) for x in items]
    sys.stdout.flush()
    sys.stderr.flush()
    _work = work
    try:
        with multiprocessing.get_context("fork").Pool(min(n, len(items)), maxtasksperchild=1) as p:
            out = []
            for result, printed, said in p.imap(_call, items, chunksize=1):
                _replay(printed, said)
                out.append(result)
            return out
    finally:
        _work = None


def _call(item):
    """In a process of the pool: the result of the work and what it printed. stdout and stderr are kept, so that
    the check prints them in the order of the volumes."""
    from . import texcheck

    said = texcheck._said
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = _work(item)
    return result, (out.getvalue(), err.getvalue()), texcheck._said and not said


def _replay(printed: tuple[str, str], said: bool) -> None:
    """Print what a call printed. The note that P003 has no KaTeX prints once in a check: a process that printed it
    again leaves it out when the check printed it before."""
    from . import texcheck

    out, err = printed
    if said:
        if texcheck._said:
            err = err.replace(texcheck.SKIPPED + "\n", "", 1)
        texcheck._said = True
    if out:
        sys.stdout.write(out)
        sys.stdout.flush()
    if err:
        sys.stderr.write(err)
        sys.stderr.flush()
