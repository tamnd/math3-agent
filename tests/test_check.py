"""Tests of the checks of concepts, notation, prose, anatomy, references, budgets and allowances.

    uv run pytest
"""

from __future__ import annotations

import json
import os
import shutil

import pytest
from conftest import make

from mhb import budget, prose
from mhb.__main__ import main
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"
Y1CH = "content/Y1-counting/01-small-numbers/chapter.yaml"
Y1IDX = "content/Y1-counting/01-small-numbers/index.md"
Y1SUM = "content/Y1-counting/01-small-numbers/summary.md"
Y2SEC = "content/Y2-adding/01-sums/01-two-sets.md"
Y2IDX = "content/Y2-adding/01-sums/index.md"
Y2SUM = "content/Y2-adding/01-sums/summary.md"
CONCEPTS = "concepts/Y.yaml"
SET = """
- id: set
  term: {en: set}
  forms: {en: [sets]}
  home: Y1/01-small-numbers/01-sets
"""


def page(title: str, body: str) -> str:
    return f"---\ntitle: {title}\n---\n\n{body}\n"


def found(root: str, volumes=None) -> list[tuple[str, str, int]]:
    return [(d.code, d.path, d.line) for d in check(Book(root), volumes)]


def md_of(root: str, code: str) -> str:
    book = Book(root)
    return book.markdown(book.volume(code))[0]


# ------------------------------------------------------------------ concepts
def test_a_concept_prints_its_term_with_a_link_and_its_home(handbook):
    body = "Two [[set|sets]] and one [[set]] make a [[set]] of things."
    root = handbook({Y2SEC: page("Two sets", body)})
    assert found(root) == []
    md = md_of(root, "Y2")
    # another volume: no link, and the home once in the chapter, in the margin of the PDF
    assert ("Two sets[Y1 §1.1]{.homeref latex-cmd=\"mhbhomeref\"} and one set make a set of things." in md)
    root = handbook({PAIRS: page("Pairs", "A pair is a [[set]] of two things, by @sec:sets.")})
    md = md_of(root, "Y1")
    # the same chapter: a link to the home and no home reference
    assert "A pair is a [set](#sec-sets) of two things" in md and "homeref" not in md


def test_concepts_before_their_home_and_promises(handbook):
    idx = page("Small numbers", "::: figure fig:dots {fig=y1-dots}\nThree dots.\n:::\n\nYou count the dots of "
               "@fig:dots and make a [[pair]], or a [[pair>]]. At the end you can:\n\n- count;\n- make pairs.")
    extra = {CONCEPTS: SET + "- id: pair\n  term: pair\n  home: Y1/01-small-numbers/02-pairs\n"
                             "- id: group\n  term: group\n",
             Y1CH: "title: Small numbers\nbudget: 10\nconcepts: [set, pair]\n",
             PAIRS: page("Pairs", "A **pair** has two things.\n\nThen [[group>]], and [[group]], and [[nothing]]."),
             Y1IDX: idx}
    got = check(Book(handbook(extra)))
    assert [(d.code, d.path, d.line, d.level) for d in got] == [
        ("C003", PAIRS, 7, "fault"),           # [[nothing]]: no concept
        ("C003", PAIRS, 7, "fault"),           # [[group]]: no home and not forward
        ("C009", PAIRS, 7, "listed"),          # [[group>]]: a promise
        ("C003", Y1IDX, 9, "fault"),           # [[pair]] before its home; [[pair>]] is fine
    ]
    assert "used before its home Y1/01-small-numbers/02-pairs" in got[3].msg


def test_bold_terms_and_their_homes(handbook):
    extra = {PAIRS: page("Pairs", "A **pair** has two things, and a **set** has more.")}
    got = check(Book(handbook(extra)))
    assert [(d.code, d.line) for d in got] == [("C001", 5), ("C001", 5)]
    assert "not the term of a concept" in got[0].msg and "whose home is Y1/01-small-numbers/01-sets" in got[1].msg
    # the home without its bold term, and chapter.yaml without the concept
    extra = {SETS: page("Sets", "A set is a collection of things, and @thm:none."),
             Y1CH: "title: Small numbers\nbudget: 10\nconcepts: [sum]\n"}
    got = [(d.code, d.path) for d in check(Book(handbook(extra))) if d.code.startswith("C")]
    assert got == [("C002", CONCEPTS), ("C002", Y1CH), ("C002", Y1CH)]


def test_the_registry_is_checked(handbook):
    extra = {CONCEPTS: SET + "- id: sum\n  term: sum\n  requires: [set, group, ring]\n"
                             "- id: group\n  term: group\n  requires: [sum]\n"
                             "- id: field\n  home: Y1/09-none/01-x\n  colour: red\n"}
    got = [(d.code, d.line, d.msg) for d in check(Book(handbook(extra)))]
    assert ("C005", 5, "concept sum requires ring, which is no concept") in got
    assert any(c == "C005" and "cycle" in m for c, _, m in got)
    assert ("S003", 11, "concept field: `colour` is not a field of a concept") in got
    assert any(c == "S003" and "`term`" in m for c, _, m in got)
    assert any(c == "C002" and "which the volume.yaml of Y1 does not list" in m for c, _, m in got)


def test_prerequisites_and_homes_not_written(handbook):
    extra = {CONCEPTS: SET + "- id: sum\n  term: sum\n  prerequisites: [set, ring]\n  first_met: Y1\n"
                             "  home: Y1/01-small-numbers/09-later\n"
                             "- id: pair\n  term: pair\n  home: Y8/01-x/01-y\n"
                             "- id: both\n  term: both\n  prerequisites: [set]\n  requires: [set]\n"}
    got = check(Book(handbook(extra)))
    plain = [(d.code, d.level, d.msg) for d in got]
    assert ("C005", "fault", "concept sum requires ring, which is no concept") in plain
    assert ("C002", "warning", "the home Y1/01-small-numbers/09-later of concept sum is not written yet") in plain
    assert any(c == "C002" and lv == "fault" and "Y8, which is not a volume" in m for c, lv, m in plain)
    assert any(c == "S003" and "give the prerequisites once" in m for c, _, m in plain)


def test_volumes_and_link_sections(handbook):
    # Y1 has no prerequisite, so it cannot use a concept of Y2
    y2 = {CONCEPTS: SET + "- id: sum\n  term: sum\n  home: Y2/01-sums/01-two-sets\n",
          "content/Y2-adding/01-sums/chapter.yaml": "title: Sums\nbudget: 10\nconcepts: [sum]\n",
          Y2SEC: page("Two sets", "A **sum** puts two sets together.")}
    body = "A pair is two things.\n\n## Sums {#sec:sums-link link=Y2}\n\nA [[sum]] of two.\n\n## Later\n\nA [[sum]]."
    root = handbook({**y2, PAIRS: page("Pairs", body)})
    got = check(Book(root))
    assert [(d.code, d.line) for d in got] == [("C006", 13)]      # line 9 is in the Link section
    assert "which is not a prerequisite of Y1" in got[0].msg
    # a reference to a Link section, and a link to no volume
    body = "By @sec:sums-link.\n\n## Sums {#sec:sums-link link=Y2}\n\nA [[sum]].\n\n## More {#sec:more link=Y9}"
    root = handbook({**y2, PAIRS: page("Pairs", body)})
    got = check(Book(root))
    assert [(d.code, d.line) for d in got] == [("C006", 5), ("C006", 11)]
    assert "refers to a Link section" in got[0].msg and "Y9" in got[1].msg


def test_prerequisites_are_read_first_wherever_they_stand_in_the_series(handbook):
    # the series puts Y2 before Y1 (shelf order), but Y2 needs Y1, so Y1 is read first and Y2 may use its concepts
    series = "title: Math 3.0\nauthor: Duc-Tam Nguyen\nlicense: CC BY-NC-SA 4.0\nvolumes: [Y2, Y1]\n"
    root = handbook({"content/series.yaml": series, Y2SEC: page("Two sets", "Two [[set|sets]] put together.")})
    assert found(root) == []
    # within one volume the order still counts: Y1 uses [[pair]] in its opening, before the home of pair
    extra = {"content/series.yaml": series,
             CONCEPTS: SET + "- id: pair\n  term: pair\n  home: Y1/01-small-numbers/02-pairs\n",
             Y1CH: "title: Small numbers\nbudget: 10\nconcepts: [set, pair]\n",
             PAIRS: page("Pairs", "A **pair** has two things."),
             Y1IDX: page("Small numbers", "::: figure fig:dots {fig=y1-dots}\nThree dots.\n:::\n\nYou count the "
                         "dots of @fig:dots and make a [[pair]]. At the end you can:\n\n- count;\n- make pairs."),
             Y2SEC: page("Two sets", "Two [[set|sets]] make a [[pair]].")}
    got = check(Book(handbook(extra)))
    assert [(d.code, d.path, d.line) for d in got] == [("C003", Y1IDX, 9)]
    # the other way round: Y1 does not need Y2, so a concept of Y2 is C006 wherever Y2 stands
    extra = {CONCEPTS: SET + "- id: sum\n  term: sum\n  home: Y2/01-sums/01-two-sets\n",
             "content/Y2-adding/01-sums/chapter.yaml": "title: Sums\nbudget: 10\nconcepts: [sum]\n",
             Y2SEC: page("Two sets", "A **sum** puts two sets together."),
             PAIRS: page("Pairs", "A pair is not a [[sum]].")}
    for order in ("[Y1, Y2]", "[Y2, Y1]"):
        series_o = series.replace("[Y2, Y1]", order)
        got = check(Book(handbook({**extra, "content/series.yaml": series_o})))
        assert [d.code for d in got] == ["C006"]


# ------------------------------------------------------------------ notation
REGISTRY = """
- latex: '\\mathbb{N}'
  macro: '\\N'
  meaning: the natural numbers
  volume: Y1
- latex: 'n'
  meaning: a count
  volume: Y1
  local:
    - scope: Y2/01-sums
      meaning: the number of terms of a sum
- latex: '\\lvert #1 \\rvert'
  macro: '\\abs'
  args: 1
  meaning: the absolute value of a number
  volume: Y2
"""
TABLE = "\n\n| Symbol | Meaning | Section |\n| --- | --- | --- |\n"


def test_the_tables_against_the_registry(handbook):
    rows = ("| $\\N$ | the natural numbers | @sec:sets |\n| $n$ | the count of dots | @sec:sets |\n"
            "| $\\abs{x}$ | the absolute value of $x$ | @sec:sets |\n")
    y2 = "| $n$ | the number of terms of a sum | @sec:two-sets |\n| $\\mathbb{Q}$ | the rational numbers | " \
         "@sec:two-sets |\n| $n$ | the size of a set | @sec:two-sets |\n"
    root = handbook({"notation/registry.yaml": REGISTRY, Y1SUM: page("Summary", "You can count." + TABLE + rows),
                     Y2SUM: page("Summary", "You can add." + TABLE + y2)})
    got = [(d.code, d.path, d.line) for d in check(Book(root))]
    assert got == [("C007", Y2SUM, 10), ("C008", Y2SUM, 11)]
    # a check of Y1 alone still checks the tables of Y2: a change of the registry can break another volume
    assert found(root, ["Y1"]) == got
    # the macros become their LaTeX in the mathematics, for the PDF and the EPUB alike
    root = handbook({"notation/registry.yaml": REGISTRY, PAIRS: page("Pairs", "So $n \\in \\N$ and $\\abs{-2} = 2$.")})
    assert "So $n \\in {\\mathbb{N}}$ and ${\\lvert -2 \\rvert} = 2$." in md_of(root, "Y1")


DOTS = """
# the form of the handbook: a map, and a dot for each argument
symbols:
  - latex: '\\operatorname{rank} .'
    macro: '\\rank'
    meaning: the rank of a matrix
    volume: Y1
  - latex: '\\mathbf{.}'
    meaning: a vector
    volume: Y1
  - latex: '\\le'
    macro: '\\le'
    meaning: less than or equal to
    volume: Y1
  - latex: '\\{ . \\}'
    macro: '\\{ \\}'
    meaning: the set of the things listed
    volume: Y1
"""


def test_the_registry_as_a_map_with_dots(handbook):
    rows = ("| $\\rank A$ | the rank of a matrix | @sec:sets |\n| $\\mathbf{v}$ | a vector | @sec:sets |\n"
            "| $\\le$ | less than or equal to | @sec:sets |\n")
    root = handbook({"notation/registry.yaml": DOTS, Y1SUM: page("Summary", "You can count." + TABLE + rows),
                     PAIRS: page("Pairs", "So $\\rank A \\le \\rank{B}$ and $\\{3\\}$.")})
    assert [(d.code, d.line, d.msg) for d in check(Book(root)) if d.level == "fault"] == []
    # \rank is defined by its dot form; \le is the LaTeX command itself, so it stays
    assert "So ${\\operatorname{rank} A} \\le {\\operatorname{rank} B}$ and $\\{3\\}$." in md_of(root, "Y1")


COMMANDS = """
symbols:
  - latex: '. \\leftarrow .'
    macro: '\\leftarrow'
    meaning: the assignment of a value
    volume: Y1
  - latex: '\\Pr[.]'
    macro: '\\Pr'
    meaning: the probability of an event in a game
    volume: Y1
  - latex: '\\mathbb{C}'
    macro: '\\C'
    meaning: the complex numbers
    volume: Y1
"""


def test_a_command_inside_its_latex_only_names_the_symbol(handbook):
    # the registry of C9 Ch1 (math3-handbook#2823): `\\leftarrow` and `\\Pr` became macros of 2 and 1 arguments whose
    # bodies held them again, and the build rewrote each `\\leftarrow` and `\\Pr` of every book five times
    rows = ("| $x \\leftarrow y$ | the assignment of a value | @sec:sets |\n"
            "| $\\Pr[E]$ | the probability of an event in a game | @sec:sets |\n"
            "| $\\C$ | the complex numbers | @sec:sets |\n")
    text = "So $k \\leftarrow k + 1$, $\\Pr[E] \\le \\Pr[F]$ and $z \\in \\C$."
    root = handbook({"notation/registry.yaml": COMMANDS, Y1SUM: page("Summary", "You can count." + TABLE + rows),
                     PAIRS: page("Pairs", text)})
    got = [(d.code, d.line, d.msg) for d in check(Book(root)) if d.code in ("S003", "C007", "C008")]
    assert got == []
    reg = Book(root).notation
    lr, pr, c = reg.symbols
    assert (lr.names, lr.defines, lr.clash, lr.args) == (True, False, False, 0)
    assert (pr.names, pr.defines, pr.clash, pr.args) == (True, False, False, 0)
    # `\\C` is no command of LaTeX or KaTeX: a macro of its own, which the build replaces
    assert (c.names, c.defines, c.clash) == (False, True, False)
    assert "So $k \\leftarrow k + 1$, $\\Pr[E] \\le \\Pr[F]$ and $z \\in {\\mathbb{C}}$." in md_of(root, "Y1")


def test_a_known_command_with_another_body_is_a_fault(handbook):
    reg = ("symbols:\n"
           "  - latex: '\\operatorname{deg} .'\n    macro: '\\Deg'\n    meaning: the degree\n    volume: Y1\n"
           "  - latex: '\\mathbb{N}'\n    macro: '\\N'\n    meaning: the natural numbers\n    volume: Y1\n"
           "  - latex: '\\mathrm{P}(.)'\n    macro: '\\Pr'\n    meaning: a chance\n    volume: Y1\n"
           "  - latex: '\\mathbb{C}'\n    macro: '\\C'\n    meaning: the complex numbers\n    volume: Y1\n"
           "  - latex: '\\operatorname{lt}'\n    macro: '\\leftarrow'\n    meaning: a leading term\n    volume: Y1\n")
    root = handbook({"notation/registry.yaml": reg, PAIRS: page("Pairs", "So $\\Pr(A) \\leftarrow \\N + \\C$.")})
    got = [(d.code, d.line, d.msg) for d in check(Book(root)) if d.code == "S003"]
    # \\N is \\mathbb{N} in KaTeX too, and \\C is no command of KaTeX; \\Pr and \\leftarrow get another body
    assert [(c, ln) for c, ln, _ in got] == [("S003", 10), ("S003", 18)]
    assert "the macro \\Pr is a command of LaTeX or KaTeX, and the registry gives it another body" in got[0][2]
    assert "the macro \\leftarrow is a command of LaTeX or KaTeX" in got[1][2]
    # a fault defines nothing, so the build leaves the command of every book as it is
    assert "So $\\Pr(A) \\leftarrow {\\mathbb{N}} + {\\mathbb{C}}$." in md_of(root, "Y1")
    got = {s.macro: (s.defines, s.clash) for s in Book(root).notation.symbols}
    assert got == {"\\Deg": (True, False), "\\N": (True, False), "\\Pr": (False, True), "\\C": (True, False),
                   "\\leftarrow": (False, True)}


def test_the_list_of_katex_commands_is_the_katex_of_the_site():
    import subprocess

    from mhb.paths import asset
    from mhb.texcheck import node_dir
    have = open(asset("site", "katex-commands.txt"), encoding="utf-8").read()
    assert "\\leftarrow\n" in have and "\\Pr\n" in have and "\\N\t\\mathbb{N}\n" in have and "\n\\C\n" not in have
    d = node_dir()
    if not shutil.which("node") or not os.path.isdir(os.path.join(d, "node_modules", "katex")):
        pytest.skip("needs node and the KaTeX of the site, installed before (no npm in the tests)")
    out = subprocess.run(["node", asset("site", "katex-commands.mjs")], capture_output=True, text=True, check=True,
                         env={**os.environ, "MHB_NODE_DIR": d}).stdout
    assert out == have, "make site/katex-commands.txt again with site/katex-commands.mjs"


def test_the_most_fixed_form_wins(tmp_path):
    from mhb.diag import Diags
    from mhb.notation import load_registry
    reg = "symbols:\n  - {latex: '-.', meaning: the opposite of a number, volume: Y1}\n" \
          "  - {latex: '-\\mathbf{.}', meaning: the opposite of a vector, volume: Y1}\n"
    reg += "  - {latex: '\\mathbf{.}', meaning: a vector, volume: Y1}\n" \
           "  - {latex: '. \\times .', meaning: the cross product, volume: Y1}\n"
    (tmp_path / "notation").mkdir()
    (tmp_path / "notation" / "registry.yaml").write_text(reg)
    notation = load_registry(str(tmp_path), {"Y1"}, None, Diags())
    assert notation.find_form("-\\mathbf{v}").meaning == "the opposite of a vector"
    assert notation.find_form("-a").meaning == "the opposite of a number"
    # each argument has its braces in pairs: this is not \mathbf of "u}\times\mathbf{v"
    assert notation.find_form("\\mathbf{u}\\times\\mathbf{v}").meaning == "the cross product"
    assert notation.find_form("\\mathbf{v}").meaning == "a vector"
    assert notation.find_form("\\mathbf{u}\\times") is None


def test_the_registry_entries(handbook):
    reg = REGISTRY + "- latex: '\\mathbb{N}'\n  meaning: the counting numbers\n  volume: Y1\n" \
                     "- latex: '\\mathcal{F}'\n  meaning: a family\n  volume: Y7\n  macro: 'F1'\n"
    got = [(d.code, d.level, d.line) for d in check(Book(handbook({"notation/registry.yaml": reg})))]
    assert got == [("C007", "warning", 16), ("C008", "fault", 16),       # the same symbol twice
                   ("C007", "warning", 19), ("S003", "fault", 19), ("S003", "fault", 19)]   # no volume Y7, a bad macro


# ------------------------------------------------------------------ prose
def test_prose_rules():
    w = prose.load_words()
    text = page("T", "This is obviously true, and in order to see it we count a lot of `stuff`.\n\n"
                     "This kind of set is fine, but it is kind of big.\n\n"
                     "The $x$ and @thm:x are words, e.g. here. " + " ".join(["word"] * 36) + ".")
    got = [(f.code, f.line, f.col) for f in prose.check(text, w)]
    assert got == [("W002", 5, 9), ("W002", 5, 29), ("W005", 5, 57), ("W005", 7, 37), ("W003", 9, 1)]
    passive = " ".join(["The set is given by a rule.", "A count is made."] * 3 + ["We count it."] * 3)
    got = prose.check(page("T", passive), w)
    assert [(f.code, f.line) for f in got] == [("W004", 5)] and "6 of 9 sentences (67%)" in got[0].message
    assert prose.check(page("T", "```text\nobviously\n```\n\n$$\nx = obviously\n$$"), w) == []


def test_the_banned_list_of_the_handbook(handbook):
    root = handbook({"style/banned.yaml": "- {word: distinct, reason: a test}\n",
                     PAIRS: page("Pairs", "Obviously, a pair has two things.")})
    got = [(d.code, d.path, d.line, d.msg) for d in check(Book(root))]
    assert got == [("W002", SETS, 8, '"distinct" is on the banned list (a test)')]


# ------------------------------------------------------------------ anatomy and references
def test_the_anatomy_of_a_chapter(handbook):
    root = handbook({"content/Y1-counting/01-small-numbers/notes.md": None})
    assert found(root) == [("S002", Y1CH, 1)]
    idx = page("Small numbers", "- count\n\n::: figure fig:dots {fig=y1-dots}\nDots.\n:::")
    assert found(handbook({"content/Y1-counting/01-small-numbers/index.md": idx})) == [
        ("S002", "content/Y1-counting/01-small-numbers/index.md", 5)]


def test_released_labels_and_figures_and_records(handbook):
    extra = {".mhb/labels-released.txt": "# released in 0.1.0\nthm:three\nthm:gone\n",
             PAIRS: page("Pairs", "::: figure fig:late {fig=y1-dots}\nLate.\n:::\n\nSee @fig:late."),
             "refs/knuth1997.yaml": "key: knuth1997\ntype: book\nauthors: [Donald Knuth]\ntitle: Art\npublisher: AW\n"
                                    "year: 1997\n"}
    root = handbook(extra)
    assert found(root) == [("R003", ".mhb/labels-released.txt", 3),
                           ("R004", PAIRS, 5), ("R005", "refs/knuth1997.yaml", 1)]
    assert ("R005", "refs/knuth1997.yaml", 1) not in found(root, ["Y1"])   # only a check of all volumes


# ------------------------------------------------------------------ budgets
def test_budgets_from_the_words(handbook):
    words = " ".join(["word"] * 700)
    root = handbook({PAIRS: page("Pairs", words + "\n\n" + words),
                     Y1CH: "title: Small numbers\nbudget: 2\nconcepts: [set]\n"})
    got = [d for d in check(Book(root)) if d.code.startswith("B")]
    # an estimate can be wrong, so it gives a warning; only pages counted in a build give a fault
    assert [(d.code, d.level, d.path, d.line) for d in got] == [("B001", "warning", Y1CH, 2)]
    assert "estimated from the words" in got[0].msg and "over its budget of 2" in got[0].msg
    assert got[0].hint == "build the volume to count the pages"


def test_budgets_from_the_last_build(handbook):
    root = handbook()
    book = Book(root)
    vol = book.volume("Y1")
    toc = ("\\contentsline {chapter}{Contents}{iii}{section*.1}%\n"
           "\\contentsline {chapter}{\\numberline {1}Small numbers}{1}{section*.2}%\n"
           "\\contentsline {section}{\\numberline {1.1}Sets}{2}{section*.3}%\n"
           "\\contentsline {chapter}{Solutions}{12}{section*.9}%\n")
    assert budget.toc_pages(toc, 22) == {"1": 11}
    budget.record(root, vol, toc, 23)
    data = json.load(open(os.path.join(root, ".cache", "pages", "Y1.json")))
    assert data["pages"] == 23 and data["chapters"]["1"]["pages"] == 11
    got = [(d.code, d.level, d.msg) for d in check(Book(root)) if d.code.startswith("B")]
    assert got == [("B002", "warning", "the volume Y1 has 23 pages (counted in the last build), 15% over its budget "
                                       "of 20")]
    budget.record(root, vol, toc, 30)
    got = [(d.code, d.level) for d in check(Book(root)) if d.code.startswith("B")]
    assert got == [("B002", "fault")]
    # a change of the chapter: its pages are the count of the last build, scaled by its words
    root = handbook({PAIRS: page("Pairs", "A pair has two things, as @thm:three[(a)] and @sec:sets say.")})
    assert [d.code for d in check(Book(root)) if d.code.startswith("B")] == []
    ch = Book(root).volume("Y1").chapters[0]
    chs, _ = budget.counts(root, "Y1")
    pages, how, built = budget.pages_of(ch, chs["1"], budget.PER_PAGE)
    assert how == "scaled from the 11 pages of its last build by its words" and built and pages < 11


def test_budgets_count_the_lean_boxes(handbook):
    """A ::: lean box counts as the lines it shows in the PDF, so a scaled count sees a box that comes or goes. A
    count of a build before the boxes were counted scales by the words alone."""
    root = handbook()
    os.makedirs(os.path.join(root, "lean"))
    long = "\n".join(f"(h{k} : {k} = {k})" for k in range(30))
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"decls": [{"label": "thm:three", "statement": long}]}, f)
    lean = budget.lean_statements(root)
    assert budget.lean_units(long) == budget.LEAN_LINE * (budget.LEAN_FRAME + 8 + 1)
    assert budget.lean_units("theorem t : True") == budget.LEAN_LINE * (budget.LEAN_FRAME + 1)
    vol = Book(root).volume("Y1")
    budget.record(root, vol, _toc(11), 20)
    chs, _ = budget.counts(root, "Y1")
    assert chs["1"][-1]["lean"] == 1
    plain = budget.units(vol.chapters[0], lean)
    # the same chapter with a box: the words hardly change, the scaled pages go up by the lines of the box
    root2 = handbook({PAIRS: page("Pairs", "A pair has two things.\n\n::: lean thm:three\n:::")})
    os.makedirs(os.path.join(root2, "lean"), exist_ok=True)
    with open(os.path.join(root2, "lean", "book.json"), "w") as f:
        json.dump({"decls": [{"label": "thm:three", "statement": long}]}, f)
    ch = Book(root2).volume("Y1").chapters[0]
    boxed = budget.units(ch, lean)
    assert boxed - budget.units(ch) == budget.lean_units(long)
    rec = {"pages": 11, "units": plain, "hash": "x", "lean": 1}
    pages, how, built = budget.pages_of(ch, [rec], budget.PER_PAGE, lean)
    assert built and pages == 11 * boxed / plain
    old = {"pages": 11, "units": plain, "hash": "x"}          # no "lean" mark: the words alone
    pages, _, _ = budget.pages_of(ch, [old], budget.PER_PAGE, lean)
    assert pages == 11 * budget.units(ch) / plain


def _boxed(handbook, statement: str):
    """Y1 with a ::: lean box in Chapter 1 and its statement in lean/book.json."""
    root = handbook({PAIRS: page("Pairs", "A pair has two things.\n\n::: lean thm:three\n:::")})
    os.makedirs(os.path.join(root, "lean"), exist_ok=True)
    with open(os.path.join(root, "lean", "book.json"), "w") as f:
        json.dump({"decls": [{"label": "thm:three", "statement": statement}]}, f)
    return root


def test_budgets_leave_out_the_lean_boxes(handbook, tmp_path_factory):
    """B001 and B002 judge a chapter without its ::: lean boxes: the budgets are for the prose, the figures and the
    exercises. A build keeps the words of the boxes, and the check takes off LEAN_PAGE times their share of the
    pages. The book keeps the boxes."""
    long = "\n".join(f"(h{k} : {k} = {k})" for k in range(30))
    root = _boxed(handbook, long)
    vol = Book(root).volume("Y1")
    ch = vol.chapters[0]
    lean = budget.lean_statements(root)
    assert budget.boxes(ch, lean) == budget.lean_units(long)
    budget.record(root, vol, _toc(14), 20)          # 14 pages against a budget of 10: a fault with the boxes
    c = json.load(open(os.path.join(root, ".cache", "pages", "Y1.json")))["chapters"]["1"]
    assert c["lean_units"] == budget.lean_units(long) and c["units"] == budget.units(ch, lean)
    share = c["lean_units"] / c["units"]
    assert budget.box_share(ch, budget.counts(root, "Y1")[0]["1"], lean) == share
    bare = 14 * (1 - budget.LEAN_PAGE * share)
    assert 8 < bare < 11                             # under the budget once the box is out
    # B002 takes the same pages off the count of the volume: 20 pages with the box
    assert [d for d in check(Book(root)) if d.code.startswith("B")] == []
    budget.record(root, vol, _toc(14), 30)
    got = [(d.code, d.level, d.msg) for d in check(Book(root)) if d.code.startswith("B")]
    total = 30 - 14 + bare
    assert got == [("B002", "warning", f"the volume Y1 has {round(total)} pages (counted in the last build, 30 with "
                                       f"its Lean boxes), {round(100 * (total / 20 - 1))}% over its budget of 20")]
    # with no box, the same 14 pages are a fault, as before
    plain = make(tmp_path_factory.mktemp("plain"))
    budget.record(plain, Book(plain).volume("Y1"), _toc(14), 20)
    got = [(d.code, d.level, d.msg) for d in check(Book(plain)) if d.code == "B001"]
    assert got == [("B001", "fault", "chapter 1 has 14 pages (counted in the last build), 40% over its budget of 10")]


def test_budgets_leave_out_the_lean_boxes_of_an_old_count(handbook, tmp_path_factory):
    """A count of a build before 0.2.44 has no "lean_units": the check takes the share of the boxes from the source,
    for a count of the same source, a scaled count and an estimate."""
    long = "\n".join(f"(h{k} : {k} = {k})" for k in range(30))
    root = _boxed(handbook, long)
    vol = Book(root).volume("Y1")
    ch = vol.chapters[0]
    lean = budget.lean_statements(root)
    budget.record(root, vol, _toc(22), 30)
    share = budget.lean_units(long) / budget.units(ch, lean)
    for p in (budget.path(root, "Y1"), os.path.join(budget.store_dir(), "Y1.json")):
        data = json.load(open(p))
        for c in data["chapters"].values():
            for x in (c if isinstance(c, list) else [c]):
                del x["lean_units"]
        json.dump(data, open(p, "w"))
    known = budget.counts(root, "Y1")[0]["1"]
    assert "lean_units" not in known[-1]
    assert budget.box_share(ch, known, lean) == share
    bare = 22 * (1 - budget.LEAN_PAGE * share)
    assert 12.5 < bare < 22
    got = [(d.code, d.level, d.msg) for d in check(Book(root)) if d.code == "B001"]
    assert got == [("B001", "fault", f"chapter 1 has {round(bare)} pages (counted in the last build, 22 with its Lean "
                                     f"boxes), {round(100 * (bare / 10 - 1))}% over its budget of 10")]
    # a change of the chapter in another clone: the old count from the store, scaled, less the boxes of the source
    other = make(tmp_path_factory.mktemp("clone"),
                 {PAIRS: page("Pairs", "A pair has two things, and three.\n\n::: lean thm:three\n:::")})
    shutil.copytree(os.path.join(root, "lean"), os.path.join(other, "lean"))
    och = Book(other).volume("Y1").chapters[0]
    known = budget.counts(other, "Y1")[0]["1"]
    pages, how, built = budget.pages_of(och, known, budget.PER_PAGE, lean)
    assert how.startswith("scaled") and built
    assert budget.box_share(och, known, lean) == budget.lean_units(long) / budget.units(och, lean)
    got = [d.msg for d in check(Book(other)) if d.code == "B001"]
    assert got and "22 pages of its last build by its words, " in got[0] and "with its Lean boxes)" in got[0]
    # a count with no "lean" mark at all (before 0.2.35) also takes the share from the source
    assert budget.box_share(ch, [{"pages": 16, "units": 100, "hash": "x"}], lean) == share
    # no lean/book.json and no box: nothing to take off
    assert budget.box_share(Book(make(tmp_path_factory.mktemp("plain"))).volume("Y1").chapters[0], [], {}) == 0.0
    assert budget.without_boxes(10, 0.9) == 0.0


def _toc(pages: int) -> str:
    return ("\\contentsline {chapter}{\\numberline {1}Small numbers}{1}{section*.2}%\n"
            f"\\contentsline {{chapter}}{{Solutions}}{{{pages + 1}}}{{section*.9}}%\n")


def test_budgets_from_the_store(handbook, tmp_path_factory):
    """A build in one clone gives the pages to a new clone of the same handbook, as `mhb publish` and a new worktree
    have: B001 is a fault from the count, with no build in the new clone."""
    root = handbook()
    budget.record(root, Book(root).volume("Y1"), _toc(14), 20)       # 14 pages against a budget of 10
    other = make(tmp_path_factory.mktemp("clone"))
    assert not os.path.exists(os.path.join(other, ".cache", "pages"))
    got = [(d.code, d.level, d.msg) for d in check(Book(other)) if d.code == "B001"]
    assert got == [("B001", "fault", "chapter 1 has 14 pages (counted in the last build), 40% over its budget of 10")]


def test_a_budget_fault_does_not_stop_a_release(handbook, capsys):
    """B001 is a fault of `mhb check` (a pull request), but a release ships the book and its notes list the chapter.
    A fault of a reference still stops the release."""
    from mhb import release
    root = handbook()
    budget.record(root, Book(root).volume("Y1"), _toc(14), 20)       # 14 pages against a budget of 10
    assert main(["check", "--root", root]) == 1
    bad, _, soft = release.faults(Book(root))
    assert bad == [] and [d.code for d in soft] == ["B001"]
    assert "1 of the faults are page budgets, which do not stop a release" in capsys.readouterr().err
    text = release.notes("v0.1.0", "abc", "0.2.18", [], "o/r", [], soft)
    assert ("Over the page budget" in text and "chapter 1 has 14 pages (counted in the last build), 40% over its "
            "budget of 10" in text)
    root = handbook({PAIRS: page("Pairs", "By @thm:none.")})
    bad, _, soft = release.faults(Book(root))
    assert [d.code for d in bad] == ["R002"] and [d.code for d in soft] == ["B001"]


def test_budgets_scaled_from_the_last_build(handbook):
    """A change of a chapter after its build: the count of the build, scaled by the words of the chapter now. It can
    be a fault, as a count is."""
    root = handbook()
    vol = Book(root).volume("Y1")
    budget.record(root, vol, _toc(9), 20)
    u = budget.units(vol.chapters[0])
    assert [d.code for d in check(Book(root)) if d.code == "B001"] == []
    words = " ".join(["word"] * (u // 2))           # the chapter grows by about a half: 9 pages become about 13
    root = handbook({PAIRS: page("Pairs", "A pair has two things, as @thm:three[(a)] and @sec:sets say.\n\n" + words)})
    got = [d for d in check(Book(root)) if d.code == "B001"]
    assert [(d.level, d.path, d.line) for d in got] == [("fault", Y1CH, 2)]
    assert "(scaled from the 9 pages of its last build by its words)" in got[0].msg
    assert got[0].hint == "cut, or split the chapter"


def test_budgets_estimate_with_the_measured_page(handbook, tmp_path_factory):
    """With no count of the chapter, the estimate divides by the words of a page that a build measured."""
    root = handbook()
    vol = Book(root).volume("Y1")
    u = budget.units(vol.chapters[0])
    assert budget.per_page(root, "Y1", ["Y1"]) == budget.PER_PAGE
    budget.record(root, vol, _toc(4), 10)
    assert budget.per_page(root, "Y1", ["Y1", "Y2"]) == u / 4
    assert budget.per_page(root, "Y2", ["Y1", "Y2"]) == u / 4     # of any volume, when Y2 has no build


# ------------------------------------------------------------------ allowances
def test_allowances(handbook, capsys):
    long = " ".join(["word"] * 40) + "."
    body = f"<!-- mhb:allow W003 the list reads best as one sentence -->\n{long}\n\n{long}\n\n" \
           "<!-- mhb:allow W002 -->\nObviously.\n\n<!-- mhb:allow W005 nothing to allow -->\nPlain text."
    root = handbook({PAIRS: page("Pairs", body)})
    got = check(Book(root))
    assert [(d.code, d.level, d.line) for d in got] == [("W003", "warning", 8), ("S004", "fault", 10),
                                                         ("W002", "fault", 11), ("S004", "warning", 13)]
    assert [(a.line, a.codes, a.used) for a in got.allowed] == [(5, ("W003",), 1)]
    assert "mhb:allow" not in md_of(root, "Y1")
    assert main(["check", "--root", root, "--allowed"]) == 1
    out = capsys.readouterr()
    assert f"{PAIRS}:5: W003 allowed (1): the list reads best as one sentence" in out.out
    assert "2 faults, 2 warnings, 1 allowed" in out.err


def test_the_banned_list_with_entries(handbook):
    """The handbook's own form: `entries:` with `phrase`, `context` for a word banned in one sense, marks to W001."""
    root = handbook({"style/banned.yaml": "entries:\n"
                     "  - {phrase: distinct, group: hype, reason: a test}\n"
                     "  - {phrase: deep, group: hype, reason: praise, context: as praise}\n"
                     "  - {phrase: \"\\u2014\", group: marks, reason: no em dash}\n",
                     SETS: "---\ntitle: Sets\n---\n\nA distinct and deep idea.\n"})
    got = [(d.code, d.level) for d in check(Book(root)) if d.path == SETS and d.code.startswith("W")]
    assert got == [("W002", "fault"), ("W006", "warning")]


def test_a_phrase_that_the_context_allows_is_not_a_hit(handbook):
    """'simply connected' in the context of "simply" (and an `allow` list) is allowed, with a space or a hyphen;
    "simply" alone is still a hit, and a quote of the word alone (as 'just') allows nothing."""
    root = handbook({"style/banned.yaml": "entries:\n"
                     "  - {phrase: simply, group: false-ease, reason: ease,"
                     " context: \"as false ease; 'simply connected' in topology is allowed\"}\n"
                     "  - {phrase: just, group: false-ease, reason: ease,"
                     " context: \"as only easy; 'just' in the sense of exactly is allowed\"}\n"
                     "  - {phrase: deep, group: hype, reason: praise, context: as praise, allow: [deep learning]}\n",
                     SETS: "---\ntitle: Sets\n---\n\nThe disc is simply connected. A simply-connected set.\n\n"
                     "Simply Connected domains. We simply add. Deep learning is just a name. A deep idea.\n"})
    got = [(d.code, d.line, d.col) for d in check(Book(root)) if d.path == SETS and d.code == "W006"]
    assert got == [("W006", 7, 30), ("W006", 7, 59), ("W006", 7, 74)]     # simply add, just, a deep idea
    w = prose.load_words(root)
    assert w.allowed["just"] is None and w.allowed["simply"].search("simply  connected")
    assert prose.allowed_phrases("deep", {"allow": ["deep learning"], "context": "'deep'"}) == ["deep learning"]


# ------------------------------------------------------------------ the records of refs/ (R006)
def test_journal_and_booktitle_are_names_of_the_venue(tmp_path):
    from mhb.refs import Ref
    art = {"type": "article", "authors": ["Alan M. Turing"], "title": "Rounding-off errors in matrix processes",
           "journal": "The Quarterly Journal of Mechanics and Applied Mathematics", "volume": 1, "number": 1,
           "pages": "287-308", "year": 1948}
    assert ("*The Quarterly Journal of Mechanics and Applied Mathematics* 1(1), 287-308, 1948."
            in Ref("turing1948", art).cite())
    paper = {"type": "inproceedings", "authors": ["A. B"], "title": "T", "booktitle": "Proceedings of X", "year": 2000}
    assert "T. *Proceedings of X*, 2000." in Ref("b2000", paper).cite()
    assert "*V*" in Ref("v", {**art, "venue": "V"}).cite()   # venue comes first


def test_a_field_out_of_the_schema_is_a_warning(handbook):
    rec = ("key: knuth1997\ntype: article\nauthors: [Donald Knuth]\ntitle: Art\njournal: J\nyear: 1997\n"
           "doi: 10.1/x\nnumber: 2\nopen: false\naccessed: 2026-12-15\nmonth: May\n")
    extra = {"refs/knuth1997.yaml": rec, PAIRS: page("Pairs", "See [@knuth1997].")}
    root = handbook(extra)
    got = [d for d in check(Book(root)) if d.code == "R006"]
    assert [(d.path, d.line, d.level) for d in got] == [("refs/knuth1997.yaml", 11, "warning")]
    assert "month" in got[0].msg and "journal" in got[0].hint
    root = handbook({"refs/knuth1997.yaml": "key: knuth\ntitle: [", PAIRS: None})
    assert [(d.code, d.level) for d in check(Book(root)) if d.code == "R006"] == [("R006", "fault")]


@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")
def test_a_url_with_a_tilde_stays_as_it_is():
    from mhb.latex import brace_scripts, break_names, guard_scripts, pandoc_latex
    from mhb.refs import Ref
    url = "https://mathcs.clarku.edu/~djoyce/java/elements/bookIX/bookIX.html"
    r = Ref("joyce1996b", {"type": "web", "authors": ["David E. Joyce"], "title": "Book IX", "url": url})
    tex = pandoc_latex(r.cite() + "\n")
    tex = guard_scripts(break_names(brace_scripts(tex)))
    assert f"\\url{{{url}}}" in tex
    # a run of capitals after the ~ is a path for break_names, but not inside \url and \href
    odd = "https://x.edu/~Joyce/Java/Elements.html"
    assert break_names(f"\\url{{{odd}}} and \\href{{{odd}}}{{text}}") == f"\\url{{{odd}}} and \\href{{{odd}}}{{text}}"
    assert break_names("See Foo/Bar.") == "See Foo/\\allowbreak{}Bar."


def test_a_check_with_nothing_changed_takes_its_results_from_the_store(handbook, monkeypatch, capsys):
    """A second check of the same files gives the same diagnostics from the store, without the checks; a change of
    one file checks again."""
    from mhb import check as chk
    root = handbook()
    first = check(Book(root))
    calls = []
    inner = chk.run_checks
    monkeypatch.setattr(chk, "run_checks", lambda *a, **k: calls.append(1) or inner(*a, **k))
    again = check(Book(root))
    assert calls == [] and list(again) == list(first)
    assert "nothing that the check reads changed" in capsys.readouterr().err
    assert [str(a) for a in again.allowed] == [str(a) for a in first.allowed]
    sets = os.path.join(root, "content", "Y1-counting", "01-small-numbers", "01-sets.md")
    with open(sets, "a", encoding="utf-8") as f:
        f.write("\nThis is very simple.\n")
    changed = check(Book(root))
    assert calls == [1] and list(changed) != list(first)
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    check(Book(root))
    assert calls == [1, 1]


def test_the_style_of_a_file_that_did_not_change_comes_from_the_store(handbook, monkeypatch):
    """After a change of one file, the style and prose checks read only that file; the faults are the same as a
    check that reads all."""
    from mhb import check as chk
    from mhb import prose as pr
    root = handbook()
    first = check(Book(root))
    read = []
    inner = pr.check
    monkeypatch.setattr(pr, "check", lambda text, words: read.append(text) or inner(text, words))
    sets = os.path.join(root, "content", "Y1-counting", "01-small-numbers", "01-sets.md")
    with open(sets, "a", encoding="utf-8") as f:
        f.write("\nThis is very simple.\n")
    changed = check(Book(root))
    assert len(read) == 1 and "This is very simple." in read[0]
    assert len(list(changed)) > len(list(first))
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    read.clear()
    full = chk.check(Book(root))
    assert len(read) > 1 and sorted(map(str, full)) == sorted(map(str, changed))


def test_budgets_borrow_the_rate_of_the_same_track(tmp_path, monkeypatch):
    """A volume with no build borrows the words of a page pooled over the built volumes of its own track: school
    books have big type and many pictures, so their rate would make a university estimate far too high."""
    store = tmp_path / "pages"
    store.mkdir()
    monkeypatch.setenv("MHB_PAGES_DIR", str(store))

    def built(code: str, units: int, pages: int):
        rec = {"chapters": {"1": [{"pages": pages, "units": units, "hash": "h", "at": 1}]}}
        (store / f"{code}.json").write_text(json.dumps(rec))

    built("S1", 4550, 10)                                     # 455 a page
    built("A1", 11000, 20)                                    # 550 a page
    built("N3", 5600, 10)                                     # 560 a page
    root = str(tmp_path / "hb")
    codes = ["S1", "S2", "A1", "N3", "N7"]
    assert budget.per_page(root, "N7", codes) == (11000 + 5600) / 30
    assert budget.per_page(root, "S2", codes) == 455
    assert budget.per_page(root, "A1", codes) == 550          # its own build first
    assert budget.per_page(root, "S2", ["S2", "A1"]) == 550   # no school build: any built volume
    assert budget.per_page(root, "N7", ["N7"]) == budget.PER_PAGE


def test_hyphens_that_print_as_a_dash_are_a_fault(handbook):
    """W009: the old title of kasami1968, "codes--I", printed "codes–I" on the site. The fault is at the line of the
    record, and also for a concept term, a chapter title and the prose of a page; the code of a page is no dash."""
    rec = ("key: kasami1968\ntype: article\nauthors: [Tadao Kasami]\n"
           "title: New generalizations of the Reed-Muller codes--I\njournal: J\nyear: 1968\n")
    extra = {"refs/kasami1968.yaml": rec,
             PAIRS: page("Pairs", "See [@kasami1968]. A pair -- two things. Run `mhb check --no-web`.")}
    root = handbook(extra)
    got = sorted((d.path, d.line, d.level) for d in check(Book(root)) if d.code == "W009")
    assert got == [(PAIRS, 5, "fault"), ("refs/kasami1968.yaml", 4, "fault")]
    rec = rec.replace("codes--I", "codes, I")
    root = handbook({"refs/kasami1968.yaml": rec, PAIRS: page("Pairs", "See [@kasami1968]. A pair.")})
    assert [d for d in check(Book(root)) if d.code == "W009"] == []
