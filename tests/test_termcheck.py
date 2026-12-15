"""Tests of scripts/termcheck.py: it reads the forms of a language in concepts/*.yaml as `mhb check` does (I002).

    uv run pytest tests/test_termcheck.py
"""

from __future__ import annotations

import importlib.util
import os
import shutil

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
HOME = "i18n/vi/Z0-even-and-odd/01-parity/01-even-and-odd.md"
SPEC = importlib.util.spec_from_file_location(
    "termcheck", os.path.join(os.path.dirname(__file__), "..", "scripts", "termcheck.py"))
termcheck = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(termcheck)


@pytest.fixture
def copy(tmp_path):
    root = str(tmp_path / "handbook")
    shutil.copytree(ROOT, root)
    return root


def edit(root: str, rel: str, old: str, new: str) -> None:
    p = os.path.join(root, rel)
    text = open(p, encoding="utf-8").read()
    assert old in text, old
    with open(p, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new, 1))


def test_the_test_volume_has_no_fault():
    assert termcheck.check(ROOT, "Z0", "01-parity") == []
    assert termcheck.check(ROOT, "Z0-even-and-odd", "02-odd-sums") == []


def test_a_bold_term_that_is_not_the_term_is_a_fault(copy):
    edit(copy, HOME, "**số chẵn**", "**các số chẵn**")
    (f,) = termcheck.check(copy, "Z0", "01-parity")
    assert "even-number" in f and HOME in f


def test_a_registered_form_is_not_a_fault(copy):
    edit(copy, HOME, "**số chẵn**", "**các số chẵn**")
    edit(copy, "concepts/Z.yaml", "forms: {en: [even numbers]}", "forms: {en: [even numbers], vi: [các số chẵn]}")
    assert termcheck.check(copy, "Z0", "01-parity") == []


def test_the_main_function_reads_the_volume_from_vol(copy, monkeypatch, capsys):
    monkeypatch.setenv("VOL", "Z0-even-and-odd")
    assert termcheck.main([copy, "01-parity"]) == 0
    edit(copy, HOME, "**số lẻ**", "số lẻ")
    assert termcheck.main([copy, "01-parity"]) == 1
    assert "odd-number" in capsys.readouterr().out
