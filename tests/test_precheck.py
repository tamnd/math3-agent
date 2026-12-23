"""Tests of scripts/precheck.py: the quick part of a check finds the faults that send a draft back.

    uv run pytest tests/test_precheck.py
"""

from __future__ import annotations

import importlib.util
import os
import pathlib

import pytest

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


def test_finds_a_concept_defined_twice(handbook):
    """S003: two files of concepts/ that define one id stop the precheck, as the full check would."""
    root = handbook({})
    z = pathlib.Path(root, "concepts", "Z.yaml")
    assert pc.double_concepts(root) == []
    twice = "- id: set\n  term: {en: set}\n  home: Y1/01-small-numbers/01-sets\n"
    z.write_text(twice, encoding="utf-8")
    assert pc.double_concepts(root) == ["set in Y.yaml, Z.yaml"]
    with pytest.raises(SystemExit, match="S003, a concept is defined twice.*set in Y.yaml, Z.yaml"):
        pc.precheck(root, "Y1")
    z.write_text(twice + twice, encoding="utf-8")
    assert "set two times in concepts/Z.yaml" in pc.double_concepts(root)


def test_finds_a_key_two_times_in_one_entry(handbook, monkeypatch):
    """S003: a key that one entry of concepts/ or notation/registry.yaml has two times stops the precheck, and the
    full check reports it at its line (YAML keeps the last value without a word, #3108)."""
    from mhb import check
    from mhb.book import Book

    root = handbook({})
    assert pc.double_keys(root) == []
    y = pathlib.Path(root, "concepts", "Y.yaml")
    y.write_text("- id: set\n  term: {en: set, vi: tập}\n  term: {en: set, vi: tập hợp}\n"
                 "  home: Y1/01-small-numbers/01-sets\n", encoding="utf-8")
    reg = pathlib.Path(root, "notation", "registry.yaml")
    reg.parent.mkdir(exist_ok=True)
    reg.write_text("- latex: 'x'\n  meaning: a number\n  meaning: a whole number\n", encoding="utf-8")
    assert pc.double_keys(root) == ["key term two times in one entry, concepts/Y.yaml:3",
                                    "key meaning two times in one entry, notation/registry.yaml:3"]
    with pytest.raises(SystemExit, match="S003.*key term two times in one entry"):
        pc.precheck(root, "Y1")
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    monkeypatch.setenv("MHB_NO_WEB", "1")
    out = check.check(Book(root))
    got = {(d.path, d.line) for d in out if d.code == "S003" and "two times in one entry" in d.msg}
    assert got == {("concepts/Y.yaml", 3), ("notation/registry.yaml", 3)}


def test_of_absent_volume():
    """The S003 of a symbol of a volume that a sparse worktree does not check out is not counted."""
    d = pc.Diag("notation/registry.yaml", 3, 1, "S003", "fault",
                "volume: must be the code of a volume of the series, not Y9")
    assert pc.of_absent_volume(d, {"Y1", "Y9"})
    assert not pc.of_absent_volume(d, {"Y1"})
