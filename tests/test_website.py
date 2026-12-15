"""Tests of mhb site: the tools are in the package, the folder of the site is checked, and gen runs on a site.

    uv run pytest tests/test_website.py
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from mhb import website
from mhb.__main__ import main


def test_the_tools_are_there():
    for name in ("build.sh", "deploy.sh", "publish.sh", "gen.py", "check_site.py", "tex.mjs", "package.json",
                 "package-lock.json"):
        assert os.path.isfile(website.tool(name)), name


def test_a_folder_without_shell_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="no shell/ folder"):
        main(["site", "check", "--site", str(tmp_path)])
    assert main(["site", "nothing"]) == 2


def test_gen_writes_the_marked_parts(tmp_path, capsys):
    shell = tmp_path / "shell"
    shell.mkdir()
    (shell / "about").mkdir()
    (shell / "map").mkdir()
    (shell / "layout").mkdir()

    def marked(*names):
        return "".join(f"<!-- gen:{n} -->old<!-- /gen:{n} -->\n" for n in names)
    # the parts may be on any page of the shell; a template of the builder is left alone
    (shell / "about" / "index.html").write_text(marked("linear-map", "linear-map-readout", "riemann"))
    (shell / "map" / "index.html").write_text(marked("shelf-map"))
    (shell / "layout" / "page.html").write_text(marked("riemann-readout"))
    assert main(["site", "gen", "--site", str(tmp_path)]) == 1          # riemann-readout is on no page
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 1
    (shell / "index.html").write_text(marked("riemann-readout"))
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 1
    assert main(["site", "gen", "--site", str(tmp_path)]) == 0
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 0
    for page in ("index.html", "about/index.html", "map/index.html"):
        assert "-->old<!--" not in (shell / page).read_text()
    assert "-->old<!--" in (shell / "layout" / "page.html").read_text()


def test_publish_runs_from_a_copy(tmp_path):
    """site/publish.sh runs mhb from a copy of the committed files, so a checkout that moves to another release
    during a publish does not mix two versions (the handbook deploy of 2026-12-15 stopped with "no message
    'site.download'": the Python of 0.2.8 read the strings.yaml of 0.2.9). The copy is gone at the end."""
    import shutil
    import subprocess
    repo = os.path.dirname(os.path.dirname(website.tool("publish.sh")))
    if not (shutil.which("uv") and shutil.which("git") and os.path.isdir(os.path.join(repo, ".git"))):
        pytest.skip("needs uv and a git checkout")
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    r = subprocess.run(["bash", website.tool("publish.sh"), "--help"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "usage: mhb publish" in r.stdout
    assert f"copied to {tmp_path}/mhb-publish." in r.stderr
    assert not [n for n in os.listdir(tmp_path) if n.startswith("mhb-publish.")]


def test_the_check_of_the_site_reads_the_ids_of_its_own_pages_only(tmp_path):
    """A fragment of a link to another site is not an id of the page that has the link."""
    page = ('<!doctype html><html lang="en"><head><title>T</title></head><body><main id="top">'
            '<a href="https://example.org/#/g/game">a game</a> <a href="#top">top</a> {}</main></body></html>')
    (tmp_path / "index.html").write_text(page.format(""), encoding="utf-8")
    run = [sys.executable, website.tool("check_site.py"), str(tmp_path)]
    out = subprocess.run(run, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout
    (tmp_path / "index.html").write_text(page.format('<a href="#nothing">no</a>'), encoding="utf-8")
    out = subprocess.run(run, capture_output=True, text=True)
    assert out.returncode == 1 and "the link #nothing names no id of its page" in out.stdout
