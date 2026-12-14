"""Tests of the command line: the root, the exit codes, the formats of the diagnostics and the LaTeX of a build.

    uv run pytest
"""

from __future__ import annotations

import json
import os
import re
import shutil

import pytest

from mhb import __version__
from mhb.__main__ import edition_warning, find_root, main

PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"


def test_check_exit_codes(handbook, capsys):
    root = handbook()
    assert main(["check", "--root", root]) == 0
    assert "0 faults, 0 warnings" in capsys.readouterr().err
    assert main(["check", "--bad"]) == 2
    root = handbook({PAIRS: "---\ntitle: Pairs\n---\n\nBy @thm:none.\n"})
    assert main(["--root", root, "check"]) == 1
    out = capsys.readouterr()
    assert f"{PAIRS}:5:" in out.out and "R002 fault" in out.out


def test_check_formats(handbook, capsys):
    root = handbook({PAIRS: "---\ntitle: Pairs\n---\n\nBy @thm:none.\n"})
    main(["check", "--root", root, "--format", "json"])
    got = json.loads(capsys.readouterr().out)
    assert [(d["code"], d["path"], d["line"]) for d in got] == [("R002", PAIRS, 5)]
    main(["check", "--root", root, "--format", "github"])
    assert capsys.readouterr().out.startswith(f"::error file={PAIRS},line=5,")


def test_the_edition_pins_a_version(handbook, capsys):
    # another version than the pin gives a warning on the first line, and mhb still runs
    root = handbook()
    with open(os.path.join(root, "EDITION"), "w") as f:
        f.write("edition: 1\nagent_version: v0.0.1\n")
    assert main(["check", "--root", root]) == 0
    err = capsys.readouterr().err
    assert err.startswith(f"mhb: warning: EDITION pins math3-agent v0.0.1, but this is mhb {__version__}\n")
    for pin in (f"v{__version__}", "pending", ""):
        with open(os.path.join(root, "EDITION"), "w") as f:
            f.write(f"edition: 1\nagent_version: {pin}\n")
        assert edition_warning(root) == ""


def test_the_root(handbook, tmp_path, monkeypatch):
    root = handbook()
    (tmp_path / "EDITION").write_text("1\n")
    sub = tmp_path / "content" / "Y1-counting"
    monkeypatch.chdir(sub)
    monkeypatch.delenv("MHB_ROOT", raising=False)
    assert find_root() == root
    monkeypatch.setenv("MHB_ROOT", "/elsewhere")
    assert find_root() == "/elsewhere" and find_root("x") == str(sub / "x")


def test_number_prints_the_labels(handbook, capsys):
    assert main(["number", "--root", handbook(), "--volume", "Y1"]) == 0
    out = capsys.readouterr().out
    assert "Y1\tthm:three\ttheorem\t1.2\tcontent/Y1-counting/01-small-numbers/01-sets.md:11" in out.split("\n")
    assert "Y2" not in out


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc is not installed")
def test_build_writes_balanced_latex(handbook):
    root = handbook()
    assert main(["build", "--root", root, "--volume", "Y1", "--formats", "tex", "--version", "0.1.0",
                 "--date", "2026-12-14"]) == 0
    with open(os.path.join(root, "build", "Y1", "body.tex"), encoding="utf-8") as f:
        body = f.read()
    for env in ("mhbproof", "mhbthm", "mhbdefn", "mhbcheck", "mhbnote", "mhbinformal", "mhbpitfall", "mhbexercise"):
        begins = [m.start() for m in re.finditer(r"\\begin\{" + env + r"\}", body)]
        ends = [m.start() for m in re.finditer(r"\\end\{" + env + r"\}", body)]
        assert begins and len(begins) == len(ends) and all(b < e for b, e in zip(begins, ends, strict=True)), env
    assert "\\mhbchapter{1}{Small numbers}{sec-small-numbers}" in body
    assert "\\mhbsection{1.1}{Sets}{sec-sets}" in body
    assert "\\begin{mhbcheck}{Check yourself}" in body and "\\begin{mhbnote}{For parents}" in body
    assert "\\mhbseeref{sol-exr-to-three}{Solution}" in body
    assert "\\tag{1.1}" in body and "\\mhbsthead{Exercise 1.2 ★★★★ (Compute).}" in body
