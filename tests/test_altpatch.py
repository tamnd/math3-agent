"""Tests of scripts/altpatch.py: a new alt text in the program and in its pictures, with no draw.

    uv run pytest tests/test_altpatch.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess

import pytest

from mhb import figs

SPEC = importlib.util.spec_from_file_location(
    "altpatch", os.path.join(os.path.dirname(__file__), "..", "scripts", "altpatch.py"))
altpatch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(altpatch)

PROG = '''from mhb.figlib import figure

ALT = ("Two dots joined by a curved line. The left dot is blue and the right dot is red, and "
       "the line has the label \\"edge\\".")


@figure("t1-pair", size=(2, 1), alt=ALT)
def pair(c):
    c.dot((0, 0))


@figure("t1-lone", size=(2, 1), alt="One dot.")
def lone(c):
    c.dot((0, 0))


@figure("t1-made", size=(2, 1), alt="One dot" + " again.")
def made(c):
    c.dot((0, 0))
'''
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="9pt" height="9pt" viewBox="0 0 9 9">\n'
       '<path d="M0 0L9 9"/>\n</svg>\n')
PICTURES = {("t1-pair", ""): "Two dots.", ("t1-pair", ".vi"): "Hai chấm.", ("t1-pair", ".fr"): "Two dots.",
            ("t1-lone", ""): "One dot.", ("t1-made", ""): "One dot again."}


def put(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def book(tmp_path):
    put(tmp_path / "figs/T1/t1-dots.py", PROG)
    put(tmp_path / "i18n/vi/figs/T1/t1-dots.yaml", 'alt:\n  t1-pair: "Hai chấm."\n')
    for p in figs.programs(str(tmp_path), "T1"):
        for (name, suffix), alt in PICTURES.items():
            if name == p.name:
                rec = figs.Record(name, "figs/T1/t1-dots.py", p.function, [], figs.source_hash(p), alt)
                put(tmp_path / f"figs/T1/{name}{suffix}.svg", figs.stamp_svg(SVG, rec))
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "one"]):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
    return tmp_path


def run(book, line: str, *args: str) -> int:
    put(book / "edits.tsv", line + "\n")
    return altpatch.main([str(book), str(book / "edits.tsv"), *args])


def state(book) -> dict[str, str]:
    return {f.name: f.read_text(encoding="utf-8") for f in sorted((book / "figs/T1").iterdir())}


def alt(book, picture: str) -> str:
    return figs.read_record(str(book / "figs/T1" / picture))["alt"]


def all_current(book) -> bool:
    by = {p.name: p for p in figs.programs(str(book), "T1")}
    return not any(figs.stale(str(book), by[name], suffix) for name, suffix in PICTURES)


def test_the_program_and_each_picture_get_the_alt(book, capsys):
    before = state(book)
    assert run(book, "T1\tt1-pair\ta curved line\ta straight line") == 0
    new = 'Two dots joined by a straight line. The left dot is blue and the right dot is red, and the line has the ' \
          'label "edge".'
    assert alt(book, "t1-pair.svg") == new
    assert alt(book, "t1-pair.fr.svg") == new           # no sidecar: the English alt
    assert alt(book, "t1-pair.vi.svg") == "Hai chấm."    # the alt of the sidecar stays
    assert alt(book, "t1-lone.svg") == "One dot."        # another figure of the file gets only the hash
    assert all_current(book)
    after = state(book)
    assert all(figs.METAEL.sub("", after[f]) == figs.METAEL.sub("", before[f]) for f in after if f.endswith(".svg"))
    assert max(map(len, after["t1-dots.py"].split("\n"))) <= 119
    assert "1 of 1 edits written" in capsys.readouterr().out


def test_it_stops_and_changes_nothing(book, capsys):
    before = state(book)
    for line, why in (("T1\tt1-pair\tdot\tpoint", "3 times"), ("T1\tt1-pair\tgreen\tblue", "0 times"),
                      ("T1\tt1-made\tdot\tpoint", "no plain string"), ("T1\tt1-none\ta\tb", "no program"),
                      ("T1\tt1-pair\ta curved line", "too few fields")):
        assert run(book, line) == 1
        assert why in capsys.readouterr().out
        assert state(book) == before


def test_it_stops_at_a_picture_that_is_not_current(book, capsys):
    f = book / "figs/T1/t1-dots.py"
    f.write_text(PROG.replace("(0, 0)", "(0, 1)"), encoding="utf-8")
    before = state(book)
    assert run(book, "T1\tt1-pair\ta curved line\ta straight line") == 1
    assert "another version of its program" in capsys.readouterr().out
    assert state(book) == before


def test_svg_only_takes_an_edit_by_hand(book, capsys):
    f = book / "figs/T1/t1-dots.py"
    f.write_text(PROG.replace("a curved", "a straight"), encoding="utf-8")
    assert run(book, "T1\tt1-pair", "--svg-only", "HEAD") == 0
    assert "a straight line" in alt(book, "t1-pair.svg") and all_current(book)
    f.write_text(PROG.replace("(0, 0)", "(0, 1)"), encoding="utf-8")
    subprocess.run(["git", "-C", str(book), "checkout", "-q", "HEAD", "--", "figs/T1/t1-pair.svg",
                    "figs/T1/t1-pair.vi.svg", "figs/T1/t1-pair.fr.svg", "figs/T1/t1-lone.svg", "figs/T1/t1-made.svg"])
    assert run(book, "T1\tt1-pair", "--svg-only", "HEAD") == 1
    assert "outside its alt" in capsys.readouterr().out


def test_a_module_that_a_missing_program_imports(book, capsys):
    put(book / "figs/T1/base.py", '@figure("t1-base", alt="A dot.")\ndef base(c):\n    pass\n')
    put(book / "figs/T1/t1-user.py", "from base import base\n\n\ndef tikz():\n    return ''\n")
    subprocess.run(["git", "-C", str(book), "add", "."], check=True)
    subprocess.run(["git", "-C", str(book), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm",
                    "two"], check=True)
    os.remove(book / "figs/T1/t1-user.py")
    assert run(book, "T1\tt1-base\tA dot\tOne dot") == 1
    assert "is not checked out" in capsys.readouterr().out
