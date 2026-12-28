"""A term in bold inside a concept reference, as [[derandomization|**Derandomization**]] (D14, T3, G12). The anchor of
the index went before the bold, inside the reference, and _CONCEPT does not read a reference with a bracket in its
text: up to mhb 0.2.53 the page, the PDF and the EPUB printed [[derandomization|Derandomization]] as it was written.
The anchor now goes before the [[, and the reader finds a reference that prints as written."""

import os
import re
import shutil
import subprocess
import zipfile

import pytest
from conftest import translate

from mhb import check as check_mod
from mhb import md, reader
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
LINES = ("\nThe [[set|**sets**]] of this line are bold, and so is [[set|a **set** of two]].\n\n"
         "Code `[[set|**set**]]` and math $[[a, b]]$ stay, beside a **set**.\n\n"
         "```text\n[[set|**set**]] in a block\n```\n")

needs_pandoc = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")


def with_lines(handbook, lang: str = "en") -> tuple[str, str]:
    """A handbook with the lines in the section on sets, in English and, for vi, in a draft translation: the root
    and the file of the lines."""
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write(LINES)
    if lang == "en":
        return root, SETS
    (p,) = translate(root, "01-sets.md", "Y1")
    return root, os.path.relpath(p, root)


def volume_md(root: str, lang: str = "en") -> str:
    book = Book(root) if lang == "en" else Book(root, lang)
    return book.markdown(book.volume("Y1"))[0]


def old_anchor(monkeypatch):
    """The converter of mhb 0.2.53, which put the anchor of a term inside the reference around it."""
    monkeypatch.setattr(md, "_concept_spans", lambda ln: [])


def pandoc(fmt: str, text: str, tmp_path) -> str:
    """The output of pandoc with the reader of the site, the PDF and the EPUB; for epub3, the text of its pages."""
    cmd = ["pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", fmt, "--wrap=none"]
    if fmt != "epub3":
        return subprocess.run(cmd, input=text, capture_output=True, text=True, check=True).stdout
    out = os.path.join(tmp_path, "t.epub")
    subprocess.run([*cmd, "-o", out], input=text, capture_output=True, text=True, check=True)
    with zipfile.ZipFile(out) as z:
        return "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))


@pytest.mark.parametrize("lang", ["en", "vi"])
def test_the_anchor_of_the_term_goes_before_the_reference(handbook, lang):
    out = volume_md(with_lines(handbook, lang)[0], lang)
    assert re.search(r"The \[\]\{#idx-\d+\}\[\*\*sets\*\*\]\(#[^)]+\) of this line", out)
    assert re.search(r"so is \[\]\{#idx-\d+\}\[a \*\*set\*\* of two\]\(#[^)]+\)\.", out)
    assert "[[set|" not in out.replace("`[[set|**set**]]`", "").replace("[[set|**set**]] in a block", "")
    # code, math and a code block stay as written, and a term beside them keeps its anchor right before it
    assert "`[[set|**set**]]`" in out and "$[[a, b]]$" in out and "[[set|**set**]] in a block" in out
    assert re.search(r"beside a \[\]\{#idx-\d+\}\*\*set\*\*\.", out)


@pytest.mark.parametrize("lang", ["en", "vi"])
def test_a_line_with_no_reference_is_as_before(handbook, lang, monkeypatch):
    root = handbook()
    if lang != "en":
        translate(root, "01-sets.md", "Y1")
    new = volume_md(root, lang)
    old_anchor(monkeypatch)
    assert volume_md(root, lang) == new


@needs_pandoc
@pytest.mark.parametrize("lang", ["en", "vi"])
@pytest.mark.parametrize("fmt", ["html5", "latex", "epub3"])
def test_the_page_the_pdf_and_the_epub_print_the_term(handbook, lang, fmt, monkeypatch, tmp_path):
    """All three read the same Markdown with the same reader of pandoc, so all three printed the reference."""
    root = with_lines(handbook, lang)[0]
    bold, raw, code = {"html5": ("<strong>sets</strong>", "[[set|", "[[set|**set**]]"),
                       "epub3": ("<strong>sets</strong>", "[[set|", "[[set|**set**]]"),
                       "latex": (r"\textbf{sets}", r"{[}{[}set\textbar", r"{[}{[}set\textbar{}**set**")}[fmt]
    body = pandoc(fmt, volume_md(root, lang), tmp_path)
    assert bold in body and code in body and raw not in body.replace(code, "")
    old_anchor(monkeypatch)
    old = pandoc(fmt, volume_md(root, lang), tmp_path)
    assert old.replace(code, "").count(raw) == 2


def part(html: str, source: str = "content/Y1/01-a/01-s.md") -> reader.Part:
    return reader.Part("s", "section", "s", source=source, html=html)


def test_the_reader_finds_a_reference_that_prints_as_written():
    clean = part('<p>The <a href="#sec-x"><strong>sets</strong></a>, <code>[[set|**set**]]</code>, '
                 '<span class="tex">[[a, b]]</span> and</p>\n<pre><code>[[set]]\n[[set|x]]</code></pre>\n'
                 '<div class="tex-d">[[x]]</div>\n<svg><text>[[y]]</text></svg>\n'
                 '<p>[[<a href="#ref-x">Euclid</a>]] and [x] and [<a href="#y">1</a>]</p>')
    one = part('<p>The [[set|<span id="idx-3"></span><strong>sets</strong>]] here.</p>', "content/Y1/01-a/02-t.md")
    two = part("<p>[[set]] and [[set&gt;]] and [[set&gt;|sets]]</p>", "content/Y1/01-a/notes.md")
    three = part("<p>A [[nilpotent group]] and a\n[[Lie algebra|Lie algebras]].</p>", "content/A15/02-b/01-c.md")
    assert reader.raw_concepts("Y1", [clean]) == []
    got = reader.raw_concepts("Y1", [clean, one, two, three])
    assert got == ["Y1: 1 concept reference of content/Y1/01-a/02-t.md prints as written, with [[ ]]",
                   "Y1: 3 concept references of content/Y1/01-a/notes.md print as written, with [[ ]]",
                   "Y1: 2 concept references of content/A15/02-b/01-c.md print as written, with [[ ]]"]
    assert [check_mod.RAW_CONCEPT.match(f).group(1) for f in got] == ["content/Y1/01-a/02-t.md",
                                                                       "content/Y1/01-a/notes.md",
                                                                       "content/A15/02-b/01-c.md"]


# The alt of the picture f6-mnd-laws of F6 (figs/F6/f6-mnd-laws.py of v0.1.72): lists of lists, with [[
F6_ALT = ("Left: [a, b] at the left and at the right, with [[a, b]] above and [[a], [b]] below; eta_T and T(eta) go "
          "out of the left copy and mu comes into the right copy. Right: a square from [[[a], [b]], [[a, b]]] to "
          "[a, b, a, b], through [[a, b], [a, b]] along T(mu) and through [[a], [b], [a, b]] along mu_T.")


def test_the_alt_of_a_picture_is_no_reference():
    """mhb 0.2.54 read the attributes of the tags too: the alt of f6-mnd-laws gave P001 at the file in F6, with no
    reference in the text of the page. A title of a link, in quotes of either kind, is no text either."""
    src = "content/F6-category-theory/08-monads/02-mnd-definition.md"
    fig = part(f'<figure id="fig:mnd-laws">\n<img src="../figs/F6/f6-mnd-laws.svg" data-fig="f6-mnd-laws" '
               f'alt="{F6_ALT}" />\n<figcaption>The unit laws of a monad, on <span class="tex">[a, b]</span>.'
               '</figcaption>\n</figure>\n'
               """<p>A <a href="#c-monad" title='[[monad]] > [[x|y]]'>monad</a>.</p>""", src)
    assert reader.raw_concepts("F6", [fig]) == []


def test_a_reference_beside_an_alt_is_still_found():
    """A [[ in the text of the page is found as before, also right after a picture with [[ in its alt, inside a
    caption, and in a part with an attribute with > in it."""
    src = "content/F6-category-theory/08-monads/02-mnd-definition.md"
    fig = part(f'<figure>\n<img src="f.svg" alt="{F6_ALT}" />[[monad]]\n<figcaption>A [[monad|monads]] and '
               '<span title="a > b">[[unit law]]</span></figcaption>\n</figure>', src)
    assert reader.raw_concepts("F6", [fig]) == [f"F6: 3 concept references of {src} print as written, with [[ ]]"]


@needs_pandoc
@pytest.mark.parametrize("lang", ["en", "vi"])
def test_the_dry_run_of_the_reader_finds_the_references_of_mhb_0_2_53(handbook, lang, monkeypatch, tmp_path):
    """With the converter of mhb 0.2.53 the page prints the two references as written, and the check gives P001 at
    the file; with this one there is no such fault. Code and math with [[ give none."""
    from mhb import texcheck
    monkeypatch.delenv("MHB_NO_WEB", raising=False)
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)
    root, want = with_lines(handbook, lang)
    book = (lambda: Book(root)) if lang == "en" else (lambda: Book(root, "vi"))

    def p001(store: str) -> list:
        monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / store))
        return [(d.path, d.msg, d.hint) for d in check(book(), None, web_pages=True)
                if d.code == "P001" and "concept reference" in d.msg]

    assert p001("new") == []
    old_anchor(monkeypatch)
    ((path, msg, hint),) = p001("old")
    assert path == want and msg.endswith(f"2 concept references of {want} print as written, with [[ ]]")
    assert "C003" in hint and "[[nilpotent-group]]" in hint


IDS = ("\nA [[nilpotent group]] here, a [[Small Set|small sets]] and a [[Set]] there, [[set|a [small] set]] and "
       "[[set|sets\n"
       "that go on]].\n\nForward [[set>]] and [[set>|sets]] are references, and so are `[[a b]]` and $[[a, b]]$.\n")


@pytest.mark.parametrize("lang", ["en", "vi"])
def test_mhb_check_finds_a_reference_that_is_none(handbook, lang):
    """C003 for a [[...]] that _CONCEPT does not read: an id with a space or a capital, a text with a bracket or a line
    break. The forward form and code and math give none."""
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write(IDS)
    path = SETS
    if lang != "en":
        path = os.path.relpath(translate(root, "01-sets.md", "Y1")[0], root)
    book = Book(root) if lang == "en" else Book(root, lang)
    lines = open(os.path.join(root, path), encoding="utf-8").read().split("\n")
    n = next(k for k, ln in enumerate(lines, 1) if "[[nilpotent group]]" in ln)
    got = sorted({(d.path, d.line, d.msg, d.hint) for d in check(book) if d.code == "C003"}, key=lambda x: x[2])
    assert [(p, line) for p, line, _, _ in got] == [(path, n)] * 4
    msgs = {m: h for _, _, m, h in got}
    assert msgs == {
        "[[Set]] is no concept reference: an id has lower-case letters, digits and hyphens only, so the page and the "
        "book print it as written": "write the id of the concept of the registry, as [[set]] or [[set|Set]]",
        "[[nilpotent group]] is no concept reference: an id has lower-case letters, digits and hyphens only, so the "
        "page and the book print it as written":
            "write the id of the concept of the registry, as [[nilpotent-group]] or "
            "[[nilpotent-group|nilpotent group]]",
        "[[Small Set|...]] is no concept reference: an id has lower-case letters, digits and hyphens only, so the "
        "page and the book print it as written": "write the id of the concept of the registry, as [[small-set|...]]",
        "[[set|...]] prints as written: the text after | has a bracket, or the reference goes on to the next line":
            "take the brackets out of the text after |, and keep the reference on one line",
    }
