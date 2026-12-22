"""Tests of scripts/tabcheck.py: a branch that is clean in its own volume can break the table of another one.

    uv run pytest tests/test_tabcheck.py
"""

from __future__ import annotations

import importlib.util
import os

import pytest

SPEC = importlib.util.spec_from_file_location(
    "tabcheck", os.path.join(os.path.dirname(__file__), "..", "scripts", "tabcheck.py"))
tc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tc)

SUMMARY = "content/Y2-adding/01-sums/summary.md"
TABLE = """
    ---
    title: Summary
    ---

    You can add two small numbers.

    ## Symbols

    | Symbol | Meaning | Section |
    | --- | --- | --- |
    | $V_j$ | the cell of the centre j | @sec:two-sets |
"""
REGISTRY = """
    symbols:
      - latex: 'V_j'
        meaning: the entry j of the transform of a word
        volume: Y1
"""
LOCAL = """        local:
          - scope: Y2/01-sums
            meaning: the cell of the centre j
"""


def codes(root) -> set[str]:
    return {d.code for d in tc.tabcheck(str(root))[0]}


def test_finds_a_clash_with_the_table_of_another_volume(handbook, capsys):
    root = str(handbook({SUMMARY: TABLE, "notation/registry.yaml": REGISTRY}))
    faults, volumes = tc.tabcheck(root)
    assert volumes == 2
    assert [(d.path, d.code) for d in faults if d.code == "C008"] == [(SUMMARY, "C008")]
    assert tc.main([root]) == 1
    assert "C008 fault" in capsys.readouterr().out


def test_a_local_meaning_settles_the_clash(handbook):
    assert "C008" not in codes(handbook({SUMMARY: TABLE, "notation/registry.yaml": REGISTRY + LOCAL}))


def test_finds_a_folder_name_of_another_volume(handbook):
    assert "R001" not in codes(handbook({}))
    root = handbook({"content/Y2-adding/01-sums/01-sets.md": """
        ---
        title: Sets again
        ---

        A set has things.
    """})
    assert "R001" in codes(root)


def test_one_volume_gives_only_the_faults_of_its_tables(handbook, capsys):
    root = str(handbook({SUMMARY: TABLE, "notation/registry.yaml": REGISTRY}))
    faults, volumes = tc.tabcheck(root, "Y2")
    assert volumes == 1
    assert {(d.path, d.code) for d in faults} == {(SUMMARY, "C008")}
    assert tc.tabcheck(root, "Y1") == ([], 1)
    assert tc.main([root, "--volume", "Y2"]) == 1
    assert "C008 fault" in capsys.readouterr().out


def test_a_volume_that_is_not_there_stops_the_run(handbook):
    with pytest.raises(SystemExit):
        tc.main([str(handbook({})), "--volume", "Y9"])
