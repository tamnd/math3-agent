"""Tests of the translated figures (mhb/figlib/i18n.py, `mhb figs --lang`, I006), the translated symbol tables, and the
pages of the site in another language (/vi/read/, the hreflang links, the switch of languages, home.py).

    uv run pytest tests/test_i18n_site.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

from mhb import figs, languages, notation, reader
from mhb.__main__ import main
from mhb.book import Book
from mhb.check import check
from mhb.figlib import i18n
from mhb.refs import Ref
from mhb.strings import Strings

ROOT = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
HOME_PY = os.path.join(os.path.dirname(__file__), "..", "site", "home.py")
SIDE = "i18n/vi/figs/Z0/z0-pairs.yaml"
TOOLS = all(shutil.which(t) for t in ("pandoc", "tectonic"))


@pytest.fixture
def copy(tmp_path):
    """A copy of the test handbook that a test may change, with Vietnamese active."""
    root = str(tmp_path / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    own = open(languages.path(), encoding="utf-8").read()
    open(os.path.join(root, "i18n", "languages.yaml"), "w", encoding="utf-8").write(
        own.replace("state: planned", "state: active", 1))
    return root


def write(root: str, rel: str, text: str) -> None:
    with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
        f.write(text)


# ---------------------------------------------------------------------------------------------- labels
TIKZ = (r"\node[font=\small] at (0,0) {\itshape true}; \node at (1,0) {$x$}; "
        r"\node[anchor=west] at (2,0) {(a) one line}; \draw (0,0) -- (1,1) node[midway,above] {$2x$ more}; "
        r"\node at (3,0) {7}; \node at (4,0) {\{a\} set};")


def test_the_labels_of_a_tikz_figure():
    assert i18n.labels(TIKZ) == ["true", "(a) one line", "$2x$ more", r"\{a\} set"]
    assert not i18n.is_text("(a)") and not i18n.is_text("$x$ and $y$"[:3]) and i18n.is_text("Ben")


def test_a_word_in_the_text_of_a_formula_is_a_label():
    tikz = (r"\node at (0,0) {$\text{saddle}$}; \node at (1,0) {$\log_{10}\,\mathrm{off}$}; "
            r"\node at (2,0) {$\mathbf{v}\ \text{first}$}; \node at (3,0) {$\operatorname{rref} A$}; "
            r"\node at (4,0) {$\mathrm{rank}\,A$}; \node at (5,0) {$\text{tr}\,A$}; \node at (6,0) {$30\text{ km}$}; "
            r"\node at (7,0) {$\mathrm{hn} : \mathrm{Even}\; n$}; \node at (8,0) {$5\,\mathrm{V}$};")
    assert i18n.labels(tikz) == [r"$\text{saddle}$", r"$\log_{10}\,\mathrm{off}$", r"$\mathbf{v}\ \text{first}$"]
    assert i18n.math_words(r"$x\text{ years and } \textbf{span}$") == ["years", "and"]
    out = i18n.translate(tikz, {r"$\text{saddle}$": r"$\text{yên ngựa}$"})
    assert r"{$\text{yên ngựa}$}" in out and r"{$\mathrm{rank}\,A$}" in out


def test_a_translation_keeps_the_font_switches():
    out = i18n.translate(TIKZ, {"true": "đúng", "(a) one line": "(a) một dòng", "$2x$ more": "thêm $2x$"})
    assert r"{\itshape đúng}" in out and "{(a) một dòng}" in out and "{thêm $2x$}" in out
    assert "{$x$}" in out and "{7}" in out and r"{\{a\} set}" in out      # no entry: unchanged


def test_a_sidecar_keeps_words_as_words(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text('source: figs/Z0/x.py\ntrue: đúng\nno: không\n"one  line": một dòng\nempty: ""\n7: bảy\n',
                 encoding="utf-8")
    assert i18n.load(str(p)) == {"true": "đúng", "no": "không", "one line": "một dòng", "7": "bảy"}
    assert i18n.load(str(tmp_path / "none.yaml")) == {}
    assert i18n.sidecar("/r", "vi", "/r/figs/S11/s11-a.py") == "/r/i18n/vi/figs/S11/s11-a.yaml"


# ---------------------------------------------------------------------------------------------- I006
def i006(root: str) -> list[str]:
    return [d.msg for d in check(Book(root, "vi")) if d.code == "I006"]


def test_the_sidecar_of_z0_checks_clean():
    assert [d for d in check(Book(ROOT, "vi")) if d.level in ("fault", "warning")] == []


def test_i006_a_label_with_no_entry(copy):
    os.remove(os.path.join(copy, SIDE))
    assert i006(copy) == ["figure z0-pairs: 1 label with no vi entry: “left over”"]


def test_i006_an_entry_with_no_label(copy):
    write(copy, SIDE, '"left over": "còn thừa"\n"nothing": "không có gì"\n')
    d = [x for x in check(Book(copy, "vi")) if x.code == "I006"]
    assert len(d) == 1 and "nothing" in d[0].msg and d[0].path == SIDE and d[0].line == 2


def test_i006_a_picture_of_the_language_that_is_missing(copy):
    os.remove(os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg"))
    assert i006(copy) == ["figure z0-pairs: the picture figs/Z0/z0-pairs.vi.svg beside the program is missing"]


def test_i005_in_a_sidecar(copy):
    write(copy, SIDE, '"left over": "côn thừa"\n')               # not in NFC
    assert any(d.code == "I005" and d.path == SIDE for d in check(Book(copy, "vi")))


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_figs_draws_the_vietnamese_pictures(copy, capsys):
    cache = os.path.join(copy, ".cache", "figs", "Z0")
    assert main(["figs", "--root", copy, "--volume", "Z0", "--lang", "vi"]) == 0
    assert "1 figures drawn with the labels of vi" in capsys.readouterr().err
    vi = os.path.join(cache, "z0-pairs.vi.svg")
    assert os.path.exists(os.path.join(cache, "z0-pairs.vi.pdf")) and os.path.exists(vi)
    assert open(vi).read() != open(os.path.join(cache, "z0-pairs.svg")).read()
    assert not os.path.exists(os.path.join(cache, "z0-gnomons.vi.svg"))      # no sidecar: English only
    shown = os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg")                # beside the English picture
    english = open(os.path.join(copy, "figs", "Z0", "z0-pairs.svg"), encoding="utf-8").read()
    text = open(shown, encoding="utf-8").read()
    assert 'id="m3-figure"' in text and text != english
    assert figs.stale(copy, next(p for p in figs.programs(copy, "Z0") if p.name == "z0-pairs"), ".vi") == ""
    assert not os.path.exists(os.path.join(copy, "figs", "Z0", "z0-gnomons.vi.svg"))
    assert figs.run(copy, "Z0", lang="vi") == (0, [])                          # current
    write(copy, SIDE, '"left over": "dư một"\n')
    assert figs.run(copy, "Z0", lang="vi") == (1, [])
    os.remove(os.path.join(copy, SIDE))
    assert figs.run(copy, "Z0", lang="vi") == (0, [])
    assert not os.path.exists(vi) and not os.path.exists(shown)               # its sidecar went away


# ---------------------------------------------------------------------------------------------- works cited
def test_the_words_of_a_reference_follow_the_language():
    three = Ref("g", {"type": "book", "authors": ["R. Graham", "D. Knuth", "O. Patashnik"], "title": "CM",
                      "edition": 2, "publisher": "AW", "year": 1994}, "")
    two = Ref("h", {"type": "thesis", "authors": ["A. B", "C. D"], "title": "T", "school": "MIT", "year": 1990}, "")
    assert three.short == "Graham et al. 1994" and two.short == "B and D 1990"
    assert "2nd edition." in three.cite() and "PhD thesis, MIT." in two.cite()
    vi = Strings("vi")
    assert three.short_in(vi) == "Graham và cs. 1994" and two.short_in(vi) == "B và D 1990"
    assert "R. Graham, D. Knuth và O. Patashnik." in three.cite(vi) and "Ấn bản thứ 2." in three.cite(vi)
    assert "Luận án tiến sĩ, MIT." in two.cite(vi)


# ---------------------------------------------------------------------------------------------- symbol tables
def test_a_translated_symbol_table():
    md = "| Ký hiệu | Ý nghĩa | Mục |\n|---|---|---|\n| $n$ | một số | @sec:even |\n"
    assert notation.tables(md) == []
    assert notation.tables(md, translated=True) == [(3, "$n$", "một số", ["sec:even"])]
    other = "| A | B | C |\n|---|---|---|\n| 1 | 2 | 3 |\n"
    assert notation.tables(other, translated=True) == []                       # no section refs: not a symbol table


# ---------------------------------------------------------------------------------------------- the reader
EN = reader.Alt("en", "English", "/read/", "/")
VI = reader.Alt("vi", "Tiếng Việt", "/vi/read/", "/vi/", {"Z0"})


def test_the_same_page_in_each_language():
    pairs = reader.alternates([EN, VI], "/read/", "/read/z0/parity/", "Z0")
    assert [(a.lang, u) for a, u in pairs] == [("en", "/read/z0/parity/"), ("vi", "/vi/read/z0/parity/")]
    assert [a.lang for a, _ in reader.alternates([EN, VI], "/read/", "/read/a1/", "A1")] == ["en"]
    head = reader.head_links(pairs, "https://x")
    assert '<link rel="alternate" hreflang="vi" href="https://x/vi/read/z0/parity/">' in head
    assert head.endswith('<link rel="alternate" hreflang="x-default" href="https://x/read/z0/parity/">')
    assert reader.head_links(pairs[:1], "https://x") == ""


def test_the_switch_of_languages():
    def s(key, **kw):
        return {"site.languages": "Languages"}[key]
    pairs = reader.alternates([EN, VI], "/read/", "/read/z0/", "Z0")
    nav = reader.switcher([EN, VI], pairs, "en", s)
    assert nav == ('<nav class="langs" aria-label="Languages"><a href="/vi/read/z0/" hreflang="vi" lang="vi">'
                   'Tiếng Việt</a></nav>')
    # a page that the other language does not have links to its home page
    nav = reader.switcher([EN, VI], reader.alternates([EN, VI], "/read/", "/read/a1/", "A1"), "en", s)
    assert 'href="/vi/"' in nav
    assert reader.switcher([EN], pairs[:1], "en", s) == ""


def test_an_english_part_in_a_translated_page():
    out = reader.in_english('<h1>Title</h1>\n<div class="untranslated">\n<p>Chưa dịch</p>\n</div>', "vi")
    assert out.startswith('<div lang="en">') and '<div class="untranslated" lang="vi">' in out


@pytest.fixture
def vi_site(copy, tmp_path):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    s = tmp_path / "site"
    (s / "shell" / "layout").mkdir(parents=True)
    (s / "shell" / "layout" / "page.html").write_text(
        '<!doctype html><html lang="{{lang}}"><head><title>{{title}}</title>{{alternates}}'
        '<link rel="preload" href="/fonts/{{font}}.woff2"></head><body><a href="{{home}}">{{home_label}}</a>'
        "{{languages}}<main>{{body}}</main><footer>{{byline}} {{licence}}</footer></body></html>\n")
    if TOOLS:
        assert main(["figs", "--root", copy, "--lang", "vi"]) == 0
    assert main(["site", "pages", "--site", str(s), "--root", copy, "--downloads", "no"]) in (0, 1)
    return s / "site"


def test_the_vietnamese_pages(vi_site):
    en = sorted(str(p.relative_to(vi_site / "read")) for p in (vi_site / "read").rglob("index.html"))
    vi = sorted(str(p.relative_to(vi_site / "vi" / "read")) for p in (vi_site / "vi" / "read").rglob("index.html"))
    assert vi == en and "z0/parity/index.html" in vi
    page = (vi_site / "vi" / "read" / "z0" / "parity" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="vi">' in page and 'href="/fonts/libertinus-serif-vi-regular.woff2"' in page
    assert 'hreflang="x-default" href="https://math3.tamnd.com/read/z0/parity/"' in page
    assert '<a href="/read/z0/parity/" hreflang="en" lang="en">English</a>' in page
    assert '<a href="/vi/">Math 3.0, trang chủ</a>' in page and "Tác giả Duc-Tam Nguyen." in page
    assert 'class="i18n-note"' in page                                       # the translation is a draft
    english = (vi_site / "read" / "z0" / "parity" / "index.html").read_text(encoding="utf-8")
    assert '<a href="/vi/read/z0/parity/" hreflang="vi" lang="vi">Tiếng Việt</a>' in english
    assert "By Duc-Tam Nguyen." in english and 'class="i18n-note"' not in english
    data = json.loads((vi_site / "vi" / "read" / "volumes.json").read_text())
    assert data["lang"] == "vi" and data["volumes"][0]["url"] == "/vi/read/z0/"
    if TOOLS:
        svg = (vi_site / "vi" / "read" / "z0" / "figs" / "z0-pairs.svg").read_text()
        assert svg != (vi_site / "read" / "z0" / "figs" / "z0-pairs.svg").read_text()


def test_the_vietnamese_pages_fall_back_to_english(copy, tmp_path):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    shutil.rmtree(os.path.join(copy, "i18n", "vi", "Z0-even-and-odd", "01-parity"))
    s = tmp_path / "site"
    (s / "shell").mkdir(parents=True)
    assert main(["site", "pages", "--site", str(s), "--root", copy, "--downloads", "no"]) in (0, 1)
    page = (s / "site" / "vi" / "read" / "z0" / "parity" / "index.html").read_text(encoding="utf-8")
    assert '<div lang="en">' in page and '<div class="untranslated" lang="vi">' in page


# ---------------------------------------------------------------------------------------------- home.py
def test_the_vietnamese_home_page(tmp_path):
    page = tmp_path / "index.html"
    page.write_text('<p class="state"><!-- read:state -->Đang dịch.<!-- /read:state --></p>\n'
                    "<!-- read:more --><!-- /read:more -->\n", encoding="utf-8")
    vol = {"code": "S1", "title": "Các số đến 100", "url": "/vi/read/s1/", "chapters": 2, "complete": True,
           "needs": [], "pages_planned": 150, "files": {}, "translated": [3, 4],
           "written": [{"num": 1, "title": "1 Có bao nhiêu?", "url": "/vi/read/s1/how-many/"},
                       {"num": 2, "title": "2 Đếm", "url": "/vi/read/s1/count/"}]}
    data = tmp_path / "volumes.json"
    data.write_text(json.dumps({"lang": "vi", "volumes": [vol]}), encoding="utf-8")
    subprocess.run([sys.executable, HOME_PY, str(page), str(data)], check=True, capture_output=True)
    out = page.read_text(encoding="utf-8")
    assert "Đọc trên web" in out and "150 trang" in out and "Đã viết đủ 2 chương. Đã dịch 3 trong 4 tệp." in out
    assert "Đang dịch." in out                                     # not all files translated: not out yet
    vol["translated"] = [4, 4]
    data.write_text(json.dumps({"lang": "vi", "volumes": [vol]}), encoding="utf-8")
    page.write_text('<p class="state"><!-- read:state -->Đang dịch.<!-- /read:state --></p>\n', encoding="utf-8")
    subprocess.run([sys.executable, HOME_PY, str(page), str(data)], check=True, capture_output=True)
    assert "đã có đủ bản tiếng Việt, đọc được ở đây." in page.read_text(encoding="utf-8")
    vol["chapters"], vol["translated"] = 3, [3, 4]                 # a chapter that is not translated yet
    vol["written"][1].update(title="2 Counting", english=True)
    data.write_text(json.dumps({"lang": "vi", "volumes": [vol]}), encoding="utf-8")
    page.write_text("<!-- read:more --><!-- /read:more -->\n", encoding="utf-8")
    subprocess.run([sys.executable, HOME_PY, str(page), str(data)], check=True, capture_output=True)
    assert '<a href="/vi/read/s1/count/" lang="en">2 Counting</a> (chưa dịch)' in page.read_text(encoding="utf-8")
