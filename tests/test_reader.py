"""Tests of the web reader (mhb site pages) on the test volume Z0.

    uv run pytest tests/test_reader.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

import pytest

from mhb import texcheck as _texcheck
from mhb.__main__ import main

RENDER = _texcheck.render       # the KaTeX of the site: conftest gives each test one that renders each formula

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
    # the page of the volume: its cover, its state and its contents, and no second contents at the side
    p = page(site, "z0")
    assert 'class="vol-head"' in p and 'class="toc-head"' not in p
    assert '<img src="/read/z0/cover.svg"' in p and (site / "z0" / "cover.svg").exists()
    assert z0["cover"] == "/read/z0/cover.svg" and z0["first"].startswith("/read/z0/")
    assert data["css"].startswith("/read/covers-") and (site / data["css"][len("/read/"):]).exists()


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
    # a figure is an <svg> in the page, with ids of its own, and points at its program
    if TOOLS:
        svg = re.search(r'<svg [^>]*data-fig="z0-pairs".*?</svg>', p, flags=re.S).group(0)
        assert re.search(r'class="fig-img" role="img" aria-label="[^"<]+" data-fig="z0-pairs"', svg)
        assert "<title" not in svg          # a <title> would show as a tooltip
        assert not (site / "z0" / "figs" / "z0-pairs.svg").exists()
        ids = re.findall(r'\sid="([^"]+)"', svg)
        assert ids and all(i.startswith("z0-pairs--") for i in ids)
        page_ids = re.findall(r'\sid="([^"]+)"', p)
        assert len(page_ids) == len(set(page_ids))
        refs = re.findall(r'url\(#([^)]+)\)', svg) + re.findall(r'href="#([^"]+)"', svg)
        assert all(r in ids for r in refs)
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


def test_the_state_of_a_volume(site):
    z0 = json.loads((site / "volumes.json").read_text())["volumes"][0]
    assert z0["complete"] and z0["status"] == "Complete, 2 chapters"
    shelf = page(site, ".")
    assert '<li class="book">' in shelf and "Complete, 2 chapters" in shelf
    # the cover repeats the title link, so the keyboard and a screen reader skip it
    assert 'class="book-cover" href="/read/z0/" tabindex="-1" aria-hidden="true"' in shelf


def test_the_card_of_a_draft():
    from mhb.reader import book_card

    def s(key, **kw):
        return {"site.read": "Read", "site.pdf": "PDF", "site.epub": "EPUB"}[key]
    x = {"code": "A1", "title": "Linear <Algebra>", "url": "/read/a1/", "first": "/read/a1/preface/",
         "cover_html": "<span></span>", "level_name": "Undergraduate", "status": "3 of 11 chapters written",
         "files": {"pdf": "https://example.org/A1.pdf"}}
    card = book_card(x, s, h=2)
    assert "<h2 class=\"book-title\"><a href=\"/read/a1/\">Linear &lt;Algebra&gt;</a></h2>" in card
    assert '<a href="/read/a1/preface/">Read</a> <a href="https://example.org/A1.pdf">PDF</a>' in card
    assert "3 of 11 chapters written" in card and "EPUB" not in card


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


# ---------------------------------------------------------------------------------------------- P001 in mhb check
def _copy(tmp_path, vi: bool = False) -> str:
    root = str(tmp_path / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    if vi:
        from mhb import languages
        own = open(languages.path(), encoding="utf-8").read()
        with open(os.path.join(root, "i18n", "languages.yaml"), "w", encoding="utf-8") as f:
            f.write(own.replace("state: planned", "state: active", 1))
    return root


def _p001(root: str, web: bool = True) -> list:
    from mhb.book import Book
    from mhb.check import check
    return [d for d in check(Book(root), None, web_pages=web) if d.code == "P001"]


@pytest.fixture
def web(monkeypatch, tmp_path):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    monkeypatch.delenv("MHB_NO_WEB", raising=False)
    monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / "web-store"))
    from mhb import texcheck
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)      # no npm here: the tests of P003 set their own


def test_check_runs_the_reader(tmp_path, web, monkeypatch):
    """A figure that the reader cannot use is a fault of mhb check (P001), not of the next deploy. The PNG picture of
    v0.1.6: F003 found the picture beside its program, and only `mhb site pages` stopped. Here the reader takes only
    SVG, as before 0.2.6, and the check gives the fault at the program of the figure."""
    from PIL import Image

    from mhb import reader
    root = _copy(tmp_path)
    figs = os.path.join(root, "figs", "Z0")
    for f in os.listdir(figs):
        if f.startswith("z0-pairs.") and not f.endswith((".py", ".yaml")):
            os.remove(os.path.join(figs, f))
    Image.new("RGB", (600, 300), (200, 30, 30)).save(os.path.join(figs, "z0-pairs.png"), dpi=(300, 300))
    real = reader.figure_file
    monkeypatch.setattr(reader, "figure_file", lambda *a, **k: p if (p := real(*a, **k)) and p.endswith(".svg")
                        else None)
    found = _p001(root)
    assert [(d.path, d.level) for d in found] == [("figs/Z0/z0-pairs.py", "fault")]
    assert "the figure z0-pairs is not drawn" in found[0].msg and "figs/Z0/z0-pairs.svg" in found[0].hint
    assert _p001(root, web=False) == []
    monkeypatch.setenv("MHB_NO_WEB", "1")
    assert _p001(root) == []


def test_an_error_of_the_reader_is_a_fault(tmp_path, web, monkeypatch):
    from mhb import reader

    def broken(md):
        raise reader.Fault("pandoc failed: no such filter")
    monkeypatch.setattr(reader, "pandoc", broken)
    found = _p001(_copy(tmp_path))
    assert len(found) == 1 and found[0].path.endswith("volume.yaml") and found[0].level == "fault"
    assert "the reader stops: Fault: pandoc failed: no such filter" in found[0].msg


def test_a_clean_book_has_no_p001_and_no_double(tmp_path, web, monkeypatch):
    """The dry run converts the volumes again; the diagnostics of the check stay the same, with no copies, and the
    temporary pages are gone."""
    import tempfile

    from mhb.book import Book
    from mhb.check import check
    root = _copy(tmp_path)
    tmp = tmp_path / "tmp"          # not the shared temporary folder, where other checks may run at the same time
    tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    with_web = check(Book(root), None)
    assert [str(d) for d in with_web] == [str(d) for d in check(Book(root), None, web_pages=False)]
    assert not [n for n in os.listdir(tmp) if n.startswith("mhb-web-")]


def test_check_runs_the_reader_of_each_language(tmp_path, web, monkeypatch):
    """The deploy writes /vi/read/ too, so the check of English runs the reader of each active language on its
    translated volumes, and `mhb check --lang vi` the reader of Vietnamese."""
    from mhb import reader
    from mhb.book import Book
    from mhb.check import check
    real = reader.run

    def only_english(book, *a, **k):
        if book.lang is not None:
            raise KeyError("site.vi_only")
        return real(book, *a, **k)
    monkeypatch.setattr(reader, "run", only_english)
    root = _copy(tmp_path, vi=True)
    found = _p001(root)
    assert len(found) == 1 and found[0].msg.startswith("vi: the web reader cannot make the pages: Z0: the reader "
                                                       "stops: KeyError")
    assert [d.code for d in check(Book(root, "vi"), None) if d.code == "P001"] == ["P001"]
    assert _p001(_copy(tmp_path / "en")) == []


def test_the_dry_run_runs_only_for_a_changed_volume(tmp_path, web, monkeypatch):
    """A dry run that passed keeps its key; the next check runs the reader again only when the volume changed."""
    import glob

    from mhb import reader
    root = _copy(tmp_path)
    assert _p001(root) == [] and len(os.listdir(tmp_path / "web-store")) == 1
    calls = []
    monkeypatch.setattr(reader, "run", lambda *a, **k: calls.append(1) or ([], ["Z0: a fault"]))
    assert _p001(root) == [] and calls == []
    md = sorted(glob.glob(os.path.join(root, "content", "Z0-*", "*", "*.md")))[0]
    with open(md, "a", encoding="utf-8") as f:
        f.write("\nOne more sentence.\n")
    assert [d.msg for d in _p001(root)] == ["the web reader cannot make the pages: Z0: a fault"] and calls == [1]


def _delta(root: str) -> tuple[str, int]:
    """A formula that the site cannot render, as in N6 on 2026-12-19: a Greek letter inside \\text."""
    import glob
    md = sorted(glob.glob(os.path.join(root, "content", "Z0-*", "01-*", "02-sums.md")))[0]
    with open(md, "a", encoding="utf-8") as f:
        f.write("\nThe step is $h = \\text{the δ of the grid}$ here.\n")
    return os.path.relpath(md, root), len(open(md, encoding="utf-8").read().splitlines())


def _p003(root: str) -> list:
    from mhb.book import Book
    from mhb.check import check
    return [d for d in check(Book(root), None, web_pages=True) if d.code == "P003"]


def test_check_flags_a_formula_the_site_cannot_render(tmp_path, web, monkeypatch):
    """With KaTeX, a formula that it refuses in strict mode is a fault at its line, and the dry run of its volume
    runs again at the next check; a formula that rendered is kept by its hash and not rendered again."""
    import glob

    from mhb import texcheck
    root = _copy(tmp_path)
    rel, line = _delta(root)
    (tmp_path / "node" / "node_modules" / "katex").mkdir(parents=True)
    (tmp_path / "node" / "node_modules" / "katex" / "package.json").write_text('{"version": "0.19.1"}')
    monkeypatch.setattr(texcheck, "katex_dir", lambda: str(tmp_path / "node"))
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    seen = []

    def render(items, d):
        seen.append(len(items))
        return ['Unrecognized Unicode character "δ" (948) [unknownSymbol]' if "δ" in f.tex else "" for f in items]
    monkeypatch.setattr(texcheck, "render", render)
    found = _p003(root)
    assert [(d.path, d.line, d.level) for d in found] == [(rel, line, "fault")]
    assert 'the site cannot render "h = \\text{the δ of the grid}"' in found[0].msg
    assert "unknownSymbol" in found[0].msg and "\\delta" in found[0].hint
    assert seen[0] > 1 and not glob.glob(str(tmp_path / "web-store" / "*"))      # no pass kept: it runs again
    assert len(_p003(root)) == 1 and seen[1] == 1      # only the formula that failed renders again
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        text = f.read()
    with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
        f.write(text.replace("the δ of", "the $\\delta$ of"))
    assert _p003(root) == [] and len(os.listdir(tmp_path / "web-store")) == 1


def test_with_no_katex_a_letter_in_text_is_a_warning(tmp_path, web):
    """With no node or npm, the check of the formulas is a rule of thumb, and it gives warnings."""
    root = _copy(tmp_path)
    rel, line = _delta(root)
    found = _p003(root)
    assert [(d.path, d.line, d.level) for d in found] == [(rel, line, "warning")]
    assert 'the letter "δ" (U+03B4) inside \\text{...}' in found[0].msg


def test_with_no_katex_the_check_says_so_and_a_release_stops(tmp_path, web, monkeypatch, capsys):
    """A writer with no node sees one line "P003 skipped: no node"; a release (MHB_KATEX=need) gets a fault."""
    from mhb import texcheck
    monkeypatch.setattr(texcheck, "_said", False)
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    root = _copy(tmp_path)
    assert _p003(root) == []
    assert capsys.readouterr().err.count("P003 skipped: no node") == 1
    monkeypatch.setenv("MHB_KATEX", "need")
    found = _p003(root)
    assert [(d.level, d.msg.split(":")[0]) for d in found] == [("fault", "no KaTeX to render the formulas as the "
                                                                          "site does")]


_OLD_REGISTRY = """- latex: '. \\leftarrow .'
  macro: '\\leftarrow'
  meaning: the assignment of an algorithm
  volume: Z0
- latex: '\\Pr[.]'
  macro: '\\Pr'
  meaning: the probability of an event
  volume: Z0
"""


def _no_web_p003(root: str, lang: str | None) -> list:
    from mhb.book import Book
    from mhb.check import check
    return [d for d in check(Book(root, lang or "en"), None, web_pages=False) if d.code == "P003"]


@pytest.mark.parametrize("lang", [None, "vi"])
def test_a_check_with_no_web_renders_the_formulas_of_the_sources(tmp_path, monkeypatch, lang):
    """`mhb check --no-web`, as each pull request runs it, gives each formula of the source files to KaTeX with the
    macros of the registry written out. The registry of C9 before handbook #2861 (`. \\leftarrow .` named
    \\leftarrow, `\\Pr[.]` named \\Pr) stopped the release of 2026-12-22 with 480 P003 faults: now `\\Pr[E]` goes to
    KaTeX as written, and only the broken formula is a fault, at its file and line. A Vietnamese file is a page in
    its language (plain), and its fault is at the line of the translated file."""
    from mhb import texcheck
    root = _copy(tmp_path, vi=lang == "vi")
    with open(os.path.join(root, "notation", "registry.yaml"), "a", encoding="utf-8") as f:
        f.write(_OLD_REGISTRY)
    if lang == "vi":
        rel = os.path.join("i18n", "vi", "Z0-even-and-odd", "01-parity", "01-even-and-odd.md")
    else:
        rel = os.path.join("content", "Z0-even-and-odd", "01-parity", "02-sums.md")
    with open(os.path.join(root, rel), "a", encoding="utf-8") as f:
        f.write("\nSo $\\Pr[E] \\leftarrow x$, and `$\\frac{1}{2$` is code.\n\n$$\n\\frac{1}{2\n$$\n")
    line = len(open(os.path.join(root, rel), encoding="utf-8").read().splitlines()) - 2     # the line of the $$
    (tmp_path / "node" / "node_modules" / "katex").mkdir(parents=True)
    (tmp_path / "node" / "node_modules" / "katex" / "package.json").write_text('{"version": "0.19.1"}')
    monkeypatch.setattr(texcheck, "katex_dir", lambda: str(tmp_path / "node"))
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    seen = []

    def render(items, d):
        seen.extend(items)
        return ["KaTeX parse error: Expected '}', got 'EOF' at end of input" if "{2\n" in f.tex else ""
                for f in items]
    monkeypatch.setattr(texcheck, "render", render)
    found = _no_web_p003(root, lang)
    from mhb.book import Book
    assert {s.macro for s in Book(root).notation.symbols if s.names} >= {"\\leftarrow", "\\Pr"}
    assert [(d.path, d.line, d.level) for d in found] == [(rel, line, "fault")]
    assert found[0].msg.startswith('the site cannot render "\\frac{1}{2"') and "Expected '}'" in found[0].msg
    mine = [f for f in seen if f.source == rel]
    assert [(f.tex, f.display, f.plain) for f in mine[-2:]] == [
        ("\\Pr[E] \\leftarrow x", False, lang == "vi"), ("\n\\frac{1}{2\n", True, lang == "vi")]
    assert all(f.plain == (lang == "vi") for f in seen) and seen
    assert all(f.source.startswith("i18n") == (lang == "vi") for f in seen)
    assert any("\\mathbb{Z}" in f.tex for f in seen) and not any(re.search(r"\\Z\b", f.tex) for f in seen)


def test_a_check_with_no_web_and_no_node_says_so_once(tmp_path, monkeypatch, capsys):
    """With no node, the check of the sources is one line "P003 skipped: no node", not a fault."""
    from mhb import texcheck
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)
    monkeypatch.setattr(texcheck, "_said", False)
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    root = _copy(tmp_path)
    with open(os.path.join(root, "content", "Z0-even-and-odd", "01-parity", "02-sums.md"), "a",
              encoding="utf-8") as f:
        f.write("\n$$\n\\frac{1}{2\n$$\n")
    assert _no_web_p003(root, None) == [] and _no_web_p003(root, None) == []
    assert capsys.readouterr().err.count("P003 skipped: no node") == 1


def test_texcheck_renders_as_the_site(tmp_path):
    """site/texcheck.mjs takes the code of the site (texrender.mjs): the fault of 2026-12-19 and the Vietnamese
    words of a translated page. It needs the KaTeX of the site, installed before (no npm in the tests)."""
    from mhb import texcheck
    d = texcheck.node_dir()
    if not shutil.which("node") or not os.path.isdir(os.path.join(d, "node_modules", "katex")):
        pytest.skip("needs node and the KaTeX of the site")
    F = texcheck.Formula
    errors = RENDER([F("h = \\text{the δ of}", False, False, "", ""), F("\\delta", True, False, "", ""),
                              F("x \\text{ đúng}", False, True, "", ""), F("1 &lt; 2", False, False, "", ""),
                              F("\\frac{1}{2", False, False, "", "")], d)
    assert "unknownSymbol" in errors[0] and errors[1:4] == ["", "", ""] and errors[4]


def test_the_rule_of_thumb():
    from mhb.texcheck import Formula, guess
    assert guess(Formula("a \\text{δ}", False, False, "", "")) == 'the letter "δ" (U+03B4) inside \\text{...}'
    assert guess(Formula("\\delta + \\text{é and x}", False, False, "", "")) == ""
    assert guess(Formula("\\text{đúng ở}", False, True, "", "")) == ""         # plain text of the page
    assert guess(Formula("\\text{δ}", False, True, "", "")) == ""
    assert guess(Formula("\\text{δ $x$}", False, True, "", "")) != ""          # KaTeX sets this one


def test_the_reader_has_no_style_attribute(site):
    """The pages of the reader pass the rule of site/check_site.py: no style attribute outside KaTeX. The tint of
    each cover is a class (cloth-Z0) of covers-<hash>.css."""
    import importlib.util

    from mhb import website
    spec = importlib.util.spec_from_file_location("check_site", website.tool("check_site.py"))
    check_site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check_site)
    pages = list(site.rglob("*.html"))
    assert pages
    for f in pages:
        p = check_site.Page()
        p.feed(f.read_text(encoding="utf-8"))
        assert not [x for x in p.problems if x.startswith("style attribute")], f
    assert "cloth-Z0" in page(site, "z0")
    data = json.loads((site / "volumes.json").read_text())
    assert ".cloth-Z0 {" in (site / data["css"][len("/read/"):]).read_text()


def test_the_math_of_a_blurb_goes_to_katex():
    """A blurb of the plan with $...$ (T1) gives the math as <span class="tex"> for KaTeX, not a dollar sign in the
    text, which stopped the check of the site on 2026-12-15."""
    from mhb import reader
    out = reader.inline_tex(r"when $x^2 \equiv a \pmod p$ has a solution, & more")
    assert out == r'when <span class="tex">x^2 \equiv a \pmod p</span> has a solution, &amp; more'
    assert reader.inline_tex("costs 5 dollars") == "costs 5 dollars"
    assert "$" not in reader.meta(reader.inline_tex(r"when $x^2 \equiv a$ holds"))


def test_mhb_check_finds_a_blurb_that_the_site_cannot_show(tmp_path):
    """P002: the paragraph Why read it. of the plan goes to the shelf and the volume page, so its faults show in
    mhb check and not in the check of the site at the end of a deploy."""
    from mhb import catalogue
    d = tmp_path / "docs" / "plan" / "roadmap"
    d.mkdir(parents=True)
    (d / "A-algebra.md").write_text(
        "### A1 Good\n\n**Why read it.** The group $\\mathrm{GL}_n$ and $x^{2}$ are fine, and \\$5 is a price.\n\n"
        "### A2 Bad\n\n**Why read it.** A lone $x and $\\frac{1}{2$ and \\mathbb{Z} and a — dash.\n",
        encoding="utf-8")
    faults = catalogue.blurb_faults(str(tmp_path))
    assert {line for _, line, _ in faults} == {7}
    msgs = " | ".join(m for _, _, m in faults)
    assert "no partner" in msgs and "TeX outside" in msgs and "em dash" in msgs


def test_a_new_commit_keeps_the_bytes_of_the_pages(tmp_path):
    """The pages carry no commit, no date and no list of all the volumes: a commit that changes no text of a volume
    gives the same bytes, so the deploy uploads none of them. build.js puts the commit in the footer."""
    if not shutil.which("pandoc") or not shutil.which("git"):
        pytest.skip("needs pandoc and git")
    import subprocess
    root = tmp_path / "handbook"
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))

    def git(*a):
        subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                       capture_output=True)

    def build(name: str) -> dict:
        s = tmp_path / name
        (s / "shell" / "layout").mkdir(parents=True)
        (s / "shell" / "layout" / "page.html").write_text(LAYOUT)
        assert main(["site", "pages", "--site", str(s), "--root", str(root), "--downloads", "no"]) in (0, 1)
        out = s / "site" / "read"
        return {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}

    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "one")
    one = build("one")
    series = root / "content" / "series.yaml"
    series.write_text(series.read_text().replace("volumes: [Z0]", "volumes: [Z0, Z1]"))
    git("commit", "-q", "-am", "two")
    two = build("two")
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    changed = sorted(k for k in one if k.endswith(".html") and one[k] != two.get(k))
    assert changed == ["index.html"], changed     # only the list of volumes shows the new volume
    z0 = two["z0/index.html"].decode()
    assert sha[:7] not in z0 and 'data-built="Built from math3-handbook {commit} on {date}."' in z0
    assert '<script src="/read/build.js" defer></script>' in z0 and "/version.json" in two["build.js"].decode()
    assert '<script src="/read/nav.js" defer></script>' in z0 and "mhb-pack" in two["nav.js"].decode()
    own = re.search(r'href="/read/(covers-[0-9a-f]{8}\.css)"', z0)[1]
    assert ".cloth-Z0 {" in two[own].decode() and ".cloth-Z1" not in two[own].decode()
    assert ".cloth-Z1 {" in two[json.loads(two["volumes.json"])["css"][len("/read/"):]].decode()


def test_a_picture_in_the_page_has_ids_of_its_own():
    from mhb import reader
    svg = ('<?xml version="1.0" encoding="UTF-8"?>\n<!-- drawn -->\n<svg xmlns="http://www.w3.org/2000/svg" '
           'xmlns:xlink="http://www.w3.org/1999/xlink" width="30pt" height="15pt">'
           '<defs><clipPath id="c1"><rect width="3" height="3"/></clipPath><g id="glyph-0-1"><path d="M0 0"/></g>'
           '<linearGradient id="g"/></defs><g clip-path="url(#c1)"><use xlink:href="#glyph-0-1" x="1"/>'
           '<use href="#glyph-0-1"/><rect fill="url(\'#g\')"/><a href="#elsewhere">x</a></g></svg>\n')
    out = reader.inline_svg(svg, "s1-cars--", "Two &amp; three cars", "s1-cars", (40, 20))
    assert out.startswith('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                          'viewBox="0 0 30 15" width="40" height="20" class="fig-img" role="img" '
                          'aria-label="Two &amp; three cars" data-fig="s1-cars"><defs>')
    assert "<?xml" not in out and "<!--" not in out and 'width="30pt"' not in out
    assert 'id="s1-cars--c1"' in out and 'clip-path="url(#s1-cars--c1)"' in out
    assert 'xlink:href="#s1-cars--glyph-0-1"' in out and '<use href="#s1-cars--glyph-0-1"/>' in out
    assert 'fill="url(#s1-cars--g)"' in out
    assert '<a href="#elsewhere">' in out             # not an id of the picture: left as it is
    assert "<title" not in out
    own = '<svg viewBox="0 0 1 1"><title id="t">Own</title><desc>More</desc></svg>'
    assert reader.inline_svg(own, "p--", "alt", "n", None) == (
        '<svg viewBox="0 0 1 1" class="fig-img" role="img" aria-label="alt" data-fig="n">'
        '<title id="p--t">Own</title><desc>More</desc></svg>')
    assert reader.inline_svg(own, "p--", "", "n", None) == (     # with no alt, its own title names it
        '<svg viewBox="0 0 1 1" class="fig-img" role="img" aria-labelledby="p--t" data-fig="n">'
        '<title id="p--t">Own</title><desc>More</desc></svg>')
    assert 'aria-label="n&lt;1&gt;"' in reader.inline_svg("<svg viewBox=\"0 0 1 1\"></svg>", "p--", "", "n<1>", None)


def _split_site(tmp_path_factory, name: str, join_kb: str):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    tmp = tmp_path_factory.mktemp(name)
    root = str(tmp / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    s = tmp / "site"
    (s / "shell" / "layout").mkdir(parents=True)
    (s / "shell" / "layout" / "page.html").write_text(LAYOUT)
    argv = ["site", "pages", "--site", str(s), "--root", root, "--downloads", "no", "--split", "section"]
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("MHB_JOIN_KB", join_kb)
        assert main(argv) in (0, 1)
    return s / "site"


@pytest.fixture(scope="module")
def split_site(tmp_path_factory):
    """A site folder with the reader of Z0 in site/read/, a page for each section (MHB_JOIN_KB=0)."""
    return _split_site(tmp_path_factory, "split", "0")


@pytest.fixture(scope="module")
def joined_site(tmp_path_factory):
    """The same with the sections of a chapter on shared pages (MHB_JOIN_KB=600)."""
    return _split_site(tmp_path_factory, "joined", "600")


def test_the_notes_and_the_summary_are_on_the_chapter_page(split_site):
    read = split_site / "read"
    names = sorted(str(p.relative_to(read)) for p in read.rglob("index.html"))
    assert "z0/parity/exercises/index.html" in names and "z0/parity/even-and-odd/index.html" in names
    assert not [n for n in names if n.endswith(("/summary/index.html", "/notes/index.html"))]
    p = page(read, "z0/parity")
    # the opening, the list of the pages of the chapter, then the notes and the summary as the last parts
    notes = p.index('<section class="chapter-part" id="notes">')
    summary = p.index('<section class="chapter-part" id="summary">')
    assert p.index('href="/read/z0/parity/even-and-odd/"') < min(notes, summary)
    assert 'href="/read/z0/parity/#notes"' in p and 'href="/read/z0/parity/#summary"' in p
    assert p.index('href="/read/z0/parity/#summary"') < p.index('href="/read/z0/parity/exercises/"')
    # the contents at the side of a section page go to the parts on the chapter page
    sec = page(read, "z0/parity/even-and-odd")
    assert 'href="/read/z0/parity/#notes"' in sec and 'href="/read/z0/parity/#summary"' in sec
    # the exercises page keeps the works, and no part is twice in the site
    assert '<section class="chapter-part"' not in page(read, "z0/parity/exercises")
    ids = re.findall(r'\sid="([^"]+)"', p)
    assert len(ids) == len(set(ids))


def test_each_link_of_a_split_reader_goes_to_its_page(split_site):
    test_links_go_to_their_pages(split_site / "read")


def test_the_redirects_of_the_old_pages(split_site):
    from mhb import reader
    rules = [ln.split() for ln in (split_site / "_redirects").read_text().splitlines() if not ln.startswith("#")]
    assert ["/read/:code/:chapter/notes/", "/read/:code/:chapter/#notes", "301"] in rules
    assert ["/read/:code/:chapter/summary/", "/read/:code/:chapter/#summary", "301"] in rules
    assert ["/read/z0/index/", "/read/z0/notation/#index", "301"] in rules    # the index is on the notation page
    assert len(rules) == 3 * (1 + (split_site / "vi" / "read").is_dir())
    assert reader.redirects(["/read/", "/vi/read/"]).count("\n/vi/read/:code/:chapter/") == 2



def test_with_join_0_the_site_has_no_map_of_moved_sections(split_site):
    assert not (split_site / "read" / "moved.json").exists()


def test_the_sitemap_lists_each_page_once(split_site, joined_site):
    """The sitemap of a reader has the canonical URL of each page that it wrote, and no old URL of a section."""
    for site in (split_site, joined_site):
        for read, prefix in ((site / "read", "/read/"), (site / "vi" / "read", "/vi/read/")):
            if not read.is_dir():
                continue
            text = (read / "sitemap.xml").read_text()
            assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>') and "lastmod" not in text
            urls = re.findall(r"<loc>https://math3\.tamnd\.com([^<]*)</loc>", text)
            assert len(urls) == len(set(urls)) and prefix in urls
            pages = {prefix + str(f.parent.relative_to(read)) + "/" for f in read.rglob("index.html")} - {prefix + "./"}
            assert set(urls) == pages | {prefix}
    assert "/read/z0/parity/sums/" not in (joined_site / "read" / "sitemap.xml").read_text()


def test_the_sections_of_a_chapter_share_a_page(joined_site):
    """With MHB_JOIN_KB the short sections of Z0 and the exercises go on the page of the first section, each at its
    anchor, with a list "On this page"; the opening keeps its page, with the notes and the summary."""
    read = joined_site / "read"
    names = sorted(str(p.relative_to(read)) for p in read.rglob("index.html"))
    assert "z0/parity/index.html" in names and "z0/parity/even-and-odd/index.html" in names
    assert "z0/parity/exercises/index.html" not in names and "z0/parity/sums/index.html" not in names
    moved = json.loads((read / "moved.json").read_text())
    assert moved["z0/parity/"] == {"sums": "even-and-odd/#sec-sums", "exercises": "even-and-odd/#exercises-1"}
    p = page(read, "z0/parity/even-and-odd")
    for ident in ("sec-even-and-odd", "sec-sums", "exercises-1"):
        assert f'id="{ident}"' in p and f'<li><a href="#{ident}">' in p
    assert p.index('id="sec-even-and-odd"') < p.index('class="in-chapter on-page"') < p.index('id="sec-sums"')
    assert "On this page" in p
    assert p.count("<h1") >= 3                  # each section and the exercises keep their title
    ids = re.findall(r'\sid="([^"]+)"', p)
    assert len(ids) == len(set(ids))
    # the contents at the side: each section at its anchor, the first one is the current page
    toc = p[p.index('<nav class="toc"'):p.index("</nav>", p.index('<nav class="toc"'))]
    assert '<a href="/read/z0/parity/even-and-odd/" aria-current="page">' in toc
    assert '<a href="/read/z0/parity/even-and-odd/#sec-sums">' in toc
    assert toc.index('href="/read/z0/parity/#summary"') < toc.index(
        'href="/read/z0/parity/even-and-odd/#exercises-1"')
    # the list of the chapter on its opening page; the canonical link is the page itself
    head = page(read, "z0/parity")
    assert 'href="/read/z0/parity/even-and-odd/#sec-sums"' in head and "on-page" not in head
    exercises = 'href="/read/z0/parity/even-and-odd/#exercises-1"'
    assert head.index('href="/read/z0/parity/#summary"') < head.index(exercises)
    assert '<link rel="canonical" href="https://math3.tamnd.com/read/z0/parity/even-and-odd/">' in p
    # _redirects has a rule for each old URL of a section, as the site has only a few
    rules = (joined_site / "_redirects").read_text().splitlines()
    assert "/read/z0/parity/sums/ /read/z0/parity/even-and-odd/#sec-sums 301" in rules
    assert "/read/z0/parity/exercises/ /read/z0/parity/even-and-odd/#exercises-1 301" in rules
    first_dynamic = next(i for i, r in enumerate(rules) if ":code" in r)
    assert rules.index("/read/z0/parity/sums/ /read/z0/parity/even-and-odd/#sec-sums 301") < first_dynamic


def test_the_rules_of_the_sections_fit_under_the_limit():
    """English first, then the other languages, while the static rules stay SPARE_RULES under STATIC_RULES."""
    from mhb import reader
    moved = [(f"/read/v{i}/how-to-use/", f"/read/v{i}/guide/#how-to-use") for i in range(620)]
    english = [(f"/read/a{i}/ch/s/", f"/read/a{i}/ch/f/#sec-s") for i in range(1000)]
    vi = [("/vi" + a, "/vi" + b) for a, b in english]
    taken = reader.section_rules(moved, english + vi)
    assert len(taken) == reader.STATIC_RULES - reader.SPARE_RULES - 620 == 1080
    assert taken[:1000] == english and taken[1000:] == vi[:80]
    text = reader.redirects(["/read/", "/vi/read/"], moved, english + vi)
    lines = [ln for ln in text.splitlines() if not ln.startswith("#")]
    assert len([ln for ln in lines if ":code" not in ln]) == 1700
    assert all(":code" in ln for ln in lines[1700:])            # the dynamic rules come last
    assert reader.section_rules(moved * 3, english) == []


def test_each_link_of_a_joined_reader_goes_to_its_page(joined_site):
    test_links_go_to_their_pages(joined_site / "read")
    for f in (joined_site / "read").rglob("index.html"):
        assert not re.search(r'href="/read/z0/[^/"]+/(sums|exercises)/', f.read_text()), f


def test_a_translated_reader_joins_the_sections_as_english(joined_site):
    vi = joined_site / "vi" / "read"
    if not vi.is_dir():
        pytest.skip("no Vietnamese reader")
    names = sorted(str(p.relative_to(vi)) for p in vi.rglob("index.html"))
    assert "z0/parity/even-and-odd/index.html" in names and "z0/parity/exercises/index.html" not in names
    assert "Trên trang này" in page(vi, "z0/parity/even-and-odd")


def test_the_pieces_of_a_chapter():
    from mhb import reader

    def pg(slug, n):
        part = reader.Part(f"sec-{slug}", "section", slug, html="x" * n)
        return reader.Page(f"/read/a1/ch/{slug}/", "section", [part])
    pages = [pg("a", 300), pg("b", 300), pg("c", 100), pg("d", 700), pg("exercises", 50)]
    assert reader.pieces_of(pages, 600) == [["a"], ["b", "c"], ["d"], ["exercises"]]     # 4 pages, the most even
    assert reader.pieces_of(pages, 0) == [["a"], ["b"], ["c"], ["d"], ["exercises"]]
    assert reader.pieces_of(pages, 10_000) == [["a", "b", "c", "d", "exercises"]]
    relocated = []
    out = reader.join_pages(pages, [["a", "b"], ["c", "d", "exercises"]], relocated)
    assert [x.url for x in out] == ["/read/a1/ch/a/", "/read/a1/ch/c/"] and out[0].joined and out[1].joined
    assert relocated == [("/read/a1/ch/b/", "/read/a1/ch/a/#sec-b"), ("/read/a1/ch/d/", "/read/a1/ch/c/#sec-d"),
                         ("/read/a1/ch/exercises/", "/read/a1/ch/c/#sec-exercises")]
    assert reader.moved_map(relocated) == {"a1/ch/": {"b": "a/#sec-b", "d": "c/#sec-d",
                                                      "exercises": "c/#sec-exercises"}}


def test_the_pages_of_a_chapter_are_cut_evenly():
    """The fewest pages, and of those the most even cut: not a full page and a last page with little on it."""
    from mhb import reader

    def pg(slug, n):
        return reader.Page(f"/read/a1/ch/{slug}/", "section", [reader.Part(f"sec-{slug}", "section", slug,
                                                                          html="x" * n)])
    pages = [pg("a", 150), pg("b", 140), pg("c", 20)]
    assert reader.pieces_of(pages, 300) == [["a"], ["b", "c"]]
    pages = [pg(x, 100) for x in "abcd"]
    assert reader.pieces_of(pages, 300) == [["a", "b"], ["c", "d"]]
    assert reader.pieces_of([pg("a", 500), pg("b", 50)], 300) == [["a"], ["b"]]      # a large section alone


def test_the_weight_of_a_page_counts_its_figures_in_the_page(tmp_path, monkeypatch):
    """A figure that goes in the page counts as the page has it, with the prefix of its ids; a larger one is a file
    and counts as its <img>."""
    import types

    from mhb import reader
    small, large = tmp_path / "small.svg", tmp_path / "large.svg"
    small.write_text('<svg><g id="a"/>' + "x" * 995 + "</svg>")
    large.write_text("<svg>" + "x" * 5000 + "</svg>")
    monkeypatch.setenv("MHB_INLINE_FIG_MAX", "2000")
    monkeypatch.setattr(reader, "figure_file", lambda book, v, name, variant="": str(tmp_path / f"{name}.svg"))
    html = '<p>x</p><img src="a" data-fig="small" alt=""><img src="b" data-fig="large" alt="">'
    page = reader.Page("/read/a1/ch/a/", "section", [reader.Part("sec-a", "section", "a", html=html)])
    inline = ('<svg class="fig-img" role="img" aria-label="small" data-fig="small"><g id="small--a"/>' + "x" * 995
              + "</svg>")
    assert reader.page_weight(None, types.SimpleNamespace(code="A1"))(page) == len(html) + len(inline)


def test_the_weight_of_a_page_counts_its_math_as_katex_writes_it():
    """A formula counts about 141 bytes for each sign inline and 137 on a line of its own, as KaTeX makes it."""
    from mhb import reader
    assert reader.rendered("<p>x</p>") == 8
    inline = '<span class="tex">x^{2} + \\alpha &lt; 1</span>'          # x ^ 2 + \alpha < 1: 7 signs
    assert reader.rendered(f"<p>{inline}</p>") == 7 + 311 + 141 * 7
    display = '<div class="tex-d">\\frac{a}{b}</div>'                     # \frac a b: 3 signs
    assert reader.rendered(display) == 633 + 137 * 3


def test_the_weight_of_a_page_counts_the_solutions_that_go_in_it():
    """The hint, the solution and the answer after an exercise count with their math, as details() puts them."""
    import types

    from mhb import reader
    html = '<p>Find x.</p><!-- mhb-after ex-1 -->'
    page = reader.Page("/read/a1/ch/exercises/", "section", [reader.Part("exercises", "section", "exercises",
                                                                         html=html)])
    blocks = {"sol-ex-1": '<p><span class="tex">x</span></p>', "hint-ex-1": "<p>Look.</p>", "ans-ex-2": "<p>2</p>"}
    weight = reader.page_weight(None, types.SimpleNamespace(code="A1"), blocks)
    assert weight(page) == len(html) + 100 + 7 + 311 + 141 + 100 + len("<p>Look.</p>")


def test_the_list_of_a_page_is_not_in_its_description():
    from mhb import reader
    nav = '<nav class="in-chapter on-page" aria-label="On this page"><p class="label">On this page</p></nav>'
    assert reader.meta(f"<h1>Sums</h1>\n{nav}\n<p>Add 3 and 5.</p>") == "Sums Add 3 and 5."


def test_join_kb_reads_the_environment(monkeypatch):
    from mhb import reader
    monkeypatch.delenv("MHB_JOIN_KB", raising=False)
    assert reader.join_most() == 1_200_000
    monkeypatch.setenv("MHB_JOIN_KB", "0")
    assert reader.join_most() == 0
    monkeypatch.setenv("MHB_JOIN_KB", "big")
    with pytest.raises(reader.Fault):
        reader.join_most()


def test_a_message_of_the_site_alone_is_not_in_the_key_of_a_book():
    """book_builder_hash leaves out the lines of WEB_ONLY (and of IN_MARKDOWN), so that site.on_page builds no book
    again."""
    from mhb import __main__ as cli
    for lang in ("en", "vi"):
        path = os.path.join(os.path.dirname(cli.__file__), "i18n", lang, "strings.yaml")
        text = open(path, encoding="utf-8").read()
        assert "\nsite.on_page: " in text
        kept = cli._builder_bytes(path).decode()
        left_out = cli.WEB_ONLY + cli.IN_MARKDOWN
        out = sum(len(m[0]) for m in re.finditer(r"(?m)^([\w.]+): .*\n", text) if m[1] in left_out)
        assert "site.on_page" not in kept and len(kept) == len(text) - out


def test_a_title_with_a_plain_star_keeps_its_heading(tmp_path, web, monkeypatch):
    """`title: C*-algebras` gave `# C*-algebras {#sec-x num="11.5"}`, which pandoc read as no heading with
    attributes: the site printed the braces as the title of N7 Section 11.5 of v0.1.46, and the section lost its
    anchor (#94). The converter escapes the star; without the escape, the dry run of the reader is a fault (P001) at
    the file of the heading."""
    from mhb import md
    root = _copy(tmp_path)
    rel = "content/Z0-even-and-odd/01-parity/02-sums.md"
    p = os.path.join(root, rel)
    text = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(text.replace("title: Sums of even and odd numbers", "title: C*-sums", 1))
    assert _p001(root) == []
    monkeypatch.setattr(md, "escape_title", lambda s: s)
    monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / "web-store-2"))
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")      # the source is the same: only the converter changed
    found = _p001(root)
    assert [(d.path, d.level) for d in found] == [(rel, "fault")]
    assert "prints its attributes" in found[0].msg and "C\\*-algebras" in found[0].hint


def test_a_negated_sign_is_one_letter(tmp_path):
    """The slash of KaTeX stood beside the narrow = of the text font on every page (seen on 2026-12-23): the page
    gets the letter of the text font, in a subscript too, or both parts come from the font of the slash."""
    from mhb import texcheck, website
    d = texcheck.node_dir()
    if not shutil.which("node") or not os.path.isdir(os.path.join(d, "node_modules", "katex")):
        pytest.skip("needs node and the KaTeX of the site")
    prog = tmp_path / "t.mjs"
    prog.write_text(f"""import {{ createRequire }} from "node:module";
import {{ render }} from {json.dumps(str(website.tool("texrender.mjs")))};
const katex = createRequire({json.dumps(os.path.join(d, "package.json"))})("katex");
const tex = ["a \\\\ne b", "x_{{i \\\\neq j}}", "a \\\\notin B", "x_{{i \\\\notin B}}", "a \\\\not\\\\equiv b",
             "a \\\\not&lt; b", "A \\\\not\\\\cong B"];
console.log(JSON.stringify(tex.map((t) => render(katex, t, false).split('class="katex-html"')[1])));
""")
    r = subprocess.run(["node", str(prog)], capture_output=True, text=True, check=True)
    got = json.loads(r.stdout)
    for h, sign in zip(got, "≠≠∉∉≢≮", strict=False):
        assert sign in h and "lap" not in h
    assert 'class="mrel mainrm">≅' in got[6] and "rlap" in got[6]


def test_the_description_of_a_figure_keeps_its_formulas():
    from mhb.reader import describe
    fig = ('<img src="a.svg" data-fig="a" alt="">\n<figcaption><span class="fig-n">Figure 2.1.</span> '
           'The map <span class="tex">z \\mapsto z^3</span> near <span class="tex">0</span>, if '
           '<span class="tex">|z| &lt; 1</span>.</figcaption>')
    assert 'alt="The map z ↦ z³ near 0, if |z| &lt; 1."' in describe(fig)
    assert describe(fig).count("<figcaption>") == 1
    kept = fig.replace('alt=""', 'alt="Three dots &amp; a line."')        # the alt of the record stays
    assert describe(kept) == kept
