"""Tests of scripts/precheck.py: the quick part of a check finds the faults that send a draft back.

    uv run pytest tests/test_precheck.py
"""

from __future__ import annotations

import importlib.util
import os

SPEC = importlib.util.spec_from_file_location(
    "precheck", os.path.join(os.path.dirname(__file__), "..", "scripts", "precheck.py"))
pc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pc)

CHAP = "content/Y1-counting/01-small-numbers/"
PAIRS = """
    ---
    title: Pairs
    ---

    A pair has two things, by {ref}.{more}

    ### Counting pairs

    ::: algorithm alg:count (Count)
    1. set $n = 0$
    :::

    ::: example ex:shoes
    Two shoes make a pair.
    :::
"""


def codes(root, **kw) -> set[str]:
    return {d.code for d in pc.precheck(str(root), kw.get("volume", "Y1")) if d.level == "fault"}


def test_finds_a_wrong_label_and_a_bold_word(handbook):
    clean = codes(handbook({}))
    root = handbook({CHAP + "02-pairs.md": PAIRS.format(ref="@thm:thre", more=" It is **bold words**.")})
    assert codes(root) - clean == {"R002", "C001"}


def test_finds_a_concept_without_its_bold_term(handbook):
    root = handbook({CHAP + "01-sets.md": """
        ---
        title: Sets
        ---

        A set is a collection of things.
    """})
    assert "C002" in codes(root)


def test_only_the_volume_and_the_chapter(handbook, capsys):
    root = handbook({CHAP + "02-pairs.md": PAIRS.format(ref="@thm:thre", more="")})
    assert not any(d.path.startswith("content/Y1") for d in pc.precheck(str(root), "Y2"))
    assert pc.main([str(root), "Y1", "1"]) == 1
    assert "02-pairs.md:5: R002 fault" in capsys.readouterr().out
    pc.main([str(root), "Y1", "7"])
    assert "02-pairs.md" not in capsys.readouterr().out


def test_finds_a_tab_in_a_listing(handbook):
    def page(indent: str) -> dict[str, str]:
        listing = f"\n    ```go\n    for {{\n    {indent}break\n    }}\n    ```\n"
        return {CHAP + "02-pairs.md": PAIRS.format(ref="@thm:three", more="") + listing}

    assert "S005" not in codes(handbook(page("    ")))
    assert "S005" in codes(handbook(page("\t")))
