"""Tests of `mhb figlint` (mhb/figlint.py) on the small pictures of testdata/figlint/.

Each fixture has the form of a pdftocairo picture: glyph outlines in <defs>, placed by <use>, and the drawing as
<path> elements. The tests need rsvg-convert or cairosvg, and skip without them.
"""

from __future__ import annotations

import json
import os
import shutil

import pytest

from mhb import figlint
from mhb.__main__ import main

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "testdata", "figlint")


def _can_render() -> bool:
    if figlint._rsvg():
        return True
    try:
        import cairosvg  # noqa: F401
    except (ImportError, OSError):
        return False
    return True


pytestmark = pytest.mark.skipif(not _can_render(), reason="needs rsvg-convert or cairosvg")


def kinds(name: str) -> list[str]:
    with open(os.path.join(HERE, name + ".svg"), encoding="utf-8") as f:
        return [x.kind for x in figlint.lint_svg(f.read())]


@pytest.mark.parametrize(
    "name", ["clean", "halo", "halo-tint", "tint", "fraction", "twice", "pieces", "fraction-wide", "mesh"]
)
def test_clean_pictures_have_no_fault(name):
    # a label away from the line; on a white box over a line; inside a tinted region; a fraction bar between glyphs;
    # a long arrow and a tall bracket of pieces that overlap; a wide numerator over a short denominator; a label on the
    # thin outlines of the cells of a mesh
    assert kinds(name) == []


def test_a_line_through_a_label():
    faults = figlint.lint_svg(open(os.path.join(HERE, "text-on-line.svg"), encoding="utf-8").read())
    assert [f.kind for f in faults] == ["text-drawing"]
    f = faults[0]
    assert f.score > figlint.LIMIT["text-drawing"]
    assert 19 <= f.x <= 21 and 25 <= f.y <= 28 and f.w > 10      # the line at y = 27 under the label at x = 20


def test_two_labels_that_overlap_or_touch():
    assert "text-text" in kinds("text-text")       # the ink of two glyphs covers each other
    assert kinds("touch") == ["text-text"]         # two labels 0.6 pt apart


def test_ink_outside_the_viewbox():
    # a label and a line run out on the right; a clip at the page edge hides the line, and figlint still sees it
    assert kinds("outside").count("outside") == 2
    assert kinds("clipped") == ["outside"]


def test_a_fill_over_an_axis():
    # the tint hides the x axis from 20 to 90 and the y axis from 15 to 45; the score is the length hidden
    faults = sorted(figlint.lint_svg(open(os.path.join(HERE, "fill-axis.svg"), encoding="utf-8").read()),
                    key=lambda f: f.w)
    assert [f.kind for f in faults] == ["fill-axis", "fill-axis"]
    assert 28 <= faults[0].score <= 31 and 14 <= faults[0].y <= 16 and faults[0].h > 25     # the y axis
    assert 68 <= faults[1].score <= 71 and 19 <= faults[1].x <= 21 and faults[1].w > 65     # the x axis


def test_a_fill_under_an_axis_or_on_it_is_clean():
    # the tint drawn first; a bar that stands on the axis (and a tick under it); a point on the axis
    assert kinds("fill-under-axis") == []
    assert kinds("bars-on-axis") == []


def test_a_big_dot_on_an_axis_is_a_point(monkeypatch):
    # dots 9, 11 (in a group with a transform) and 8 pt wide on the axes, as on a number line: each hides more of the
    # axis than RUN, but a round fill at most DOT wide is a point on the axis
    assert kinds("dots-on-axis") == []
    pic = figlint.Picture(open(os.path.join(HERE, "dots-on-axis.svg"), encoding="utf-8").read())
    dots = sorted(d for *_, ds in pic.axes()[:1] for d in ds)
    assert [tuple(round(v, 2) for v in d) for d in dots] == [(30, 30, 4.5), (60, 15, 4), (90, 30, 5.5)]
    monkeypatch.setattr(figlint, "DOT", 6.0)       # one fault for each axis: the dots are fills that hide it
    assert kinds("dots-on-axis") == ["fill-axis", "fill-axis"]


def test_the_rule_of_a_fraction_counts_when_it_is_not_known(monkeypatch):
    monkeypatch.setattr(figlint, "RULE", 0.0)
    assert kinds("fraction") == ["text-drawing"]
    assert kinds("fraction-wide") == ["text-drawing"]


def test_contours_cut_holes():
    pic = figlint.Picture(open(os.path.join(HERE, "clean.svg"), encoding="utf-8").read())
    full, ring = pic.glyphs[0].mask, pic.glyphs[1].mask      # glyph-0-0 is a bar, glyph-0-1 a box with a hole
    assert full.all()
    assert not ring[ring.shape[0] // 2, ring.shape[1] // 2]
    assert ring[0, :-1].all()


def test_labels_are_runs_of_near_glyphs():
    pic = figlint.Picture(open(os.path.join(HERE, "text-text.svg"), encoding="utf-8").read())
    assert [len(lab) for lab in pic.labels()] == [5, 3]         # the third label is near the first, in the file too
    pic = figlint.Picture(open(os.path.join(HERE, "touch.svg"), encoding="utf-8").read())
    assert [len(lab) for lab in pic.labels()] == [3, 17, 2]     # near on the page, but far apart in the file


def test_the_command(tmp_path, capsys):
    figs = tmp_path / "figs" / "Y1"
    figs.mkdir(parents=True)
    for name in ("clean", "text-on-line"):
        shutil.copy(os.path.join(HERE, name + ".svg"), figs / f"y1-{name}.svg")
    shutil.copy(os.path.join(HERE, "text-text.svg"), figs / "y1-clean.vi.svg")
    (tmp_path / "EDITION").write_text("agent_version: pending\n", encoding="utf-8")
    assert main(["figlint", "--root", str(tmp_path), "--jobs", "1", "--format", "tsv"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "volume\tfigure\tkind\tscore\tx\ty\tw\th"
    assert [r.split("\t")[:3] for r in out[1:]] == [["Y1", "y1-text-on-line", "text-drawing"]]
    assert main(["figlint", "--root", str(tmp_path), "--jobs", "1", "--lang", "vi", "--format", "json"]) == 1
    got = json.loads(capsys.readouterr().out)
    assert [g["file"] for g in got] == [os.path.join("figs", "Y1", "y1-clean.vi.svg")]
    assert got[0]["faults"][0]["kind"] == "text-text"
    assert main(["figlint", "--root", str(tmp_path), "--jobs", "1", "--only", "clean"]) == 0
    assert main(["figlint", "--jobs", "1", str(figs / "y1-text-on-line.svg")]) == 1
    assert "text-drawing" in capsys.readouterr().out



def _grouped(svg: str) -> str:
    """The SVG with the colour, the width and the transform of each drawn path on a group round it."""
    from mhb import figs

    def one(m):
        attrs = figs.ATTR.findall(m.group(1))
        up = [(k, v) for k, v in attrs if k in figs.INHERIT]
        if not up:
            return m.group(0)
        g = " ".join(f'{k}="{v}"' for k, v in up)
        return f"<g {g}>" + figs._path([a for a in attrs if a not in up]) + "</g>"

    head, defs, body = svg.partition("</defs>")
    return head + defs + figs.PATHEL.sub(one, body) if defs else svg


@pytest.mark.parametrize("name", sorted(f[:-4] for f in os.listdir(HERE) if f.endswith(".svg")))
def test_a_compact_picture_has_the_same_faults(name):
    # compact_svg moves the colour, the width and the transform of the paths to groups: figlint reads them there
    from mhb import figs

    with open(os.path.join(HERE, name + ".svg"), encoding="utf-8") as f:
        svg = f.read()

    def faults(s):
        return [(x.kind, round(x.score, 2), x.where()) for x in figlint.lint_svg(s)]

    want = faults(svg)
    assert faults(figs.compact_svg(svg)) == want
    assert faults(_grouped(svg)) == want
