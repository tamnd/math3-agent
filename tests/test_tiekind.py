"""Tests of scripts/tiekind.py: it gives each tie of a math3-lean source the kind of book.json and checks it as L002.

    uv run pytest tests/test_tiekind.py
"""

from __future__ import annotations

import importlib.util
import os

SPEC = importlib.util.spec_from_file_location(
    "tiekind", os.path.join(os.path.dirname(__file__), "..", "scripts", "tiekind.py"))
tiekind = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tiekind)

GOOD = '''/-!
# Docs

`@[book "thm:rank-nullity"]` ties a declaration to a label.
-/

-- @[book "thm:in-a-line-comment"]

/-- A group. The docstring names `@[book "prop:in-a-docstring"]`. -/
@[book "def:grp-group"]
structure Grp where
  carrier : Type

@[book "def:grp-trivial", instance_reducible]
noncomputable def trivialGrp : Grp := ⟨Unit⟩

@[book "def:grp-abelian"]
def IsAbelian (G : Grp) : Prop := True

@[book "def:grp-full"]
abbrev Full (G : Grp) :=
  G.carrier

/-- Lagrange. -/
@[book "thm:grp-lagrange"]
theorem lagrange (n : Nat) : n = n := rfl

@[book "prop:grp-stated"]
def stated (n : Nat) :
    Prop :=
  n = n

@[simp, book "lem:grp-simp"]
lemma simpLemma : True := trivial

@[book "prop:grp-relation"]
def rel {α : Type} (r : α → α → Prop) : α → α → Prop := r

@[book "thm:grp-cases"]
def Holds : Nat → Prop
  | 0 => True
  | _ => False

@[book "alg:grp-step"]
def step (n : Nat) : Nat := n + 1
'''

BAD = '''@[book "def:cat-category"]
theorem category_axioms : True := trivial

@[book "prop:fnt-actions"]
def functorOfAction (n : Nat) : Nat := n

@[book "sec:not-a-tie"]
theorem t : True := trivial
'''


def write(root, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_a_source_with_matching_kinds_has_no_fault(tmp_path):
    write(tmp_path, "Math3/Z0/Ch01Groups.lean", GOOD)
    assert tiekind.check(str(tmp_path)) == []


def test_a_tie_of_the_wrong_kind_is_a_fault(tmp_path):
    write(tmp_path, "Math3/Z0/Ch01Groups.lean", GOOD)
    write(tmp_path, "Math3/Z0/Ch02Bad.lean", BAD)
    faults = tiekind.check(str(tmp_path))
    assert len(faults) == 3, faults
    assert faults[0].startswith("Math3/Z0/Ch02Bad.lean:1: category_axioms is a Lean theorem (theorem)")
    assert faults[1].startswith("Math3/Z0/Ch02Bad.lean:4: functorOfAction is a Lean definition (def)")
    assert faults[2] == "Math3/Z0/Ch02Bad.lean:7: sec:not-a-tie is a label that takes no Lean tie"
    assert tiekind.check(str(tmp_path), ["Math3/Z0/Ch01Groups.lean"]) == []


def test_the_exercises_and_the_solutions_take_an_exr_label(tmp_path):
    write(tmp_path, "Math3/Exercises/Z0/Ch01Groups.lean",
          '@[book "exr:grp-lean"]\ndef grp_lean : Prop := ∀ n : Nat, n = n\n')
    write(tmp_path, "Math3/Solutions/Z0/Ch01Groups.lean",
          '@[book "exr:grp-lean"]\ntheorem grp_lean : ∀ n : Nat, n = n := fun _ => rfl\n')
    assert tiekind.check(str(tmp_path)) == []


def test_main_exits_with_1_on_a_fault(tmp_path, capsys):
    write(tmp_path, "Math3/Z0/Ch02Bad.lean", BAD)
    assert tiekind.main([str(tmp_path)]) == 1
    assert "tiekind: 3 faults" in capsys.readouterr().out
    assert tiekind.main([str(tmp_path), "Math3/Z1"]) == 1
