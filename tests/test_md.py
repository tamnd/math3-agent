"""Tests of the content format: the blocks, their numbers and heads, the labels, the references and the faults.

    uv run pytest
"""

from __future__ import annotations

import json
import os
import shutil

import pytest

from mhb.book import Book
from mhb.check import check, counts

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"


def page(title: str, body: str) -> str:
    return f"---\ntitle: {title}\n---\n\n{body}\n"


def md_of(root: str, code: str = "Y1") -> str:
    book = Book(root)
    return book.markdown(book.volume(code))[0]


def codes(root: str) -> list[tuple[str, str, int]]:
    """The faults and warnings of a handbook as (code, path, line)."""
    return [(d.code, d.path, d.line) for d in check(Book(root))]


def test_the_sample_has_no_fault(handbook):
    root = handbook()
    assert codes(root) == []
    assert counts(check(Book(root))) == (0, 0)


def test_blocks_get_numbers_and_heads(handbook):
    md = md_of(handbook())
    assert '# Small numbers {#sec-small-numbers num="1"}' in md
    assert '## Sets {#sec-sets num="1.1"}' in md and '## Pairs {#sec-pairs num="1.2"}' in md
    assert '[Definition 1.1 (Set).]{latex-cmd="mhbsthead"} A set is' in md
    assert '::: {#thm-three .stmt .theorem latex-env="mhbthm"}' in md
    assert "[Theorem 1.2 (Three dots).]" in md
    assert '[[]{#alg-count}Algorithm 1.3 (Count).]{.algohead latex-cmd="mhbsthead"}' in md and "[Example 1.4.]" in md
    assert '::: {#fig-dots .mhbfig num="1.1" word="Figure"' in md and 'width="0.5"' in md
    assert "[]{#eq-sum}\n$$\n1 + 1 + 1 = 3\n\\tag{1.1}$$" in md
    assert "Count them one by one. [∎]{.qed" in md
    assert "#### Counting pairs {.unnumbered}" in md
    assert '## Exercises {#exercises-1 .unnumbered}' in md


def test_exercise_levels_print_as_stars(handbook):
    md = md_of(handbook())
    assert "[Exercise 1.1 ★.]" in md
    assert "[Exercise 1.2 ★★★★ (Compute).]" in md


def test_boxes_have_their_titles(handbook):
    md = md_of(handbook())
    assert '::: {#chk-count .box .check latex-env="mhbcheck" title="Check yourself"}' in md
    assert '::: {.box .note latex-env="mhbnote" title="For parents"}' in md
    assert '::: {.box .informal latex-env="mhbinformal" title="In plain words"}' in md
    assert '::: {#pit-zero .box .pitfall latex-env="mhbpitfall" title="Pitfall"}' in md


def test_algorithm_lines(handbook):
    md = md_of(handbook())
    assert '[1]{.ln depth="0"}set $n = 0$' in md
    assert '[3]{.ln depth="1"}add one to $n$ [one more]{.cm latex-cmd="mhbalcm"}' in md


def test_references_in_one_volume(handbook):
    md = md_of(handbook())
    assert "the dots of [Figure 1.1](#fig-dots)." in md
    assert "[Theorem 1.2](#thm-three) counts one" in md
    assert "as [(1.1)](#eq-sum) shows" in md
    assert "by [Theorem 1.2(a)](#thm-three) and [Section 1.1](#sec-sets)." in md


def test_a_reference_to_another_volume_has_its_code(handbook):
    md = md_of(handbook(), "Y2")
    assert "By Y1, Theorem 1.2, two and one make three." in md


def test_citations_and_works_cited(handbook):
    md = md_of(handbook())
    assert "counts one [[Euclid -300](#ref-1-euclid300), Book VII]." in md
    assert "## Works cited {#works-1 .unnumbered}" in md
    assert "[]{#ref-1-euclid300}Euclid. *Elements*." in md


def test_a_citation_in_the_front_matter_has_a_list_of_its_own(handbook):
    md = md_of(handbook({"content/Y1-counting/00-front/01-preface.md": """
        ---
        title: Preface
        ---

        The book follows Euclid [@euclid300].
    """}))
    assert "follows Euclid [[Euclid -300](#ref-front-preface-euclid300)]." in md
    assert "## Works cited {#works-preface .unnumbered}" in md
    assert "[]{#ref-front-preface-euclid300}Euclid. *Elements*." in md
    assert "[]{#ref-1-euclid300}Euclid. *Elements*." in md


def test_solutions_hints_and_answers_link_both_ways(handbook):
    md = md_of(handbook())
    assert "[[Solution](#sol-exr-to-three){.pageref} · [Hint](#hint-exr-to-three){.pageref}]" in md
    assert "[[Answer](#ans-chk-count){.pageref}]" in md
    assert "[]{#sol-exr-to-three}[[Solution to Exercise 1.1](#exr-to-three){.pageref} ★.]" in md
    assert "[]{#ans-chk-count}[[Section 1.1](#chk-count){.pageref}.]" in md
    assert md.index("## Answers {#answers-1") < md.index("## Works cited") < md.index("# Solutions {#solutions}")


def test_the_label_must_have_the_prefix_of_its_kind(handbook):
    root = handbook({SETS: page("Sets", "::: theorem lem:three\nThree.\n:::")})
    assert ("R001", SETS, 5) in codes(root)


def test_a_label_is_unique_in_the_series(handbook):
    root = handbook({"content/Y2-adding/01-sums/01-two-sets.md": page("Two sets", "::: theorem thm:three\nA.\n:::")})
    got = [d for d in check(Book(root)) if d.code == "R001"]
    assert len(got) == 1 and "defined twice" in got[0].msg and SETS in got[0].hint


def test_a_reference_to_no_label(handbook):
    root = handbook({PAIRS: page("Pairs", "By @thm:four and @lem:none, but not by name@mail.org.")})
    got = [(d.code, d.col, d.msg) for d in check(Book(root))]
    assert sorted(got) == [("R002", 1, "@lem:none names no label"), ("R002", 1, "@thm:four names no label")]


Y1_DRAFT = """
    code: Y1
    slug: counting
    title: Counting
    level: elementary
    budget: 20
    prerequisites: []
    chapters:
      - 01-small-numbers
      - 02-later
"""


def test_an_open_reference_in_a_draft_volume(handbook):
    """Y1 lists a chapter that is not written yet, so a reference to no label is R010, a warning, and the text of
    the reference is the kind and the words of the label."""
    root = handbook({PAIRS: page("Pairs", "By @thm:limit-algebra[(b)] and @eq:sum-rule."),
                     "content/Y1-counting/volume.yaml": Y1_DRAFT})
    diags = check(Book(root))
    got = sorted((d.code, d.level) for d in diags if d.code in ("R002", "R010"))
    assert got == [("R010", "warning"), ("R010", "warning")]
    assert any(d.msg.startswith("@thm:limit-algebra names no label yet") for d in diags if d.code == "R010")
    assert counts(diags)[0] == 0
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    # an equation prints only its name, as it prints only its number once it exists: "(4.1)"
    assert "By Theorem (limit algebra)(b) and (sum rule)." in md
    assert "??" not in md and "limit-algebra" not in md


def test_an_open_reference_from_a_complete_volume_is_a_fault(handbook):
    """Y1 is a draft, but Y2 is complete: a reference of Y2 to no label stays R002, and its text is still readable."""
    two = "content/Y2-adding/01-sums/01-two-sets.md"
    root = handbook({two: page("Two sets", "By @thm:limit-algebra."), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    got = [(d.code, d.path) for d in check(Book(root)) if d.code in ("R002", "R010")]
    assert got == [("R002", two)]
    book = Book(root)
    assert "By Theorem (limit algebra)." in book.markdown(book.volume("Y2"))[0]


def test_a_reference_in_a_complete_volume_prints_no_question_marks(handbook):
    root = handbook({PAIRS: page("Pairs", "By @thm:four.")})
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    assert "Theorem (four)" in md and "??" not in md


def test_an_open_reference_prints_names_of_people_as_names(handbook):
    """The words of a label are lower case; the text of an open reference prints a name of a person with its capital
    (from NAMES and from the terms of the concepts registry), and keeps the hyphen between two names."""
    body = ("By @thm:bolzano-weierstrass, @def:cauchy-sequence, @thm:heine-cantor, @alg:gram-schmidt, "
            "@thm:lhopital-rule, @prop:pair-of-sets and @def:lu-decomposition.")
    concepts = "\n- id: lu-decomposition\n  term: {en: LU decomposition}\n  home: promise\n"
    root = handbook({PAIRS: page("Pairs", body), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    with open(os.path.join(root, "concepts", "Y.yaml"), "a", encoding="utf-8") as f:
        f.write(concepts)
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    assert ("By Theorem (Bolzano-Weierstrass), Definition (Cauchy sequence), Theorem (Heine-Cantor), "
            "Algorithm (Gram-Schmidt), Theorem (L'Hôpital rule), Proposition (pair of sets) and "
            "Definition (LU decomposition).") in md


@pytest.mark.parametrize("text,word", [
    ("as Exercise @exr:to-three says", "Exercise"),
    ("as in Section @sec:sets", "Section"),
    ("by theorem @thm:three", "theorem"),
    ("by Theorems @thm:three and @thm:four", "Theorems"),
    ("as Pitfall @pit:zero says", "Pitfall"),
])
def test_a_kind_word_before_a_reference_prints_twice(handbook, text, word):
    """R011: the reference prints its kind word, so a kind word right before it prints twice."""
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}."), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    got = [d for d in check(Book(root)) if d.code == "R011"]
    assert [(d.level, d.path, d.line) for d in got] == [("warning", PAIRS, 5)]
    assert got[0].msg.startswith(f"the word {word} before @") and "prints twice" in got[0].msg


@pytest.mark.parametrize("text", [
    "by @thm:three and @exr:to-three",            # no word before
    "by Equation @eq:sum-rule",                 # an equation prints only its number
    "the next Theorem, @thm:three",             # a comma between
    "this exercise and @exr:to-three",              # a word between
])
def test_no_doubled_kind_word(handbook, text):
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}."), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    assert [d for d in check(Book(root)) if d.code == "R011"] == []


@pytest.mark.parametrize("text, noun", [
    ("by Euler's lemma @thm:three", "lemma"),
    ("by the Theorem @exr:to-three", "Theorem"),
    ("by the corollaries @thm:three and @thm:four", "corollaries"),
    ("by the definition @thm:three[(b)]", "definition"),
])
def test_a_noun_before_a_reference_of_another_kind(handbook, text, noun):
    """R012: "Weyl's theorem @cor:x" prints two nouns in a row, "Weyl's theorem Corollary 8.2"."""
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}."), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    got = [d for d in check(Book(root)) if d.code in ("R011", "R012")]
    assert [(d.code, d.level, d.path, d.line) for d in got] == [("R012", "warning", PAIRS, 5)]
    assert got[0].msg.startswith(f"the noun {noun} right before @") and f"\"{noun} (@" in got[0].hint


@pytest.mark.parametrize("text", [
    "by Euler's lemma (@thm:three)",             # in parentheses
    "by Euler's lemma [@thm:three]",             # in brackets
    "by the definition @eq:sum-rule",            # an equation prints only its number
    "in the model @thm:three",                   # a name that is not in the list
    "by the sublemma @thm:three",                # another word
    "by the lemma, @thm:three",                  # a comma between
    "by the lemma `@thm:three`",                 # code
    "by theorem @thm:three",                     # its own kind word: R011
])
def test_no_noun_before_a_reference(handbook, text):
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}."), "content/Y1-counting/volume.yaml": Y1_DRAFT})
    assert [d for d in check(Book(root)) if d.code == "R012"] == []


@pytest.mark.parametrize("text, ref", [
    ("by @Thm:three", "@Thm:three"),
    ("as @Exr:to-three says", "@Exr:to-three"),
    ("by @THM:three and @thm:three", "@THM:three"),
    ("by Theorem @Thm:three", "@Thm:three"),
])
def test_a_reference_with_a_capital_kind(handbook, text, ref):
    """R013: the kind of a label is lower case, so "@Thm:x" is no reference, and the page and the book printed it as it
    is with no word of the check before mhb 0.2.50."""
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}.")})
    got = [d for d in check(Book(root)) if d.code == "R013"]
    assert [(d.level, d.path, d.line) for d in got] == [("fault", PAIRS, 5)]
    kind, rest = ref[1:].split(":")
    assert got[0].msg.startswith(f"{ref} is no reference") and got[0].hint == f"write @{kind.lower()}:{rest}"


@pytest.mark.parametrize("text", [
    "by `@Thm:three`",                          # code
    "by $x @Thm:three$",                        # a formula
    "by\n\n$$\n@Thm:three\n$$\n",               # a display formula
    "by\n\n```text\n@Thm:three\n```\n",         # a block of code
    "write to a@Thm:three",                     # an address
    "by @thm:three",                            # a reference
    "by @Thm: three",                           # no label after the colon
])
def test_no_reference_with_a_capital_kind(handbook, text):
    root = handbook({PAIRS: page("Pairs", f"It is so, {text}.")})
    assert [d for d in check(Book(root)) if d.code == "R013"] == []


def test_a_citation_needs_its_work(handbook):
    root = handbook({PAIRS: page("Pairs", "As [@nobody2020] says.")})
    assert ("R005", PAIRS, 5) in codes(root)


@pytest.mark.parametrize("body,word", [
    ("::: exercise exr:x {level=5}\nA.\n:::", "level from 1 to 4"),
    ("::: exercise exr:x\nA.\n:::", "level from 1 to 4"),
    ("::: note {for=everyone}\nA.\n:::", "for=parents"),
    ("::: lemmas lem:x\nA.\n:::", "is not a block"),
    ("A <span>word</span>.", "raw HTML"),
    ("A note.[^1]\n\n[^1]: The note.", "footnotes"),
    ("![A dot](dot.png)", "images"),
    ("# A heading", "only ## and ###"),
    ("::: solution exr:to-three\nA.\n:::", "belongs in solutions.md"),
    ("```\ncode\n```", "needs a language"),
    ("::: theorem thm:x\nA.", "is not closed"),
])
def test_forms_that_the_format_does_not_allow(handbook, body, word):
    root = handbook({PAIRS: page("Pairs", body)})
    got = [d for d in check(Book(root)) if d.code == "S004"]
    assert got and word in got[0].msg and got[0].path == PAIRS


def test_an_exercise_has_one_solution(handbook):
    sol = "content/Y1-counting/01-small-numbers/solutions.md"
    two = "::: solution exr:to-three\nA.\n:::\n\n::: solution exr:to-three\nB.\n:::"
    root = handbook({sol: page("Solutions", two)})
    got = [(d.code, d.line) for d in check(Book(root))]
    assert got == [("E002", 9)]


def test_a_line_of_solutions_md_outside_its_blocks(handbook):
    """S008: the build keeps only the solution, hint and answer blocks of solutions.md. A loose paragraph or code
    block is lost; a heading, a blank line and the lines inside a block are right."""
    sol = "content/Y1-counting/01-small-numbers/solutions.md"
    body = ("## Exercises\n\n::: solution exr:to-three\nOne, two, three.\n\n```text\n1 2 3\n```\n:::\n\n"
            "A loose paragraph.\n\n```text\nloose\n```\n\n::: answer chk:count\nThree.\n:::")
    root = handbook({sol: page("Solutions", body)})
    got = [(d.code, d.level, d.line) for d in check(Book(root)) if d.code == "S008"]
    assert got == [("S008", "fault", 15), ("S008", "fault", 17)]


def test_a_solution_names_an_exercise(handbook):
    sol = "content/Y1-counting/01-small-numbers/solutions.md"
    root = handbook({sol: page("Solutions", "::: solution exr:none\nA.\n:::")})
    assert [d.code for d in check(Book(root))] == ["R002"]


def test_the_lean_box(handbook):
    root = handbook({PAIRS: page("Pairs", "::: lean thm:three\n:::\n\n::: lean pit:zero\n:::")})
    os.makedirs(os.path.join(root, "lean"))
    decls = [{"label": "thm:three", "name": "Math3.Y1.three", "statement": "theorem three : 1 + 1 + 1 = 3",
              "axioms": ["propext"]}]
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"decls": decls}, f)
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    assert "Lean name: `Math3.Y1.three`" in md and "theorem three : 1 + 1 + 1 = 3" in md
    assert "The proof in Lean is complete." in md
    assert [(d.code, "names a statement" in d.msg) for d in check(Book(root))] == [("R001", True)]
    decls[0]["axioms"].append("sorryAx")
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"decls": decls}, f)
    book = Book(root)
    assert "The proof in Lean is not complete yet." in book.markdown(book.volume("Y1"))[0]


@pytest.mark.parametrize("doc, why", [
    ("The check.\n\nIn Lean: `c T`. Partial: the step to `C` is left out.", "the step to `C` is left out."),
    ("Partial: part 2\n  is left out.\n\nMore text.", "part 2 is left out."),
    ("The whole statement.", None),
    ("Non-Partial: no.", None),
    ("Partial:   ", None),
])
def test_the_part_that_a_lean_statement_leaves_out(doc, why):
    from mhb.md import lean_partial
    assert lean_partial({"docstring": doc}) == why
    assert lean_partial(None) is None and lean_partial({}) is None


def test_a_partial_lean_box(handbook):
    """A tie whose docstring has "Partial:" gives the box the title "In Lean (partial)" and, in English, the line
    with the part that Lean leaves out; another language gives a fixed line and the place of the statement."""
    langs = ("languages:\n"
             "  - tag: en\n    full_tag: en-US\n    folder: content\n    url: /\n    name: English\n"
             "    script: Latn\n    order: 1\n    state: source\n"
             "  - tag: vi\n    full_tag: vi-VN\n    folder: i18n/vi\n    url: /vi/\n    name: Tiếng Việt\n"
             "    script: Latn\n    order: 2\n    state: planned\n    terminology: i18n/vi/terms.yaml\n")
    root = handbook({PAIRS: page("Pairs", "::: lean thm:three\n:::\n\n::: lean thm:two\n:::"),
                     "i18n/languages.yaml": langs})
    os.makedirs(os.path.join(root, "lean"))
    decls = [{"label": "thm:three", "name": "Math3.Y1.three", "statement": "theorem three : 1 + 1 + 1 = 3",
              "axioms": [], "file": "Math3/Y1/Ch01Small.lean", "lines": [41, 44],
              "docstring": "Three ones.\n\nIn Lean: `three`. Partial: the order of the sum is left out."},
             {"label": "thm:two", "name": "Math3.Y1.two", "statement": "theorem two : 1 + 1 = 2", "axioms": [],
              "docstring": "Two ones."}]
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"repository": "o/lean", "commit": "abc123", "decls": decls}, f)
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    assert md.count('title="In Lean (partial)"') == 1 and md.count('title="In Lean"') == 1
    assert "The Lean statement covers only part of the text: the order of the sum is left out." in md
    assert md.index("covers only part") < md.index("Lean name: `Math3.Y1.three`") < md.index("Math3.Y1.two")
    book = Book(root, "vi")
    md = book.markdown(book.volume("Y1"))[0]
    assert md.count('title="Trong Lean (một phần)"') == 1 and "the order of the sum" not in md
    assert ("Phát biểu trong Lean chỉ bao quát một phần của văn bản. Chú thích của phát biểu trong math3-lean, "
            "[Math3/Y1/Ch01Small.lean, dòng 41](https://github.com/o/lean/blob/abc123/Math3/Y1/Ch01Small.lean#L41), "
            "cho biết phần nào.") in md


def test_the_messages_of_a_partial_box_keep_the_key_of_the_books():
    """book_builder_hash leaves out the lines of IN_MARKDOWN: the Markdown of a volume, in its key, holds them."""
    from mhb import __main__ as m
    path = os.path.join(os.path.dirname(m.__file__), "i18n", "en", "strings.yaml")
    data = m._builder_bytes(path).decode("utf-8")
    assert "lean.partial" not in data and "kind.lean_partial" not in data and "kind.lean: " in data


def test_a_long_lean_statement_is_cut_in_print(handbook):
    """The PDF and the EPUB show the first LEAN_LINES lines of a long statement and where the rest is; the site
    shows all of it (.lean-full), and a short statement stays whole."""
    from mhb.md import LEAN_LINES, lean_shown
    root = handbook({PAIRS: page("Pairs", "::: lean thm:three\n:::")})
    os.makedirs(os.path.join(root, "lean"))
    long = "\n".join(f"  (h{k} : {k} = {k})" for k in range(20))
    decls = [{"label": "thm:three", "name": "Math3.Y1.three", "statement": long, "axioms": [],
              "file": "Math3/Y1/Ch01Small.lean", "lines": [41, 60]}]
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"repository": "o/lean", "commit": "abc123", "decls": decls}, f)
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    short = md[md.index("::: {.lean-short}"):md.index("::: {.lean-full}")]
    assert "(h7 : 7 = 7)" in short and "(h8 : 8 = 8)" not in short
    assert ("... (full statement: math3-lean, [Math3/Y1/Ch01Small.lean, line 41]"
            "(https://github.com/o/lean/blob/abc123/Math3/Y1/Ch01Small.lean#L41))") in short
    assert "(h19 : 19 = 19)" in md[md.index("::: {.lean-full}"):]
    assert lean_shown("a\nb") == (["a", "b"], False) and len(lean_shown(long)[0]) == LEAN_LINES
    decls[0]["statement"] = "theorem three : 1 + 1 + 1 = 3"
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"decls": decls}, f)
    book = Book(root)
    md = book.markdown(book.volume("Y1"))[0]
    assert "theorem three : 1 + 1 + 1 = 3" in md and "lean-short" not in md and "full statement" not in md


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_the_cut_lean_statement_in_print_and_on_the_site():
    import subprocess

    from mhb.latex import pandoc_latex
    from mhb.paths import asset
    md = ('::: {#lean-a .box .lean latex-env="mhbleanbox" title="In Lean"}\nLean name: `A.a`\n\n'
          "::: {.lean-short}\n```lean\nshortline\n```\n\nthe rest is elsewhere\n:::\n\n"
          "::: {.lean-full}\n```lean\nfullline\n```\n:::\n\n:::\n")
    tex = pandoc_latex(md)
    assert "shortline" in tex and "the rest is elsewhere" in tex and "fullline" not in tex
    html = subprocess.run(["pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", "html", "--lua-filter",
                           asset("filters", "site.lua")], input=md, capture_output=True, text=True, check=True).stdout
    assert "fullline" in html and "shortline" not in html and "elsewhere" not in html
    assert html.index('<details class="lean"') < html.index("fullline") < html.index("</details>")


def test_faults_give_the_line_of_the_file(handbook):
    root = handbook({PAIRS: page("Pairs", "Line five.\n\nLine seven, by @thm:none.")})
    d = next(d for d in check(Book(root)) if d.code == "R002")
    assert (d.path, d.line) == (PAIRS, 7)
    assert str(d).startswith(f"{PAIRS}:7:1: R002 fault: @thm:none names no label")


def test_front_and_back_matter(handbook):
    root = handbook({
        "content/Y1-counting/00-front/01-preface.md": page("Preface", "This volume counts."),
        "content/Y1-counting/99-back/01-tables.md": page("Tables", "A table of sums, see @sec:preface."),
    })
    md = md_of(root)
    assert "# Preface {#sec-preface}" in md
    assert '# Appendix A: Tables {#sec-tables}' in md
    assert md.index("# Preface") < md.index("# Small numbers") < md.index("# Appendix A") < md.index("# Solutions")
    assert "see [Preface](#sec-preface)." in md


# ------------------------------------------------------------------ Go listings (X001)
GO = """package count

// Count returns the number of things.
func Count(xs []int) int {
\t// region count
\tn := 0
\tfor range xs {
\t\tn++
\t}
\treturn n
\t// endregion
}
"""
LISTING = ("Text.\n\n```go file=examples/Y1/count/count.go region=count\n"
           "n := 0\nfor range xs {\n    n++\n}\nreturn n\n```")


def test_a_go_listing_is_a_code_block_with_its_file(handbook):
    root = handbook({PAIRS: page("Pairs", LISTING), "examples/Y1/count/count.go": GO})
    md = md_of(root)
    assert '```{.go data-file="examples/Y1/count/count.go" data-region="count"}\nn := 0\n' in md
    assert '::: codesrc\n[`examples/Y1/count/count.go`]{latex-cmd="mhbcodesrc"}\n:::' in md
    assert md.index("::: codesrc") < md.index("```{.go")
    assert codes(root) == []


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_pandoc_reads_the_go_listing_as_code():
    # the form of the content format is no code block for pandoc; the form mhb writes is
    from mhb.latex import pandoc_latex
    assert "\\begin{Highlighting}" not in pandoc_latex("```go file=x.go region=a\nfunc f() {}\n```\n")
    tex = pandoc_latex('```{.go data-file="x.go" data-region="a"}\nfunc f() {}\n```\n')
    assert "\\begin{Highlighting}" in tex and "\\KeywordTok{func}" in tex


@pytest.mark.parametrize("files, body, line, words", [
    ({}, LISTING, 7, "does not exist"),
    ({"examples/Y1/count/count.go": GO.replace("region count", "region other")}, LISTING, 7, "has no region count"),
    ({"examples/Y1/count/count.go": GO}, LISTING.replace("n++", "n += 1"), 10, "the file has 'n++'"),
    ({"examples/Y1/count/count.go": GO}, LISTING.replace("\nreturn n", ""), 11, "stops before the end"),
    ({"examples/Y1/count/count.go": GO}, LISTING.replace("return n", "return n\n// more"), 13, "more lines"),
    ({}, LISTING.replace(" region=count", ""), 7, "needs file= and region="),
    ({}, "Text.\n\n```go\nfunc f() {}\n```", 7, "needs file= and region="),
    ({}, LISTING.replace("examples/Y1", "../Y1"), 7, "not under examples/"),
])
def test_a_go_listing_that_is_not_its_region(handbook, files, body, line, words):
    root = handbook({PAIRS: page("Pairs", body), **files})
    got = [d for d in check(Book(root)) if d.code == "X001"]
    assert [(d.path, d.line) for d in got] == [(PAIRS, line)]
    assert words in got[0].msg and got[0].hint


# ------------------------------------------------------------------ code blocks in an algorithm and after text
CODE = "```go file=examples/Y1/count/count.go region=count\nn := 0\nfor range xs {\n    n++\n}\nreturn n\n```"


@pytest.mark.parametrize("inside", [
    CODE,                                           # right after the line that opens the block
    "\n" + CODE,                                    # after a blank line
    "Count the things of `xs` as @thm:three says.\n" + CODE,     # right after a line of prose
    "1. set $n = 0$\n2. add one for each\n\n" + CODE,           # after the steps
])
def test_a_go_listing_in_an_algorithm_is_code(handbook, inside):
    """A fence in an algorithm opens a code block as in the text. Before, the converter read each line of an algorithm
    as prose, so the fence ```go file=... region=... went to pandoc as it was and the page printed it as text."""
    body = f"Text.\n\n::: algorithm alg:count-things (Count the things)\n{inside}\n:::"
    root = handbook({PAIRS: page("Pairs", body), "examples/Y1/count/count.go": GO})
    md = md_of(root)
    assert "```go file=" not in md
    assert '```{.go data-file="examples/Y1/count/count.go" data-region="count"}\nn := 0\nfor range xs {\n' in md
    algo = md[md.index('::: {.algorithm latex-env="mhbalgo"}'):]
    assert algo.index("\n\n::: codesrc\n") < algo.index("```{.go")
    assert codes(root) == []


def test_a_go_listing_in_an_algorithm_is_checked(handbook):
    body = f"Text.\n\n::: algorithm alg:count-things (Count the things)\n{CODE.replace('n++', 'n += 1')}\n:::"
    root = handbook({PAIRS: page("Pairs", body), "examples/Y1/count/count.go": GO})
    got = [d for d in check(Book(root)) if d.code == "X001"]
    assert [(d.path, d.line) for d in got] == [(PAIRS, 11)] and "the file has 'n++'" in got[0].msg


def test_a_go_listing_right_after_text_gets_a_blank_line(handbook):
    """The name of the file is a div, and pandoc reads a div only after a blank line."""
    root = handbook({PAIRS: page("Pairs", "The function `Count` does it:\n" + CODE),
                     "examples/Y1/count/count.go": GO})
    assert "does it:\n\n::: codesrc\n" in md_of(root)
    assert codes(root) == []


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
@pytest.mark.parametrize("body", [
    "::: algorithm alg:count-things (Count the things)\n" + CODE + "\n:::",
    "::: algorithm alg:count-things (Count the things)\nThe steps.\n\n" + CODE + "\n:::",
    "The function `Count` does it:\n" + CODE,
])
def test_pandoc_sets_the_listing_as_code(handbook, body):
    from mhb.latex import pandoc_latex
    root = handbook({PAIRS: page("Pairs", body), "examples/Y1/count/count.go": GO})
    tex = pandoc_latex(md_of(root))
    assert "\\begin{Highlighting}" in tex and "\\mhbcodesrc{" in tex
    assert "region=" not in tex and "codesrc" not in tex.replace("\\mhbcodesrc", "")


# ------------------------------------------------------------------ a fence that prints no code block (S012)
@pytest.mark.parametrize("body, line, words", [
    ("```text\na\n```text\nb\n```", 7, "does not end a code block at ```text"),
    ("::: algorithm alg:count-things (Count)\n```text\na\n``` text\n:::", 8, "does not end a code block"),
    ("$$\n```text\nx\n```\n$$", 6, "inside display math"),
    ("@fig:dots shows them.\n\n::: figure fig:dots2 {fig=y1-dots width=0.5}\n```text\nx\n```\nDots.\n:::", 8,
     "inside a figure"),
])
def test_a_fence_that_prints_no_code_block_is_a_fault(handbook, body, line, words):
    root = handbook({PAIRS: page("Pairs", body)})
    got = [d for d in check(Book(root)) if d.code == "S012"]
    assert [(d.level, d.path, d.line) for d in got] == [("fault", PAIRS, line)]
    assert words in got[0].msg and got[0].hint


def test_fences_that_print_code_blocks_are_right(handbook):
    body = ("Text.\n```text\na\n```\n\n````text\n```\nb\n````\n\n- an item\n\n  ```text\nc\n  ```\n\n"
            "::: algorithm alg:count-things (Count)\n1. count\n```text\nd\n```\n:::")
    root = handbook({PAIRS: page("Pairs", body)})
    assert [d for d in check(Book(root)) if d.code == "S012"] == []


# ------------------------------------------------------------------ inline math that pandoc does not read (S006)
@pytest.mark.parametrize("text, col", [
    ("the lines $c_1 = $ constant and $c_2 = $ constant", 11),
    ("a $ x$ here", 3),
    ("it costs $5 and $x$", 10),
    ("$x$5 is wrong", 1),
    ("$x$, $y$ and $$z$$ are right", None),
    ("a dollar \\$5 and `$ x` in code are right", None),
    ("$\\{x \\mid x > 0\\}$ is right", None),
])
def test_dollars_that_pandoc_does_not_read(text, col):
    from mhb.md import dollars
    assert dollars(text) == (None if col is None else col - 1)


# ------------------------------------------------------------------ a bar in the math of a table row (S011)
@pytest.mark.parametrize("tex, fix", [
    ("A|z|^2 + C = 0", "A\\lvert z\\rvert^2 + C = 0"),
    ("\\{x | x > 0\\}", "\\{x \\mid x > 0\\}"),
    ("|a| + |b|", "\\lvert a\\rvert + \\lvert b\\rvert"),
])
def test_the_fix_of_a_bar_in_math(tex, fix):
    from mhb.md import table_bars, unbar
    assert unbar(tex) == fix
    assert table_bars(f"| ${tex}$ | m |") == [(2, tex)]


def test_a_bar_in_the_math_of_a_table_row_is_a_fault(handbook):
    """S011 shows the fix; \\|, \\lvert, \\mid, a bar in code and a bar in the math of a paragraph are right."""
    body = ("| Symbol | Meaning |\n| :--- | :--- |\n| $(A, B)$ | the circle $A|z|^2 = B$ |\n"
            "| $\\|v\\|$ | the norm, $\\lvert z\\rvert$, $\\{x \\mid x > 0\\}$, `a|b` |\n\n"
            "In a paragraph $|x|$ is right.")
    root = handbook({PAIRS: page("Pairs", body)})
    got = [d for d in check(Book(root)) if d.code == "S011"]
    assert [(d.level, d.line, d.col) for d in got] == [("fault", 7, 25)]
    assert "write $A\\lvert z\\rvert^2 = B$" in got[0].hint


# ------------------------------------------------------------------ TeX in a table row outside $...$ (S013)
@pytest.mark.parametrize("row, got", [
    ("| $x$ | the angle \\alpha of the lines |", (18, "\\alpha")),
    ("| $F$ | the field F_p of p elements |", (18, "F_p")),
    ("| $E$ | the curve y^2 = x^3 - x |", (18, "y^2")),
    ("| $N$ | the count N_{n} of points |", (18, "N_{")),
    ("| $\\alpha$ | the angle $x_1$, `a_b` and `\\alpha` in code, the snake_case word |", None),
    ("| $a$ | b |", None),
    ("The field F_p in a paragraph is not a row.", None),
])
def test_tex_in_a_table_row(row, got):
    from mhb.md import table_tex
    assert table_tex(row) == got


def test_tex_in_a_table_row_is_a_warning(handbook):
    """S013 is a warning in a row of a table; display math and a paragraph are right."""
    body = ("| Symbol | Meaning |\n| :--- | :--- |\n| $E$ | the curve y^2 = x^3 - x |\n| $F$ | the field $F_p$ |\n\n"
            "$$\n| x |^2\n$$\n\nIn a paragraph F_p is not checked.")
    root = handbook({PAIRS: page("Pairs", body)})
    got = [d for d in check(Book(root)) if d.code == "S013"]
    assert [(d.level, d.line, d.col) for d in got] == [("warning", 7, 19)]
    assert "y^2" in got[0].msg


# ------------------------------------------------------------------ a formula in words in a summary (S014)
@pytest.mark.parametrize("row, lang, got", [
    ("| $x$ | the angle alpha of the lines |", "en", "alpha"),
    ("| $f$ | f(x) = 0 at the roots |", "en", "="),
    ("| $a$ | a -> b, the map |", "en", "->"),
    ("| $B$ | the beta numbers, the gamma function and the Dirac delta |", "en", None),
    ("| $B$ | các số beta và hàm gamma |", "vi", None),
    ("| $p$ | số pi của đường tròn |", "vi", None),
    ("| $p$ | the number pi |", "en", "pi"),
    ("| $a$ | $a = b$, `x = 1`, [@thm:pairs] and <br> |", "en", None),
    ("| $a$ | the angle \\alpha |", "en", None),     # S013, not S014
    ("The angle alpha in a paragraph is not a row.", "en", None),
])
def test_a_formula_in_words_in_a_row(row, lang, got):
    from mhb.md import summary_formula
    assert summary_formula(row, lang) == got


def test_a_formula_in_words_is_a_warning_only_in_a_summary(handbook):
    """S014 warns in a row of summary.md; the same row in a section is right."""
    row = "| Symbol | Meaning |\n| :--- | :--- |\n| $f$ | f(x) = 0 at the roots |\n"
    root = handbook({PAIRS: page("Pairs", row),
                     "content/Y1-counting/01-small-numbers/summary.md": page("Summary", row)})
    got = [d for d in check(Book(root)) if d.code == "S014"]
    assert [(d.level, d.path.endswith("summary.md")) for d in got] == [("warning", True)]
    assert "=" in got[0].msg


# ------------------------------------------------------------------ curly quotes in pandoc attributes (S007)
@pytest.mark.parametrize("text, col", [
    ("Ta gọi [độ dài]{.idx sub=“của vectơ”} của nó", 26),
    ("the [length]{.idx sub=‘of a vector’} of it", 23),
    ("## Lines {#sec:lines title=“Lines”}", 28),
    ('the [length]{.idx sub="of a vector"} of it', None),
    ('::: theorem thm:three {title="Euclid’s lemma"}', None),
    ("“Quoted” text and a set $\\{“a”\\}$ and `{.x a=“b”}` are right", None),
])
def test_curly_quotes_in_attributes(text, col):
    from mhb.md import curly
    assert curly(text) == (None if col is None else col - 1)


def test_curly_quotes_in_attributes_are_a_fault(handbook):
    """S007 is a fault in the text, in a heading, and once in a block of solutions.md, whose body is read again."""
    sol = "content/Y1-counting/01-small-numbers/solutions.md"
    body = "## Pairs {#sec:pairs-of-things title=“Pairs”}\n\nA [pair]{.idx sub=“of things”} is two."
    answer = "::: answer chk:count\nThree [pairs]{.idx sub=“of things”}.\n:::"
    root = handbook({PAIRS: page("Pairs", body), sol: page("Solutions", answer)})
    got = [(d.code, d.level, d.path, d.line) for d in check(Book(root)) if d.code == "S007"]
    assert got == [("S007", "fault", PAIRS, 5), ("S007", "fault", PAIRS, 7), ("S007", "fault", sol, 6)]


def test_inline_math_with_a_space_is_a_fault(handbook):
    body = "Line five.\n\nThe lines $c_1 = $ constant and $c_2 = $ constant.\n\n$$\nx = $ y\n$$\n\n```text\n$ x\n```"
    root = handbook({PAIRS: page("Pairs", body)})
    got = [(d.code, d.path, d.line, d.col) for d in check(Book(root))]
    assert got == [("S006", PAIRS, 7, 11)]


@pytest.mark.parametrize("title, want", [
    ("C*-algebras", "C\\*-algebras"),
    ("C*-algebras and C*-subalgebras", "C\\*-algebras and C\\*-subalgebras"),
    ("*Ab initio* methods", "*Ab initio* methods"),
    ("**Bold** and C*", "**Bold** and C\\*"),
    ("The $C^*$-algebra of $x_1$", "The $C^*$-algebra of $x_1$"),
    ("snake_case and `a*b`", "snake\\_case and `a*b`"),
    ("_x_ and y_", "_x_ and y\\_"),
    ("A *b* c* d", "A *b* c\\* d"),
    ("Already C\\*-algebras", "Already C\\*-algebras"),
    ("See [x](#sec-a_b)", "See [x](#sec-a_b)"),
])
def test_a_title_escapes_a_star_that_opens_no_emphasis(title, want):
    """A * or _ of a title that opens or closes no emphasis gets a backslash, outside code, mathematics and links;
    emphasis stays (#94)."""
    from mhb.md import escape_title
    assert escape_title(title) == want


def test_a_heading_with_a_plain_star_keeps_its_attributes(handbook):
    root = handbook({SETS: page("C*-sets", "Text.")})
    assert "# C\\*-sets {#" in md_of(root)


DOLLAR_LINES = [(r"$\$$", [r"\$"]), (r"a marker $\star \$$ at the left", [r"\star \$"]),
                (r"it costs \$5 and \$6", []), (r"$a + b$ and $c$", ["a + b", "c"]),
                (r"The tape is $\$111\#11\#\#1\#$ for the registers $3, 2$.", [r"\$111\#11\#\#1\#", "3, 2"]),
                ("$a\nb$", []), (r"$x \\$ and $y$", [r"x \\", "y"])]


@pytest.mark.parametrize("line,tex", DOLLAR_LINES)
def test_an_escaped_dollar_does_not_end_inline_math(line, tex):
    """A \\$ inside inline math is a dollar sign of the formula, not its end: $\\$$ is one formula (F5 put the
    marker $\\$$ on a tape, and P003 read the formula "\\"). A formula still ends at a line break."""
    import types

    from mhb import epub, index, md, notation, texcheck
    page = types.SimpleNamespace(body=line, rel="p.md", line0=1)
    note = types.SimpleNamespace(expand=lambda s: s)
    assert [f.tex for f in texcheck.from_files([page], note, False)] == [t.replace("&", "&amp;") for t in tex]
    for pattern in (md._MATH, epub._MATH, index._MATH, notation._MATHS):
        assert [m.group(0)[1:-1] for m in pattern.finditer(line)] == tex


def test_a_volume_code_right_before_a_reference_prints_once(handbook):
    """The author writes only the reference, and it prints the code of its volume. When the text right before it
    names the same volume already, as "Y1, @thm:three" or "(Y1, @thm:three)", the code prints once, not
    "Y1, Y1, Theorem 1.2". Other text before the reference stays as the author wrote it."""
    md = md_of(handbook({"content/Y2-adding/01-sums/01-two-sets.md": page("Two sets", "\n\n".join([
        "By Y1, @thm:three, two and one make three.",
        "Y1 @thm:three at the start of a line, and (Y1, @thm:three) in brackets.",
        "Y1, @thm:three and @thm:three.",
        "Y1, Chapter 1, @thm:three.",
        "XY1, @thm:three.",
        "| a | b |\n|---|---|\n| Y1, @thm:three | 1 |"]))}), "Y2")
    assert "By Y1, Theorem 1.2, two and one make three." in md
    assert "Y1 Theorem 1.2 at the start of a line, and (Y1, Theorem 1.2) in brackets." in md
    assert "Y1, Theorem 1.2 and Y1, Theorem 1.2." in md
    assert "Y1, Chapter 1, Y1, Theorem 1.2." in md
    assert "XY1, Y1, Theorem 1.2." in md
    assert "| Y1, Theorem 1.2 | 1 |" in md
    assert md.count("Y1, Y1") == 1           # in "XY1, Y1, Theorem 1.2" only


@pytest.mark.parametrize(("loc", "vi"), [
    ("Theorem 1.8.5", "Định lý 1.8.5"),
    ("Chapter 4", "Chương 4"),
    ("Section 3.2", "Mục 3.2"),
    ("Lemma 2.1 and Corollary 2.4", "Bổ đề 2.1 và Hệ quả 2.4"),
    ("Theorems 2.1 and 2.3", "Định lý 2.1 và 2.3"),
    ("Chapters 4-6", "Chương 4-6"),
    ("Appendices A and B", "Phụ lục A và B"),
    ("Chapter IV, Exercise 12", "Chương IV, Bài tập 12"),
    ("Equation (3.1)", "Công thức (3.1)"),
    ("pp. 12-15", "pp. 12-15"),
    ("p. 7 and Proposition 3", "p. 7 và Mệnh đề 3"),
    ("Theorem of Kolmogorov", "Theorem of Kolmogorov"),
    ("Section Notes", "Section Notes"),
    ("§3.2", "§3.2"),
])
def test_a_vietnamese_page_prints_the_words_of_a_citation_locator_in_vietnamese(loc, vi):
    """The words come from kind.* of strings.yaml, as in the cross-references; a word that is not a kind stays."""
    from types import SimpleNamespace

    from mhb.md import Converter
    from mhb.strings import Strings
    page = SimpleNamespace(text_lang="vi", s=Strings("vi"), _loc=None)
    assert Converter._locator(page, loc) == vi
    english = SimpleNamespace(text_lang="en", s=Strings("vi"), _loc=None)      # a file the book prints in English
    assert Converter._locator(english, loc) == loc
    assert Converter._locator(SimpleNamespace(text_lang="en", s=Strings("en"), _loc=None), loc) == loc

