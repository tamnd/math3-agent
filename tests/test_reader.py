"""Tests of the web reader (mhb site pages) on the test volume Z0.

    uv run pytest tests/test_reader.py
"""

from __future__ import annotations

import json
import os
import re
import shutil

import pytest

from mhb.__main__ import main

ROOT = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
TOOLS = all(shutil.which(t) for t in ("pandoc", "tectonic"))
LAYOUT = """<!doctype html><html lang="{{lang}}"><head><title>{{title}}</title>
<link rel="canonical" href="{{canonical}}"></head><body><nav>{{breadcrumbs}}</nav>
<nav class="toc" aria-label="{{toc_label}}">{{toc}}</nav><main>{{body}}</main>{{pager}}<footer>{{footer}}</footer>
</body></html>
"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """A site folder with the reader of Z0 in site/read/."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    tmp = tmp_path_factory.mktemp("reader")
    root = str(tmp / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    s = tmp / "site"
    (s / "shell" / "layout").mkdir(parents=True)
    (s / "shell" / "layout" / "page.html").write_text(LAYOUT)
    if TOOLS:
        assert main(["figs", "--root", root]) == 0
    assert main(["site", "pages", "--site", str(s), "--root", root, "--downloads", "no"]) in (0, 1)
    return s / "site" / "read"


def page(site, rel: str) -> str:
    return (site / rel / "index.html").read_text(encoding="utf-8")


def test_the_pages_of_z0(site):
    names = sorted(str(p.relative_to(site)) for p in site.rglob("index.html"))
    assert "index.html" in names and "z0/index.html" in names
    assert "z0/parity/index.html" in names and "z0/odd-sums/index.html" in names
    data = json.loads((site / "volumes.json").read_text())
    z0 = next(v for v in data["volumes"] if v["code"] == "Z0")
    assert [c["num"] for c in z0["written"]] == [1, 2]
    assert z0["url"] == "/read/z0/" and z0["files"] == {}
    # the contents in the page of the volume have no second title of the volume
    assert page(site, "z0").count('class="toc-head"') == 1


def test_a_chapter_page(site):
    p = page(site, "z0/parity")
    # the template is filled and no field is left
    assert "{{" not in p
    assert '<link rel="canonical" href="https://math3.tamnd.com/read/z0/parity/">' in p
    # math for KaTeX, never a raw dollar
    assert '<span class="tex">' in p and not re.search(r"\$[^ <]", re.sub(r"<[^>]+>", "", p))
    # statements with their numbers, proofs, exercises with stars, solutions and hints in place
    assert re.search(r'<div id="thm-even-or-odd" class="stmt theorem">', p)
    assert '<span class="head">Theorem 1.2' in p
    assert '<span class="prooftitle">Proof.</span>' in p
    assert '<span class="stars" aria-label="Two stars">★★</span>' in p
    assert re.search(r'<details class="sol" id="sol-exr-[\w-]+">', p)
    assert re.search(r'<details class="hint" id="hint-exr-[\w-]+">', p)
    assert '<details class="lean"><summary>' in p
    # no heading skips a level, and no style attribute is left
    levels = [int(x) for x in re.findall(r"<h([1-6])\b", p)]
    assert all(b <= a + 1 for a, b in zip(levels, levels[1:], strict=False))
    assert " style=" not in p
    # a figure points at its program
    if TOOLS:
        assert '<img src="/read/z0/figs/z0-pairs.svg"' in p
        assert (site / "z0" / "figs" / "z0-pairs.svg").exists()
    assert '<a class="fig-src" href="https://github.com/tamnd/math3-handbook/blob/main/figs/Z0/z0-pairs.py">' in p
    # the next page, and the source of the page
    assert '<nav class="pager"' in p and 'rel="next" href="/read/z0/odd-sums/"' in p
    assert 'class="page-src"' in p


def test_a_go_listing(site):
    from mhb import codestyle
    p = page(site, "z0/odd-sums")
    # the style of the code is one file next to the pages, linked from each page
    name = codestyle.web_css_name()
    assert (site / name).read_text() == codestyle.web_css()
    assert f'<link rel="stylesheet" href="/read/{name}">' in p
    # the file name over the listing goes to the file, and the code is highlighted without line anchors
    assert ('<div class="codesrc">\n<p><a href="https://github.com/tamnd/math3-handbook/blob/main/'
            'examples/Z0/oddsum/oddsum.go"><code>examples/Z0/oddsum/oddsum.go</code></a></p>') in p
    assert '<pre class="sourceCode go">' in p and '<span class="op">:=</span>' in p
    assert 'href="#cb' not in p


def test_links_go_to_their_pages(site):
    ids = {}
    for f in site.rglob("index.html"):
        rel = f.parent.relative_to(site).as_posix()
        url = "/read/" if rel == "." else f"/read/{rel}/"
        for i in re.findall(r'\sid="([^"]+)"', f.read_text()):
            ids.setdefault(url, set()).add(i)
    for f in site.rglob("index.html"):
        for href in re.findall(r'href="(/read/[^"#]*)#([^"]+)"', f.read_text()):
            assert href[1] in ids.get(href[0], set()), href


def test_a_draft_is_marked(site):
    from mhb.reader import vol_state

    def s(key, **kw):
        return {"site.all_written": "All {total}", "site.written": "{done} of {total}",
                "site.draft": "{written}, a draft"}[key].format(**kw)
    assert vol_state({"complete": True, "chapters": 2, "written": [1, 2]}, s) == "All 2"
    assert vol_state({"complete": False, "chapters": 11, "written": [1, 2, 3]}, s) == "3 of 11, a draft"
    z0 = json.loads((site / "volumes.json").read_text())["volumes"][0]
    assert z0["complete"] and "a draft" not in page(site, ".")


def test_a_raster_figure(tmp_path):
    """A program that draws a PNG (mhb/figs.py allows base.png): the reader copies the PNG with its own colours and
    gives its size at its resolution. Before, the reader knew only SVG, and `mhb site` stopped with "the figure ...
    is not drawn"."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    from PIL import Image
    root = str(tmp_path / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    figs = os.path.join(root, "figs", "Z0")
    for f in os.listdir(figs):
        if f.startswith("z0-pairs.") and not f.endswith((".py", ".yaml")):
            os.remove(os.path.join(figs, f))
    Image.new("RGB", (600, 300), (200, 30, 30)).save(os.path.join(figs, "z0-pairs.png"), dpi=(300, 300))
    s = tmp_path / "site"
    (s / "shell" / "layout").mkdir(parents=True)
    (s / "shell" / "layout" / "page.html").write_text(LAYOUT)
    assert main(["site", "pages", "--site", str(s), "--root", root, "--downloads", "no", "--lang", "en"]) == 0
    read = s / "site" / "read"
    p = page(read, "z0/parity")
    assert '<img src="/read/z0/figs/z0-pairs.png" width="192" height="96" loading="lazy" data-fig="z0-pairs"' in p
    assert (read / "z0" / "figs" / "z0-pairs.png").read_bytes() == open(os.path.join(figs, "z0-pairs.png"),
                                                                         "rb").read()
    assert not (read / "z0" / "figs" / "z0-pairs.svg").exists()
