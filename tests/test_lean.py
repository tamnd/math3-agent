"""Tests of the Lean checks L001 to L006 (mhb/lean.py) on the small handbook of conftest.py.

The volume Y1 has the definition def:set and the theorem thm:three in 01-sets.md, the algorithm alg:count in
02-pairs.md, and the exercise exr:to-three. The tests give Y1 a `lean_lib` and a level, and write lean/book.json and
EDITION.
"""

from __future__ import annotations

import json
import os

import pytest

from mhb.__main__ import main
from mhb.book import Book
from mhb.check import check

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"
STD = ["Classical.choice", "Quot.sound", "propext"]


def volume(level: str = "high", lean_lib: str = "Y1") -> dict[str, str]:
    year = "year: 1\n" if level == "undergraduate" else ""
    lib = f"lean_lib: {lean_lib}\n" if lean_lib else ""
    return {"content/Y1-counting/volume.yaml": f"code: Y1\nslug: counting\ntitle: Counting\nlevel: {level}\n{year}"
            f"budget: 20\nprerequisites: []\n{lib}chapters:\n  - 01-small-numbers\n"}


def decl(label: str, kind: str = "theorem", volume: str = "Y1", **kw) -> dict:
    status = {"theorem": "proved", "statement": "stated"}.get(kind, "defined")
    d = {"label": label, "volume": volume, "kind": kind, "name": f"Math3.Y1.{label.split(':')[1]}",
         "statement": "theorem x : True", "axioms": STD, "sorry": False, "complete": True, "status": status,
         "proves": None, "deprecated": False}
    return d | kw


TIES = [decl("def:set", "definition"), decl("thm:three")]
BOXES = "::: lean def:set\n:::\n\n::: lean thm:three\n:::\n"


def sets(boxes: str = BOXES, theorem_attr: str = "") -> dict[str, str]:
    return {SETS: f"""---
title: Sets
---

A **set** is a collection of things, and @thm:three counts one [@euclid300, Book VII].

::: definition def:set (Set)
A set is a collection of distinct objects.
:::

::: theorem thm:three (Three dots){theorem_attr}
The row has three dots, as @eq:sum shows.
:::

$$
1 + 1 + 1 = 3
$$ {{#eq:sum}}

{boxes}
::: check chk:count
How many dots are there?
:::

::: note {{for=parents}}
Count with your child, and point at each dot.
:::

::: informal
Three is one more than two.
:::

::: pitfall pit:zero
Do not start at zero.
:::
"""}


def lean_root(handbook, decls=None, level="high", lean_lib="Y1", boxes=BOXES, theorem_attr="", top=None,
              edition=None) -> str:
    files = volume(level, lean_lib) | sets(boxes, theorem_attr)
    if edition is not None:
        files["EDITION"] = edition
    root = handbook(files)
    data = {"commit": "248f994c735b266a21810559575eeec3964e7e37", "dirty": False, "toolchain": "4.36.0",
            "mathlib": {"rev": "v4.36.0", "commit": "fc4f59e5"}} | (top or {})
    data["decls"] = TIES if decls is None else decls
    os.makedirs(os.path.join(root, "lean"), exist_ok=True)
    with open(os.path.join(root, "lean", "book.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    return root


def lcodes(root: str) -> list[tuple[str, str, str, int]]:
    """The Lean diagnostics as (code, level, path, line)."""
    return [(d.code, d.level, d.path, d.line) for d in check(Book(root)) if d.code.startswith("L")]


def test_a_volume_with_every_tie_is_clean(handbook):
    assert lcodes(lean_root(handbook)) == []


def test_a_volume_without_lean_lib_has_no_lean_checks(handbook):
    assert lcodes(lean_root(handbook, decls=[], lean_lib="", boxes="")) == []


def test_l001_a_statement_with_no_tie_is_a_warning(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition")], boxes="::: lean def:set\n:::\n")
    assert lcodes(root) == [("L001", "warning", SETS, 11)]
    d = [x for x in check(Book(root)) if x.code == "L001"]
    assert "the Lean follower adds the tie" in d[0].hint


@pytest.mark.parametrize("level", ["elementary", "middle", "high", "undergraduate", "graduate", "research"])
def test_l001_no_tie_is_a_warning_at_every_level(handbook, level):
    root = lean_root(handbook, decls=[decl("def:set", "definition")], level=level, boxes="::: lean def:set\n:::\n")
    assert lcodes(root) == [("L001", "warning", SETS, 11)]


def test_l001_a_reason_is_enough(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition")], boxes="::: lean def:set\n:::\n",
                     theorem_attr=' {lean="none: Mathlib has no dots"}')
    assert lcodes(root) == []


def test_l001_an_empty_reason_or_a_tie_and_a_reason(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition")], boxes="::: lean def:set\n:::\n",
                     theorem_attr=' {lean="none: "}')
    assert lcodes(root) == [("L001", "fault", SETS, 11)]
    root = lean_root(handbook, theorem_attr=' {lean="none: Mathlib has no dots"}')
    d = [x for x in check(Book(root)) if x.code == "L001"]
    assert len(d) == 1 and "and lean=" in d[0].msg


def test_l001_a_deprecated_tie_is_no_tie(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition"), decl("thm:three", deprecated=True)],
                     boxes="::: lean def:set\n:::\n")
    d = [x for x in check(Book(root)) if x.code.startswith("L")]
    assert [(x.code, x.line) for x in d] == [("L001", 11)] and "deprecated" in d[0].msg


def test_l002_a_tie_to_no_label_is_a_warning(handbook):
    root = lean_root(handbook, decls=TIES + [decl("thm:four")])
    assert lcodes(root) == [("L002", "warning", "lean/book.json", 45)]


def test_l002_a_definition_tied_to_a_theorem_and_back(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "theorem"), decl("thm:three", "definition")])
    got = [x for x in check(Book(root)) if x.code == "L002"]
    assert [(x.path, x.line) for x in got] == [("lean/book.json", 11), ("lean/book.json", 28)]
    assert "def:set is a definition" in got[0].msg and "thm:three is a theorem" in got[1].msg


def test_l002_the_kinds_that_match(handbook):
    decls = [decl("def:set", "statement"), decl("thm:three", "statement"), decl("thm:three", "theorem"),
             decl("alg:count", "definition"), decl("exr:to-three", "exercise", axioms=["sorryAx"], sorry=True,
                                                    complete=False, status="sorry")]
    assert lcodes(lean_root(handbook, decls=decls)) == []


def test_l002_ignores_other_volumes_and_deprecated_entries(handbook):
    decls = TIES + [decl("thm:gone", volume="A9"), decl("thm:gone", volume=None), decl("thm:old", deprecated=True)]
    assert lcodes(lean_root(handbook, decls=decls)) == []


def test_l002_a_tie_in_the_wrong_volume(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition"), decl("thm:three", volume="Y2")])
    assert [x[:2] for x in lcodes(root)] == [("L002", "fault")]


def test_the_warnings_do_not_stop_check_or_release(handbook):
    # mhb release runs `mhb check` and refuses on a nonzero exit, so the warnings of L001 and L002 must give 0
    root = lean_root(handbook, decls=[decl("def:set", "definition"), decl("thm:four")],
                     boxes="::: lean def:set\n:::\n")
    assert sorted(x[:2] for x in lcodes(root)) == [("L001", "warning"), ("L002", "warning")]
    assert main(["check", "--root", root]) == 0


def test_l003_a_sorry_at_the_high_level(handbook):
    decls = [decl("def:set", "definition"), decl("thm:three", axioms=["propext", "sorryAx"], sorry=True,
                                                  complete=False, status="sorry")]
    assert lcodes(lean_root(handbook, decls=decls)) == [("L003", "fault", SETS, 11)]


def test_l003_an_axiom_beyond_the_three(handbook):
    decls = [decl("def:set", "definition"), decl("thm:three", axioms=STD + ["Math3.Y1.dots"], status="axiom")]
    got = [x for x in check(Book(lean_root(handbook, level="undergraduate", decls=decls))) if x.code == "L003"]
    assert len(got) == 1 and "Math3.Y1.dots" in got[0].msg


def test_l003_a_statement_without_a_proof(handbook):
    decls = [decl("def:set", "definition"), decl("thm:three", "statement")]
    assert lcodes(lean_root(handbook, level="middle", decls=decls)) == [("L003", "fault", SETS, 11)]


def test_l003_a_statement_with_its_proof(handbook):
    decls = [decl("def:set", "definition"), decl("thm:three", "statement", name="Math3.Y1.Three"),
             decl("thm:three", "theorem", name="Math3.Y1.three", proves="Math3.Y1.Three")]
    assert lcodes(lean_root(handbook, level="middle", decls=decls)) == []


def test_l003_a_definition_may_be_a_prop(handbook):
    decls = [decl("def:set", "statement"), decl("thm:three")]
    assert lcodes(lean_root(handbook, decls=decls)) == []


def test_l004_a_statement_only_tie_at_the_graduate_level(handbook):
    decls = [decl("def:set", "definition"), decl("thm:three", "statement", axioms=[])]
    assert lcodes(lean_root(handbook, level="graduate", decls=decls)) == [("L004", "warning", SETS, 11)]
    decls = [decl("def:set", "definition"), decl("thm:three", axioms=["propext", "sorryAx"], sorry=True)]
    assert lcodes(lean_root(handbook, level="research", decls=decls)) == []


EDITION = """lean_repo: tamnd/math3-lean
lean_commit: {commit}
lean_tag: pending
mathlib_tag: {mathlib}
lean_toolchain: {toolchain}
agent_version: v0.1.7
"""


def edition(commit="248f994c735b266a21810559575eeec3964e7e37", mathlib="v4.36.0",
            toolchain="leanprover/lean4:v4.36.0") -> str:
    return EDITION.format(commit=commit, mathlib=mathlib, toolchain=toolchain)


def test_l005_the_pin_matches_in_each_form(handbook):
    for e in (edition(), edition(commit="248f994", mathlib="4.36.0", toolchain="v4.36.0"),
              edition(commit="248F994C735B", toolchain="4.36.0")):
        assert lcodes(lean_root(handbook, edition=e)) == [], e


def test_l005_a_pin_that_differs(handbook):
    e = edition(commit="1234567", mathlib="v4.37.0", toolchain="leanprover/lean4:v4.37.0")
    assert lcodes(lean_root(handbook, edition=e)) == [("L005", "fault", "EDITION", 2),
                                                       ("L005", "fault", "EDITION", 4),
                                                       ("L005", "fault", "EDITION", 5)]
    assert lcodes(lean_root(handbook, edition=edition(commit="248f99"))) == [("L005", "fault", "EDITION", 2)]
    root = lean_root(handbook, edition=edition(), top={"commit": ""})
    assert lcodes(root) == [("L005", "fault", "EDITION", 2)]


def test_l005_a_pending_pin_is_a_warning(handbook):
    e = edition(commit="pending  # a full commit hash", mathlib="pending", toolchain="pending")
    got = [x for x in check(Book(lean_root(handbook, edition=e))) if x.code == "L005"]
    assert [(x.level, x.path, x.line) for x in got] == [("warning", "EDITION", 2)]
    assert "lean_commit, lean_toolchain, mathlib_tag are pending" in got[0].msg


def test_l005_a_dirty_export(handbook):
    root = lean_root(handbook, top={"dirty": True})
    assert lcodes(root) == [("L005", "fault", "lean/book.json", 3)]
    root = lean_root(handbook, edition=edition(), top={"dirty": True})
    assert [x[:3] for x in lcodes(root)] == [("L005", "fault", "lean/book.json")]


def test_l005_a_lean_volume_needs_book_json(handbook):
    root = handbook(volume("high") | sets(""))
    assert [(d.code, d.path) for d in check(Book(root)) if d.code == "L005"] == [
        ("L005", "content/Y1-counting/volume.yaml")]


def test_l006_a_box_with_no_tie(handbook):
    root = lean_root(handbook, boxes=BOXES + "\n::: lean alg:count\n:::\n")
    assert lcodes(root) == [("L006", "fault", SETS, 25)]


def test_l006_one_box_is_enough_for_a_section(handbook):
    assert lcodes(lean_root(handbook, boxes="::: lean def:set\n:::\n")) == []


def test_l006_a_section_with_ties_and_no_box(handbook):
    root = lean_root(handbook, boxes="")
    got = [x for x in check(Book(root)) if x.code.startswith("L")]
    assert [(x.code, x.level, x.path, x.line) for x in got] == [("L006", "warning", SETS, 7)]
    assert "2 tied formal statements (def:set, thm:three)" in got[0].msg


def test_l006_no_box_at_the_elementary_level(handbook):
    assert lcodes(lean_root(handbook, level="elementary", boxes="")) == []


def test_l_codes_can_be_allowed(handbook):
    root = lean_root(handbook, decls=[decl("def:set", "definition")], boxes="::: lean def:set\n:::\n",
                     theorem_attr="")
    p = os.path.join(root, SETS)
    text = open(p, encoding="utf-8").read().replace("::: theorem thm:three",
                                                    "<!-- mhb:allow L001 the tie comes later -->\n"
                                                    "::: theorem thm:three")
    open(p, "w", encoding="utf-8").write(text)
    assert lcodes(root) == []
