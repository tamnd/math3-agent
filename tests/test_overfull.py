"""The list of wide boxes of scripts/overfull.py: the kinds, the source lines, and the languages."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BODY = r"""\section{One}\label{sec-one}
A line of text.
\[ \begin{gathered} a + b = c, \qquad d + e = f \end{gathered} \]
\begin{longtable}[]{@{}ll@{}}
\(x\) & a wide cell of the table \\
\end{longtable}
\mhbsthead{\mhbseeref{exr-two}{Exercise 1.2}}
The numbers are not in the source at all.
"""
LOG = r"""Overfull \hbox (26.3pt too wide) detected at line 3
Overfull \hbox (26.3pt too wide) detected at line 3
Overfull \hbox (12.0pt too wide) in paragraph at lines 5--5
Overfull \hbox (30.5pt too wide) in paragraph at lines 8--9
Overfull \hbox (4.0pt too wide) in paragraph at lines 2--2
"""
SOURCE = """# One

A line of text.
$$ \\begin{gathered} a + b = c, \\qquad d + e = f \\end{gathered} $$ {#eq:one}

| $x$ | a wide cell of the table |
"""


def run(*args: str) -> str:
    return subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "overfull.py"), *args],
                          capture_output=True, text=True, check=True).stdout


def test_a_solution_head_of_its_own_line():
    sys.path.insert(0, str(ROOT / "scripts"))
    from overfull import boxes
    body = r"\mhbstheadline[0]{\phantomsection\label{sol-two}}{\mhbseeref{exr-two}{Exercise 1.2}}" + "\nA line of text."
    log = r"Overfull \hbox (30.5pt too wide) in paragraph at lines 2--2"
    assert [b[2] for b in boxes(log, body, 1)] == ["the solution of exr-two"]


def test_list(tmp_path):
    for name in ("Z1", "Z1-vi"):
        (tmp_path / "books" / name).mkdir(parents=True)
        (tmp_path / "books" / name / "main.log").write_text(LOG)
        (tmp_path / "books" / name / "body.tex").write_text(BODY)
    (tmp_path / "content" / "Z1-one").mkdir(parents=True)
    (tmp_path / "content" / "Z1-one" / "01-one.md").write_text(SOURCE)
    want = ["Z1: 3",
            "  30.5 pt text: near the solution of exr-two",
            "  26.3 pt display: Z1-one/01-one.md:4",
            "  12.0 pt table: Z1-one/01-one.md:6",
            "3 boxes at least 10 pt too wide in 1 volumes"]
    args = (str(tmp_path / "books"), str(tmp_path / "content"))
    assert run(*args).splitlines() == want
    assert run(*args, "Z1", "--lang", "vi").splitlines() == want
    assert run(*args, "Z2").splitlines()[-1] == "no LaTeX log for Z2"
    assert "4 boxes at least 1 pt" in run(*args, "--min", "1")


def test_the_warning_of_a_build():
    from mhb import overfull
    found = [{"pt": 60.0 - n, "kind": "display", "at": f"content/Z1-one/01-one.md:{n}"} for n in range(12)]
    lines = overfull.warning(found)
    assert lines[0] == ("warning: 12 boxes past the right margin of the PDF by 5 pt or more, up to 60.0 pt "
                        "(all of them in report.json)")
    assert lines[1] == "  60.0 pt display: content/Z1-one/01-one.md:0" and lines[-1] == "  and 2 more"
    assert len(lines) == 12 and overfull.warning([]) == []


def test_the_boxes_of_a_build_are_kept_for_the_store(tmp_path):
    from mhb import overfull
    (tmp_path / "main.log").write_text(LOG)
    (tmp_path / "body.tex").write_text(BODY)
    found = overfull.of_build(str(tmp_path), [("content/Z1-one/01-one.md", SOURCE)])
    assert [(b["pt"], b["kind"], b["at"]) for b in found] == [
        (30.5, "text", "near the solution of exr-two"), (26.3, "display", "content/Z1-one/01-one.md:4"),
        (12.0, "table", "content/Z1-one/01-one.md:6")]
    assert overfull.stored(str(tmp_path)) == found
    assert overfull.of_build(str(tmp_path / "none"), []) is None and overfull.stored(str(tmp_path / "none")) is None
