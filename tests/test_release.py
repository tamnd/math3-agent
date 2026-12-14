"""Tests of `mhb release` that need neither GitHub nor a TeX build: the stable names, the states and the notes.

    uv run pytest tests/test_release.py
"""

from __future__ import annotations

from types import SimpleNamespace

from mhb.__main__ import main
from mhb.release import notes, stable_name, status


def vol(written: int, planned: int):
    return SimpleNamespace(code="S11", slug="expressions-and-equations", title="Expressions and Equations",
                           chapters=[object()] * written, planned=["x"] * planned)


def test_stable_name_has_no_version():
    assert stable_name(vol(12, 0)) == "S11-expressions-and-equations"


def test_status():
    assert status(vol(12, 0)) == "complete"
    assert status(vol(8, 3)) == "draft, 8 of 11 chapters"


def test_notes_link_each_file():
    rows = [{"code": "S11", "title": "Expressions and Equations", "name": "S11-expressions-and-equations",
             "state": "complete", "pages": 236, "figures": 158, "exercises": 233, "pdf": "a.pdf", "epub": "a.epub"}]
    text = notes("v0.1.0", "2abe01c6a2ca0000", "0.1.3", rows, "tamnd/math3-handbook")
    assert "releases/download/v0.1.0/S11-expressions-and-equations.pdf" in text
    assert "releases/download/v0.1.0/S11-expressions-and-equations.epub" in text
    assert "| S11 Expressions and Equations | complete | 236 | 158 | 233 |" in text
    assert "Built from 2abe01c6a2ca with mhb 0.1.3." in text
    assert "—" not in text and "–" not in text


def test_release_needs_a_tag():
    assert main(["release"]) == 2
