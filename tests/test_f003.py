"""Tests of scripts/f003.py: the pictures that are behind their programs, with no draw.

    uv run pytest tests/test_f003.py
"""

from __future__ import annotations

import importlib.util
import os

import pytest

from mhb import figs

SPEC = importlib.util.spec_from_file_location(
    "f003", os.path.join(os.path.dirname(__file__), "..", "scripts", "f003.py"))
f003 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(f003)

PROG = '''from mhb.figlib import figure


@figure("t1-one", size=(2, 1), alt="One dot.")
def one(c):
    c.dot((0, 0))


@figure("t1-one-more", size=(2, 1), alt="One more dot.")
def more(c):
    c.dot((1, 0))
'''
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="9pt" height="9pt" viewBox="0 0 9 9">\n'
       '<path d="M0 0L9 9"/>\n</svg>\n')


def draw(root, name: str, suffix: str = "") -> None:
    p = next(q for q in figs.programs(str(root), "T1") if q.name == name)
    rec = figs.Record(name, "figs/T1/t1-dots.py", p.function, [], figs.source_hash(p), "A dot.")
    (root / f"figs/T1/{name}{suffix}.svg").write_text(figs.stamp_svg(SVG, rec), encoding="utf-8")


@pytest.fixture
def book(tmp_path):
    (tmp_path / "figs/T1").mkdir(parents=True)
    (tmp_path / "figs/T1/t1-dots.py").write_text(PROG, encoding="utf-8")
    for name, suffix in (("t1-one", ""), ("t1-one", ".vi"), ("t1-one-more", "")):
        draw(tmp_path, name, suffix)
    return tmp_path


def test_all_current(book, capsys):
    assert f003.main([str(book)]) == 0
    assert "T1: 2 figures, 0 pictures behind" in capsys.readouterr().out


def test_every_figure_of_a_changed_program_is_behind(book, capsys):
    prog = book / "figs/T1/t1-dots.py"
    prog.write_text(PROG.replace("(1, 0)", "(1, 1)"), encoding="utf-8")
    draw(book, "t1-one-more")
    assert f003.main([str(book), "T1"]) == 1
    out = capsys.readouterr().out
    assert "2 pictures behind" in out and "t1-one.vi.svg" in out and "t1-one-more" not in out
    draw(book, "t1-one")
    assert f003.behind(str(book), "T1")[1][0].startswith("t1-one (t1-dots.py): the picture figs/T1/t1-one.vi.svg")


def test_a_missing_picture_and_an_empty_volume(book, capsys):
    (book / "figs/T1/t1-one.svg").unlink()
    assert "is missing" in f003.behind(str(book), "T1")[1][0]
    draw(book, "t1-one")
    assert f003.main([str(book), "T1", "T2"]) == 1
    assert "T2: 0 figures" in capsys.readouterr().out
