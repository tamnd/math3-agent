"""site/squeeze.py: the pages of the site are compressed on the disk of a Mac, and nowhere is a byte changed."""

import os
import stat
import subprocess
import sys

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
