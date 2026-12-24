"""The heads and the anchors in the LaTeX of a book (filters/mhb.lua, tex/math3.sty): no head alone at the foot of a
page, and each anchor on the page of its text."""

import shutil

import pytest

from mhb import latex

pytestmark = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
EXAMPLE = '::: {#exa-b .stmt .example latex-env="mhbrem"}\n[Example 1.2.]{latex-cmd="mhbsthead"}'
SOLUTION = '[]{#sol-b}[[Solution to Exercise 1.2](#exr-b){.pageref} ★.]{latex-cmd="mhbsthead"}'
CHECK = '::: {#chk-a .box .check latex-env="mhbcheck" title="Check"}\n'


@pytest.mark.parametrize("text", ["1. One.\n2. Two.", "- One.\n- Two.", "$$ a = b $$",
                                  "| a | b |\n| --- | --- |\n| 1 | 2 |"])
def test_a_head_in_front_of_a_list_or_a_display_keeps_the_lines_after_it(text):
    """A list allows a page break in front of it, so the head of a solution stayed alone at the foot of a page (P4 en
    of v0.1.51, pages 463 and 464). \\mhbstheadline asks for room and allows no break after the head."""
    tex = latex.pandoc_latex(f"{EXAMPLE}\n\n{text}\n:::\n\n{SOLUTION}\n\n{text}\n")
    assert r"\mhbstheadline[0]{\phantomsection\label{exa-b}}{Example 1.2.}" in tex
    assert r"\mhbstheadline[0]{\phantomsection\label{sol-b}}{\mhbseeref{exr-b}{Solution to Exercise 1.2} ★.}" in tex
    assert r"\mhbsthead{" not in tex


def test_a_head_in_front_of_a_short_listing_counts_its_lines():
    assert r"\mhbstheadline[3]{" in latex.pandoc_latex(f"{SOLUTION}\n\n```go\na := 1\nb := 2\nc := 3\n```\n")


@pytest.mark.parametrize("text", ["Some text.", "See [Exercise 1.3](#exr-c){.pageref}", "Take $x$ in *A*."])
def test_a_head_with_text_after_it_stays_in_the_paragraph(text):
    tex = latex.pandoc_latex(f"{EXAMPLE} {text}\n:::\n\n{SOLUTION} {text}\n")
    assert r"\mhbstheadline" not in tex and tex.count(r"\mhbsthead{") == 2


def test_the_anchor_of_a_statement_is_in_its_first_line():
    """An anchor in front of the environment stayed at the foot of a page when the environment went to the next page:
    "Exercise 1.18, p. 44" for an exercise of page 45 (P4 en of v0.1.51)."""
    tex = latex.pandoc_latex(f"{EXAMPLE} Text.\n:::\n")
    assert r"\leavevmode\phantomsection\label{exa-b}\mhbsthead{Example 1.2.} Text." in tex
    assert tex.index(r"\begin{mhbrem}") < tex.index(r"\label{exa-b}")


def test_the_anchor_of_a_box_is_in_its_first_line():
    for text in ("What is $a$?", "1. What is $a$?\n2. And $b$?"):
        tex = latex.pandoc_latex(f"{CHECK}{text}\n:::\n")
        assert r"\leavevmode\phantomsection\label{chk-a}What is" in tex and tex.count(r"\label{") == 1
    # a box that starts with a display has no line for it: the anchor stays in front of the box
    tex = latex.pandoc_latex(f"{CHECK}$$ a $$\n:::\n")
    assert tex.index(r"\label{chk-a}") < tex.index(r"\begin{mhbcheck}") and r"\leavevmode" not in tex


def test_an_anchor_at_the_start_of_a_paragraph_is_in_its_first_line():
    """The anchors of the index and of the solutions: \\phantomsection in vertical mode may stay on the page before."""
    assert r"\leavevmode\phantomsection\label{t1}\phantomsection\label{t2}A term" in latex.pandoc_latex(
        "[]{#t1}[]{#t2}A term.\n")
    assert "\\leavevmode" not in latex.pandoc_latex("[]{#eq-a}\n$$ a $$\n")    # a display makes its own first line


def test_the_style_keeps_a_head_with_its_text():
    sty = open(latex.asset("tex", "math3.sty"), encoding="utf-8").read()
    line = sty[sty.index(r"\newcommand\mhbstheadline"):].split("\n\\newcommand", 1)[0]
    assert r"\if@nobreak\else\needspace" in line and r"\par\nobreak\vspace{3pt}\@afterheading" in line
    assert r"\phantomsection\label{#5}\nobreak" in sty               # a figure and its anchor
