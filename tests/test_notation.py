"""Tests of the appendix Notation and of its check.

    uv run pytest
"""

from __future__ import annotations

from mhb import notation
from mhb.book import Book
from mhb.content import load

SUMMARY = "content/Y1-counting/01-small-numbers/summary.md"


def table(rows: str) -> str:
    return "| Symbol | Meaning | Section |\n| --- | --- | --- |\n" + rows


def page(title: str, body: str) -> str:
    return f"---\ntitle: {title}\n---\n\n{body}\n"


def make(handbook, y1: str, y2: str = "") -> str:
    """The sample handbook with symbol tables in the summaries of Y1 and Y2."""
    extra = {SUMMARY: page("Summary", table(y1))}
    if y2:
        extra["content/Y2-adding/01-sums/summary.md"] = page("Summary", table(y2))
    return handbook(extra)


def test_symbols_of_a_cell():
    assert notation.symbols("$c$, $e$") == ["c", "e"]
    assert notation.symbols("$\\mathbf{P}_0, \\ldots, \\mathbf{P}_n$") == ["\\mathbf{P}_0,\\dots,\\mathbf{P}_n"]
    assert notation.symbols("$U = (u_0, \\dots, u_m)$") == ["U"]
    assert notation.symbols("$B_{i,n}(t)$") == notation.symbols("$B_{i,n}(u)$") == ["B_{i,n}(·)"]
    assert notation.symbols("$t \\in [0, 1]$") == []
    assert notation.symbols("In, On, Out") == ["In", "On", "Out"]
    # a sign on its own is the symbol of its row
    signs = ("$=$", "$<$", "$>$", "$\\le$", "$+$")
    assert [notation.symbols(c) for c in signs] == [["="], ["<"], [">"], ["\\le"], ["+"]]


def test_math_and_code_are_one_piece_in_a_cell():
    """A bar in math or code does not end the cell, \\| in math stays TeX, and \\{ \\} hold a comma (the Schläfli
    symbol); the appendix escapes a bar outside math only."""
    row = "| $\\{p, q\\}$, $\\|v\\|$ | the circle $A|z|^2 = 0$, `a|b` and a \\| bar | @sec:x |"
    assert notation._cells(row) == ["$\\{p, q\\}$, $\\|v\\|$", "the circle $A|z|^2 = 0$, `a|b` and a | bar", "@sec:x"]
    assert notation._cells("| a | b |  |") == ["a", "b", ""]
    assert notation.symbols("$\\{p, q\\}$, $\\lfloor x, y\\rfloor$") == ["\\{p,q\\}", "\\lfloorx,y\\rfloor"]
    assert notation._cell("$A|z|$ or a|b") == "$A|z|$ or a\\|b"


def test_same_meaning_in_other_words():
    assert notation.same_meaning("the degree sequence", "the degree sequence of a graph")
    assert notation.same_meaning("the normal of a plane", "the unit normal")
    assert notation.same_meaning("the depth of a tree", "the depth of a node")
    assert not notation.same_meaning("the multiplicity of a root", "the index of a subgroup")


def test_meanings_follow_the_symbols_of_a_row():
    row = notation.Row("$c$, $e$", "the focal distance and the eccentricity of a conic", [],
                       symbols=["c", "e"])
    assert [m for _, m, ok in notation.meanings(row) if ok] == ["the focal distance of a conic",
                                                               "the eccentricity of a conic"]
    row = notation.Row("$\\mathbf{N}$, $\\mathbf{n}$", "the normal vector of a plane and its unit vector", [],
                       symbols=["\\mathbf{N}", "\\mathbf{n}"])
    assert [ok for *_, ok in notation.meanings(row)] == [True, False]


def test_two_meanings_are_reported(handbook):
    root = make(handbook, "| $c$ | the focal distance | @sec:sets |\n| $\\mathbf{w}$ | a weight vector | @sec:sets |\n"
                          "| $c$ | the speed of light | @sec:pairs |\n| $\\mathbf{w}$ | the winding numbers | "
                          "@sec:pairs |\n| $h$ | the pitch | @sec:sets |\n")
    rows = notation.collect(load(root).volumes[0])
    assert [r.line for r in rows] == [7, 8, 9, 10, 11] and rows[0].path == SUMMARY
    out = notation.clashes(rows)
    assert set(out) == {"c", "\\mathbf{w}"}
    assert [u.row.chapter for u in out["\\mathbf{w}"]] == ["1", "1"]


def test_appendix_groups_the_rows(handbook):
    root = make(handbook, "| $\\alpha$ | an angle | @sec:sets |\n| $\\mathbf{p}$ | a point | @sec:sets |\n"
                          "| $\\partial F$ | the boundary | @sec:pairs |\n| $a$ | the radius | @sec:pairs |\n"
                          "| $a$ | the radius | @sec:pairs |\n")
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    md = md[md.index("# Notation {#notation}"):md.index("# Index")]
    latin, greek, other = (md.index(f"## {g.capitalize()}") for g in ("latin", "greek", "other"))
    assert latin < md.index("| $a$ | the radius | [1](#sec-pairs) |") < md.index("$\\mathbf{p}$") < greek
    assert greek < md.index("| $\\alpha$ | an angle |") < other < md.index("$\\partial F$")
    assert md.count("the radius") == 1


def test_a_bar_command_is_the_bar():
    """S011 asks a table for \\lvert and \\rvert, so the symbol of the table is the |x| of the text."""
    assert notation.norm_math(r"\lvert x\rvert_p") == notation.norm_math("|x|_p") == "|x|_p"
    assert notation.norm_math(r"T\rvert_U") == notation.norm_math("T|_{U}")
    assert notation.norm_math(r"a \mid b") == "a|b"
    assert notation.norm_math(r"\lVert v \rVert") == notation.norm_math(r"\Vert v\Vert") == r"\|v\|"
    assert notation.norm_math(r"\vartheta") == r"\vartheta"
    assert notation.symbols(r"$\lvert x\rvert_p$") == ["|x|_p"]
