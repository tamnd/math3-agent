"""Tests of the outputs: the solutions appendix, the cover, the preamble of the PDF and the fixed words.

    uv run pytest
"""

from __future__ import annotations

import os
import re

from PIL import Image

from mhb import latex, solutions
from mhb.book import Book
from mhb.cover import cover_png
from mhb.md import Block
from mhb.strings import Strings

S = Strings("en")


def block(kind, number, chapter="1", stars=""):
    return Block(kind, number, f"exr-{number}", f"{kind}-{number}", stars, chapter, "Text.")


def test_solutions_go_by_chapter_and_number():
    bs = [block("solution", "2.1", "2"), block("solution", "1.10"), block("hint", "1.10"),
          block("solution", "1.2", stars="★")]
    md = solutions.appendix(bs, {"1": "1 One", "2": "2 Two"}, S)
    assert md.startswith("# Solutions {#solutions}")
    heads = [ln for ln in md.split("\n") if ln.startswith("[]{#")]
    assert [h.split("}")[0][4:] for h in heads] == ["solution-1.2", "hint-1.10", "solution-1.10", "solution-2.1"]
    assert "[[Solution to Exercise 1.2](#exr-1.2){.pageref} ★.]" in md
    assert md.index("## 1 One {#solutions-1") < md.index("## 2 Two {#solutions-2")
    assert solutions.appendix([], {}, S) == ""


def test_answers_of_one_chapter():
    bs = [Block("answer", "1.2", "chk-b", "ans-chk-b", "", "1", "B."),
          Block("answer", "1.1", "chk-a", "ans-chk-a", "", "1", "A."),
          Block("answer", "2.1", "chk-c", "ans-chk-c", "", "2", "C.")]
    md = solutions.answers(bs, "1", S)
    assert md.startswith("## Answers {#answers-1 .unnumbered}")
    assert md.index("[Section 1.1](#chk-a)") < md.index("[Section 1.2](#chk-b)") and "chk-c" not in md


def test_stars_and_plurals():
    assert [S("exercise.stars", level=n) for n in (1, 2, 3, 4)] == ["★", "★★", "★★★", "★★★★"]
    assert S("ref.other_volume", volume="A1", ref="Theorem 4.2") == "A1, Theorem 4.2"


def test_the_cover(handbook, tmp_path):
    book = Book(handbook())
    path = str(tmp_path / "cover.png")
    cover_png(book.volume("Y1"), "Math 3.0", "Duc-Tam Nguyen", "Volume Y1", "Version 0.1.0", path)
    with Image.open(path) as im:
        assert im.size == (1400, 2000)


def test_the_preamble_names_the_series_and_the_author(handbook):
    book = Book(handbook())
    tex = latex.main_tex(book, book.volume("Y1"), "0.1.0", "2026-12-14")
    assert "\\usepackage{math3}" in tex
    assert "pdftitle={Math 3.0, Volume Y1: Counting}" in tex
    assert "pdfauthor={Duc-Tam Nguyen}" in tex
    assert "\\mhbtitlepage{Math 3.0}" in tex and "\\mhbcover{cover.png}" in tex


def test_no_fixed_word_in_the_style():
    with open(os.path.join(os.path.dirname(__file__), "..", "tex", "math3.sty"), encoding="utf-8") as f:
        sty = f.read()
    for word in ("Contents", "Figure", "Volume", "Proof", "Exercise"):
        assert f"{{{word}}}" not in sty


def test_the_mathlib_orthogonal_complement_is_drawn_and_not_missing():
    """No font of the chain has U+15EE, which Mathlib writes for the orthogonal complement (`Kᗮ`, issue #89). The
    PDF draws a raised ⊥ in one cell of the mono font. In a code listing a space after a control word is printed,
    so the LaTeX has none, and the backquote is active there, so the width of M is asked by its number."""
    from mhb import fonts
    fb = fonts.Fallback.__new__(fonts.Fallback)
    fb.common, fb.memo, fb.missing = set(), {}, {}
    out = fb.apply(r"\texttt{Kᗮ} and \NormalTok{y ∈ Kᗮ :=} and \(K^\perp\)")
    assert "ᗮ" not in out.replace("}{ᗮ}", "")
    assert out.count(r"\textsuperscript{\mhbfbB{}⊥}") == 2
    assert "ᗮ" not in fb.missing
    tex = fonts.LOOKALIKE["ᗮ"]
    assert "`" not in tex and not re.search(r"\\[A-Za-z]+ ", tex)


def test_the_japanese_long_vowel_mark_is_drawn_and_not_missing():
    """No font of the chain has ー (U+30FC), which S6 writes in パーセント: the PDF draws the full-width em dash of
    FandolSong in its place, and the build does not fail on it."""
    from mhb import fonts
    fb = fonts.Fallback.__new__(fonts.Fallback)
    fb.common, fb.memo, fb.missing = set(), {}, {}
    out = fb.apply("people say パーセント")
    assert "ー" not in out.replace("}{ー}", "") and out.count('{\\mhbfbE{}\\symbol{"2014}}') == 1
    assert "ー" not in fb.missing


def test_a_code_block_with_a_letter_beyond_ascii_takes_the_font_fallback():
    """A plain code block (no highlighting) with ᗮ: the fallback puts LaTeX in place of the letter, so the block takes
    commands, with its own backslashes and braces escaped. A block in ASCII stays as pandoc wrote it."""
    tex = ("\\begin{verbatim}\nexample (K : Submodule ℝ E) : {x} ⊆ Kᗮ := \\a\n\\end{verbatim}\n"
           "\\begin{verbatim}\ndef f {x} := \\a\n\\end{verbatim}\n")
    out = latex._VERBATIM.sub(latex._verbatim, tex)
    one, two = out.split("\\end{Verbatim}")[:2]
    assert one.startswith("\\begin{Verbatim}[breaklines=true,breakanywhere=true,fontsize=\\small,"
                          "commandchars=\\\\\\{\\}]\n")
    assert "\\{x\\} ⊆ Kᗮ := \\textbackslash{}a" in one
    assert two == "\n\\begin{Verbatim}[breaklines=true,breakanywhere=true,fontsize=\\small]\ndef f {x} := \\a\n"
