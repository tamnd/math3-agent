"""S016 and S017, the lists that print wrong with no word from pandoc (mhb/lists.py)."""

import json
import os
import subprocess

import pytest
from conftest import translate

from mhb import lists
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
HEAD = "---\ntitle: Sets\n---\n\n"


def faults(text):
    return [(f.line, f.code) for f in lists.check(text)]


# the text, the lines with S016, and the number of list items that pandoc reads
RUN_ON = [
    ("Then\n1. a holds;\n2. b holds.\n", [2], 0),
    ("Then\n\n1. a holds;\n2. b holds.\n", [], 2),
    ("Then\n- a holds;\n- b holds.\n", [2], 0),
    ("Let\n$$ x = 1 . $$\n1. a\n2. b\n", [3], 0),
    ("Let\n$$\nx = 1\n$$\n\n1. a\n2. b\n", [], 2),
    ("1. a\n$$ x = 1 $$\n2. b\n", [], 2),                       # a display in an item, and the next item
    ("1. a\n\n$$ x = 1 $$\n2. b\n", [4], 1),                    # the display ends the list
    ("1. a\n\n   more of a\n2. b\n", [], 2),
    ("1. a\n\nA paragraph.\n2. b\n", [4], 1),
    ("1. a\n\nA paragraph.\n\n2. b\n", [], 2),
    ("Text.\n```text\nx\n```\n1. a\n", [], 1),
    ("## A heading\n1. a\n", [], 1),
    ("It costs \\$$x$ and\n- a\n", [2], 0),
]


def items(text) -> int:
    """The number of the list items that pandoc reads in the text."""
    out = subprocess.run(["pandoc", "-f", "markdown", "-t", "json"], input=text, capture_output=True, text=True,
                         check=True).stdout

    def count(x):
        if isinstance(x, dict):
            own = {"OrderedList": lambda c: len(c[1]), "BulletList": len}.get(x.get("t"))
            return (own(x["c"]) if own else 0) + sum(map(count, x.values()))
        return sum(map(count, x)) if isinstance(x, list) else 0
    return count(json.loads(out)["blocks"])


@pytest.mark.parametrize("text, lines, n", RUN_ON)
def test_a_list_directly_under_a_paragraph(text, lines, n):
    """The rule says the same as pandoc: with a fault, items are missing from the lists."""
    assert faults(text) == [(ln, "S016") for ln in lines]
    assert items(text) == n


@pytest.mark.parametrize("line, what", [("## Examples", "heading"), ("| a | b |", "table"), ("> a quote", "quote")])
def test_other_blocks_directly_under_a_paragraph(line, what):
    (f,) = lists.check(f"The form is\n$$ x = 1 . $$ {{#eq:x}}\n{line}\n")
    assert (f.line, f.code) == (3, "S016")
    assert f"this {what} as text" in f.message and f.hint == f"put a blank line before the {what}"
    assert lists.check(f"The form is\n$$ x = 1 . $$ {{#eq:x}}\n\n{line}\n") == []


@pytest.mark.parametrize("text, lines", [
    ("1. a\n2. b\n3. c\n5. d\n6. e\n", [4]),
    ("1. a\n\n   more\n\n3. b\n", [5]),
    ("1. a\n1. b\n", [2]),
    ("4. a\n5. b\n", []),                                       # a start number is kept
    ("1. a\n   1. a1\n   2. a2\n2. b\n   1. b1\n3. c\n", []),   # a list in a list
    ("1. a\n2. b\n\nText.\n\n1. c\n", []),
    ("1. a\n2. b\n\n1) c\n2) d\n", []),
    ("1. a\n3. b\n\n::: proof\n3. c\n:::\n", [2]),
    ("```text\n1. a\n3. b\n```\n", []),
    ("::: algorithm alg:count (Count)\nInput: a set.\n1. a\n3. b\n:::\n", []),
])
def test_the_numbers_of_a_list_run_on(text, lines):
    assert faults(text) == [(ln, "S017") for ln in lines]


def test_the_message_has_the_number_that_prints():
    got = [f.message for f in lists.check("1. a\n3. b\n2. c\n")]
    assert [m.split(", because")[0] for m in got] == ["the item 3 of the list prints as 2",
                                                      "the item 2 of the list prints as 3"]


def test_mhb_check_names_the_file_and_the_line(handbook):
    root = handbook({SETS: HEAD + "Then\n1. a holds;\n2. b holds.\n\nText.\n\n1. a\n3. b\n"})
    got = [(d.path, d.line, d.level, d.code) for d in check(Book(root)) if d.code in ("S016", "S017")]
    assert got == [(SETS, 6, "fault", "S016"), (SETS, 12, "fault", "S017")]


def test_a_translation_has_the_rule_too(handbook):
    root = handbook()
    p = next(p for p in translate(root, "01-sets.md", "Y1"))
    with open(p, "a", encoding="utf-8") as f:
        f.write("\nKhi đó\n1. a\n2. b\n")
    n = len(open(p, encoding="utf-8").read().split("\n"))
    got = [(d.path, d.line, d.level) for d in check(Book(root, "vi")) if d.code == "S016"]
    assert got == [(os.path.relpath(p, root), n - 2, "fault")]
