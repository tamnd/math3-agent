"""Figure captions that pandoc reads as a list ("(a) ...", "(i) ...", "1. ...", "A.  ...", "a) ...") or as more than one
paragraph: the site (filters/site.lua), the PDF and the EPUB (filters/mhb.lua) print the label as it is written and the
whole text. Up to mhb 0.2.50 the site printed an empty caption for each of them (958 English figures)."""
import html as htmllib
import re
import shutil
import subprocess

import pytest

from mhb import latex, reader
from mhb.paths import asset

pytestmark = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")

CASES = [
    ("(a) The grid. (b) The image.", "(a) The grid. (b) The image."),
    ("(a) Left.\n(b) Right on a line of its own.", "(a) Left. (b) Right on a line of its own."),
    ("(c) The third part. (d) The fourth.", "(c) The third part. (d) The fourth."),
    ("(i) One. (ii) Two.", "(i) One. (ii) Two."),
    ("(i) One.\n(ii) Two.\n(iii) Three.\n(iv) Four.", "(i) One. (ii) Two. (iii) Three. (iv) Four."),
    ("(x) The axis. (y) The other.", "(x) The axis. (y) The other."),
    ("1. The first step.", "1. The first step."),
    ("A.  The upper case.", "A. The upper case."),
    ("a) With one paren.", "a) With one paren."),
    ("The first paragraph.\n\nThe second paragraph.", "The first paragraph. The second paragraph."),
    ("(a) A list,\n\nthen a paragraph.", "(a) A list, then a paragraph."),
    ("A plain caption with $x^2$.", "A plain caption with"),
]


def once(body: str, want: str) -> bool:
    """The label of a caption that starts with one is in the text once."""
    label = want.split(" ", 1)[0]
    return not re.fullmatch(r"\(?[a-zA-Z0-9]+[.)]", label) or body.count(label) == 1


def figure_md(caption: str) -> str:
    return ('::: {#fig-t .mhbfig num="2.1" word="Figure" pdf="t.pdf" svg="t.svg" name="t" width="0.5"}\n'
            f"{caption}\n:::\n")


def site_html(md: str) -> str:
    return subprocess.run(["pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", "html", "--lua-filter",
                           asset("filters", "site.lua")], input=md, capture_output=True, text=True, check=True).stdout


def epub_html(md: str) -> str:
    return subprocess.run(["pandoc", "-f", "markdown-auto_identifiers", "-t", "html", "--lua-filter",
                           asset("filters", "mhb.lua")], input=md, capture_output=True, text=True, check=True).stdout


def text(s: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).replace(" .", ".").strip()


def caption_text(s: str) -> str:
    """The text of a caption without its number."""
    t = text(s)
    assert t.startswith("Figure 2.1. "), t
    return t.removeprefix("Figure 2.1. ")


@pytest.mark.parametrize(("caption", "want"), CASES)
def test_the_site_prints_the_label_and_the_whole_caption(caption, want):
    out = site_html(figure_md(caption))
    cap = re.search(r"<figcaption>(.*?)</figcaption>", out, re.S).group(1)
    assert caption_text(cap).startswith(want)
    assert once(caption_text(cap), want)
    assert "<ol" not in out and "<li" not in out


@pytest.mark.parametrize(("caption", "want"), CASES)
def test_the_pdf_prints_the_label_and_the_whole_caption(caption, want):
    tex = latex.pandoc_latex(figure_md(caption))
    m = re.search(r"\\mhbfig\[0\.5\]\{t\.pdf\}\{2\.1\}\{(.*)\}\{fig-t\}", tex, re.S)
    assert m, tex
    body = re.sub(r"\s+", " ", m.group(1))
    assert want in body
    assert once(body, want)
    assert r"\begin{enumerate}" not in tex


@pytest.mark.parametrize(("caption", "want"), CASES)
def test_the_epub_prints_the_label_and_the_whole_caption(caption, want):
    out = epub_html(figure_md(caption))
    cap = re.search(r'<div class="caption">(.*?)</div>', out, re.S).group(1)
    assert caption_text(cap).startswith(want)
    assert once(caption_text(cap), want)
    assert "<ol" not in out


def test_a_box_title_that_reads_as_a_list_keeps_its_label():
    md = '::: {#b .box .pitfall latex-env="mhbpitfall" title="(a) The first case"}\nText.\n:::\n'
    assert "(a) The first case" in text(site_html(md))
    assert "(a) The first case" in latex.pandoc_latex(md)


def test_the_reader_finds_an_empty_caption():
    text = site_html(figure_md("(a) Some text."))
    full = reader.Part("s", "section", "s", source="content/Y1/01-a/01-s.md", html=text)
    empty = reader.Part("t", "section", "t", source="content/Y1/01-a/02-t.md", html=site_html(figure_md("")))
    assert reader.empty_captions("Y1", [full]) == []
    assert reader.empty_captions("Y1", [full, empty]) == [
        "Y1: the figure fig-t of content/Y1/01-a/02-t.md has an empty caption"]


def test_the_check_points_an_empty_caption_at_its_file():
    from mhb import check
    m = check.EMPTY_CAPTION.match("Y1: the figure fig-t of content/Y1/01-a/02-t.md has an empty caption")
    assert m and m.group(1) == "content/Y1/01-a/02-t.md"
