"""Markup of the format that the converter does not read prints as written. In v0.1.74 G16 had
`$$ ... $$ {#eq:nsqz-K}`: _EQ reads only a label in lower case (LABEL), so the page and the EPUB printed {#eq:nsqz-K}
and mhb 0.2.52 said nothing. Now the converter gives S004 for a {#...} that is no label after $$, in a heading and
after the kind of a block, and the dry run of the reader finds {#, [[, ]] and a ::: at the start of a line left in
the text of a page, whatever the cause."""
import os
import shutil

import pytest

from mhb import reader
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
needs_pandoc = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")


def with_text(handbook, text: str) -> str:
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write(text)
    return root


def s004(root: str) -> list[tuple[str, str]]:
    return [(d.path, d.msg) for d in check(Book(root), None, web_pages=False) if d.code == "S004"]


def test_a_label_with_a_capital_after_dollars_is_a_fault(handbook):
    root = with_text(handbook, "\n$$ K(z) = m - H(z) $$ {#eq:nsqz-K}\n\nand $$ x = 1 $$ {#eq:good-one}\n")
    found = s004(root)
    assert (SETS, "{#eq:nsqz-K} after $$ is not a label, so it prints as text") in found
    assert not any("good-one" in msg for _, msg in found)


def test_a_bad_label_of_a_heading_or_a_block_is_a_fault(handbook):
    root = with_text(handbook, "\n### Big sets {#sec:Big}\n\n::: theorem thm:Big\nA set.\n:::\n\n"
                               "::: theorem {#thm:hidden}\nAnother set.\n:::\n")
    found = [msg for path, msg in s004(root) if path == SETS]
    assert "sec:Big is not a label" in found
    assert "::: theorem thm:Big: thm:Big is not a label" in found
    assert "::: theorem {#thm:hidden}: a {#...} of a block is not read" in found


def test_a_label_of_a_display_in_an_algorithm_is_a_fault(handbook):
    """G8 eq:jac-program, G9 eq:trnv-krawczyk and P7 eq:mnlb-cv in v0.1.74: a labelled display in a step of an
    algorithm, which the converter does not number."""
    root = with_text(handbook, "\n::: algorithm alg:jac (Steps)\n1. Set\n\n   $$ x = 1 $$ {#eq:jac-program}\n"
                               "2. Stop.\n:::\n")
    found = [msg for path, msg in s004(root) if path == SETS]
    assert "{#eq:jac-program}: a display in an algorithm has no number, so its label prints as text" in found


def part(html: str, source: str = "content/Y1/01-a/01-s.md") -> reader.Part:
    return reader.Part("s", "section", "s", source=source, html=html)


def test_the_reader_finds_markup_left_on_a_page():
    clean = part('<p>A <code>{#eq:x}</code> and <span class="tex">[[a, b]]</span>, [[<a href="#ref-x">Euclid</a>]]'
                 ' and [<a href="#y">1</a>].</p>\n<pre><code>::: theorem\n]]</code></pre>\n'
                 '<div class="tex-d">x {#eq:y}</div>\n<svg><text>{#z}</text></svg>\n<p>The ratio 3:2 and a::b.</p>')
    eq = part('<div class="tex-d">K(z)</div>\n<p>{#eq:nsqz-K}</p>', "content/G16/10-n/06-e.md")
    block = part("<p>::: theorem thm:Big\nA set.\n:::</p>\n<p>and ]] alone</p>", "content/Y1/01-a/02-t.md")
    concept = part("<p>The [[set]] here.</p>", "content/Y1/01-a/03-u.md")
    assert reader.raw_markup("Y1", [clean, concept]) == []      # a concept reference is the fault of raw_concepts
    assert reader.raw_markup("Y1", [clean, eq, block]) == [
        "Y1: content/G16/10-n/06-e.md prints markup as written: {# (1)",
        "Y1: content/Y1/01-a/02-t.md prints markup as written: ::: (2), ]] (1)"]


def test_the_attributes_of_a_tag_are_no_markup_left():
    """The alt of a picture is no text of a page, as for raw_concepts since 0.2.55: the alt of f6-mnd-laws of F6 has
    lists of lists, and an alt in quotes may have a > in it."""
    fig = part('<p><img src="figs/F6/f6-mnd-laws.svg" alt="Left: [a, b], with [[a, b]] above and [[a], [b]] below; '
               'a > b {#x} and a square from [[[a], [b]], [[a, b]]]" /></p>', "content/F6/08-m/02-d.md")
    assert reader.raw_concepts("F6", [fig]) == [] and reader.raw_markup("F6", [fig]) == []
    after = part('<p><img src="f.svg" alt="a > b" /> and {#eq:K}</p>', "content/F6/08-m/03-e.md")
    assert reader.raw_markup("F6", [after]) == ["F6: content/F6/08-m/03-e.md prints markup as written: {# (1)"]


def test_a_heading_that_prints_its_attributes_gives_one_fault():
    """A heading that prints its attributes is the fault of kept_attributes (math3-agent#94); raw_markup leaves it out,
    so the dry run gives one fault for it, not two, but still finds markup in the rest of the page."""
    rel = "content/Z0/01-p/02-s.md"
    head = part('<h2 id="x">C*-sums {#sec-x num="11.5"}</h2>\n<p>Sums.</p>', rel)
    assert len(reader.kept_attributes("Z0", [head])) == 1 and reader.raw_markup("Z0", [head]) == []
    more = part('<h2 id="x">C*-sums {#sec-x num="11.5"}</h2>\n<p>Sums {#eq:K}.</p>', rel)
    assert reader.raw_markup("Z0", [more]) == [f"Z0: {rel} prints markup as written: {{# (1)"]


@needs_pandoc
def test_the_dry_run_of_the_reader_gives_p001_at_the_file(handbook, monkeypatch, tmp_path):
    from mhb import texcheck
    monkeypatch.delenv("MHB_NO_WEB", raising=False)
    monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / "web"))
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)
    root = with_text(handbook, "\n$$ K(z) = m - H(z) $$ {#eq:nsqz-K}\n")
    found = [(d.path, d.msg, d.hint) for d in check(Book(root), None, web_pages=True) if d.code == "P001"]
    ((path, msg, hint),) = found
    assert path == SETS and msg.endswith(f"{SETS} prints markup as written: {{# (1)")
    assert "{#eq:nsqz-k}" in hint
