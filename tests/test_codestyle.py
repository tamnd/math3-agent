"""Tests of the look of the code listings (mhb/codestyle.py): one style for the PDF, the EPUB and the web reader.

    uv run pytest tests/test_codestyle.py
"""

from __future__ import annotations

import json
import os
import re
import shutil

import pytest

from mhb import codestyle

HERE = os.path.dirname(__file__)
REPO = os.path.join(HERE, "..")

# the colours of the book: the ink, two greys, the one blue, in the light and the dark theme
PALETTE = {"1a1a1a", "4a4a4a", "6b6b6b", "1f4e8a", "e8e8e6", "c2c2bf", "959591", "8db4e6"}

# each kind of token of pandoc's highlighter (skylighting), with its short class in HTML
PANDOC_TOKENS = {
    "Keyword": "kw", "ControlFlow": "cf", "Import": "im", "Preprocessor": "pp", "DataType": "dt", "BuiltIn": "bu",
    "Function": "fu", "Variable": "va", "Operator": "op", "Other": "ot", "Extension": "ex", "Attribute": "at",
    "Constant": "cn", "DecVal": "dv", "BaseN": "bn", "Float": "fl", "String": "st", "VerbatimString": "vs",
    "SpecialString": "ss", "Char": "ch", "SpecialChar": "sc", "Comment": "co", "Documentation": "do",
    "Annotation": "an", "CommentVar": "cv", "Information": "in", "Warning": "wa", "RegionMarker": "re",
    "Alert": "al", "Error": "er",
}

GO = """\
```go
// Sum adds the odd numbers.
func Sum(n int) (s float64) {
\tseen := map[rune]bool{'a': true}
\tfor k, v := range []int{1, 3} {
\t\ts += float64(k + v) // "quoted"
\t}
\tfmt.Println(`raw \\n`, "x\\n", len(seen), nil)
\treturn
}
```
"""


def read(*parts: str) -> str:
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def test_each_token_has_one_style():
    assert {n: c for n, (c, *_) in codestyle.TOKENS.items()} == PANDOC_TOKENS
    assert set(codestyle.ROLES) == {"ink", "keyword", "string", "comment"}
    assert {r for _, r, _, _ in codestyle.TOKENS.values()} <= set(codestyle.ROLES)
    # keywords in the blue, comments in grey italic, strings in a dark grey
    assert codestyle.ROLES["keyword"][0] == "1f4e8a" and codestyle.ROLES["keyword"][1] == "8db4e6"
    assert codestyle.TOKENS["Comment"][1:] == ("comment", False, True)
    assert codestyle.TOKENS["String"][1] == "string"


def test_only_the_colours_of_the_book():
    used = {c for pair in codestyle.ROLES.values() for c in pair}
    assert used <= PALETTE
    for text in (codestyle.latex(), codestyle.web_css(), json.dumps(codestyle.theme_dict())):
        found = {c.lower() for c in re.findall(r"#?\b([0-9A-Fa-f]{6})\b", text)}
        assert found <= PALETTE, found - PALETTE
        assert "red" not in text.lower()


def test_the_latex_macros():
    tex = codestyle.latex()
    assert r"\newcommand{\NormalTok}[1]{#1}" in tex
    for name in PANDOC_TOKENS:
        assert tex.count(rf"\newcommand{{\{name}Tok}}") == 1, name
    assert r"\newcommand{\KeywordTok}[1]{\textcolor{mhbcodekeyword}{#1}}" in tex
    assert r"\newcommand{\CommentTok}[1]{\textcolor{mhbcodecomment}{\textit{#1}}}" in tex
    assert r"\newcommand{\DecValTok}[1]{#1}" in tex
    # the style file reads them, and has no Tok macro of its own
    sty = read("tex", "math3.sty")
    assert r"\input{mhbcode.tex}" in sty
    assert "Tok}" not in sty.replace(r"pandoc's Tok macros", "")


def test_the_pandoc_theme(tmp_path):
    path = codestyle.theme(str(tmp_path))
    data = json.loads(open(path, encoding="utf-8").read())
    assert data == codestyle.theme_dict()
    assert set(data["text-styles"]) == set(PANDOC_TOKENS)
    assert data["text-styles"]["Keyword"]["text-color"] == "#1f4e8a"
    assert data["text-styles"]["Comment"]["italic"] is True
    # the same path again, the file is not written again
    mtime = os.path.getmtime(path)
    assert codestyle.theme(str(tmp_path)) == path and os.path.getmtime(path) == mtime


def test_the_three_outputs_use_the_one_style():
    for f in ("latex.py", "epub.py", "reader.py"):
        text = read("mhb", f)
        assert '"--syntax-highlighting=" + codestyle.theme()' in text, f
        assert "pygments" not in text and "--syntax-highlighting=none" not in text, f
        assert "--highlight-style" not in text, f
    lua = read("filters", "mhb.lua")
    assert re.search(r"local LINES_KEPT = (\d+)", lua).group(1) == str(codestyle.LINES_KEPT)


def test_the_web_css():
    css = codestyle.web_css()
    # a long line scrolls inside the block, never the page, and the code is at least 15 px
    assert re.search(r"\.prose pre\.sourceCode \{[^}]*overflow-x: auto;", css)
    assert re.search(r"\.prose pre\.sourceCode \{[^}]*white-space: pre;", css)
    assert re.search(r"\.prose div\.sourceCode \{[^}]*max-width: 100%;", css)
    assert "font-size: max(15px, .8em)" in css
    assert "border" not in css
    # each token with a colour has it in the dark theme too
    for name, (cls, role, _, _) in codestyle.TOKENS.items():
        if role != "ink":
            assert f'code span.{cls} {{ color: #{codestyle.ROLES[role][0]};' in css, name
            assert f':root[data-theme="dark"] code span.{cls} {{ color: #{codestyle.ROLES[role][1]}; }}' in css, name
    assert re.fullmatch(r"code-[0-9a-f]{8}\.css", codestyle.web_css_name())


def test_the_epub_css():
    css = read("web", "book.css")
    # a long line wraps inside the page of a phone
    assert re.search(r"pre\.sourceCode \{[^}]*white-space: pre-wrap;[^}]*overflow-wrap: anywhere;", css)
    assert re.search(r"pre > code\.sourceCode \{[^}]*white-space: pre-wrap;", css)
    assert re.search(r"code, pre \{ font-family: ui-monospace,[^}]*monospace; \}", css)
    assert "div.codesrc" in css
    assert "code span.kw { color: #1f4e8a; }" in codestyle.token_css()


def test_the_web_html():
    html = ('<div class="codesrc">\n<p><code>examples/Z0/oddsum/oddsum.go</code></p>\n</div>\n'
            '<div class="sourceCode" id="cb1"><pre class="sourceCode go"><code class="sourceCode go">'
            '<span id="cb1-1"><a href="#cb1-1" aria-hidden="true" tabindex="-1"></a>s <span class="op">:=</span> '
            '<span class="dv">0</span></span></code></pre></div>')
    out = codestyle.web_html(html, "https://github.com/tamnd/math3-handbook/blob/main/")
    assert ('<p><a href="https://github.com/tamnd/math3-handbook/blob/main/examples/Z0/oddsum/oddsum.go">'
            '<code>examples/Z0/oddsum/oddsum.go</code></a></p>') in out
    assert 'href="#cb' not in out
    assert '<span class="op">:=</span>' in out


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_go_in_latex_and_html():
    from mhb import latex
    tex = latex.pandoc_latex(GO)
    assert r"\begin{Shaded}" in tex and r"\begin{Highlighting}" in tex
    # a short listing is kept on one page
    assert tex.index(r"\mhbcodekeep") < tex.index(r"\begin{Shaded}")
    for tok in (r"\CommentTok{// Sum adds the odd numbers.}", r"\ControlFlowTok{for}", r"\KeywordTok{range}",
                r"\OperatorTok{:=}", r"\CharTok{\textquotesingle{}a\textquotesingle{}}", r"\DataTypeTok{float64}"):
        assert tok in tex, tok
    # a raw string keeps its backticks and its backslash; an escape in a string is a Char
    assert r"\StringTok{\textasciigrave{}raw \textbackslash{}n\textasciigrave{}}" in tex
    assert r"\StringTok{" + '"x}' + r"\CharTok{\textbackslash{}n}" in tex
    # a long listing may break across pages
    long = "```go\n" + "\n".join(f"x{i} := {i}" for i in range(codestyle.LINES_KEPT + 1)) + "\n```\n"
    assert r"\mhbcodekeep" not in latex.pandoc_latex(long)
    short = "```go\n" + "\n".join(f"x{i} := {i}" for i in range(codestyle.LINES_KEPT)) + "\n```\n"
    assert r"\mhbcodekeep" in latex.pandoc_latex(short)


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_the_head_of_an_algorithm_is_kept_with_the_lines_of_its_box_that_do_not_break():
    """\\begin{mhbalgo}[n] gets the count of lines at the top of the box that do not break: the line of the source and a
    short listing. The box is breakable, but these lines move it to the next page as one block, so the head asks for
    room for them (tex/math3.sty), or it stays alone at the foot of the page (P4 en of v0.1.49, page 55)."""
    from mhb import latex

    def algo(code_lines: int | None, src: bool = True) -> str:
        body = ':::: {.algorithm latex-env="mhbalgo"}\n'
        if src:
            body += '::: codesrc\n[`examples/a.go`]{latex-cmd="mhbcodesrc"}\n:::\n\n'
        if code_lines is None:
            body += "Some steps.\n"
        else:
            body += "```go\n" + "\n".join(f"x{i} := {i}" for i in range(code_lines)) + "\n```\n"
        return '[[]{#alg-x}Algorithm 1.1 (X).]{.algohead latex-cmd="mhbsthead"}\n\n' + body + "::::\n"

    tex = latex.pandoc_latex(algo(2))
    assert r"\mhbalgohead{\phantomsection\label{alg-x}Algorithm 1.1 (X).}" in tex
    assert r"\begin{mhbalgo}[3]" in tex
    assert r"\begin{mhbalgo}[2]" in latex.pandoc_latex(algo(2, src=False))
    kept = codestyle.LINES_KEPT
    assert rf"\begin{{mhbalgo}}[{kept + 1}]" in latex.pandoc_latex(algo(kept))
    assert r"\begin{mhbalgo}[1]" in latex.pandoc_latex(algo(kept + 1))         # a long listing breaks
    assert r"\begin{mhbalgo}[1]" in latex.pandoc_latex(algo(None))
    sty = open(latex.asset("tex", "math3.sty"), encoding="utf-8").read()
    assert r"\newenvironment{mhbalgo}[1][0]{\mhb@algostart{#1}" in sty
