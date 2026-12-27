"""A line, a list item, a quote or a definition whose text starts with a citation and a colon, as
"- [@marker2002, Section 3.1]: quantifier elimination". md.py writes the citation as [[Marker 2002](#ref-...), Section
3.1], and pandoc read that and the colon as a link reference definition: the item printed empty, and another citation
with the same text became a link to the text (F8 notes, the site step of v0.1.63). The converter escapes the colon,
S018 finds the text, and the reader finds an empty list item of a page."""

import os
import re
import shutil
import subprocess
import zipfile

import pytest
from conftest import translate

from mhb import check as check_mod
from mhb import lists, md, reader
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
NOTES = ("\nThe two books of Euclid [@euclid300].\n\n"
         "- [@euclid300, Book VII]: the numbers as lengths.\n"
         "- [@euclid300]: the whole work, in one volume.\n\n"
         "> [@euclid300]: a line of a quote.\n\n"
         "See [@euclid300, Book VII] and [@euclid300] again.\n\n"
         "In a line [@euclid300]: the colon stays.\n")

needs_pandoc = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")


def with_notes(handbook) -> str:
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write(NOTES)
    return root


def old_cite(monkeypatch):
    """The converter of mhb 0.2.52, which did not escape the colon after a citation."""
    real = md.Converter._cite
    monkeypatch.setattr(md.Converter, "_cite", lambda self, m, i, plain=False: real(self, m, i, plain).rstrip("\\"))


def pandoc(fmt: str, text: str, tmp_path=None) -> str:
    """The output of pandoc with the reader of the site, the PDF and the EPUB; for epub3, the text of its pages."""
    cmd = ["pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", fmt, "--wrap=none"]
    if fmt != "epub3":
        return subprocess.run(cmd, input=text, capture_output=True, text=True, check=True).stdout
    out = os.path.join(tmp_path, "t.epub")
    subprocess.run([*cmd, "-o", out], input=text, capture_output=True, text=True, check=True)
    with zipfile.ZipFile(out) as z:
        return "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))


def volume_md(root: str) -> str:
    book = Book(root)
    return book.markdown(book.volume("Y1"))[0]


def test_the_converter_escapes_the_colon_after_a_citation(handbook):
    out = volume_md(with_notes(handbook))
    assert "- [[Euclid" in out and re.search(r"^- \[\[Euclid[^\n]*, Book VII\]\\: the numbers", out, re.M)
    assert re.search(r"^> \[\[Euclid[^\n]*\]\\: a line of a quote", out, re.M)
    assert re.search(r"\[\[Euclid[^\n]*\] again", out)       # no colon: as before
    assert re.search(r"^In a line \[\[Euclid[^\n\\]*\]: the colon stays", out, re.M)    # not at the start: as before
    assert "[@euclid300" not in out


@needs_pandoc
@pytest.mark.parametrize("fmt", ["html5", "latex", "epub3"])
def test_the_page_the_pdf_and_the_epub_print_the_items(handbook, fmt, monkeypatch, tmp_path):
    """All three read the same Markdown with the same reader of pandoc, so all three lost the items."""
    root = with_notes(handbook)
    body = pandoc(fmt, volume_md(root), tmp_path)
    for words in ("the numbers as lengths", "the whole work, in one volume", "a line of a quote",
                  "the colon stays"):
        assert words in body
    assert not re.search(r"<li>\s*</li>", body) and "%20" not in body
    old_cite(monkeypatch)
    old = pandoc(fmt, volume_md(root), tmp_path)
    assert "the numbers as lengths" not in old and "the whole work" not in old


# the line, and the column of S018 (0 for none)
LINES = [
    ("- [@marker2002, Section 3.1]: quantifier elimination", 3),
    ("* [@marker2002]: lectures", 3),
    ("+ [@a; @b]: two works", 3),
    ("1. [@marker2002]: lectures", 4),
    ("   2) [@marker2002]: lectures", 7),
    ("> [@marker2002]: a quote", 3),
    (">[@marker2002]: a quote", 2),
    ("> - [@marker2002]: an item of a quote", 5),
    (": [@marker2002]: a definition", 3),
    ("[@marker2002]: a line", 1),
    ("- Lectures [@marker2002]: words first", 0),
    ("- [@marker2002] lectures: no colon after it", 0),
    ("- [@marker2002] : a space before the colon", 0),
    ("- [@marker2002]", 0),
    ("- [see @marker2002]: no citation of the form", 0),
    ("The text [@marker2002]: in a line", 0),
]


@pytest.mark.parametrize("line, col", LINES)
def test_s018_finds_a_citation_and_a_colon_at_the_start(line, col):
    got = [(f.line, f.col, f.code) for f in lists.check("Text.\n\n" + line + "\n")]
    assert got == ([(3, col, "S018")] if col else [])


def test_s018_reads_no_code_and_no_display():
    assert lists.check("```text\n- [@a]: x\n```\n\n$$\n[@a]: x\n$$\n") == []


def test_the_message_and_the_hint():
    (f,) = lists.check("- [@marker2002, Section 3.1]: quantifier elimination\n")
    assert "[@marker2002, Section 3.1]: at the start of a line" in f.message and "link reference" in f.message
    assert f.hint.endswith('"Quantifier elimination in a graduate text [@marker2002, Section 3.1]."')


def test_mhb_check_gives_s018_in_english_and_in_a_translation(handbook):
    root = with_notes(handbook)
    n = len(open(os.path.join(root, SETS), encoding="utf-8").read().split("\n"))
    got = [(d.path, d.line, d.level) for d in check(Book(root)) if d.code == "S018"]
    assert got == [(SETS, n - 8, "fault"), (SETS, n - 7, "fault"), (SETS, n - 5, "fault")]
    p = translate(root, "01-sets.md", "Y1")[0]
    got = [(d.path, d.level) for d in check(Book(root, "vi")) if d.code == "S018"]
    assert got == [(os.path.relpath(p, root), "fault")] * 3


def test_the_reader_finds_an_empty_list_item():
    full = reader.Part("s", "section", "s", source="content/Y1/01-a/01-s.md", html="<ul>\n<li>one</li>\n</ul>")
    one = reader.Part("t", "section", "t", source="content/Y1/01-a/02-t.md", html="<ul>\n<li>a</li>\n<li></li>\n</ul>")
    two = reader.Part("u", "section", "u", source="content/Y1/01-a/notes.md", html="<ol><li> </li><li>\n</li></ol>")
    assert reader.empty_items("Y1", [full]) == []
    got = reader.empty_items("Y1", [full, one, two])
    assert got == ["Y1: 1 list item of content/Y1/01-a/02-t.md prints empty",
                   "Y1: 2 list items of content/Y1/01-a/notes.md print empty"]
    assert [check_mod.EMPTY_ITEM.match(f).group(1) for f in got] == ["content/Y1/01-a/02-t.md",
                                                                      "content/Y1/01-a/notes.md"]


@needs_pandoc
def test_the_dry_run_of_the_reader_finds_the_empty_items_of_mhb_0_2_52(handbook, monkeypatch, tmp_path):
    """With the converter of mhb 0.2.52 the page of the notes has two empty items, and the check gives P001 at the
    file; with this one the page prints them, and the only fault is S018."""
    from mhb import texcheck
    monkeypatch.delenv("MHB_NO_WEB", raising=False)
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)
    root = with_notes(handbook)

    def p001(store: str) -> list:
        monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / store))
        return [(d.path, d.msg, d.hint) for d in check(Book(root), None, web_pages=True)
                if d.code == "P001" and "print" in d.msg and "empty" in d.msg]

    assert p001("new") == []
    old_cite(monkeypatch)
    ((path, msg, hint),) = p001("old")
    assert path == SETS and msg.endswith(f"2 list items of {SETS} print empty")
    assert "S018" in hint
