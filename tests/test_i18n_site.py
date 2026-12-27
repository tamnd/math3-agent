"""Tests of the translated figures (mhb/figlib/i18n.py, `mhb figs --lang`, I006), the translated symbol tables, and the
pages of the site in another language (/vi/read/, the hreflang links, the switch of languages, home.py).

    uv run pytest tests/test_i18n_site.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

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
    p.write_text("source: mã nguồn\nsource_hash: af2b40ee\ntranslator: agent\ncompiled: đã biên dịch\n",
                 encoding="utf-8")
    assert i18n.load(str(p)) == {"source": "mã nguồn", "compiled": "đã biên dịch"}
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


def test_i006_an_entry_of_a_single_letter_is_a_label(copy):
    # a column head h (hundreds) is no text for is_text, but the sidecar that translates it matches it exactly
    prog = os.path.join(copy, "figs", "Z0", "z0-pairs.py")
    text = open(prog, encoding="utf-8").read().replace(
        "{left over};\")", "{left over};\")\n    out.append(r\"\\node at (0,2) {h}; \\node at (1,2) {S};\")")
    assert "{h}" in text
    write(copy, "figs/Z0/z0-pairs.py", text)
    write(copy, SIDE, '"left over": "còn thừa"\nh: tr\nS: T\n"q": "x"\n')
    assert i18n.labels(r"\node at (0,0) {h}; \node at (1,0) {o};", {"h": "tr"}) == ["h"]
    report = {p.name: (missing, extra) for p, _, missing, extra in figs.label_report(copy, "vi", "Z0")}
    assert report["z0-pairs"] == ([], ["q"])      # h and S match their labels; q matches none


def test_i006_a_picture_of_the_language_that_is_missing(copy):
    os.remove(os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg"))
    assert i006(copy) == ["figure z0-pairs: the picture figs/Z0/z0-pairs.vi.svg beside the program is missing"]


def test_i006_a_figure_program_that_fails(copy, monkeypatch):
    """A figure whose program fails gives an I006 warning (its labels were not looked at), the other figures of the
    volume keep their result, and the store keeps no result, so the next check runs the programs again."""
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    prog = os.path.join(copy, "figs", "Z0", "z0-pairs.py")
    text = open(prog, encoding="utf-8").read()
    assert text.count("    out = []\n") == 1
    write(copy, "figs/Z0/z0-pairs.py", text.replace("    out = []\n", '    raise ValueError("no data here")\n'))
    failed: list = []
    report = figs.label_report(copy, "vi", "Z0", failed)
    assert [p.name for p, _, _, _ in report] == ["z0-gnomons"]
    assert [(p.name, rel, why) for p, rel, why in failed] == [
        ("z0-pairs", SIDE, "its program does not run here (ValueError: no data here)")]
    assert figs.label_report(copy, "vi", "Z0") == report            # with no list, as before
    want = ["figure z0-pairs: its program does not run here (ValueError: no data here), so its labels were not "
            "looked at"]
    d = [x for x in check(Book(copy, "vi")) if x.code == "I006"]
    assert [x.msg for x in d] == want and d[0].level == "warning" and d[0].path == SIDE
    runs = []
    real = figs.label_report
    monkeypatch.setattr(figs, "label_report", lambda *a, **k: runs.append(a[2]) or real(*a, **k))
    assert i006(copy) == want and runs == ["Z0"]                   # no stored result: the programs ran again
    write(copy, "figs/Z0/z0-pairs.py", text)
    assert i006(copy) == [] and runs == ["Z0", "Z0"]


def test_i006_runs_the_programs_of_a_volume_only_when_its_figures_or_sidecars_changed(copy, monkeypatch):
    """The labels of the figures of a translated volume come from check_store()/figlabels/ while nothing of
    figs/<code>/, of its sidecars or of mhb changed: an edit of a chapter runs no figure program."""
    from mhb import check as checkmod

    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")          # the whole check runs; only the labels come from the store
    runs = []
    real = figs.label_report
    monkeypatch.setattr(figs, "label_report", lambda *a, **k: runs.append(a[2]) or real(*a, **k))
    write(copy, SIDE, '"left over": "còn thừa"\n"nothing": "không có gì"\n')
    first = [x for x in check(Book(copy, "vi")) if x.code == "I006"]
    assert runs == ["Z0"] and len(first) == 1 and first[0].line == 2
    chapter = next(os.path.join(d, n) for d, _, ns in os.walk(os.path.join(copy, "i18n", "vi")) for n in ns
                   if n.endswith(".md") and "figs" not in d)
    with open(chapter, "a", encoding="utf-8") as f:
        f.write("\nMột dòng mới.\n")
    assert [x for x in check(Book(copy, "vi")) if x.code == "I006"] == first and runs == ["Z0"]
    write(copy, SIDE, '"left over": "còn thừa"\n')         # the sidecar changed: the programs run again
    assert i006(copy) == [] and runs == ["Z0", "Z0"]
    prog = os.path.join(copy, "figs", "Z0", "z0-pairs.py")
    write(copy, "figs/Z0/z0-pairs.py", open(prog, encoding="utf-8").read() + "\n")
    assert "z0-pairs" in " ".join(i006(copy)) and runs == ["Z0", "Z0", "Z0"]      # the picture is stale now
    kit = 'import os, sys\nsys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "Y9"))\n'
    write(copy, "figs/Z0/_z0kit.py", kit)         # as d3kit.py of D3, which imports from figs/D1/
    i006(copy)
    assert len(runs) == 4
    os.makedirs(os.path.join(copy, "figs", "Y9"))
    write(copy, "figs/Y9/_y9.py", "X = 1\n")      # a helper of that other volume changed: the programs run again
    i006(copy)
    assert len(runs) == 5
    i006(copy)
    assert len(runs) == 5
    assert os.listdir(os.path.join(checkmod.check_store(), "figlabels"))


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


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_a_new_stamp_takes_the_drawings_of_an_older_mhb_from_the_store(copy, monkeypatch):
    """The stamp of a figure that uses figlib has the version of the drawings (FIGLIB_DRAWING), and no more the sha256
    of the source of figlib, which changed with each new feature (0.2.46 drew 9558 figures of the handbook again).
    The store entries under the stamps of an older mhb with the same drawings (OLD_LIBRARIES) serve the new stamps,
    so the new formula draws no figure again, in English or in Vietnamese. A raise of FIGLIB_DRAWING draws them."""
    prog = os.path.join(copy, "figs", "Z0", "z0-pairs.py")
    text = open(prog, encoding="utf-8").read()
    open(prog, "w", encoding="utf-8").write("from mhb import figlib  # noqa: F401\n" + text)
    assert figs.run(copy, "Z0")[1] == [] and figs.run(copy, "Z0", lang="vi")[1] == []
    p = next(p for p in figs.programs(copy, "Z0") if p.name == "z0-pairs")
    side = os.path.join(copy, SIDE)
    assert figs.uses_figlib(p)

    def entry(k):
        return os.path.join(figs.store_dir(), k[:2], k)

    monkeypatch.setattr(figs, "OLD_LIBRARIES", {"old figlib": figs.FIGLIB_DRAWING})
    news = [figs.stamp(p), figs.lang_stamp(p, side)]
    olds = [figs.stamp(p, "old figlib"), figs.lang_stamp(p, side, "old figlib")]
    assert figs._old_stamps(p) == olds[:1] and figs._old_stamps(p, side) == olds[1:]
    for new, old in zip(news, olds, strict=True):       # the store of an older mhb: entries under the old stamps
        os.makedirs(os.path.dirname(entry(old)), exist_ok=True)
        os.rename(entry(new), entry(old))
    shutil.rmtree(os.path.join(copy, ".cache"))
    assert figs.run(copy, "Z0", only="z0-pairs") == (0, [])
    assert figs.run(copy, "Z0", only="z0-pairs", lang="vi") == (0, [])
    assert all(os.path.isdir(entry(k)) for k in news)
    monkeypatch.setattr(figs, "FIGLIB_DRAWING", 2)                            # a change of the drawings
    assert figs.run(copy, "Z0", only="z0-pairs") == (1, [])
    assert figs.run(copy, "Z0", only="z0-pairs", lang="vi") == (1, [])


# ---------------------------------------------------------------------------------------------- works cited
def test_the_languages_whose_pictures_figs_draws(copy):
    assert figs.picture_langs(copy) == ["vi"]                                   # active, with i18n/vi/figs/
    assert figs.picture_langs(ROOT) == []                                       # vi is only planned there
    shutil.rmtree(os.path.join(copy, "i18n", "vi", "figs"))
    assert figs.picture_langs(copy) == []


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_figs_with_no_lang_keeps_the_vietnamese_pictures_current(copy, capsys):
    """A change of a program (or of a helper that it imports) made the Vietnamese picture stale until someone ran
    `mhb figs --lang vi`. Now `mhb figs` with no --lang draws it again too; `--lang en` draws only English."""
    pairs = next(p for p in figs.programs(copy, "Z0") if p.name == "z0-pairs")
    assert main(["figs", "--root", copy, "--volume", "Z0"]) == 0
    assert "figures drawn with the labels of vi" in capsys.readouterr().err
    assert figs.stale(copy, pairs, ".vi") == ""
    prog = os.path.join(copy, "figs", "Z0", "z0-pairs.py")
    write(copy, "figs/Z0/z0-pairs.py", open(prog, encoding="utf-8").read() + "\n# a change\n")
    pairs = next(p for p in figs.programs(copy, "Z0") if p.name == "z0-pairs")
    assert main(["figs", "--root", copy, "--volume", "Z0", "--lang", "en"]) == 0
    assert "labels of vi" not in capsys.readouterr().err
    assert figs.stale(copy, pairs, ".vi") != ""
    assert main(["figs", "--root", copy, "--volume", "Z0"]) == 0
    assert "1 figures drawn with the labels of vi" in capsys.readouterr().err
    assert figs.stale(copy, pairs, ".vi") == ""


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


def _page(root, rel: str, url: str, others: list[tuple[str, str]]) -> str:
    """Write a page of a reader at `rel` (under `root`), with the links of a page `url` and its `others`."""
    links = "".join(f'<link rel="alternate" hreflang="{lang}" href="https://x{u}">\n' for lang, u in others)
    links += f'<link rel="alternate" hreflang="x-default" href="https://x{others[0][1]}">\n'
    nav = "".join(f'<a href="{u}" hreflang="{lang}" lang="{lang}">{lang}</a>' for lang, u in others if u != url)
    text = f"<head>{links}</head><body><nav>{nav}</nav></body>\n"
    path = root / rel / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def test_a_page_that_one_language_does_not_have(tmp_path):
    """The Vietnamese S16 had an appendix Notation and the English S16 had none: the switch of the Vietnamese page
    linked /read/s16/notation/, which the site check found broken. Now it links the English home page."""
    en, vi = tmp_path / "read", tmp_path / "vi" / "read"
    both = [("en", "/read/z0/parity/"), ("vi", "/vi/read/z0/parity/")]
    keep_en = _page(en, "z0/parity", "/read/z0/parity/", both)
    keep_vi = _page(vi, "z0/parity", "/vi/read/z0/parity/", both)
    _page(vi, "z0/notation", "/vi/read/z0/notation/", [("en", "/read/z0/notation/"), ("vi", "/vi/read/z0/notation/")])
    assert reader.fix_alternates([EN, VI], {"en": str(en), "vi": str(vi)}) == 1
    page = (vi / "z0" / "notation" / "index.html").read_text(encoding="utf-8")
    assert '<a href="/" hreflang="en" lang="en">' in page and "/read/z0/notation/" not in page
    assert 'rel="alternate"' not in page                    # one language left: no alternates at all
    assert (en / "z0" / "parity" / "index.html").read_text(encoding="utf-8") == keep_en
    assert (vi / "z0" / "parity" / "index.html").read_text(encoding="utf-8") == keep_vi
    assert reader.fix_alternates([EN, VI], {"en": str(en), "vi": str(vi)}) == 0      # a second pass changes nothing


def _hreflang_targets(site) -> list[tuple[str, str]]:
    """Each link of a page of the readers to a page of a reader in another language, as (page, URL path)."""
    import re
    import urllib.parse
    out = []
    for p in site.rglob("index.html"):
        text = p.read_text(encoding="utf-8")
        for href in re.findall(r'<a href="([^"]*)" hreflang=', text) + re.findall(r'hreflang="[^"]+" href="([^"]*)"',
                                                                                  text):
            path = urllib.parse.urlsplit(href).path
            if "/read/" in path:
                out.append((str(p.relative_to(site)), path))
    return out


@pytest.fixture
def vi_site(copy, tmp_path):
    return _vi_site(copy, tmp_path)


def _vi_site(copy, tmp_path):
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
    targets = _hreflang_targets(vi_site)
    assert targets and all((vi_site / t.lstrip("/") / "index.html").is_file() for _, t in targets)
    data = json.loads((vi_site / "vi" / "read" / "volumes.json").read_text())
    assert data["lang"] == "vi" and data["volumes"][0]["url"] == "/vi/read/z0/"
    if TOOLS:
        def svg(folder):
            text = "".join(p.read_text(encoding="utf-8") for p in folder.rglob("index.html"))
            return re.search(r'<svg [^>]*data-fig="z0-pairs".*?</svg>', text, flags=re.S).group(0)
        assert svg(vi_site / "vi" / "read" / "z0") != svg(vi_site / "read" / "z0")    # the labels of vi
        assert not (vi_site / "vi" / "read" / "z0" / "figs").exists()


def test_each_volume_is_handed_over_when_its_pages_are_written(copy, tmp_path):
    """The build on a Mac compresses the folder of each volume as soon as it is written (site/squeeze.py), so that the
    plain pages of one volume at most are on the disk. Z0 has no figure files, so it comes only with its pages."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    seen = []
    out = str(tmp_path / "read")
    webs, _ = reader.run(Book(copy), out, downloads="no", after=lambda d: seen.append(
        (os.path.relpath(d, out), os.path.exists(os.path.join(d, "index.html")))))
    names = [w.url[len("/read/"):].strip("/") for w in webs]
    assert names and seen == [(name, True) for name in names]


def test_a_translated_reader_links_the_english_styles(vi_site):
    """The style sheets and the scripts of the reader are the same in each language: one copy, in /read/."""
    from mhb import codestyle
    vi = vi_site / "vi" / "read"
    assert not list(vi.glob("*.css")) and not list(vi.glob("*.js"))
    p = (vi / "z0" / "parity" / "index.html").read_text(encoding="utf-8")
    assert f'href="/read/{codestyle.web_css_name()}"' in p and 'src="/read/nav.js"' in p
    data = json.loads((vi / "volumes.json").read_text())
    assert data["css"].startswith("/read/covers-") and (vi_site / data["css"].lstrip("/")).is_file()
    assert re.search(r'href="/read/covers-[0-9a-f]{8}\.css"', p)
    rules = [ln for ln in (vi_site / "_redirects").read_text().splitlines() if not ln.startswith("#")]
    assert len(rules) == 6 and "/vi/read/:code/:chapter/summary/ /vi/read/:code/:chapter/#summary 301" in rules
    assert "/vi/read/z0/index/ /vi/read/z0/notation/#index 301" in rules     # the index is on the notation page


def test_a_figure_without_labels_of_the_language_links_the_english_file(copy, tmp_path, monkeypatch):
    """A picture too large for the page stays a file, and a Vietnamese page links the English file when the bytes
    are the same, so the site has one copy."""
    monkeypatch.setenv("MHB_INLINE_FIG_MAX", "1")
    vi_site = _vi_site(copy, tmp_path)
    en = vi_site / "read" / "z0" / "figs" / "z0-gnomons.svg"
    assert en.is_file() and not (vi_site / "vi" / "read" / "z0" / "figs" / "z0-gnomons.svg").exists()
    pages = "".join(p.read_text(encoding="utf-8") for p in (vi_site / "vi" / "read" / "z0").rglob("index.html"))
    assert '<img src="/read/z0/figs/z0-gnomons.svg"' in pages and "/vi/read/z0/figs/z0-gnomons.svg" not in pages


def test_the_vietnamese_pages_fall_back_to_english(copy, tmp_path):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    shutil.rmtree(os.path.join(copy, "i18n", "vi", "Z0-even-and-odd", "01-parity"))
    s = tmp_path / "site"
    (s / "shell").mkdir(parents=True)
    assert main(["site", "pages", "--site", str(s), "--root", copy, "--downloads", "no"]) in (0, 1)
    page = (s / "site" / "vi" / "read" / "z0" / "parity" / "index.html").read_text(encoding="utf-8")
    assert '<div lang="en">' in page and '<div class="untranslated" lang="vi">' in page


def test_the_page_of_a_volume_counts_the_whole_chapters(copy, tmp_path):
    """The Vietnamese page of a volume says how many chapters are whole in Vietnamese, as the release notes do, and
    with downloads that the rest of its books is English."""
    from conftest import translate

    def page(name: str) -> str:
        b = Book(copy, "vi")
        b.collect()
        out = tmp_path / name
        reader.run(b, str(out), prefix="/vi/read/", downloads="yes")
        return (out / "z0" / "index.html").read_text(encoding="utf-8")

    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    files = "Bản PDF và EPUB có {} trên 2 chương bằng tiếng Việt; phần còn lại bằng tiếng Anh."
    text = page("none")
    assert "Đã dịch 0 trên 2 chương" in text and files.format(0) in text
    translate(copy, "/01-parity/")
    text = page("one")
    assert "Đã dịch 1 trên 2 chương" in text and files.format(1) in text
    translate(copy)
    text = page("all")
    assert "trên 2 chương" not in text and "Bản PDF và EPUB có" not in text
    assert '<p class="vol-status">Đủ 2 chương</p>' in text


def test_the_note_of_a_whole_translation_has_no_count():
    """The note on the page of a translated volume counts the files only while some are English."""
    def s(key, **kw):
        return key + (f" {kw['done']}/{kw['total']}" if kw else "")

    def note(**t):
        return reader.translation_note(SimpleNamespace(translation=dict(t)), s)
    assert note(total=19, missing=13, draft=6) == '<p class="i18n-note">site.translated 6/19 i18n.unreviewed</p>\n'
    assert note(total=19, missing=0, draft=6) == '<p class="i18n-note">i18n.unreviewed</p>\n'
    assert note(total=19, missing=0, current=19) == ""
    assert note(total=19, missing=2, current=17) == '<p class="i18n-note">site.translated 17/19</p>\n'


@pytest.mark.parametrize("reviewed, changed, notes", [
    (False, False, ["draft"]),             # a fresh draft: the note of a draft only
    (True, False, []),                     # reviewed and fresh: no note
    (True, True, ["stale"]),               # reviewed, and the English text changed since: stale
    (False, True, ["draft", "stale"]),     # a draft that is behind: both
])
def test_a_stale_page_says_that_english_changed(copy, tmp_path, reviewed, changed, notes):
    """A page whose translation is older than its English file shows that older text; a short note says so and links
    the English page."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    rel = "Z0-even-and-odd/00-front/preface.md"
    if reviewed:
        p = os.path.join(copy, "i18n", "vi", rel)
        text = open(p, encoding="utf-8").read()
        write(copy, f"i18n/vi/{rel}", text.replace('reviewed_by: ""', "reviewed_by: R", 1))
    if changed:
        with open(os.path.join(copy, "content", rel), "a", encoding="utf-8") as f:
            f.write("\nOne more line.\n")
    page = (_site(copy, tmp_path) / "vi" / "read" / "z0" / "preface" / "index.html").read_text(encoding="utf-8")
    got = [k for k, mark in (("draft", "Bản dịch này là bản nháp."),
                             ("stale", "Bản tiếng Anh của trang này đã thay đổi từ khi dịch.")) if mark in page]
    assert got == notes
    assert ('<a href="/read/z0/preface/" hreflang="en" lang="en">Đọc bằng tiếng Anh</a>' in page) == changed


def _sign(root: str, rel: str) -> None:
    """Make the symbol table of a summary a table of another kind, with the same third column."""
    text = open(os.path.join(root, rel), encoding="utf-8").read()
    write(root, rel, text.replace("| Symbol | Meaning | Section |", "| Sign | Sense | Where |"))


def _site(root: str, tmp_path):
    s = tmp_path / "site"
    (s / "shell").mkdir(parents=True)
    assert main(["site", "pages", "--site", str(s), "--root", root, "--downloads", "no"]) in (0, 1)
    return s / "site"


def test_a_table_that_is_not_a_symbol_table_in_english(copy, tmp_path):
    """The case of S16: a summary has a table | Fact | Label | Section |, and its translation | Sự kiện | Nhãn | Mục |
    was read as a symbol table, so Vietnamese had an appendix Notation that English did not have."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    for ch in ("01-parity", "02-odd-sums"):
        _sign(copy, f"content/Z0-even-and-odd/{ch}/summary.md")
    assert notation.collect(Book(copy, "vi").volume("Z0")) == []
    site = _site(copy, tmp_path)
    assert not (site / "read" / "z0" / "notation").exists() and not (site / "vi" / "read" / "z0" / "notation").exists()


def test_a_notation_page_only_in_english(copy, tmp_path):
    """When one language has a page that the other has not, the links to the other language go to its home page."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    _sign(copy, "content/Z0-even-and-odd/02-odd-sums/summary.md")
    rel = "i18n/vi/Z0-even-and-odd/01-parity/summary.md"
    text = open(os.path.join(copy, rel), encoding="utf-8").read()
    write(copy, rel, "\n".join(ln for ln in text.split("\n") if not ln.startswith("|")))     # no table
    site = _site(copy, tmp_path)
    assert not (site / "vi" / "read" / "z0" / "notation").exists()
    page = (site / "read" / "z0" / "notation" / "index.html").read_text(encoding="utf-8")
    assert '<a href="/vi/" hreflang="vi" lang="vi">' in page and "/vi/read/z0/notation/" not in page
    targets = _hreflang_targets(site)
    assert targets and all((site / t.lstrip("/") / "index.html").is_file() for _, t in targets)


# ---------------------------------------------------------------------------------------------- home.py
def test_the_vietnamese_home_page(tmp_path):
    """home.py puts a card for each volume on the shelf of its stage. The Vietnamese page also shows the volumes that
    are only in English yet, and each card links the same volume in the other language."""
    page = tmp_path / "index.html"
    shell = ("<head><!-- shelf:css --></head>\n<!-- shelf:books --><p>Đọc các tập</p><!-- /shelf:books -->\n"
             "<!-- shelf:next --><!-- /shelf:next -->\n")
    page.write_text(shell, encoding="utf-8")

    def vol(code, title, url, level, **kw):
        return {"code": code, "title": title, "url": url, "first": url + "preface/", "level": level,
                "level_name": level, "status": "Complete, 2 chapters",
                "cover_html": f'<span class="cover">{code}</span>',
                "files": {}, "written": [], **kw}
    en = {"lang": "en", "css": "/read/covers-1.css",
          "volumes": [vol("S1", "Numbers to 100", "/read/s1/", "elementary"),
                      vol("A1", "Linear Algebra", "/read/a1/", "undergraduate", files={"pdf": "https://x/A1.pdf"})],
          "next": [{"code": "A2", "title": "Advanced Linear Algebra", "shelf": "A", "level": "undergraduate"},
                   {"code": "S3", "title": "Multiplying", "shelf": "S", "level": "elementary", "cloth": "7B2D1F"},
                   {"code": "S4", "title": "Big", "shelf": "S", "level": "elementary", "cloth": "x;}"}]}
    vi = {"lang": "vi", "css": "/vi/read/covers-1.css",
          "volumes": [vol("S1", "Các số đến 100", "/vi/read/s1/", "elementary", status="Đủ 2 chương")], "next": []}
    (tmp_path / "en.json").write_text(json.dumps(en), encoding="utf-8")
    (tmp_path / "vi.json").write_text(json.dumps(vi), encoding="utf-8")
    subprocess.run([sys.executable, HOME_PY, str(page), str(tmp_path / "vi.json"), str(tmp_path / "en.json")],
                   check=True, capture_output=True)
    out = page.read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="/vi/read/covers-1.css">' in out and "Đọc các tập" not in out
    assert out.index('id="shelf-school"') < out.index("Các số đến 100") < out.index('id="shelf-university"')
    assert '<a href="/vi/read/s1/preface/">Đọc</a>' in out and "Đủ 2 chương" in out
    assert '<a href="/read/s1/" hreflang="en" lang="en">English</a>' in out
    # A1 is only in English: its title says so, it links the English reader, and it is not translated yet
    assert '<a href="/read/a1/" lang="en">Linear Algebra</a>' in out and "Chưa dịch" in out
    assert '<a href="/read/a1/preface/">Đọc bằng tiếng Anh</a>' in out
    assert '<a href="https://x/A1.pdf" lang="en">PDF</a>' in out
    # the volumes that come next, named in English
    assert '<li class="spine shelf-A"><span class="spine-code">A2</span><span class="spine-title" lang="en">' in out
    assert '<li class="spine shelf-S cloth-S3"><span class="spine-code">S3</span>' in out
    assert '<li class="spine shelf-S"><span class="spine-code">S4</span>' in out        # not a colour: no class
    assert "style=" not in out

    page.write_text(shell, encoding="utf-8")
    subprocess.run([sys.executable, HOME_PY, str(page), str(tmp_path / "en.json"), str(tmp_path / "vi.json")],
                   check=True, capture_output=True)
    out = page.read_text(encoding="utf-8")
    assert '<a href="/vi/read/s1/" hreflang="vi" lang="vi">Tiếng Việt</a>' in out
    assert '<span class="spine-title">Advanced Linear Algebra</span>' in out and "Chưa dịch" not in out


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_the_records_keep_the_alt_of_the_program(copy):
    """A picture of a figure with a decorator takes its alt from the program, in English and in Vietnamese, also
    when the drawing is current: the English picture of s5-parts-opening lost its alt in handbook #252, and each
    redraw then gave the Vietnamese one no alt (#86)."""
    write(copy, "figs/Z0/z0-alt.py", 'from mhb.figlib import figure\n\n\n'
          '@figure("z0-alt", size=(1, 1), alt="One dot.")\ndef alt(c):\n    c.point((0, 0))\n')
    write(copy, "i18n/vi/figs/Z0/z0-alt.yaml", '"dot": "chấm"\n')
    assert figs.run(copy, "Z0")[1] == []
    en = os.path.join(copy, "figs", "Z0", "z0-alt.svg")
    vi = os.path.join(copy, "figs", "Z0", "z0-alt.vi.svg")
    assert figs.read_record(en)["alt"] == "One dot."
    text = open(en, encoding="utf-8").read()
    open(en, "w", encoding="utf-8").write(text.replace(', "alt": "One dot."', ""))     # the picture lost its alt
    assert "alt" not in figs.read_record(en)
    assert figs.run(copy, "Z0", lang="vi")[1] == []
    assert figs.read_record(vi)["alt"] == "One dot."
    assert figs.run(copy, "Z0") == (0, [])                       # nothing to draw, but the record is written again
    assert figs.read_record(en)["alt"] == "One dot."


# ---------------------------------------------------------------------------------------------- the alt of a language
ALT2 = ('from mhb.figlib import figure\n\n\n'
        '@figure("z0-alt", size=(1, 1), alt="One dot.")\ndef alt(c):\n    c.point((0, 0))\n\n\n'
        '@figure("z0-alt2", size=(1, 1), alt="Two dots.")\ndef alt2(c):\n    c.point((0, 0))\n    c.point((1, 0))\n')


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_the_record_of_a_language_takes_the_alt_of_its_sidecar(copy):
    """The map alt: of a sidecar gives the alt of the record of the picture of the language; a figure that is not in
    it keeps the English alt. A new alt changes the record, not the drawing."""
    write(copy, "figs/Z0/z0-alt.py", ALT2)
    side = "i18n/vi/figs/Z0/z0-alt.yaml"
    write(copy, side, '"dot": "chấm"\nalt:\n  z0-alt: "Một chấm."\n')
    assert figs.run(copy, "Z0")[1] == [] and figs.run(copy, "Z0", lang="vi")[1] == []
    rec = {n: figs.read_record(os.path.join(copy, "figs", "Z0", n + ".vi.svg")) for n in ("z0-alt", "z0-alt2")}
    assert rec["z0-alt"]["alt"] == "Một chấm." and rec["z0-alt2"]["alt"] == "Two dots."
    assert figs.figure_alt(copy, "Z0", "z0-alt", "vi") == "Một chấm."
    assert figs.figure_alt(copy, "Z0", "z0-alt2", "vi") == "Two dots."
    assert figs.figure_alt(copy, "Z0", "z0-alt") == "One dot."
    p = next(x for x in figs.programs(copy, "Z0") if x.name == "z0-alt")
    before = figs.lang_stamp(p, os.path.join(copy, side))
    write(copy, side, '"dot": "chấm"\nalt:\n  z0-alt: "Một chấm đen."\n')
    assert figs.lang_stamp(p, os.path.join(copy, side)) == before
    assert figs.run(copy, "Z0", lang="vi") == (0, [])           # nothing drawn, the record is new
    assert figs.read_record(os.path.join(copy, "figs", "Z0", "z0-alt.vi.svg"))["alt"] == "Một chấm đen."
    write(copy, side, '"dot": "chấm"\n"more": "thêm"\nalt:\n  z0-alt: "Một chấm đen."\n')
    assert figs.lang_stamp(p, os.path.join(copy, side)) != before      # a label: drawn again


ONLY_ALT = 'alt:\n  z0-pairs: "Bảy chấm, \\"ba\\" cặp <1> & một chấm $x$."\n'


@pytest.mark.skipif(not TOOLS, reason="needs pandoc and tectonic")
def test_a_sidecar_with_only_alt_draws_no_picture(copy, tmp_path):
    """A sidecar with no label, only alt:, draws no second picture: the Vietnamese page shows the English picture,
    with the Vietnamese alt as the aria-label, escaped, and with no <title>. A figure of a file with no translation
    keeps the English alt."""
    assert figs.run(copy, "Z0", lang="vi")[1] == []
    assert os.path.exists(os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg"))
    write(copy, SIDE, ONLY_ALT)
    assert figs.run(copy, "Z0", lang="vi")[1] == []
    assert not os.path.exists(os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg"))      # removed
    assert not os.path.exists(os.path.join(copy, ".cache", "figs", "Z0", "z0-pairs.vi.svg"))
    assert i006(copy) == ["figure z0-pairs: 1 label with no vi entry: “left over”"]      # and no picture is missing
    assert [d for d in check(Book(copy, "vi")) if d.code == "I007"] == []
    site = _vi_site(copy, tmp_path)

    def svg(folder, name):
        text = "".join(p.read_text(encoding="utf-8") for p in folder.rglob("index.html"))
        return re.search(r'<svg [^>]*data-fig="' + name + '".*?</svg>', text, flags=re.S).group(0)
    vi = svg(site / "vi" / "read" / "z0", "z0-pairs")
    assert 'aria-label="Bảy chấm, &quot;ba&quot; cặp &lt;1&gt; &amp; một chấm $x$."' in vi and "<title" not in vi
    assert vi.split(">", 1)[1] == svg(site / "read" / "z0", "z0-pairs").split(">", 1)[1]    # the English picture
    assert "Bảy" not in svg(site / "read" / "z0", "z0-pairs")                                 # English: the caption
    gnomons = svg(site / "vi" / "read" / "z0", "z0-gnomons")       # in a file with no translation: English
    assert gnomons.split(">", 1)[0] == svg(site / "read" / "z0", "z0-gnomons").split(">", 1)[0]


def test_an_unknown_figure_in_alt_is_a_fault(copy):
    write(copy, SIDE, '"left over": "còn thừa"\nalt:\n  z0-pairs: "Bảy chấm."\n  z0-nope: "x"\n')
    d = [x for x in check(Book(copy, "vi")) if x.code == "I007"]
    assert [(x.level, x.path, x.line) for x in d] == [("fault", SIDE, 4)] and "z0-nope" in d[0].msg
    write(copy, SIDE, '"left over": "còn thừa"\nalt:\n  z0-pairs:\n    a: b\n')
    d = [x for x in check(Book(copy, "vi")) if x.code == "I007"]
    assert len(d) == 1 and d[0].line == 3 and "no text" in d[0].msg
    write(copy, SIDE, '"left over": "còn thừa"\nalt:\n  z0-pairs: "Bảy chấm."\n')
    assert [x for x in check(Book(copy, "vi")) if x.code in ("I006", "I007")] == []


def test_an_edit_of_a_vi_alt_rebuilds_only_the_vi_books(copy):
    """The alt that a translated book reads from a sidecar is in its Markdown, so in the key of its books and of its
    pages (volume_key, reader.pandoc); the English books keep theirs."""
    from mhb.__main__ import volume_key

    def keys():
        out = {}
        for lang in ("en", "vi"):
            b = Book(copy, lang)
            v = b.volume("Z0")
            md = b.markdown(v)[0]
            out[lang] = (volume_key(b, v, md, {"pdf", "epub"}), md)
        return out
    write(copy, SIDE, '"left over": "còn thừa"\nalt:\n  z0-pairs: "Bảy chấm & \\"ba\\" cặp."\n')
    one = keys()
    assert re.search(r'name="z0-pairs" width="[\d.]+" alt="Bảy chấm &amp; &quot;ba&quot; cặp."\}', one["vi"][1])
    assert "Bảy" not in one["en"][1]
    write(copy, SIDE, '"left over": "còn thừa"\nalt:\n  z0-pairs: "Bảy chấm thành ba cặp."\n')
    two = keys()
    assert two["vi"][0] != one["vi"][0] and two["en"] == one["en"]


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_the_epub_and_the_site_take_the_alt_of_the_figure():
    from mhb.paths import asset
    md = ('::: {#fig-a .mhbfig num="1.1" word="Figure" pdf="a.pdf" svg="a.svg" name="a" width="0.8" '
          'alt="Dots &amp; &quot;pairs&quot; &lt;3"}\nThe caption $x$.\n:::\n\n'
          '::: {#fig-b .mhbfig num="1.2" word="Figure" pdf="b.pdf" svg="b.svg" name="b" width="0.8"}\nPlain caption.\n'
          ':::\n')

    def run(lua):
        return subprocess.run(["pandoc", "-f", "markdown", "-t", "html5", "--lua-filter", asset("filters", lua)],
                              input=md, capture_output=True, text=True, check=True).stdout
    epub = run("mhb.lua")
    assert 'src="a.svg"' in epub and 'alt="Dots &amp; &quot;pairs&quot; &lt;3"' in epub
    assert re.search(r'<img src="b.svg" [^>]*alt="Plain caption."', epub)
    site = run("site.lua")
    assert '<img src="a.svg" data-fig="a" alt="Dots &amp; &quot;pairs&quot; &lt;3">' in site
    assert '<img src="b.svg" data-fig="b" alt="">' in site          # with no alt, reader.describe() gives the caption
    from mhb.reader import describe
    assert '<img src="b.svg" data-fig="b" alt="Plain caption.">' in describe(site)
    assert '<img src="a.svg" data-fig="a" alt="Dots &amp; &quot;pairs&quot; &lt;3">' in describe(site)


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_the_epub_says_the_formulas_of_a_caption_as_plain_text():
    from mhb.epub import figure_math
    from mhb.paths import asset
    md = ('::: {#fig-a .mhbfig num="1.1" word="Figure" pdf="a.pdf" svg="a.svg" name="a" width="0.8"}\n'
          'The map $z \\mapsto z^3$ on $|z|=1$, with $\\frac{2\\pi}{3}$, $a \\ne b$ and "$x$" & co.\n:::\n\n'
          '::: {#fig-b .mhbfig num="1.2" word="Figure" pdf="b.pdf" svg="b.svg" name="b" width="0.8" alt="Dots"}\n'
          'The caption $x$.\n:::\n')
    src = figure_math(md)
    assert 'alt-math="z &#92;mapsto z^3\ue000z ↦ z³\ue001' in src
    assert 'alt="Dots"}' in src and src.count("alt-math") == 1
    html = subprocess.run(["pandoc", "-f", "markdown", "-t", "html5", "--mathml", "--lua-filter",
                           asset("filters", "mhb.lua")], input=src, capture_output=True, text=True, check=True).stdout
    assert re.search(r'<img src="a.svg" [^>]*alt="The map z ↦ z³ on \|z\|=1, with 2π/3, a ≠ b and “x” &amp; co."', html)
    assert "<math" in html and "alt-math" not in html
    assert re.search(r'<img src="b.svg" [^>]*alt="Dots"', html)


# ---------------------------------------------------------------------------------------------- the guide of a volume
GUIDE_FILES = {
    "00-front/01-z0-how-to-use.md": "How to use this book",
    "00-front/02-z0-are-you-ready.md": "Are you ready?",
    "99-back/01-z0-answers.md": "Answers to the test",
    "99-back/02-z0-milestone-answers.md": "Answers to the milestone check",
    "99-back/where-next.md": "Where next",
}


def _rules(text: str) -> list[tuple[re.Pattern, str]]:
    """The rules of _redirects as the host reads them (the asset worker of Cloudflare, workers-shared): a placeholder
    :name is one part of a path, up to the next slash, and a static rule after a dynamic one counts as dynamic."""
    out, dynamic = [], False
    for ln in text.splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        old, new, status = ln.split()
        assert status == "301"
        has = bool(re.search(r":[A-Za-z]\w*|\*", old))
        assert has or not dynamic, f"a static rule after a dynamic one: {ln}"
        dynamic = dynamic or has
        rx = re.sub(r":([A-Za-z]\w*)", r"(?P<\1>[^/]+)", re.escape(old).replace(r"\:", ":"))
        out.append((re.compile(f"^{rx}$"), new))
    return out


def _to(rules, path: str) -> str | None:
    for rx, new in rules:
        m = rx.match(path)
        if m:
            for k, val in m.groupdict().items():
                new = new.replace(f":{k}", val)
            return new
    return None


def test_the_files_of_the_guide_share_one_page(copy, tmp_path):
    """How to use the book, the test, its answers and where next are on the page of the first of them, in each
    language, and so is the index on the page of the notation; the contents list each at its place, the pager skips
    them, and the old URLs go to their anchors."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    vol = os.path.join(copy, "content", "Z0-even-and-odd")
    for rel, title in GUIDE_FILES.items():
        body = f"## Part of {title.lower()}\n\nThe text of {title.lower()}."
        if rel.endswith("01-z0-answers.md"):
            body += " These are the answers to @sec:z0-are-you-ready."
        write(copy, os.path.join(vol, rel), f"---\ntitle: {title}\n---\n\n{body}\n")
    site = _site(copy, tmp_path)
    for prefix in ("/read/", "/vi/read/"):
        read = site / prefix.strip("/")
        names = sorted(p.parent.relative_to(read).as_posix() for p in (read / "z0").rglob("index.html"))
        assert "z0/z0-how-to-use" in names and "z0/z0-milestone-answers" in names and "z0/preface" in names
        assert not {"z0/z0-are-you-ready", "z0/z0-answers", "z0/where-next", "z0/index"} & set(names)
        assert "z0/notation" in names
        nt = (read / "z0" / "notation" / "index.html").read_text(encoding="utf-8")
        nt = nt[nt.index("<main"):nt.index("</main>")]
        assert len(re.findall(r"<h1\b", nt)) == 1 and nt.index('id="notation"') < nt.index('id="index"')
        assert re.search(r'<h2[^>]* id="index"', nt)
        p = (read / "z0" / "z0-how-to-use" / "index.html").read_text(encoding="utf-8")
        main_ = p[p.index("<main"):p.index("</main>")]
        # one h1, and each other file is an h2 with its anchor, in the order of the volume
        assert len(re.findall(r"<h1\b", main_)) == 1
        at = [main_.index(f'id="{i}"') for i in ("sec-z0-how-to-use", "sec-z0-are-you-ready", "sec-z0-answers",
                                                  "sec-where-next")]
        assert at == sorted(at)
        assert re.search(r'<h2[^>]* id="sec-z0-are-you-ready"', main_) and re.search(r'<h3[^>]*>Part of are you', main_)
        assert 'href="#sec-z0-are-you-ready"' in main_              # the link of the answers stays on the page
        ids = re.findall(r'\sid="([^"]+)"', main_)
        assert len(ids) == len(set(ids))
        # the contents of the volume: each file at its place, the moved ones with the link to their anchor
        vp = (read / "z0" / "index.html").read_text(encoding="utf-8")
        toc = vp[vp.index('class="toc-list"'):vp.index("</main>")]
        hrefs = [h for h in re.findall(r'href="([^"]+)"', toc) if "/z0/" in h]
        u = f"{prefix}z0/"
        want = [f"{u}z0-how-to-use/", f"{u}z0-how-to-use/#sec-z0-are-you-ready", f"{u}preface/", f"{u}parity/",
                f"{u}odd-sums/", f"{u}z0-how-to-use/#sec-z0-answers", f"{u}z0-milestone-answers/",
                f"{u}table-of-squares/", f"{u}z0-how-to-use/#sec-where-next", f"{u}notation/", f"{u}notation/#index"]
        assert [h for h in hrefs if h in want] == want
        # the pager: the volume page, then the guide, then the preface; the last chapter, then the milestone answers
        assert re.search(rf'class="next" rel="next" href="{u}z0-how-to-use/"', vp)
        assert re.search(rf'class="next" rel="next" href="{u}preface/"', p)
        last = (read / "z0" / "odd-sums" / "index.html").read_text(encoding="utf-8")
        assert re.search(rf'class="next" rel="next" href="{u}z0-milestone-answers/"', last)
        # the same page in the other language
        other = "/vi/read/" if prefix == "/read/" else "/read/"
        assert f'hreflang="{"vi" if other == "/vi/read/" else "en"}" href="https://math3.tamnd.com{other}' \
               f'z0/z0-how-to-use/"' in p
    # the old URLs go to the anchors; no page that exists is behind a rule
    text = (site / "_redirects").read_text(encoding="utf-8")
    rules = _rules(text)
    for prefix in ("/read/", "/vi/read/"):
        u = f"{prefix}z0/"
        assert _to(rules, f"{u}z0-are-you-ready/") == f"{u}z0-how-to-use/#sec-z0-are-you-ready"
        assert _to(rules, f"{u}z0-answers/") == f"{u}z0-how-to-use/#sec-z0-answers"
        assert _to(rules, f"{u}where-next/") == f"{u}z0-how-to-use/#sec-where-next"
        assert _to(rules, f"{u}index/") == f"{u}notation/#index"
        assert _to(rules, f"{u}parity/summary/") == f"{u}parity/#summary"
        read = site / prefix.strip("/")
        for f in read.rglob("index.html"):
            rel = f.parent.relative_to(read).as_posix()
            assert _to(rules, prefix if rel == "." else f"{prefix}{rel}/") is None, rel
    assert len([r for r in text.splitlines() if r.startswith("/") and ":" not in r.split()[0]]) == 8
    # the cover of the Vietnamese volume is the English picture (only the note at its top names the volume): one file
    en_cover = (site / "read" / "z0" / "cover.svg").read_text(encoding="utf-8")
    assert "The cover of Z0 Even and Odd" in en_cover and not (site / "vi" / "read" / "z0" / "cover.svg").exists()
    assert '<img src="/read/z0/cover.svg"' in (site / "vi" / "read" / "z0" / "index.html").read_text(encoding="utf-8")
    vols = json.loads((site / "vi" / "read" / "volumes.json").read_text(encoding="utf-8"))["volumes"]
    assert [x["cover"] for x in vols] == ["/read/z0/cover.svg"]
    assert reader.cover_file(en_cover.replace("<polyline", "<polygon"), Book(copy, "vi").volume("Z0"), "/vi/read/z0/",
                             str(site / "vi" / "read"), "/vi/read/", (str(site / "read"), "/read/")) \
        == "/vi/read/z0/cover.svg"          # another picture is a file of its own


def test_a_group_over_the_limit_keeps_its_pages(copy, tmp_path, monkeypatch):
    """A group of joint() with more HTML than JOIN_MOST keeps a page for each part, with no redirect, in each
    language; and the build stops when _redirects would have more static rules than STATIC_RULES."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    vol = os.path.join(copy, "content", "Z0-even-and-odd")
    for rel, title in GUIDE_FILES.items():
        write(copy, os.path.join(vol, rel), f"---\ntitle: {title}\n---\n\nThe text of {title.lower()}.\n")
    monkeypatch.setattr(reader, "JOIN_MOST", 10)
    site = _site(copy, tmp_path)
    for prefix in ("/read/", "/vi/read/"):
        read = site / prefix.strip("/")
        names = {p.parent.relative_to(read).as_posix() for p in (read / "z0").rglob("index.html")}
        assert {"z0/z0-how-to-use", "z0/z0-are-you-ready", "z0/z0-answers", "z0/where-next", "z0/notation",
                "z0/index"} <= names
    text = (site / "_redirects").read_text(encoding="utf-8")
    assert not [r for r in text.splitlines() if r.startswith("/") and ":" not in r.split()[0]]
    moved = [(f"/read/x{i}/index/", f"/read/x{i}/notation/#index") for i in range(reader.STATIC_RULES + 1)]
    with pytest.raises(reader.Fault, match="1901 static rules"):
        reader.redirects(["/read/"], moved)
    assert reader.redirects(["/read/"], moved[:-1]).count(" 301\n") == reader.STATIC_RULES + len(reader.FOLDED)


def test_a_picture_of_the_language_that_is_not_drawn_comes_from_beside_the_program(copy):
    """A Vietnamese picture that the cache does not have (its draw failed) is the committed figs/<code>/<name>.vi.svg
    in the Markdown of the volume (the web and the EPUB) and in the reader, not the English picture. The cache wins
    when it has one, and the English picture is taken only when the language has none."""
    book = Book(copy, "vi")
    v = book.volume("Z0")
    cache = book.figdir(v)
    committed = os.path.join(copy, "figs", "Z0", "z0-pairs.vi.svg")
    assert os.path.exists(committed) and not os.path.exists(os.path.join(cache, "z0-pairs.vi.svg"))
    assert reader.figure_file(book, v, "z0-pairs", ".vi") == committed
    assert f'svg="{committed}"' in book.markdown(v)[0]
    assert f'pdf="{os.path.join(cache, "z0-pairs.pdf")}"' in book.markdown(v)[0]      # LaTeX takes no SVG

    os.makedirs(cache, exist_ok=True)
    for e in (".pdf", ".svg"):
        write(copy, f".cache/figs/Z0/z0-pairs.vi{e}", "drawn")
    book = Book(copy, "vi")
    assert reader.figure_file(book, v, "z0-pairs", ".vi") == os.path.join(cache, "z0-pairs.vi.svg")
    md = book.markdown(book.volume("Z0"))[0]
    assert f'svg="{os.path.join(cache, "z0-pairs.vi.svg")}"' in md
    assert f'pdf="{os.path.join(cache, "z0-pairs.vi.pdf")}"' in md

    for p in (committed, os.path.join(cache, "z0-pairs.vi.svg"), os.path.join(cache, "z0-pairs.vi.pdf")):
        os.remove(p)
    assert reader.figure_file(book, v, "z0-pairs", ".vi") == os.path.join(copy, "figs", "Z0", "z0-pairs.svg")
    assert reader.figure_file(book, v, "z0-pairs") == os.path.join(copy, "figs", "Z0", "z0-pairs.svg")


def test_draw_figures_gives_back_the_pictures_of_a_language_that_failed(copy, monkeypatch, capsys):
    from mhb import website

    calls = []

    def run(root, code="all", **k):
        calls.append(k.get("lang", ""))
        return (3, ["Z0/z0-pairs"] if k.get("lang") else ["Z0/z0-gnomons"])

    monkeypatch.setattr(figs, "run", run)
    assert website.draw_figures(copy, [SimpleNamespace(tag="vi")]) == ["vi: Z0/z0-pairs"]   # English keeps its own
    assert calls == ["", "vi"]
    err = capsys.readouterr().err
    assert "3 figures drawn, 1 failed" in err and "3 figures drawn with the labels of vi, 1 failed" in err
    monkeypatch.setattr(figs, "run", lambda root, code="all", **k: (0, []))
    assert website.draw_figures(copy, [SimpleNamespace(tag="vi")]) == []


def test_the_pages_fail_when_a_picture_of_a_language_fails_to_draw(copy, tmp_path, monkeypatch, capsys):
    """`mhb site sync` (and so `mhb publish`) does not deploy pages whose picture of a language did not draw; the
    page shows the committed picture of the language meanwhile, not the English one."""
    from mhb import website

    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    s = tmp_path / "site"
    (s / "shell" / "layout").mkdir(parents=True)
    (s / "shell" / "layout" / "page.html").write_text('<html lang="{{lang}}"><main>{{body}}</main></html>\n')
    monkeypatch.setattr(website, "draw_figures", lambda root, langs: ["vi: Z0/z0-pairs"])
    assert website.write_pages(copy, str(s), downloads="no", draw=True) == 1
    assert "1 pictures with the labels of a language failed to draw" in capsys.readouterr().err

    def box(svg: str) -> str:
        return re.search(r'viewBox="([^"]+)"', svg).group(1)

    def shown(*parts: str) -> str:      # the viewBox of the picture z0-pairs in the page
        page = (s / "site").joinpath(*parts, "read", "z0", "parity", "index.html").read_text(encoding="utf-8")
        return re.search(r'<svg [^>]*viewBox="([^"]+)"[^>]*data-fig="z0-pairs"', page).group(1)

    vi, en = (open(os.path.join(copy, "figs", "Z0", f"z0-pairs{x}.svg"), encoding="utf-8").read() for x in (".vi", ""))
    assert box(vi) != box(en)
    assert shown("vi") == box(vi) and shown() == box(en)       # the committed Vietnamese picture, not the English one
    monkeypatch.setattr(website, "draw_figures", lambda root, langs: [])
    assert website.write_pages(copy, str(s), downloads="no", draw=True) == 0
