"""S015, a letter that no font of the books has (mhb/letters.py)."""

import pytest

from mhb import fonts, letters
from mhb.book import Book
from mhb.check import check

SETS = "content/A1-sets-logic-proof/01-sets/01-sets.md"


def test_the_letters_that_the_books_print():
    """Text of the languages, signs, a combining accent, and the letters with LaTeX of their own."""
    for c in "aéđễ⌊∎→“ℝ𝔽漢한\u0302ᗮー":
        assert letters.has_font(c), c


def test_a_letter_with_no_font_has_its_line_and_column():
    got = letters.check("One.\nA ᚠ and a second ᚠ, then ᗮ.\nThe end \U0001F9EE\n")
    assert [(f.line, f.col, f.code) for f in got] == [(2, 3, "S015"), (3, 9, "S015")]
    assert "U+16A0, RUNIC LETTER FEHU FEOH FE F" in got[0].message
    assert letters.check("Đồ thị của hàm số là một đường.\n") == []


def test_mhb_check_names_the_file_and_the_line(handbook):
    root = handbook({SETS: "---\ntitle: Sets\n---\n\nA set ᚠ.\n"})
    got = [(d.path, d.line, d.col, d.level) for d in check(Book(root)) if d.code == "S015"]
    assert got == [(SETS, 5, 7, "fault")]


def test_the_table_is_that_of_the_fonts():
    if not all(fonts._find(f) for _, f in fonts.CHAIN):
        pytest.skip("the cache of tectonic does not have the fonts")
    with open(letters.TABLE, encoding="ascii") as f:
        assert f.read() == letters.table()
