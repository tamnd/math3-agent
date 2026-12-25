#!/usr/bin/env python3
"""Keep the files of the built site compressed on the disk of a Mac.

    python3 squeeze.py DIR                 compress the text files below DIR
    python3 squeeze.py --during DIR -- COMMAND ...
                                           run COMMAND, which writes files below DIR, and compress each file that it
                                           has written, while it runs and at its end; the exit code is that of COMMAND

The site is 4 GB of HTML and SVG and grows with each volume. APFS can hold a file compressed: each program reads the
same bytes, and the file takes about a quarter of the space. `ditto --hfsCompression`, a part of macOS, writes such
a file. A program that writes to a compressed file makes it a plain file again, so each pass of the build that writes
the pages is followed by a pass of this script.

--during takes a file only when COMMAND has written it (its time is after the start) and not in the last SETTLE
seconds. COMMAND must write each file one time only, as tex.mjs does. When the plain files that COMMAND has written
come to more than MHB_SQUEEZE_MB megabytes (default MOST_MB), COMMAND stops (SIGSTOP) until they are compressed, and
then goes on (SIGCONT). Without this, tex.mjs wrote the pages faster than ditto compressed them, and the site was
almost all plain at the end of tex.mjs: in the run 20261225-214337 of mhb publish, the disk had about 4 GB less
free space until the last pass. The line at the end gives the most plain bytes that waited.

On other systems, without ditto, or with MHB_SQUEEZE=0, it compresses nothing and only runs COMMAND.
Only the Python standard library.
"""

from __future__ import annotations

import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

TEXT = (".html", ".svg", ".json", ".js", ".css", ".xml", ".txt")
SMALL = 4096        # a file of one block gets no smaller
BATCH = 256
SETTLE = 3.0
PAUSE = 2.0
MOST_MB = 256       # the plain bytes of COMMAND that may wait for ditto before COMMAND stops (MHB_SQUEEZE_MB)


def active() -> bool:
    return sys.platform == "darwin" and os.environ.get("MHB_SQUEEZE") != "0" and bool(shutil.which("ditto"))


def candidates(root: str, since: int = 0, settle: float = 0.0) -> list[tuple[str, os.stat_result]]:
    """The plain text files below root that are not compressed. With since (ns), only those written after it; with
    settle (s), not those written so short a time ago."""
    out = []
    last = time.time_ns() - int(settle * 1e9)
    for top, _, names in os.walk(root):
        for n in names:
            if not n.endswith(TEXT):
                continue
            path = os.path.join(top, n)
            try:
                st = os.lstat(path)
            except FileNotFoundError:
                continue
            if (stat.S_ISREG(st.st_mode) and st.st_size > SMALL and not st.st_flags & stat.UF_COMPRESSED
                    and st.st_mtime_ns > since and (not settle or st.st_mtime_ns < last)):
                out.append((path, st))
    return out


def most() -> int:
    """The bytes of plain files that may wait: MHB_SQUEEZE_MB megabytes (at least 1), else MOST_MB."""
    raw = os.environ.get("MHB_SQUEEZE_MB", "").strip()
    try:
        return max(1, int(raw)) * 2**20 if raw else MOST_MB * 2**20
    except ValueError:
        return MOST_MB * 2**20


def same(a: os.stat_result, b: os.stat_result) -> bool:
    return (a.st_ino, a.st_size, a.st_mtime_ns) == (b.st_ino, b.st_size, b.st_mtime_ns)


def compress(root: str, files: list[tuple[str, os.stat_result]]) -> int:
    """Replace each file with a compressed copy of itself. The number of files replaced. A file that changed since
    its stat was read stays as it is."""
    done = 0
    parent = os.path.dirname(os.path.abspath(root))
    for at in range(0, len(files), BATCH):
        batch = files[at:at + BATCH]
        with tempfile.TemporaryDirectory(prefix=".squeeze-", dir=parent) as tmp:
            src, dst = os.path.join(tmp, "a"), os.path.join(tmp, "b")
            os.mkdir(src)
            for i, (path, _) in enumerate(batch):
                os.link(path, os.path.join(src, str(i)))
            r = subprocess.run(["ditto", "--hfsCompression", src, dst], capture_output=True, text=True)
            if r.returncode:
                print(f"squeeze: ditto failed, the files stay as they are: {r.stderr.strip()[:300]}", file=sys.stderr)
                return done
            for i, (path, st) in enumerate(batch):
                new = os.path.join(dst, str(i))
                if os.lstat(new).st_size == st.st_size and same(os.lstat(path), st):
                    os.replace(new, path)
                    done += 1
    return done


def squeeze(root: str) -> int:
    """Compress the text files below root. Nothing else may write to root in this time."""
    return compress(root, candidates(root)) if active() and os.path.isdir(root) else 0


def during(root: str, cmd: list[str]) -> int:
    """Run cmd and compress the files that it writes below root while it runs. When the plain files that it has
    written come to more than most() bytes, cmd stops until those that it has not written in the last SETTLE seconds
    before the stop are compressed."""
    if not active():
        return subprocess.run(cmd).returncode
    start = time.time_ns()
    limit = most()
    p = subprocess.Popen(cmd)
    n = peak = waits = 0
    stopped = False
    try:
        while True:
            try:
                p.wait(PAUSE)
                break
            except subprocess.TimeoutExpired:
                pass
            files = candidates(root, since=start)
            plain = sum(st.st_size for _, st in files)
            peak = max(peak, plain)
            if plain > limit:           # cmd writes faster than ditto compresses: it waits
                os.kill(p.pid, signal.SIGSTOP)
                stopped = True
                waits += 1
            cut = time.time_ns() - int(SETTLE * 1e9)      # a file written since then may be half written
            n += compress(root, [(f, st) for f, st in files if st.st_mtime_ns < cut])
            if stopped:
                os.kill(p.pid, signal.SIGCONT)
                stopped = False
    except BaseException:
        if stopped:
            os.kill(p.pid, signal.SIGCONT)
        p.terminate()
        p.wait()
        raise
    n += squeeze(root)
    print(f"squeeze: {n} files are compressed on the disk; at most {peak / 2**20:.0f} MB of plain files waited"
          + (f", and the command waited {waits} times for ditto" if waits else ""), file=sys.stderr)
    return p.returncode


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "--during" and argv[2] == "--":
        return during(argv[1], argv[3:])
    if len(argv) == 1 and not argv[0].startswith("-"):
        n = squeeze(argv[0])
        if n:
            print(f"squeeze: {n} files are compressed on the disk", file=sys.stderr)
        return 0
    print("usage: squeeze.py DIR | squeeze.py --during DIR -- COMMAND ...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
