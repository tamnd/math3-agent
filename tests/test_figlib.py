"""Tests of the figure library (mhb.figlib) and of the pictures beside the figure programs.

    uv run pytest tests/test_figlib.py
"""

from __future__ import annotations

import json
import math
import os
from fractions import Fraction

import numpy as np
import pytest
from conftest import pictures, write

from mhb import figlib, figs
from mhb.figlib import geom, space, style
from mhb.figlib.tikz import Canvas, text_size

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------------------------- geometry
def test_lines_and_angles():
    p = geom.intersect_lines((0, 0), (1, 1), (2, 0), (-1, 1))
    assert np.allclose(p, (1, 1))
    assert geom.intersect_lines((0, 0), (1, 0), (0, 1), (2, 0)) is None
    assert math.isclose(geom.angle_between((1, 0), (0, 2)), 90)
    assert geom.orient((0, 0), (1, 0), (0, 1)) > 0
    assert np.allclose(geom.rotate((1, 0), 90), (0, 1))
    assert np.allclose(geom.perp((2, 0)), (0, 2)) or np.allclose(geom.unit(geom.perp((2, 0))), (0, 1))


def test_clip_line_to_box():
    a, b = geom.clip_line((0, 0), (1, 1), (-1, 2, -1, 1))
    assert np.allclose(sorted([tuple(a), tuple(b)]), [(-1, -1), (1, 1)])
    assert geom.clip_line((0, 5), (1, 0), (-1, 1, -1, 1)) is None


def test_planes():
    n, d = (1, 2, 2), 6
    x = geom.plane_point(n, d)
    assert math.isclose(np.dot(n, x), d)
    u, v = geom.plane_basis(n)
    assert abs(u @ np.array(n)) < 1e-12 and abs(v @ np.array(n)) < 1e-12 and abs(u @ v) < 1e-12
    patch = geom.plane_patch(n, d, (0, 0, 0), 1.0)
    assert len(patch) == 4 and np.allclose(patch @ np.array(n, float), d)
    box = geom.plane_in_box((0, 0, 1), 0.5, (0, 0, 0), (1, 1, 1))
    assert len(box) == 4 and np.allclose(box[:, 2], 0.5)
    p, w = geom.meet_of_planes((1, 0, 0), 1, (0, 0, 1), 3)
    assert np.isclose(p[0], 1) and np.isclose(p[2], 3) and np.allclose(np.cross(w, (0, 1, 0)), 0)
    assert geom.meet_of_planes((0, 0, 1), 0, (0, 0, 2), 1) is None


def test_exact_algebra():
    M = [[1, 1, 1, 6], [2, 1, -1, 1], [1, -1, 2, 5]]
    assert geom.rank(M) == 3
    R = geom.rref(M)
    assert [row[-1] for row in R] == [1, 2, 3]
    steps = geom.rref_steps(M)
    assert steps[0][0] == "" and steps[-1][1] == R
    assert all(isinstance(x, Fraction) for row in R for x in row)
    assert not any("-1 R" in op or r"1\,R" in op for op, _ in steps)
    assert geom.solve_kind([(1, 1, 1, 6), (2, 1, -1, 1), (1, -1, 2, 5)]) == "one"
    assert geom.solve_kind([(0, 0, 1, 3), (1, 0, 0, 1), (1, 0, 1, 4)]) == "many"
    assert geom.solve_kind([(0, 0, 1, 3), (1, 0, 0, 1), (1, 0, 1, 5)]) == "none"
    assert geom.tex_frac(Fraction(-3, 2)) == r"-\tfrac{3}{2}"
    assert geom.tex_frac(4) == "4"


def test_ticks_and_numbers():
    assert geom.ticks(-2.2, 2.2) == [-2, -1, 0, 1, 2]
    assert geom.nice_step(10) in (1, 2, 2.5)
    assert geom.fmt(0.30000000004) == "0.3" and geom.fmt(-0.0) == "0"


# ---------------------------------------------------------------------------------------------- colours
def test_series_colours_pass_the_check():
    """The series keep a contrast of 3 with white and stay apart for the three kinds of colour blindness."""
    assert style.check_series() == []


def test_colour_helpers():
    assert style.contrast("ink") > 12
    assert style.delta_e("ink", "ink") == 0
    assert style.tint("ink", 1.0).upper() in ("FFFFFF", "#FFFFFF")
    style.use_volume("A1")
    a = style.accent()
    style.use_volume("S1")
    assert style.accent() != a
    assert r"\definecolor{accent}" in style.preamble_colours("A1")


# ---------------------------------------------------------------------------------------------- space
def test_depth_order_puts_the_far_plane_first():
    cam = space.Camera(30, 20)
    near = space.Poly3(geom.plane_patch((*cam.eye,), 1.0, cam.eye * 1.0, 0.5), {"n": "near"})
    far = space.Poly3(geom.plane_patch((*cam.eye,), -1.0, -cam.eye * 1.0, 0.5), {"n": "far"})
    out = space.order([near, far], [], cam)
    names = [it.style["n"] for it in out if isinstance(it, space.Poly3)]
    assert names == ["far", "near"]


def test_crossing_planes_are_cut():
    cam = space.Camera(-40, 25)
    a = space.Poly3(geom.plane_patch((0, 0, 1), 0, (0, 0, 0), 1.0), {})
    b = space.Poly3(geom.plane_patch((1, 0, 0), 0, (0, 0, 0), 1.0), {})
    out = [it for it in space.order([a, b], [], cam) if isinstance(it, space.Poly3)]
    assert len(out) >= 3          # one of the two planes is cut by the other


def test_the_line_where_planes_meet_is_drawn_over_them():
    for az in range(-180, 180, 30):
        cam = space.Camera(az, 25)
        a = space.Poly3(geom.plane_patch((0, 0, 1), 0, (0, 0, 0), 1.0), {})
        b = space.Poly3(geom.plane_patch((1, 0, 0), 0, (0, 0, 0), 1.0), {})
        line = space.Seg3(np.array([0.0, -1, 0]), np.array([0.0, 1, 0]), {"n": "line"})
        out = space.order([a, b], [line], cam)
        last = max(i for i, it in enumerate(out) if isinstance(it, space.Poly3))
        assert all(i > last for i, it in enumerate(out) if isinstance(it, space.Seg3)), az


def test_best_view_takes_fractions():
    assert space.best_view([(Fraction(1), Fraction(1, 2), Fraction(2))]) == space.best_view([(1, 0.5, 2)])


def test_best_view_sees_no_plane_edge_on():
    normals = [(1, 1, 1), (2, 1, -1), (1, -1, 2)]
    az, el = space.best_view(normals)
    eye = space.Camera(az, el).eye
    assert min(abs(np.dot(geom.unit(n), eye)) for n in normals) > 0.3


# ---------------------------------------------------------------------------------------------- the canvas
def test_canvas_writes_tikz_with_labels_in_the_frame():
    c = Canvas()
    c.polygon([(0, 0), (4, 0), (1, 2)])
    c.points([(0, 0), (4, 0), (1, 2)], ["A", "B", "C"])
    c.angle((0, 0), (4, 0), (1, 2), r"\alpha")
    t = figlib.picture(c, 2.5, 1.6)
    assert t.startswith(r"\begin{tikzpicture}") and t.rstrip().endswith(r"\end{tikzpicture}")
    for s in ("$A$", "$B$", "$C$", r"$\alpha$"):
        assert s in t
    w, h = c.used(2.5, 1.6)
    assert w <= 2.5 + 1e-6 and h <= 1.6 + 1e-6


def test_a_circle_in_the_plane_is_one_short_line():
    c = Canvas()
    c.circle((0, 0), 1, fill="white")
    c.circle((3, 0), 0.5)
    t = figlib.picture(c, 2.5, 1.2)
    assert t.count(" circle (") == 2 and " -- " not in t
    c = Canvas(aspect="auto")
    c.circle((0, 0), 1)
    c.segment((0, 0), (4, 0))
    assert "ellipse [x radius=" in figlib.picture(c, 2.5, 1.2)


def test_scatter_draws_many_dots_in_few_paths():
    pts = np.random.default_rng(1).random((1200, 2)) * 4 + (1, -1)
    c = Canvas()
    c.scatter(pts, color="accent", r=0.8)
    c.scatter([])
    c.point((0, 0), "P")
    t = figlib.picture(c, 2.5, 2.5)
    draws = [x for x in t.split("\n") if "line cap=round" in x]
    assert len(draws) == 3 and sum(x.count(" -- ++(0,0)") for x in draws) == 1200      # 500 dots to a path
    assert all("line width=1.6pt" in x for x in draws) and t.count(" circle (") == 1
    x0, x1, y0, y1 = c.bbox()
    assert (x0, y0) == (0, min(pts[:, 1])) and (x1, y1) == (max(pts[:, 0]), max(pts[:, 1]))
    assert len([it for it in c.items if it["kind"] == "scatter"]) == 1


def test_a_number_line_and_an_angle_have_a_halo_only_when_asked():
    def tikz(**halo):
        c = Canvas()
        c.number_line(0, 4, **halo)
        c.angle((0, 1), (4, 1), (1, 3), r"\alpha", **halo)
        return figlib.picture(c, 2.5, 1.2)

    plain = tikz()
    assert "fill=white" not in plain and tikz(halo=False) == plain
    assert tikz(halo=True).count("fill=white,fill opacity=0.85,text opacity=1,rounded corners=1pt") == 6


def test_text_size_grows_with_the_text():
    assert text_size("$x$")[0] < text_size("$x + y + z$")[0]
    assert text_size("x", "large")[0] > text_size("x", "small")[0]


def test_panels_get_letters():
    a, b = Canvas(), Canvas()
    a.segment((0, 0), (1, 1))
    b.segment((0, 0), (1, 0))
    a.caption, b.caption = "first", "second"
    t = figlib.render([a, b], 4.0, 1.5)
    assert "(a)~first" in t and "(b)~second" in t


def test_figure_decorator_and_make():
    figlib._collect = []
    try:
        @figlib.figure("t1-two", size=(3, 1.2), panels=2)
        def two(a, b):
            a.segment((0, 0), (1, 0))
            b.point((0, 0), "P")
    finally:
        got, figlib._collect = figlib._collect, None
    assert [f.name for f in got] == ["t1-two"] and got[0].function == "two"
    t = figlib.make(got[0])
    assert "$P$" in t and got[0].labels == ["$P$"]
    with pytest.raises(ValueError):
        figlib.figure("t1-tall", size=(3, 5))
    with pytest.raises(ValueError):
        figlib.figure("t1-wide", size=(6, 2))


def test_a_figure_uses_the_accent_or_the_series():
    def both(c):
        c.segment((0, 0), (1, 0), color="accent")
        c.segment((0, 1), (1, 1), color="series2")

    with pytest.raises(ValueError, match="both the accent and the series"):
        figlib.make(figlib.Fig("t1-both", both, (2, 1)))


# ---------------------------------------------------------------------------------------------- the kits
def test_school_kit_counts():
    from mhb.figlib import school
    c = Canvas()
    assert len(school.ten_frame(c, 7)) == 7
    assert len(school.dots(c, 6, how="dice")) == 6
    assert len(school.array(c, 3, 4)) == 12
    assert math.isclose(school.tally(c, 8, gap=0.2, group=0.4), school.tally_width(8, gap=0.2, group=0.4))
    pts = school.arrange(6, "dice")
    assert min(np.hypot(p[0] - q[0], p[1] - q[1]) for i, p in enumerate(pts) for q in pts[i + 1:]) > 2 * 0.27
    with pytest.raises(ValueError):
        school.ten_frame(c, 11)


def test_linalg_kit():
    from mhb.figlib import linalg
    style.use_volume("A1")
    for rows, kind in (([(1, 1, 1, 6), (2, 1, -1, 1), (1, -1, 2, 5)], "one"),
                       ([(0, 0, 1, 3), (1, 0, 0, 1), (1, 0, 1, 4)], "many"),
                       ([(0, 0, 1, 3), (1, 0, 0, 1), (1, 0, 1, 5)], "none")):
        c = Canvas()
        c.camera = space.Camera(26, 32)
        assert linalg.planes_meet(c, rows, half=1.5, center=(1, 2, 3)) == kind
        assert r"\begin{tikzpicture}" in figlib.picture(c, 2, 2)
    c = Canvas()
    assert math.isclose(linalg.unit_square(c, [[2, 1], [0.5, 1.5]]), 2.5)
    steps = linalg.row_reduction(Canvas(), [[1, 1, 1, 6], [2, 1, -1, 1], [1, -1, 2, 5]])
    assert len(steps) > 3
    r, th = linalg.complex_plane(Canvas(), 2 + 1j)
    assert math.isclose(r, math.sqrt(5)) and math.isclose(th, math.atan2(1, 2))


# ---------------------------------------------------------------------------------------------- programs and pictures
PROG = '''
"""T1, Chapter 1, fig:pair."""
from mhb.figlib import figure


@figure("t1-pair", size=(2, 1))
def pair(c):
    c.segment((0, 0), (1, 0))


@figure("t1-lone", size=(2, 1))
def lone(c):
    c.point((0, 0))
'''

TEXT = '''---
title: A section
---

::: figure fig:pair {fig=t1-pair width=0.5}
A pair.
:::
'''


def book(tmp_path) -> str:
    root = str(tmp_path)
    write(root, {"figs/T1/t1-figs.py": PROG, "figs/T1/t1-old.py": "def tikz():\n    return ''\n",
                 "content/T1-test/01-a/01-b.md": TEXT})
    return root


def test_scan_finds_decorated_figures(tmp_path):
    root = book(tmp_path)
    progs = {p.name: p for p in figs.programs(root, "T1")}
    assert set(progs) == {"t1-pair", "t1-lone", "t1-old"}
    assert progs["t1-pair"].function == "pair" and progs["t1-pair"].line == 5
    assert progs["t1-old"].function == ""
    assert figs.known(root, "T1") >= {"t1-pair", "t1-lone"}


def test_uses_where_and_index(tmp_path):
    root = book(tmp_path)
    used = figs.uses(root, "T1")
    assert [(u.label, u.line) for u in used["t1-pair"]] == [("fig:pair", 5)]
    lines = figs.where(root, "fig:pair")
    assert lines[0] == "t1-pair: figs/T1/t1-figs.py:5 (function pair)"
    assert "content/T1-test/01-a/01-b.md:5" in lines[1]
    assert figs.where(root, "t1-lone")[1].strip() == "not used in the text"
    text = figs.index(root, "T1")
    assert "fig:pair" in text and "- t1-lone" in text and "- t1-old" in text


def test_index_writes_only_the_index(handbook):
    """`mhb figs --index` with no --volume rewrote pictures of other volumes and removed some vi pictures: it drew all
    the volumes first. Now it writes the README.md files and changes no other file."""
    from mhb.__main__ import main
    root = handbook()
    before = {}
    for d, _, files in os.walk(os.path.join(root, "figs")):
        for n in files:
            p = os.path.join(d, n)
            before[p] = open(p, "rb").read()
    with open(os.path.join(root, "figs/Y1/y1-dots.py"), "a") as f:
        f.write("# a change\n")        # a stale picture: a run that draws would write it again
    before[os.path.join(root, "figs/Y1/y1-dots.py")] = open(os.path.join(root, "figs/Y1/y1-dots.py"), "rb").read()
    assert main(["figs", "--index", "--root", root]) == 0
    after = {}
    for d, _, files in os.walk(os.path.join(root, "figs")):
        for n in files:
            p = os.path.join(d, n)
            after[p] = open(p, "rb").read()
    changed = {os.path.relpath(p, root) for p in set(before) | set(after) if before.get(p) != after.get(p)}
    assert changed and all(p.endswith("README.md") for p in changed)


def test_record_round_trip(tmp_path):
    root = book(tmp_path)
    p = next(p for p in figs.programs(root, "T1") if p.name == "t1-pair")
    rec = figs.record(root, p, figs.uses(root, "T1"), alt="a <pair> & more")
    svg = figs.stamp_svg('<svg xmlns="http://www.w3.org/2000/svg">\n<path d="M 1.23456 2 L 3 4"/>\n</svg>\n', rec)
    assert svg.count('<metadata id="m3-figure">') == 1
    assert "<!-- figure t1-pair from figs/T1/t1-figs.py, function pair; fig:pair -->" in svg
    again = figs.stamp_svg(svg, rec)
    assert again == svg                             # a new record replaces the old one
    path = os.path.join(p.folder, "t1-pair.svg")
    open(path, "w").write(svg)
    got = figs.read_record(path)
    assert got == json.loads(rec.json())
    assert got["source"] == "figs/T1/t1-figs.py" and got["function"] == "pair" and got["labels"] == ["fig:pair"]
    assert got["alt"] == "a <pair> & more"


def test_small_svg_rounds_numbers():
    out = figs.small_svg('<svg width="10.123456">\n   <path d="M 1.23456 2.0001 L 3 4"/>  </svg>')
    assert 'd="M 1.23 2 L 3 4"' in out and 'width="10.123pt"' in out
    out = figs.small_svg('<svg><path fill="none" stroke-linecap="butt" stroke-opacity="1" '
                         'stroke="rgb(78.823853%, 80.784607%, 83.921814%)" d="M 0 0"/></svg>')
    assert '<path fill="none" stroke="#c9ced6" d="M 0 0"/>' in out


PDF_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">
<defs>
<clipPath id="clip-0">
<path d="M 0 0 L 5 0 L 5 5 Z"/>
</clipPath>
<clipPath id="clip-1">
<path d="M 0 0 L 5 0 L 5 5 Z"/>
</clipPath>
</defs>
<path fill="none" stroke-width="0.4" stroke="#1f2328" d="M 0 0 L 1 1 " transform="matrix(1, 0, 0, -1, 0, 10)"/>
<path fill="none" stroke-width="0.4" stroke="#1f2328" d="M 1 1 L 2 2 " transform="matrix(1, 0, 0, -1, 0, 10)"/>
<path fill="none" stroke-width="0.8" stroke="#1f2328" d="M 2 2 L 3 3 " transform="matrix(1, 0, 0, -1, 0, 10)"/>
<path fill="#c9ced6" d="M 0 0 L 4 0 L 4 4 Z M 0 0 "/>
<path fill="#c9ced6" stroke-linecap="round" stroke="#1f2328" d="M 0 0 L 4 0 L 4 4 Z M 0 0 "/>
<g clip-path="url(#clip-1)">
<path fill="#c9ced6" d="M 1 1 L 2 1 L 2 2 Z"/>
</g>
</svg>"""


def _drawn(svg: str) -> list[dict]:
    """The paths outside <defs> with the attributes that each one gets from itself and the groups round it."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(svg)
    out = []

    def walk(e, got):
        if e.tag.endswith("defs"):
            return
        mine = {**got, **{k: v for k, v in e.attrib.items() if k in figs.INHERIT or k in ("d", "clip-path")}}
        if e.tag.endswith("path"):
            out.append(mine)
        for c in e:
            walk(c, mine)

    walk(root, {})
    return out


def test_compact_svg_keeps_each_path_as_it_was():
    out = figs.compact_svg(PDF_SVG)
    assert len(out) < len(PDF_SVG)
    assert '<g fill="none" stroke="#1f2328" transform="matrix(1, 0, 0, -1, 0, 10)">' in out
    assert 'id="clip-1"' not in out and "url(#clip-0)" in out
    got, want = _drawn(out), _drawn(PDF_SVG)
    for g, w in zip(got, want, strict=True):
        if w.get("stroke-linecap", "butt") == "butt":   # the move at the end of a closed path draws nothing
            w["d"] = w["d"].replace("Z M 0 0 ", "Z")
        if w.get("clip-path") == "url(#clip-1)":
            w["clip-path"] = "url(#clip-0)"
        assert g == w
    assert figs.compact_svg(out) == out


def test_pictures_beside_programs_must_be_current(tmp_path):
    root = book(tmp_path)
    p = next(p for p in figs.programs(root, "T1") if p.name == "t1-pair")
    assert "missing" in figs.stale(root, p)
    path = os.path.join(p.folder, "t1-pair.svg")
    open(path, "w").write('<svg xmlns="http://www.w3.org/2000/svg"></svg>\n')
    assert "no record" in figs.stale(root, p)
    svg = open(path).read()
    open(path, "w").write(figs.stamp_svg(svg, figs.record(root, p, {})))
    assert figs.stale(root, p) == ""
    with open(p.path, "a") as f:
        f.write("# a change\n")
    assert "another version of its program" in figs.stale(root, p)
    helper = os.path.join(p.folder, "_t1.py")      # a helper is part of the programs that import it
    svg = open(path).read()
    open(path, "w").write(figs.stamp_svg(svg, figs.record(root, p, {})))
    open(helper, "w").write("X = 1\n")
    assert figs.stale(root, p) == ""
    with open(p.path, "a") as f:
        f.write("import _t1  # noqa: F401\n")
    open(path, "w").write(figs.stamp_svg(svg, figs.record(root, p, {})))
    assert figs.stale(root, p) == ""
    open(helper, "w").write("X = 2\n")
    assert "another version" in figs.stale(root, p)


def test_check_reports_a_stale_picture(handbook):
    from mhb.book import Book
    from mhb.check import check
    root = handbook()
    assert not [d for d in check(Book(root)) if d.code == "F003"]
    with open(os.path.join(root, "figs/Y1/y1-dots.py"), "a") as f:
        f.write("# a change\n")
    got = [(d.code, d.path) for d in check(Book(root)) if d.code == "F003"]
    assert got == [("F003", "figs/Y1/y1-dots.py")]
    open(os.path.join(root, "figs/Y1/y1-dots.svg"), "w").write('<svg xmlns="http://www.w3.org/2000/svg"></svg>\n')
    got = [(d.code, d.level, d.msg) for d in check(Book(root)) if d.code == "F003"]
    assert got == [("F003", "warning", "1 picture of figs/Y1/ has no record of the program")]


def test_check_warns_of_a_heavy_picture(handbook):
    """F006: N2 had SVG pictures of 1.3 MB, 1.0 MB and 590 KB. A picture over 300 KB, English or a language, is a
    warning at the picture, with its size."""
    from mhb.book import Book
    from mhb.check import check
    root = handbook()
    svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>\n'
    for name, n in (("y1-mesh.vi.svg", 1_300_000), ("y1-cloud.svg", 590_000), ("y1-edge.svg", 300_000)):
        body = svg.format("<!-- " + "x" * (n - len(svg.format("")) - 9) + " -->")
        open(os.path.join(root, "figs/Y1", name), "w").write(body)
        assert os.path.getsize(os.path.join(root, "figs/Y1", name)) == n
    got = [(d.path, d.level, d.msg) for d in check(Book(root)) if d.code == "F006"]
    assert got == [("figs/Y1/y1-cloud.svg", "warning", "the picture is 590 KB (590000 bytes), over 300 KB"),
                   ("figs/Y1/y1-mesh.vi.svg", "warning", "the picture is 1.3 MB (1300000 bytes), over 300 KB")]


def test_check_warns_of_colours_out_of_the_palette(handbook):
    """F007: D11 had figures with the accent and "#1D4ED8" (series1 as hex), which make() does not see. A hex colour,
    an xcolor colour at a colour argument, and a figure with the accent and a series colour are warnings at the line;
    a figure of the same file with only the series colours, a palette mix and a word in the data are not."""
    from mhb.book import Book
    from mhb.check import check
    root = handbook({"figs/Y1/y1-mix.py": '''
from mhb.figlib import figure, tint

BLUE = "#1D4ED8"
NAMES = {"R": "red", "B": "blue"}


def edge(c, a, b):
    c.segment(a, b, color=BLUE)


@figure("y1-mix", size=(2, 1))
def mix(c):
    c.polygon([(0, 0), (1, 0), (1, 1)], color="accent", fill=tint("accent", 0.8))
    edge(c, (0, 0), (1, 1))


@figure("y1-two", size=(2, 1))
def two(c):
    c.segment((0, 0), (1, 0), color="series2" if NAMES["R"] == "red" else "ink!50!white")
    c.polygon([(0, 0), (1, 0), (1, 1)], fill="black!8")
    c.segment((0, 1), (1, 1), color="#BFD3F7")
''', "figs/Y1/_kit.py": '''GREY = "#6B7280"
PALE = "#E8EDFB"
'''})
    got = [(d.path, d.line, d.level, d.msg, d.hint) for d in check(Book(root)) if d.code == "F007"]
    assert got == [
        ("figs/Y1/_kit.py", 1, "warning", "the program writes the colour #6B7280 as hex",
         'write "muted", the same colour from the palette'),
        ("figs/Y1/_kit.py", 2, "warning", "the program writes the colour #E8EDFB as hex",
         'write tint("series1", 0.9), the same colour from the palette'),
        ("figs/Y1/y1-mix.py", 3, "warning",
         'the figure y1-mix uses the accent (line 13) and the series colour "#1D4ED8"',
         "a figure uses the accent or the series colours, not both"),
        ("figs/Y1/y1-mix.py", 3, "warning", "the program writes the colour #1D4ED8 as hex",
         'write "series1", the same colour from the palette'),
        ("figs/Y1/y1-mix.py", 20, "warning", 'the colour "black!8" is not a palette colour',
         "use ink, muted, light, white, the accent or series1 to series5, or a tint of one"),
        ("figs/Y1/y1-mix.py", 21, "warning", "the program writes the colour #BFD3F7 as hex",
         "use a palette colour (ink, muted, light, the accent or series1 to series5) or a tint of one")]


def test_text_may_use_a_decorated_figure(handbook):
    from mhb.book import Book
    from mhb.check import check
    root = handbook({"figs/Y1/y1-dots.py": None,
                     "figs/Y1/y1-many.py": '''
from mhb.figlib import figure


@figure("y1-dots", size=(2, 1))
def dots(c):
    c.point((0, 0))
'''})

    pictures(root)
    assert not [d for d in check(Book(root)) if d.code in ("F001", "F003")]


def test_a_change_of_a_helper_draws_the_figure_again(tmp_path, monkeypatch):
    root = str(tmp_path)
    write(root, {
        "figs/T2/header.py": "SIDE = 1\n",
        "figs/T2/_t2.py": "WIDTH = '0.4pt'\n",
        "figs/T2/t2-square.py": '''
            from header import SIDE

            def tikz():
                return rf"\\draw (0,0) rectangle ({SIDE},{SIDE});"
            ''',
        "figs/T2/t2-dot.py": '''
            from _t2 import WIDTH  # noqa: F401
            from mhb.figlib import figure

            @figure("t2-dot", size=(1, 1))
            def dot(c):
                c.point((0, 0))
            ''',
    })
    names = {p.name: p for p in figs.programs(root, "T2")}
    assert set(names) == {"t2-square", "t2-dot"}               # header.py is a helper, not a figure
    sq, dot = names["t2-square"], names["t2-dot"]
    assert [os.path.basename(f) for f in figs.helpers(sq)] == ["header.py"]     # only what it imports
    assert [os.path.basename(f) for f in figs.helpers(dot)] == ["_t2.py"]
    drawn, failed = figs.run(root, "T2")
    assert (drawn, failed) == (2, [])
    assert figs.run(root, "T2") == (0, [])
    write(root, {"figs/T2/header.py": "SIDE = 2\n"})
    assert not figs.current(root, sq) and figs.stale(root, sq)
    assert figs.run(root, "T2") == (1, [])
    write(root, {"figs/T2/_t2.py": "WIDTH = '0.8pt'\n"})
    assert figs.run(root, "T2") == (1, [])                     # only t2-dot imports _t2
    # a new helper that no figure imports yet makes no figure stale (S6 #719 drew all its figures again)
    write(root, {"figs/T2/_new.py": "X = 1\n"})
    assert figs.run(root, "T2") == (0, []) and not figs.stale(root, sq) and not figs.stale(root, dot)
    monkeypatch.setattr(figs, "_library", lambda: "a new style")   # a change of mhb.figlib
    assert not figs.current(root, dot) and figs.current(root, sq)


def test_a_record_with_the_hash_of_all_the_helpers_is_current(tmp_path):
    """mhb 0.2.16 and before hashed all the helpers _*.py of the folder. Those records stay current, so no picture
    needs a new commit; `mhb figs` writes the new hash."""
    root = str(tmp_path)
    write(root, {
        "figs/T5/_t5.py": "X = 1\n",
        "figs/T5/t5-line.py": '''
            def tikz():
                return r"\\draw (0,0) -- (1,0);"
            ''',
    })
    p = figs.programs(root, "T5")[0]
    assert figs.run(root, "T5") == (1, [])
    svg = os.path.join(root, "figs", "T5", "t5-line.svg")
    text = open(svg, encoding="utf-8").read()
    assert figs.source_hash(p) in text and figs.legacy_hash(p) != figs.source_hash(p)
    open(svg, "w", encoding="utf-8").write(text.replace(figs.source_hash(p), figs.legacy_hash(p)))
    assert figs.stale(root, p) == ""
    # mhb check warns (F003), so that a legacy hash does not stay until a writer of another volume runs mhb figs
    import types

    from mhb import check
    from mhb.diag import Diags

    def warnings() -> list[str]:
        d = Diags()
        check._pictures(types.SimpleNamespace(root=root), "T5", d)
        assert not [x for x in d if x.level == "fault"]
        return [f"{x.code} {x.path}: {x.msg} ({x.hint})" for x in d]

    assert warnings() == ["F003 figs/T5/t5-line.svg: 1 picture of figs/T5/ has the hash of mhb 0.2.16 in the record, "
                          "and each run of mhb figs writes it again (run mhb figs --rehash --volume T5, and commit the "
                          "pictures)"]
    assert figs.rehash(root, "T5") == ["figs/T5/t5-line.svg"]          # mhb figs --rehash
    assert open(svg, encoding="utf-8").read() == text and figs.rehash(root, "T5") == []
    assert warnings() == []
    open(svg, "w", encoding="utf-8").write(text.replace(figs.source_hash(p), "0" * 64))
    assert "another version of its program" in figs.stale(root, p) and figs.rehash(root, "T5") == []


def test_two_volumes_with_a_helper_of_the_same_name(tmp_path):
    """figs/A1/c12kit.py and figs/P1/c12kit.py are two helpers: the second program gets its own one (on 2026-12-15
    the P1 pictures of Markov chains failed with "cannot import name 'chain' from 'c12kit'" of A1)."""
    root = str(tmp_path)
    write(root, {
        "figs/T3/c12kit.py": "SIDE = 1\n",
        "figs/T3/t3-square.py": "from c12kit import SIDE\n\ndef tikz():\n    return str(SIDE)\n",
        "figs/T4/c12kit.py": "def chain():\n    return 'chain'\n",
        "figs/T4/t4-chain.py": "from c12kit import chain\n\ndef tikz():\n    return chain()\n",
    })
    a = figs._load(os.path.join(root, "figs/T3/t3-square.py"), "T3")[0]
    b = figs._load(os.path.join(root, "figs/T4/t4-chain.py"), "T4")[0]
    assert (a.tikz(), b.tikz()) == ("1", "chain")


def test_a_new_clone_takes_the_figures_from_the_store(tmp_path):
    """Each drawing goes to a store outside the clone, keyed by its stamp. A new clone, or a clone without .cache/,
    draws no figure that did not change, and a helper that goes back to an old text takes the old drawing again. On
    2026-12-15 a publish drew all 2903 figures and 1029 Vietnamese ones again (24 minutes) for a new hash."""
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    files = {
        "figs/T3/header.py": "SIDE = 1\n",
        "figs/T3/t3-square.py": '''
            from header import SIDE

            def tikz():
                return rf"\\draw (0,0) rectangle ({SIDE},{SIDE});"
            ''',
    }
    write(a, files)
    write(b, files)
    assert figs.run(a, "T3") == (1, [])
    assert figs.run(b, "T3") == (0, [])                         # from the store
    sq = figs.programs(b, "T3")[0]
    assert figs.current(b, sq) and not figs.stale(b, sq)
    assert os.path.exists(os.path.join(figs.cache_dir(b, "T3"), "t3-square.svg"))
    write(b, {"figs/T3/header.py": "SIDE = 2\n"})
    assert figs.run(b, "T3") == (1, [])
    write(b, {"figs/T3/header.py": "SIDE = 1\n"})
    assert figs.run(b, "T3") == (0, [])                         # the old drawing, from the store
    assert figs.prune_store(days=0) >= 2 and figs.run(a, "T3") == (0, [])    # the cache of the clone stays


def test_a_current_picture_beside_its_program_is_not_written_again(tmp_path, monkeypatch):
    """The picture beside a program is made smaller (small_svg) and stamped only when the drawing is newer or the
    record changed: on server1 this work took 2.6 s of the 4.4 s of a `mhb figs` of A1 with nothing to draw."""
    root = str(tmp_path)
    write(root, {"figs/T3/t3-square.py": 'def tikz():\n    return r"\\draw (0,0) rectangle (1,1);"\n'})
    assert figs.run(root, "T3") == (1, [])
    sq = figs.programs(root, "T3")[0]
    pic = os.path.join(sq.folder, "t3-square.svg")
    before = open(pic).read()
    calls = []
    real = figs.small_svg
    monkeypatch.setattr(figs, "small_svg", lambda s: calls.append(1) or real(s))
    assert figs.run(root, "T3") == (0, []) and not calls and open(pic).read() == before
    base = os.path.join(figs.cache_dir(root, "T3"), "t3-square.svg")
    os.utime(base, (os.path.getmtime(pic) + 5,) * 2)          # a drawing newer than the picture
    assert figs.run(root, "T3") == (0, []) and calls and open(pic).read() == before
    calls.clear()
    with open(pic, "w") as f:                                  # a picture with an old record
        f.write(before.replace('"sha256": "', '"sha256": "0'))
    assert figs.run(root, "T3") == (0, []) and calls and open(pic).read() == before
    assert not figs.stale(root, sq)


def test_the_volumes_are_drawn_in_a_pool_of_processes(tmp_path, monkeypatch):
    """`mhb figs`, the build and the site draw all the volumes at once, a process for each volume: on server1 on
    2026-12-16 the cold figures of a release took 37 minutes, one volume after the other. A volume of the pool and a
    volume drawn in this process give the same pictures, and the counts of the workers reach COUNTS."""
    files = {}
    for c in ("T6", "T7", "T8"):
        files[f"figs/{c}/_{c.lower()}.py"] = f"SIDE = {c[1]}\n"
        files[f"figs/{c}/{c.lower()}-square.py"] = (f"from _{c.lower()} import SIDE\n\ndef tikz():\n"
                                                    f"    return rf\"\\draw (0,0) rectangle ({{SIDE}},{{SIDE}});\"\n")
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    write(a, files)
    write(b, files)
    assert figs.volume_codes(a) == ["T6", "T7", "T8"] and figs.volume_codes(a, "T8, T6,T9") == ["T8", "T6"]
    before = dict(figs.COUNTS)
    assert figs.run(a, "all", jobs=3) == (3, [])                # the pool
    assert figs.COUNTS["drawn"] == before["drawn"] + 3
    monkeypatch.setenv("MHB_FIG_DIR", str(tmp_path / "other-store"))
    assert figs.run(b, "all", jobs=1) == (3, [])                # one volume after the other, in this process
    for c in ("T6", "T7", "T8"):
        pic = f"figs/{c}/{c.lower()}-square.svg"
        assert open(os.path.join(a, pic)).read() == open(os.path.join(b, pic)).read()
    assert figs.run(a, "T6,T8", jobs=2) == (0, [])              # current


def test_a_volume_whose_worker_cannot_run_is_drawn_in_this_process(tmp_path, monkeypatch):
    """No processes (OSError), or a worker that dies: the volumes left are drawn in this process, so a figure that
    fails still names itself and the run is not lost."""
    root = str(tmp_path)
    write(root, {
        "figs/T6/t6-line.py": 'def tikz():\n    return r"\\draw (0,0) -- (1,0);"\n',
        "figs/T7/t7-bad.py": 'def tikz():\n    raise ValueError("no picture")\n',
    })
    import concurrent.futures

    class NoPool:
        def __init__(self, *a, **k):
            raise OSError("no processes")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", NoPool)
    assert figs.run(root, "all", jobs=4) == (1, ["T7/t7-bad"])
    assert figs.run(root, "all", jobs=4) == (0, ["T7/t7-bad"])


def test_the_copy_of_a_figure_replaces_the_old_one_and_leaves_the_store_as_it_was(tmp_path):
    src, dst = tmp_path / "fig.svg", tmp_path / "out.svg"
    src.write_text("<svg>store</svg>")
    dst.write_text("<svg>old, and longer than the new one</svg>")
    figs.copy(str(src), str(dst))
    assert dst.read_text() == "<svg>store</svg>"
    dst.write_text("<svg>changed</svg>")          # a clone on APFS: the store keeps its bytes
    assert src.read_text() == "<svg>store</svg>"


def test_a_region_never_hides_the_axes():
    c = Canvas(aspect="auto")
    c.axes(-8, 12, -8, 32, xlabel="S", ylabel="P", grid=True)
    c.region([(-8, 16), (11, 30), (11, -8), (-8, -8)], color="accent")
    c.path([(0, 0), (1, 1)], layer=1)                 # a program that gives the number of the fill layer
    items = [it for it in c.all_items() if it["kind"] == "path"]
    kinds = ["axis" if it["color"] == "ink" and it["arrow"] else "fill" if it["fill"] else
             "grid" if it["color"] == "light" else "line" for it in items]
    first_axis = kinds.index("axis")
    assert all(k in ("grid", "fill", "line") for k in kinds[:first_axis])
    assert kinds[first_axis:].count("fill") == 0 and kinds[first_axis:] == ["axis", "axis"]


def _labels(c: Canvas) -> dict[str, dict]:
    return {it["text"]: it for it in c.items if it["kind"] == "label"}


def test_point_brace_and_arrow3_take_a_halo():
    c = Canvas()
    c.point((0, 0), "P", halo=True, gap=5)
    c.point((1, 0), "Q")
    c.brace((0, 0), (2, 0), "n", halo=True)
    c.brace((0, 1), (2, 1), "m")
    got = _labels(c)
    assert got["$P$"]["halo"] and got["$P$"]["gap"] == 5
    assert not got["$Q$"]["halo"] and got["$Q$"]["gap"] == pytest.approx(1.7 + 1.6)
    t = figlib.picture(c, 2.5, 1.6)
    assert sum("fill=white" in line for line in t.splitlines() if "$n$" in line) == 1
    assert not any("fill=white" in line for line in t.splitlines() if "$m$" in line)
    s = Canvas(camera=figlib.Camera(30, 20))
    s.arrow3((0, 0, 0), (1, 0, 0), label="u", halo=True)
    assert _labels(s)["$u$"]["halo"]


def test_axes_halo_or_leave_out_single_numbers():
    c = Canvas()
    c.axes(-1, 3, -2, 2, xticks=range(-1, 4), yticks=range(-2, 3), halo=("x2", "y-1", "0"), bare="x1")
    labels = [it for it in c.items if it["kind"] == "label"]

    def on(pos):
        return [(it["text"], it["halo"]) for it in sorted(labels, key=lambda it: tuple(it["p"])) if it["pos"] == pos]

    assert on("below") == [("$-1$", False), ("$2$", True), ("$3$", False)]     # x: no 1, a halo on 2
    assert on("left") == [("$-2$", False), ("$-1$", True), ("$1$", False), ("$2$", False)]
    assert ("$0$", True) in on("below left")
    assert _labels(c)["$y$"]["pos"] == "above"                 # the letter y is above the tip of its axis
    c = Canvas()
    c.axes(-1, 3, -2, 2, halo=True)
    assert all(it["halo"] for it in c.items if it["kind"] == "label")


def test_a_program_knows_the_language_it_is_drawn_in(tmp_path):
    root = book(tmp_path)
    write(root, {"figs/T1/t1-lang.py": "from mhb import figlib\n\n\ndef tikz():\n"
                                       "    return '\\\\node {%s};' % figlib.lang()\n"})
    p = next(p for p in figs.programs(root, "T1") if p.name == "t1-lang")
    base = os.path.join(root, "t1-lang")
    assert figs._produce(p, {}, base, {}) == "\\node {en};"
    assert figs._produce(p, {}, base, {}, {}, None, lang="vi") == "\\node {vi};"
    assert figlib.lang() == "en"


ALTS = '''
from mhb.figlib import figure

WORDS = "Two dots"


@figure("t9-said", size=(1, 1), alt="One dot " "at the origin.")
def said(c):
    c.point((0, 0))


@figure("t9-none", size=(1, 1))
def none(c):
    c.point((0, 0))


@figure("t9-made", size=(1, 1), alt=WORDS + ".")
def made(c):
    c.point((0, 0))
'''


def test_the_alt_comes_from_the_program(tmp_path):
    """The record of a figure takes the alt of its decorator, read from the text with no run when it is a string,
    else from the module. The picture beside the program is no source: one that lost its alt does not keep the gap
    (#86)."""
    root = str(tmp_path)
    write(root, {"figs/T9/t9-alts.py": ALTS})
    progs = {p.name: p for p in figs.programs(root, "T9")}
    assert figs.decorator_alt(progs["t9-said"]) == "One dot at the origin."
    assert figs.decorator_alt(progs["t9-none"]) == ""
    assert figs.decorator_alt(progs["t9-made"]) is None          # no plain string: the module tells
    loaded, alts = {}, {}
    assert figs.program_alt(progs["t9-said"], loaded, alts) == "One dot at the origin." and not loaded
    assert figs.program_alt(progs["t9-made"], loaded, alts) == "Two dots." and loaded
    assert figs.program_alt(progs["t9-none"], loaded, {}) == ""
    assert figs.program_alt(progs["t9-said"], loaded, {"t9-said": "From the run."}) == "From the run."


def test_f008_a_picture_with_no_alt(tmp_path):
    """F008 (a warning): the record of a picture of a figure with a decorator has no alt. A picture that lost the alt
    of its decorator needs a new run of mhb figs; a decorator with no alt needs one. A tikz() program has no place
    for an alt, so its picture gives no F008."""
    from types import SimpleNamespace

    from mhb.check import _alts
    from mhb.diag import Diags
    root = str(tmp_path)
    write(root, {"figs/T9/t9-alts.py": ALTS, "figs/T9/t9-old.py": "def tikz():\n    return ''\n"})
    progs = {p.name: p for p in figs.programs(root, "T9")}
    for name in ("t9-said", "t9-none", "t9-old"):
        open(os.path.join(root, "figs", "T9", name + ".svg"), "w").write(figs.stamp_svg(
            '<svg xmlns="http://www.w3.org/2000/svg">\n</svg>\n', figs.record(root, progs[name], {})))
    open(os.path.join(root, "figs", "T9", "t9-said.vi.svg"), "w").write(figs.stamp_svg(
        '<svg xmlns="http://www.w3.org/2000/svg">\n</svg>\n', figs.record(root, progs["t9-said"], {}, "Có.")))
    assert [os.path.basename(x) for x in figs.pictures_with_no_alt(progs["t9-said"])] == ["t9-said.svg"]
    diags = Diags()
    _alts(SimpleNamespace(root=root), "T9", [(progs[n], x) for n in ("t9-said", "t9-none")
                             for x in figs.pictures_with_no_alt(progs[n])], diags)
    got = sorted((d.code, d.path, d.level, d.msg) for d in diags)
    assert got == [
        ("F008", "figs/T9/t9-none.svg", "warning",
         "1 picture of figs/T9/ has no alt in the record, and the decorator of the figure has none"),
        ("F008", "figs/T9/t9-said.svg", "warning",
         "1 picture of figs/T9/ has no alt in the record, though the decorator of the figure has one")]


def _counted_loads(monkeypatch) -> list[str]:
    loads: list[str] = []
    real = figs._load
    monkeypatch.setattr(figs, "_load", lambda path, code: loads.append(os.path.basename(path)) or real(path, code))
    return loads


def _beside(root: str) -> dict[str, bytes]:
    folder = os.path.join(root, "figs", "T9")
    return {n: open(os.path.join(folder, n), "rb").read() for n in sorted(os.listdir(folder)) if n.endswith(".svg")}


def test_a_current_figure_runs_no_program_for_its_alt(tmp_path, monkeypatch):
    """The alt that a run of a program gave is kept beside its drawing in the store (alt.json), under its stamp. So
    a pass of `mhb figs` with nothing to draw runs no program, in this clone and in a new one, and writes the same
    records. Before mhb 0.2.48 it ran each program whose alt is no plain string (11,000 in the handbook)."""
    import shutil
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    write(a, {"figs/T9/t9-alts.py": ALTS})
    assert figs.run(a, "T9") == (3, [])
    made = next(p for p in figs.programs(a, "T9") if p.name == "t9-made")
    assert figs.stored_alt(made) == "Two dots."
    before = _beside(a)
    loads = _counted_loads(monkeypatch)
    assert figs.run(a, "T9") == (0, []) and loads == [] and _beside(a) == before
    shutil.copytree(os.path.join(a, "figs"), os.path.join(b, "figs"))      # a new clone: no .cache/
    assert figs.run(b, "T9") == (0, []) and loads == [] and _beside(b) == before
    # a new figlib can give a new alt with the same drawing: the stored alt does not serve, and the program runs once
    monkeypatch.setattr(figs, "_ALT_SALT", ["a new figlib"])
    assert figs.run(a, "T9") == (0, []) and loads == ["t9-alts.py"] and _beside(a) == before
    assert figs.run(a, "T9") == (0, []) and loads == ["t9-alts.py"]
    write(a, {"figs/T9/t9-alts.py": ALTS.replace('WORDS = "Two dots"', 'WORDS = "Two points"')})
    assert figs.run(a, "T9") == (3, []) and figs.stored_alt(made) == "Two points."


def test_a_pass_at_the_same_commit_draws_nothing_again(tmp_path, monkeypatch, capsys):
    """`mhb publish` draws the figures of the books, then website.sync draws all the figures: a volume that a pass of
    the same run finished with no failure, at the same commit of a tree with no change, is not looked at again."""
    import subprocess
    root = str(tmp_path)
    write(root, {"figs/T9/t9-alts.py": ALTS, ".gitignore": ".cache/\n"})
    git = ["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@t"]
    assert figs.run(root, "T9") == (3, [])
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "x"], check=True)
    seen = []
    real = figs.run_volume
    monkeypatch.setattr(figs, "run_volume", lambda r, c, *a, **k: seen.append(c) or real(r, c, *a, **k))
    assert figs.run(root, "all") == (0, []) and seen == ["T9"]
    capsys.readouterr()
    assert figs.run(root, "all") == (0, []) and seen == ["T9"]
    assert "1 volumes passed before in this run" in capsys.readouterr().err
    assert figs.run(root, "all", force=True) == (3, [])
    write(root, {"figs/T9/t9-alts.py": ALTS + "\n"})                  # a change that is not committed
    assert figs.run(root, "all") == (3, [])
