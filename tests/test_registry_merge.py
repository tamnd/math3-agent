"""Tests of scripts/registry_merge.py: a merge of the notation registry that loses no line.

    uv run pytest tests/test_registry_merge.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess

import pytest
import yaml

SPEC = importlib.util.spec_from_file_location(
    "registry_merge", os.path.join(os.path.dirname(__file__), "..", "scripts", "registry_merge.py"))
rm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rm)

BASE = r"""# The notation registry.
symbols:
  # S1
  - latex: "+"
    meaning: plus
    concept: plus-sign
    volume: S1
  - latex: '\gamma'
    meaning: a curve
    volume: G4
    local:
      - scope: N1/01-a
        meaning: "Euler's constant: 0.577"
"""
R = "  - latex: '\\mathbf{R}'\n    meaning: the constraint force\n    concept: constraint-force\n    volume: C8\n"
OURS = BASE + "  # C8\n" + R
THEIRS = BASE + "  # A9\n  - latex: 'U_p(.)'\n    meaning: a span in U(L)\n    concept: filtered\n    volume: A9\n"


def syms(text: str) -> dict:
    return {d["latex"]: d for d in yaml.safe_load(text)["symbols"]}


def test_both_sides_add():
    text = rm.merge(BASE, OURS, THEIRS)
    assert text == THEIRS + "  # C8\n" + R
    assert syms(text) == syms(OURS) | syms(THEIRS)


def test_both_sides_add_a_scope():
    a = BASE + "      - scope: C8/06-b\n        meaning: an angle\n"
    b = BASE.replace("a curve", "a smooth curve") + "      - scope: P4/02-c\n        meaning: a law\n"
    got = syms(rm.merge(BASE, a, b))[r"\gamma"]
    assert got["meaning"] == "a smooth curve"
    assert [x["scope"] for x in got["local"]] == ["N1/01-a", "P4/02-c", "C8/06-b"]


def test_first_scope_of_an_entry():
    a = BASE.replace("    volume: S1\n", "    volume: S1\n    local:\n      - scope: A1/01-a\n        meaning: join\n")
    assert rm.merge(BASE, a, BASE) == a


def test_lost_volume_line_stops_the_merge():
    """The lost-line case: an earlier merge by hand dropped `volume:` where two added blocks met."""
    bad = OURS.replace("    concept: constraint-force\n    volume: C8\n", "    concept: constraint-force\n")
    with pytest.raises(rm.Stop, match=r"\\mathbf\{R\} has no volume"):
        rm.merge(BASE, bad, THEIRS)
    with pytest.raises(rm.Stop, match=r"lost.*volume of the symbol \\mathbf\{R\}"):
        rm.merge(OURS, bad, OURS)


def test_lost_entry_and_removed_entry():
    short = OURS.replace(R, "")
    with pytest.raises(rm.Stop, match=r"lost.*the symbol \\mathbf\{R\}"):
        rm.merge(OURS, short, OURS)
    assert syms(rm.merge(OURS, short, OURS, allow_removed=True)) == syms(BASE)
    assert syms(rm.merge(OURS, OURS, short)) == syms(BASE)


@pytest.mark.parametrize("a, b", [
    (BASE.replace("a curve", "an angle"), BASE.replace("a curve", "a path")),
    (OURS, BASE + R.replace("the constraint force", "a rotation")),
])
def test_two_meanings_stop_the_merge(a, b):
    with pytest.raises(rm.Stop, match="both sides changed meaning"):
        rm.merge(BASE, a, b)


BELOW = BASE.replace("    volume: G4\n", "    volume: G4\n  # G4 Differential Geometry, Chapter 7\n")


def test_local_below_a_comment():
    """A `local:` block below a two-space comment is part of its entry: a merge keeps it and --check sees its loss."""
    scope = "      - scope: C8/06-b\n        meaning: an angle\n"
    assert "local N1/01-a" in rm.parse(BELOW, "x")[1][r"\gamma"][1]
    assert rm.merge(BELOW, BELOW, BELOW) == BELOW
    assert rm.merge(BELOW, BELOW, BELOW + scope) == BELOW + scope
    got = syms(rm.merge(BELOW, BELOW + scope, BELOW.replace("a curve", "a path")))[r"\gamma"]
    assert got["meaning"] == "a path" and [x["scope"] for x in got["local"]] == ["N1/01-a", "C8/06-b"]
    gone = rm.lost(rm.parse(BELOW, "x")[1], rm.parse(BELOW[:BELOW.index("    local:")], "x")[1])
    assert gone == [r"local N1/01-a of the symbol \gamma"]


def test_symbol_twice_stops():
    with pytest.raises(rm.Stop, match="comes twice"):
        rm.parse(OURS + R, "x")


def test_command_in_a_merge(tmp_path, capsys):
    """The command in an open merge with a conflict, then --check on a good and on a damaged file."""
    def git(*a, ok=True):
        p = subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            "-c", "commit.gpgsign=false", *a], capture_output=True, text=True)
        assert not ok or p.returncode == 0, p.stderr
    reg = tmp_path / rm.REG
    reg.parent.mkdir()
    git("init", "-q", "-b", "main")
    for branch, text in (("main", BASE), ("ch", OURS), ("main", THEIRS)):
        if branch == "ch":
            git("checkout", "-q", "-b", "ch")
        elif text == THEIRS:
            git("checkout", "-q", "main")
        reg.write_text(text, encoding="utf-8")
        git("add", ".")
        git("commit", "-q", "-m", "x")
    git("checkout", "-q", "ch")
    git("merge", "main", ok=False)
    assert "<<<<<<<" in reg.read_text(encoding="utf-8")
    assert rm.main([str(tmp_path), "--check"]) == 1
    assert rm.main([str(tmp_path)]) == 0
    assert "4 symbols (+1 against MERGE_HEAD)" in capsys.readouterr().out
    assert syms(reg.read_text(encoding="utf-8")) == syms(OURS) | syms(THEIRS)
    assert rm.main([str(tmp_path), "--check"]) == 0
    reg.write_text(THEIRS.replace("    volume: A9\n", ""), encoding="utf-8")
    assert rm.main([str(tmp_path), "--check"]) == 1
