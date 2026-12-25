"""site/squeeze.py: the pages of the site are compressed on the disk of a Mac, and nowhere is a byte changed."""

import os
import stat
import subprocess
import sys
import time
from itertools import pairwise

import pytest

from mhb import website

TOOL = website.tool("squeeze.py")
mac = pytest.mark.skipif(not website.module("squeeze").active(), reason="ditto and APFS are only on macOS")
PAGE = "".join(f"<p>line {i} of a page</p>\n" for i in range(4000))


def _site(tmp_path):
    out = tmp_path / "public"
    (out / "read" / "a1").mkdir(parents=True)
    (out / "read" / "a1" / "index.html").write_text(PAGE)
    (out / "read" / "a1" / "fig.svg").write_text("<svg>" + PAGE + "</svg>")
    (out / "small.html").write_text("<p>one block</p>\n")
    (out / "cover.png").write_bytes(b"\x89PNG" + bytes(9000))
    return out


def _packed(path) -> bool:
    return bool(os.lstat(path).st_flags & stat.UF_COMPRESSED)


@mac
def test_the_files_take_less_space_and_keep_their_bytes_and_time(tmp_path):
    out = _site(tmp_path)
    page = out / "read" / "a1" / "index.html"
    before = page.stat()
    assert website.module("squeeze").squeeze(str(out)) == 2
    assert page.read_text() == PAGE and (out / "read" / "a1" / "fig.svg").read_text() == "<svg>" + PAGE + "</svg>"
    assert _packed(page) and page.stat().st_blocks < before.st_blocks / 2
    assert page.stat().st_mtime_ns == before.st_mtime_ns and page.stat().st_mode == before.st_mode
    assert not _packed(out / "small.html") and not _packed(out / "cover.png")
    assert website.module("squeeze").squeeze(str(out)) == 0             # a second pass has nothing to do
    assert os.listdir(tmp_path) == ["public"]                           # no working folder stays


@mac
def test_a_file_that_changes_during_the_copy_is_not_replaced(tmp_path):
    out = _site(tmp_path)
    sq = website.module("squeeze")
    files = sq.candidates(str(out))
    page = out / "read" / "a1" / "index.html"
    page.write_text(PAGE + "<p>new</p>\n")
    assert sq.compress(str(out), files) == 1
    assert page.read_text() == PAGE + "<p>new</p>\n"


@mac
def test_during_takes_only_what_the_command_has_written(tmp_path):
    out = _site(tmp_path)
    sq = website.module("squeeze")
    sq.PAUSE, sq.SETTLE = 0.2, 0.3
    seen = tmp_path / "seen"
    code = ("import os, pathlib, sys, time\n"
            "out = pathlib.Path(sys.argv[1]); p = out / 'read/a1/index.html'\n"
            "p.write_text(p.read_text().replace('line', 'LINE'))\n"
            "time.sleep(3)\n"
            "f = lambda q: bool(os.lstat(q).st_flags & 0x20)\n"
            "pathlib.Path(sys.argv[2]).write_text(f'{f(p)} {f(out / \"read/a1/fig.svg\")}')\n"
            "sys.exit(7)\n")
    assert sq.during(str(out), [sys.executable, "-c", code, str(out), str(seen)]) == 7
    assert seen.read_text() == "True False"                             # while it runs: only the page it wrote
    assert (out / "read" / "a1" / "index.html").read_text() == PAGE.replace("line", "LINE")
    assert _packed(out / "read" / "a1" / "fig.svg")                     # at the end: all


def test_off_it_only_runs_the_command(tmp_path):
    out = _site(tmp_path)
    env = {**os.environ, "MHB_SQUEEZE": "0"}
    cmd = [sys.executable, "-c", "import sys; sys.exit(5)"]
    r = subprocess.run([sys.executable, TOOL, "--during", str(out), "--", *cmd], env=env)
    assert r.returncode == 5
    assert subprocess.run([sys.executable, TOOL, str(out)], env=env).returncode == 0
    assert (out / "read" / "a1" / "index.html").read_text() == PAGE
    assert subprocess.run([sys.executable, TOOL], env=env, capture_output=True).returncode == 2


class _Fake:
    """candidates() and compress() of squeeze.py without ditto: a file counts as compressed once compress() has seen
    it, and compress() takes `slow` seconds for each file, as ditto does for a large page."""

    def __init__(self, sq, slow: float):
        self.sq, self.slow, self.done, self.calls = sq, slow, set(), []

    def candidates(self, root, since=0, settle=0.0):
        out = []
        last = time.time_ns() - int(settle * 1e9)
        for top, _, names in os.walk(root):
            for n in names:
                path = os.path.join(top, n)
                st = os.lstat(path)
                if path not in self.done and st.st_mtime_ns > since and (not settle or st.st_mtime_ns < last):
                    out.append((path, st))
        return out

    def compress(self, root, files):
        self.calls.append(len(files))
        for path, st in files:
            time.sleep(self.slow)
            if self.sq.same(os.lstat(path), st):
                self.done.add(path)
        return sum(1 for path, _ in files if path in self.done)


_WRITER = ("import pathlib, sys, time\n"
           "out = pathlib.Path(sys.argv[1]); log = open(sys.argv[2], 'w')\n"
           "for i in range(int(sys.argv[3])):\n"
           "    (out / f'p{i}.html').write_text(str(i % 10) * 2**20)\n"
           "    log.write(f'{time.monotonic()}\\n'); log.flush()\n"
           "    time.sleep(0.01)\n")


def _fake(monkeypatch, slow):
    sq = website.module("squeeze")
    fake = _Fake(sq, slow)
    monkeypatch.setattr(sq, "active", lambda: True)
    monkeypatch.setattr(sq, "candidates", fake.candidates)
    monkeypatch.setattr(sq, "compress", fake.compress)
    monkeypatch.setattr(sq, "PAUSE", 0.2)
    monkeypatch.setattr(sq, "SETTLE", 0.1)
    return sq, fake


def test_the_command_waits_while_its_plain_files_are_over_the_limit(tmp_path, monkeypatch, capsys):
    out, log = tmp_path / "public", tmp_path / "times"
    out.mkdir()
    sq, fake = _fake(monkeypatch, slow=0.05)
    monkeypatch.setenv("MHB_SQUEEZE_MB", "3")
    assert sq.during(str(out), [sys.executable, "-c", _WRITER, str(out), str(log), "40"]) == 0
    err = capsys.readouterr().err
    assert "squeeze: 40 files are compressed on the disk" in err and "the command waited" in err
    assert len(fake.done) == 40
    for i in range(40):                                              # each file whole, as the command wrote it
        assert (out / f"p{i}.html").read_text() == str(i % 10) * 2**20
    times = [float(t) for t in log.read_text().split()]
    assert max(b - a for a, b in pairwise(times)) > 0.1       # it stopped while ditto worked


def test_under_the_limit_the_command_does_not_wait(tmp_path, monkeypatch, capsys):
    out, log = tmp_path / "public", tmp_path / "times"
    out.mkdir()
    sq, fake = _fake(monkeypatch, slow=0.0)
    monkeypatch.setenv("MHB_SQUEEZE_MB", "1000")
    assert sq.during(str(out), [sys.executable, "-c", _WRITER, str(out), str(log), "5"]) == 0
    err = capsys.readouterr().err
    assert "squeeze: 5 files are compressed on the disk; at most" in err and "waited" in err
    assert "the command waited" not in err


def test_a_stopped_command_goes_on_when_the_squeeze_fails(tmp_path, monkeypatch):
    out = tmp_path / "public"
    out.mkdir()
    sq, fake = _fake(monkeypatch, slow=0.0)
    monkeypatch.setenv("MHB_SQUEEZE_MB", "1")

    def boom(root, files):          # the first pass that has a file to compress: the command is stopped then
        if files:
            raise KeyboardInterrupt
        return 0

    monkeypatch.setattr(sq, "compress", boom)
    code = ("import pathlib, sys, time\n"
            "(pathlib.Path(sys.argv[1]) / 'big.html').write_text('x' * 2**21)\n"
            "time.sleep(60)\n")
    t0 = time.monotonic()
    with pytest.raises(KeyboardInterrupt):           # a stopped process would not end on SIGTERM: this would hang
        sq.during(str(out), [sys.executable, "-c", code, str(out)])
    assert time.monotonic() - t0 < 30


def test_the_limit_of_plain_bytes(monkeypatch):
    sq = website.module("squeeze")
    monkeypatch.delenv("MHB_SQUEEZE_MB", raising=False)
    assert sq.most() == sq.MOST_MB * 2**20
    monkeypatch.setenv("MHB_SQUEEZE_MB", "64")
    assert sq.most() == 64 * 2**20
    monkeypatch.setenv("MHB_SQUEEZE_MB", "0")
    assert sq.most() == 2**20
    monkeypatch.setenv("MHB_SQUEEZE_MB", "lots")
    assert sq.most() == sq.MOST_MB * 2**20
