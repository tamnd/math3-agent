"""A reference to an equation alone in parentheses prints one pair: "(@eq:sum)" is "(1.1)", not "((1.1))"."""

import shutil

import pytest
from conftest import translate
from test_md import Y1_DRAFT

from mhb.book import Book
from mhb.check import check

PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"


def page(body: str) -> str:
    return f"---\ntitle: Pairs\n---\n\n{body}\n"


def markdown(root: str, lang: str | None = None) -> str:
    book = Book(root, lang) if lang else Book(root)
    return book.markdown(book.volume("Y1"))[0]


# the text, and what the page prints of it
FORMS = [
    ("It holds (@eq:sum).", "It holds [(1.1)](#eq-sum)."),
    ("It holds(@eq:sum).", "It holds[(1.1)](#eq-sum)."),
    ("By (@eq:sum) and (@eq:sum), it holds.", "By [(1.1)](#eq-sum) and [(1.1)](#eq-sum), it holds."),
    ("It holds (by @eq:sum).", "It holds (by [(1.1)](#eq-sum))."),
    ("It holds (@eq:sum and @eq:sum).", "It holds ([(1.1)](#eq-sum) and [(1.1)](#eq-sum))."),
    ("It holds (see @eq:sum).", "It holds (see [(1.1)](#eq-sum))."),
    ("It holds by @eq:sum.", "It holds by [(1.1)](#eq-sum)."),
    ("It holds `(@eq:sum)`.", "It holds `(@eq:sum)`."),
]


@pytest.mark.parametrize("text, want", FORMS)
def test_one_pair_of_parentheses(handbook, text, want):
    root = handbook({PAIRS: page(text)})
    assert want in markdown(root)


def vi(text: str) -> str:
    return text.replace("It holds", "Đẳng thức đúng").replace("by", "theo").replace("see", "xem").replace("and", "và")


@pytest.mark.parametrize("text, want", FORMS)
def test_one_pair_of_parentheses_in_a_translation(handbook, text, want):
    root = handbook({PAIRS: page(text)})
    (p,) = translate(root, "02-pairs.md", "Y1")
    en = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(en.replace(text, vi(text)))
    assert vi(want) in markdown(root, "vi")


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_the_page_of_the_reader_prints_one_pair(handbook):
    from mhb import reader

    root = handbook({PAIRS: page("It holds (@eq:sum), and (by @eq:sum) too.")})
    book = Book(root)
    html = reader.convert_all(book, [book.volume("Y1")])["Y1"][0]
    assert "It holds <a" in html and "((1.1)" not in html and "(by <a" in html
    assert html.count(">(1.1)</a>") >= 3          # the theorem of 01-sets.md refers to it too


def test_an_open_reference_alone_in_parentheses(handbook):
    """An equation with no label yet, in a draft volume, prints its name in parentheses, once: "(sum rule)"."""
    root = handbook({PAIRS: page("It holds (@eq:sum-rule), and (by @eq:sum-rule) too."),
                     "content/Y1-counting/volume.yaml": Y1_DRAFT})
    assert "It holds (sum rule), and (by (sum rule)) too." in markdown(root)
    assert {d.code for d in check(Book(root)) if d.code in ("R002", "R010")} == {"R010"}


def test_a_part_of_an_equation_alone_in_parentheses(handbook):
    root = handbook({PAIRS: page("It holds (@eq:sum[a]).")})
    assert "It holds [(1.1a)](#eq-sum)." in markdown(root)


def test_an_equation_of_another_volume_alone_in_parentheses(handbook):
    """The code of the volume prints once, and one pair of parentheses: "Y1 (@eq:sum)" is "Y1 (1.1)", and
    "(@eq:sum)" alone is "Y1, (1.1)", as "@eq:sum" is."""
    two = "content/Y2-adding/01-sums/01-two-sets.md"
    root = handbook({two: "---\ntitle: Two sets\n---\n\nThe sum of Y1 (@eq:sum) holds, and so does the sum "
                          "(@eq:sum), (by @eq:sum) too.\n"})
    book = Book(root)
    md = book.markdown(book.volume("Y2"))[0]
    assert "The sum of Y1 (1.1) holds, and so does the sum Y1, (1.1), (by Y1, (1.1)) too." in md
