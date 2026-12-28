"""S019, a proof block that ends in a hand-written end mark (mhb/proofs.py, #153)."""

import os

import pytest
from conftest import translate

from mhb import proofs
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
HEAD = "---\ntitle: Sets\n---\n\n"


def marks(text):
    return [(f.line, f.col, f.code) for f in proofs.check(text)]


def proof(*body):
    return "::: proof\n" + "\n".join(body) + "\n:::\n"


# the last lines of a proof block, and the line and column of the mark in the text of proof(*lines)
MARKED = [
    (["The set is open.", "", "∎"], 4, 1),
    (["The set is open. ∎"], 2, 18),
    (["The set is open. ∎", "", "<!-- a comment -->", ""], 2, 18),
    (["The set is open. □"], 2, 18),
    (["The set is open. $\\square$"], 2, 19),
    (["The set is open. $\\blacksquare$."], 2, 19),
    (["So $x = 1$. $\\quad \\Box$"], 2, 20),
    (["$$ u = 0 . \\qquad \\square $$"], 2, 19),
    (["Then", "", "$$", "u = 0 . \\qquad \\square", "$$"], 5, 16),
    (["Then", "", "$$", "u = 0 .", "\\square", "$$"], 6, 1),
]


@pytest.mark.parametrize("body, line, col", MARKED)
def test_a_hand_written_mark_at_the_end_of_a_proof(body, line, col):
    assert marks(proof(*body)) == [(line, col, "S019")]


UNMARKED = [
    ["The set is open."],
    ["Then", "", "$$ \\Box u = 0 . $$"],
    ["Then", "", "$$", "\\square \\phi = \\partial_t^2 \\phi - \\Delta \\phi .", "$$"],
    ["The wave operator is $\\square = \\partial_t^2 - \\Delta$."],
    ["The set is open. ∎", "", "And the second part holds too."],
    ["```", "x ∎", "```"],
]


@pytest.mark.parametrize("body", UNMARKED)
def test_no_mark_at_the_end_of_a_proof(body):
    assert marks(proof(*body)) == []


def test_only_a_proof_block():
    section = "## Proof of the theorem\n\nThe set is open. ∎\n\n::: remark\nThe set is open. $\\square$\n:::\n"
    assert marks(section) == []
    nested = "::: proof\nFirst.\n\n::: remark\nAn aside. ∎\n:::\n\nThe set is open. ∎\n:::\n"
    assert marks(nested) == [(8, 18, "S019")]
    assert marks("```\n::: proof\nThe set is open. ∎\n:::\n```\n") == []


def test_mhb_check_gives_a_warning(handbook):
    root = handbook({SETS: HEAD + "Text.\n\n" + proof("The set is open. $\\square$")})
    got = [(d.path, d.line, d.level) for d in check(Book(root)) if d.code == "S019"]
    assert got == [(SETS, 8, "warning")]


def test_a_translation_has_the_rule_too(handbook):
    root = handbook()
    p = next(p for p in translate(root, "01-sets.md", "Y1"))
    with open(p, "a", encoding="utf-8") as f:
        f.write("\n" + proof("Tập này mở. ∎"))
    n = len(open(p, encoding="utf-8").read().split("\n"))
    got = [(d.path, d.line, d.level) for d in check(Book(root, "vi")) if d.code == "S019"]
    assert got == [(os.path.relpath(p, root), n - 2, "warning")]
