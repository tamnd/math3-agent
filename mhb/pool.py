"""The work of a check for each volume, in a pool of processes (`mhb check --jobs N`).

The steps of check.py that take the time run once for each volume and depend only on the state of the book after the
first pass (Book.collect): the converter and the checks of a volume, the dry run of the reader and KaTeX (P001,
P003), and the figure programs of a translation (I006). `run` gives each volume to a process that is a fork of the
check, so a process has the book as the check has it and reads nothing again. The results come back in the order
of the volumes, with the text that the work printed, and the check adds them in that order. So the diagnostics and
the messages are the same as with one process; only the time changes. Each process does one volume and ends
(a fork for each volume), so the memory of the figure programs of a volume goes back to the system after the volume: in
one process the programs of all the volumes of `mhb check --lang vi` grew to 4.9 GB.

The count of processes is `--jobs`, else $MHB_CHECK_JOBS, else $MHB_JOBS (the count of `mhb build`), else the cores
less two (as `mhb build`), and not more than the cores. On a shared check host, set MHB_CHECK_JOBS or MHB_JOBS low.
With 1, or where the system has no fork, the volumes run one after another in the check itself, as before mhb 0.2.47.

A fork copies one thread of the check, and on macOS a library that had started before the fork (the Objective-C
runtime under the system frameworks) can stop the child with a crash. A process that ends with no result does not
stop the check: its item and all the items after it run in the check itself, one after another, with the same result
and the same output, and a note on stderr says so.
"""

from __future__ import annotations

import contextlib
import io
import os
import pickle
import selectors
import signal
import sys
from collections.abc import Callable, Iterable


def jobs() -> int:
    """The processes of a check: $MHB_CHECK_JOBS (`mhb check --jobs` sets it), else $MHB_JOBS, the one count of a
    host for the checks and the builds, else the cores less two (one pandoc, KaTeX or figure program uses one core, and
    two stay for the rest of the computer), at most the cores. A value that is no number counts as not set."""
    n = 0
    for name in ("MHB_CHECK_JOBS", "MHB_JOBS"):
        try:
            n = int(os.environ.get(name) or 0)
        except ValueError:
            n = 0
        if n > 0:
            break
    cores = os.cpu_count() or 1
    return max(1, min(n or cores - 2, cores))


def fig_jobs() -> int:
    """The processes that draw the figures of the volumes (figs.run_volumes): $MHB_FIG_JOBS, else the cores
    (figs.JOBS). Each process draws one volume and ends, so that a process does not keep the memory of the programs of
    a large volume (about 1 GB) for the next one; a low MHB_FIG_JOBS keeps the memory and the disk of a small
    computer free. The count does not change a drawing or its key."""
    from .figs import JOBS
    try:
        n = int(os.environ.get("MHB_FIG_JOBS") or 0)
    except ValueError:
        n = 0
    return max(1, n) if n else JOBS


def run(work: Callable, items: Iterable, n: int | None = None) -> list:
    """work(item) for each item, in the order of the items. With more than one process, each call runs in a fork
    of this process that ends after it, and what it prints to stdout and stderr is printed here after the output
    of the items before it. A call that raises raises here, as it would with one process. A process that ends with
no result (a signal or a crash) gives its item and the rest to this process."""
    items = list(items)
    n = jobs() if n is None else n
    if n <= 1 or len(items) <= 1 or not hasattr(os, "fork"):
        return [work(x) for x in items]
    sys.stdout.flush()
    sys.stderr.flush()
    done: dict[int, tuple] = {}
    out: list = []
    running: dict[int, tuple[int, int, bytearray]] = {}     # read end of the pipe: (index, pid, data)
    sel = selectors.DefaultSelector()
    nxt = 0
    here: list[int] = []        # the items whose process ended with no result: they run in this process
    try:
        while len(out) < len(items):
            while len(running) < n and nxt < len(items) and not here:
                r, pid = _start(work, items[nxt])
                running[r] = (nxt, pid, bytearray())
                sel.register(r, selectors.EVENT_READ)
                nxt += 1
            if here and not running:        # a process died: the rest of the items run here, in their order
                for i in [*here, *range(nxt, len(items))]:
                    done[i] = _call_here(work, items[i])
                here, nxt = [], len(items)
            for key, _ in sel.select() if running else ():
                r = key.fd
                i, pid, data = running[r]
                chunk = os.read(r, 1 << 20)
                if chunk:
                    data += chunk
                    continue
                sel.unregister(r)
                os.close(r)
                del running[r]
                _, status = os.waitpid(pid, 0)
                got = _result(bytes(data))
                if got is None:
                    print(f"mhb: the process of {items[i]!r} ended with no result (status {status}); it and the "
                          "items after it run in this process, one after another", file=sys.stderr)
                    here.append(i)
                else:
                    done[i] = got
            while len(out) in done:
                ok, result, printed, said = done.pop(len(out))
                _replay(printed, said)
                if not ok:
                    raise result
                out.append(result)
        return out
    finally:
        for r, (_, pid, _) in running.items():     # an error or an interrupt: the processes that still run stop
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGTERM)
                os.waitpid(pid, 0)
            with contextlib.suppress(OSError):
                os.close(r)
        sel.close()


def _start(work: Callable, item) -> tuple[int, int]:
    """Fork a process for one item; it writes (ok, result or error, printed, said) to the pipe and ends."""
    r, w = os.pipe()
    pid = os.fork()
    if pid:
        os.close(w)
        return r, pid
    code = 0
    try:
        os.close(r)
        try:
            data = pickle.dumps(_call(work, item))
        except BaseException as e:      # noqa: BLE001 - the check raises it
            try:
                data = pickle.dumps((False, e, ("", ""), False))
            except Exception:       # noqa: BLE001 - an error that does not pickle
                data = pickle.dumps((False, RuntimeError(f"{type(e).__name__}: {e}"), ("", ""), False))
        with os.fdopen(w, "wb") as f:
            f.write(data)
    except BaseException:       # noqa: BLE001 - the parent sees no result
        code = 1
    finally:
        os._exit(code)


def _result(data: bytes) -> tuple | None:
    """What a process wrote to its pipe, or None when it ended with no whole result (a signal, a crash of a library
    after the fork, or os._exit in the work)."""
    try:
        return pickle.loads(data) if data else None
    except Exception:       # noqa: BLE001 - a result cut short
        return None


def _call_here(work: Callable, item) -> tuple:
    """_call in this process, for an item whose process died. The note of P003 counts as in a process of its own,
    so that _replay prints it once."""
    from . import texcheck

    before = texcheck._said
    try:
        return _call(work, item)
    finally:
        texcheck._said = before


def _call(work: Callable, item) -> tuple:
    """In a process of the pool: the result of the work and what it printed. stdout and stderr are kept, so that
    the check prints them in the order of the volumes. An error of the work comes back with what it printed."""
    from . import texcheck

    said = texcheck._said
    out, err = io.StringIO(), io.StringIO()
    ok, result = True, None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            result = work(item)
        except Exception as e:      # noqa: BLE001 - the check raises it, after the output of the volume
            ok, result = False, e
    return ok, result, (out.getvalue(), err.getvalue()), texcheck._said and not said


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
