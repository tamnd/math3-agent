"""Tests of the list of rules (mhb/rules.py) and of `mhb rules`."""

from __future__ import annotations

import glob
import os
import re

from mhb import rules
from mhb.__main__ import main

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def given() -> set[str]:
    """The codes that the checks of mhb give: each quoted code in the source, but in rules.py."""
    out = set()
    for p in glob.glob(os.path.join(HERE, "mhb", "**", "*.py"), recursive=True):
        if os.path.basename(p) != "rules.py":
            out |= set(re.findall(r"[\"']([BCEFILPRSWX]\d{3})[\"']", open(p, encoding="utf-8").read()))
    return out


def test_the_list_and_the_checks_have_the_same_codes():
    codes = [r.code for r in rules.RULES]
    assert len(codes) == len(set(codes))
    checked = {r.code for r in rules.RULES if r.level != rules.PLANNED}
    planned = {r.code for r in rules.RULES if r.level == rules.PLANNED}
    assert given() - checked == set(), "a check gives a code that is not in mhb/rules.py"
    assert checked - given() == set(), "a rule of mhb/rules.py is given by no check: mark it planned"
    assert not planned & given()


def test_each_rule_has_a_family_a_level_and_one_line():
    letters = {f for f, _ in rules.FAMILIES}
    levels = {rules.FAULT, rules.WARNING, rules.LISTED, rules.PLANNED, "fault, warning"}
    for r in rules.RULES:
        assert re.fullmatch(r"[A-Z]\d{3}", r.code) and r.code[0] in letters
        assert r.level in levels, r
        assert r.meaning and "\n" not in r.meaning and "|" not in r.meaning
        assert not re.search("[–—]", r.meaning)


def test_print_check_and_write(tmp_path, capsys):
    assert main(["rules"]) == 0
    table = capsys.readouterr().out
    assert "| S008 |" in table and table.strip() == rules.markdown()
    doc = tmp_path / "quality.md"
    doc.write_text(f"# Quality\n\n{rules.markdown()}\n\nThe rest.\n", encoding="utf-8")
    assert main(["rules", "--check", str(doc)]) == 0
    doc.write_text(doc.read_text(encoding="utf-8").replace("| S008 |", "| S009 |", 1), encoding="utf-8")
    assert main(["rules", "--check", str(doc)]) == 1
    assert main(["rules", "--write", str(doc)]) == 0
    assert main(["rules", "--check", str(doc)]) == 0
    assert doc.read_text(encoding="utf-8").endswith("\n\nThe rest.\n")
    doc.write_text("# Quality\n", encoding="utf-8")
    assert main(["rules", "--check", str(doc)]) == 1


def test_s010_the_tables_of_the_handbook(handbook):
    from mhb.book import Book
    from mhb.check import check

    doc = f"# Quality\n\n## 1. The machine checks\n\n{rules.markdown()}\n"
    root = handbook({rules.DOC: doc})
    assert [d for d in check(Book(root)) if d.code == "S010"] == []
    root = handbook({rules.DOC: doc.replace("| S008 |", "| S009 |", 1)})
    got = [(d.level, d.path, d.line) for d in check(Book(root)) if d.code == "S010"]
    assert got == [("warning", rules.DOC, 5)]
    root = handbook({rules.DOC: "# Quality\n"})
    assert [d for d in check(Book(root)) if d.code == "S010"] == []
