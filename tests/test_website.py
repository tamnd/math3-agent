"""Tests of mhb site: the tools are in the package, the folder of the site is checked, and gen runs on a site.

    uv run pytest tests/test_website.py
"""

from __future__ import annotations

import os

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
