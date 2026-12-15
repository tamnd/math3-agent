#!/usr/bin/env python3
"""Write the computed parts of the pages of the shell (shell/**/*.html).

Each part sits between two markers, <!-- gen:NAME --> and <!-- /gen:NAME -->,
in any page of the shell (Figures 1 and 2 are on /about/, Table 1 on /map/),
and this script replaces the text between them. Each part must be in some
page. Run it after a change to the data below; it is safe to run again (the
output is the same).

    mhb site gen [--site DIR]            write the parts into the pages of DIR/shell/
    mhb site gen --check [--site DIR]    fail when a page of DIR/shell/ is not current
    python3 gen.py [--check] [DIR]       the same without mhb (DIR defaults to $MATH3_SITE, else .)

Parts:
  linear-map, linear-map-readout   Figure 1: a linear map acting on the plane grid
  riemann, riemann-readout         Figure 2: lower and upper sums under y = x^2
  shelf-map                        Table 1: the volumes planned at each level, by shelf

The figures are the states that the page shows when JavaScript is off.
shell/js/figures.js draws them with the same rules when the reader moves them.
"""

from __future__ import annotations

import os
import re
import sys
from fractions import Fraction as Q
from pathlib import Path

# The checkout of the site: the first argument that is not an option, else $MATH3_SITE, else the current folder.
_ARG = next((a for a in sys.argv[1:] if not a.startswith("-")), "")
ROOT = Path(_ARG or os.environ.get("MATH3_SITE") or ".").resolve()
SHELL = ROOT / "shell"

# ---------------------------------------------------------------- linear map

# Figure 1. The matrix A acts on the plane. The page shows this state when
# JavaScript is off; shell/js/figures.js draws the same figure with the same
# rules when the reader moves a column of A.
A = ((Q(3, 2), Q(1, 2)), (Q(1, 2), Q(3, 2)))
UNIT = 36  # pixels of the viewBox for one unit of the plane
HALF = 3.3  # the view shows [-HALF, HALF] in each axis
K = 14  # the image grid draws the lines x = k and y = k for |k| <= K
T = 40  # and each of these lines from t = -T to t = T


def apply(m, p):
    (a, b), (c, d) = m
    x, y = p
    return (a * x + b * y, c * x + d * y)


def px(p) -> str:
    """Plane point to SVG coordinates (the y axis of SVG points down)."""
    x, y = p
    return f"{float(x) * UNIT:.2f},{float(-y) * UNIT:.2f}"


def line(p, q, cls: str) -> str:
    (x1, y1), (x2, y2) = px(p).split(","), px(q).split(",")
    return f'<line class="{cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>'


def arrow(tip, cls: str) -> str:
    """A shaft from the origin to tip with a filled head, all computed."""
    tx, ty = float(tip[0]), float(tip[1])
    n = (tx * tx + ty * ty) ** 0.5
    if n < 0.05:
        return ""
    ux, uy = tx / n, ty / n
    head, wing = min(0.30, 0.6 * n), min(0.12, 0.24 * n)
    bx, by = tx - head * ux, ty - head * uy
    left = (bx - wing * uy, by + wing * ux)
    right = (bx + wing * uy, by - wing * ux)
    shaft = line((0, 0), (bx, by), cls)
    pts = " ".join(px(p) for p in ((tx, ty), left, right))
    return shaft + f'<polygon class="{cls} head" points="{pts}"/>'


def tip_label(tip, k: int, cls: str) -> str:
    """The label Ae_k just past the tip of the arrow, on the side away from 0."""
    tx, ty = float(tip[0]), float(tip[1])
    n = (tx * tx + ty * ty) ** 0.5
    if n < 0.05:
        return ""
    ux, uy = tx / n, ty / n
    x, y = tx + 0.32 * ux, ty + 0.32 * uy
    anchor = "start" if ux > 0.38 else "end" if ux < -0.38 else "middle"
    if uy < -0.38:
        y -= 0.22
    sx, sy = px((x, y)).split(",")
    return (
        f'<text class="lab {cls}" x="{sx}" y="{sy}" text-anchor="{anchor}">'
        f'<tspan class="it">Ae</tspan><tspan class="sub" dy="0.35em">{k}</tspan></text>'
    )


def fmt(x) -> str:
    """A number as the readout shows it: at most four decimals, a true minus."""
    if x == 0:
        return "0"
    s = f"{abs(float(x)):.4f}".rstrip("0").rstrip(".")
    return ("−" if x < 0 else "") + s


def linear_map_svg(m=A) -> str:
    h = HALF * UNIT
    v = f'{-h:.0f} {-h:.0f} {2 * h:.0f} {2 * h:.0f}'
    out = [
        f'<svg class="fig-svg fig-map" viewBox="{v}" role="img" aria-labelledby="fig1-title fig1-desc">',
        '<title id="fig1-title">Figure 1: a linear map acting on the plane</title>',
        '<desc id="fig1-desc">The square grid of the plane, and its image under the matrix A '
        "with rows (3/2, 1/2) and (1/2, 3/2): a grid of parallelograms. The first column of A is "
        "a blue arrow to (3/2, 1/2), the second a dark arrow to (1/2, 3/2). The unit square, drawn "
        "dashed, goes to a shaded parallelogram of area 2, the determinant of A.</desc>",
        f'<defs><clipPath id="fig1-clip"><rect x="{-h:.0f}" y="{-h:.0f}" '
        f'width="{2 * h:.0f}" height="{2 * h:.0f}"/></clipPath></defs>',
        '<g clip-path="url(#fig1-clip)">',
        f'<rect class="bg" x="{-h:.0f}" y="{-h:.0f}" width="{2 * h:.0f}" height="{2 * h:.0f}"/>',
        '<g class="draw">',
        linear_map_body(m),
        "</g>",
        "</g>",
        '<g class="labels">',
        tip_label(apply(m, (1, 0)), 1, "col1"),
        tip_label(apply(m, (0, 1)), 2, "col2"),
        "</g>",
        "</svg>",
    ]
    return "\n".join(x for x in out if x)


def linear_map_body(m) -> str:
    out = []
    # The grid before the map.
    for k in range(-3, 4):
        cls = "axis" if k == 0 else "grid0"
        out.append(line((k, -4), (k, 4), cls))
        out.append(line((-4, k), (4, k), cls))
    # The grid after the map: the images of the lines x = k and y = k.
    for k in range(-K, K + 1):
        out.append(line(apply(m, (k, -T)), apply(m, (k, T)), "grid1"))
        out.append(line(apply(m, (-T, k)), apply(m, (T, k)), "grid1"))
    # The unit square and its image.
    (a, b), (c, d) = m
    det = a * d - b * c
    sq = [(0, 0), (1, 0), (1, 1), (0, 1)]
    cls = "sq1" if det > 0 else "sq1 neg" if det < 0 else "sq1 flat"
    out.append(f'<polygon class="{cls}" points="{" ".join(px(apply(m, p)) for p in sq)}"/>')
    out.append(f'<polygon class="sq0" points="{" ".join(px(p) for p in sq)}"/>')
    # The columns of A, the images of e1 and e2.
    out.append(arrow(apply(m, (1, 0)), "col1"))
    out.append(arrow(apply(m, (0, 1)), "col2"))
    out.append('<circle class="origin" cx="0" cy="0" r="2.2"/>')
    return "\n".join(x for x in out if x)


def linear_map_readout(m=A) -> str:
    (a, b), (c, d) = m
    det = a * d - b * c
    if det > 0:
        say = f"The unit square goes to a parallelogram of area {fmt(det)}."
    elif det < 0:
        say = (f"The map turns the plane over. The parallelogram has area {fmt(-det)}, "
               "and the minus sign of the determinant records the turn.")
    else:
        say = "The two columns lie on one line, so the plane collapses and the area is 0."
    cells = "".join(f"<span>{fmt(x)}</span>" for x in (a, b, c, d))
    label = f"rows {fmt(a)}, {fmt(b)} and {fmt(c)}, {fmt(d)}"
    return (
        '<p class="readout" aria-live="polite">'
        f'<span class="ro-eq"><var>A</var> = <span class="mat" role="img" aria-label="{label}">{cells}</span></span> '
        f'<span class="ro-eq">det <var>A</var> = <span class="ro-v">{fmt(det)}</span></span> '
        f'<span class="ro-say">{say}</span></p>'
    )


# ---------------------------------------------------------------- Riemann sum

# Figure 2. The lower and upper sums of y = x^2 on [0, 1] with n strips. The
# page shows n = RN when JavaScript is off; shell/js/figures.js redraws it.
RN = 8
RX0, RW = 34, 250  # x = 0 and the width of [0, 1] in the viewBox
RY0, RH = 196, 170  # y = 0 and the height of [0, 1]


def rx(x) -> str:
    return f"{RX0 + float(x) * RW:.2f}"


def ry(y) -> str:
    return f"{RY0 - float(y) * RH:.2f}"


def riemann_body(n: int) -> str:
    out = []
    w = RW / n
    for i in range(n):
        lo = Q(i, n) ** 2
        out.append(f'<rect class="lo" x="{rx(Q(i, n))}" y="{ry(lo)}" width="{w:.2f}" height="{float(lo) * RH:.2f}"/>')
    for i in range(n):
        up = Q(i + 1, n) ** 2
        out.append(f'<rect class="up" x="{rx(Q(i, n))}" y="{ry(up)}" width="{w:.2f}" height="{float(up) * RH:.2f}"/>')
    return "\n".join(out)


def riemann_svg(n: int = RN) -> str:
    curve = " ".join(f"{rx(Q(i, 100))},{ry(Q(i, 100) ** 2)}" for i in range(101))
    out = [
        '<svg class="fig-svg fig-rs" viewBox="0 0 300 222" role="img" aria-labelledby="fig2-title fig2-desc">',
        '<title id="fig2-title">Figure 2: lower and upper sums under y = x squared</title>',
        f'<desc id="fig2-desc">The graph of y = x squared from 0 to 1, over {n} strips of equal width. '
        "In each strip a shaded rectangle lies under the graph and an outlined rectangle reaches "
        "above it. The shaded area is the lower sum, the outlined area the upper sum.</desc>",
        '<g class="draw">',
        riemann_body(n),
        "</g>",
        f'<polyline class="curve" points="{curve}"/>',
        f'<line class="axis" x1="{RX0 - 6}" y1="{RY0}" x2="{RX0 + RW + 10}" y2="{RY0}"/>',
        f'<line class="axis" x1="{RX0}" y1="{RY0 + 6}" x2="{RX0}" y2="{RY0 - RH - 12}"/>',
        f'<line class="tick" x1="{RX0 - 4}" y1="{ry(1)}" x2="{RX0}" y2="{ry(1)}"/>',
        f'<text class="num" x="{RX0}" y="{RY0 + 17}" text-anchor="middle">0</text>',
        f'<text class="num" x="{rx(1)}" y="{RY0 + 17}" text-anchor="middle">1</text>',
        f'<text class="num" x="{RX0 - 8}" y="{float(ry(1)) + 4:.2f}" text-anchor="end">1</text>',
        f'<text class="lab" x="{rx(Q(84, 100))}" y="{ry(Q(93, 100))}" text-anchor="end">'
        '<tspan class="it">y</tspan> = <tspan class="it">x</tspan><tspan class="sup" dy="-0.45em">2</tspan></text>',
        "</svg>",
    ]
    return "\n".join(out)


def riemann_readout(n: int = RN) -> str:
    lo = Q((n - 1) * (2 * n - 1), 6 * n * n)
    up = Q((n + 1) * (2 * n + 1), 6 * n * n)
    return (
        '<p class="readout" aria-live="polite">'
        f'<span class="ro-eq"><var>n</var> = <span class="ro-v">{n}</span></span> '
        f'<span class="ro-eq"><var>L</var> = <span class="ro-v">{float(lo):.4f}</span></span> '
        f'<span class="ro-eq"><var>U</var> = <span class="ro-v">{float(up):.4f}</span></span> '
        f'<span class="ro-eq"><var>U</var> − <var>L</var> = <span class="ro-v">1/{n}</span></span></p>'
    )


# ---------------------------------------------------------------- shelf map

LEVELS = ["elementary", "middle", "high", "undergraduate", "graduate", "research"]

# Shelf letter, name, short subject.
SHELVES = [
    ("S", "School", "From counting to precalculus"),
    ("F", "Foundations", "Proof, logic, sets, categories, type theory"),
    ("A", "Algebra", "Linear algebra, groups, rings, fields, representations"),
    ("N", "Analysis", "Calculus, real and complex analysis, measure, equations"),
    ("G", "Geometry and topology", "Manifolds, algebraic topology, algebraic geometry"),
    ("T", "Number theory", "Elementary, algebraic, analytic, arithmetic"),
    ("D", "Discrete mathematics", "Combinatorics, graphs, algorithms"),
    ("P", "Probability and statistics", "Probability, processes, statistics, information"),
    ("C", "Computation and applications", "Numerics, optimization, data, physics"),
    ("X", "Frontiers", "Research programs that join shelves"),
]

# The number of volumes planned for each level and shelf, from the volume
# list of the roadmap (302 volumes).
COUNTS = {
    "elementary": {"S": 8},
    "middle": {"S": 6},
    "high": {"S": 10, "G": 1},
    "undergraduate": {"F": 7, "A": 9, "N": 10, "G": 7, "T": 3, "D": 7, "P": 4, "C": 7},
    "graduate": {"F": 7, "A": 11, "N": 17, "G": 17, "T": 8, "D": 8, "P": 4, "C": 14},
    "research": {"F": 11, "A": 13, "N": 25, "G": 19, "T": 11, "D": 11, "P": 11, "C": 21, "X": 15},
}


def bucket(n: int) -> int:
    for i, top in enumerate((1, 4, 9, 14), start=1):
        if n <= top:
            return i
    return 5


def shelf_map_table() -> str:
    total = sum(sum(v.values()) for v in COUNTS.values())
    out = [
        '<table class="shelf-map">',
        '<caption><span class="fig-n">Table 1.</span> '
        f"Volumes planned on each shelf at each level: {total} in all.</caption>",
        "<thead><tr>",
        '<th scope="col" class="corner">Shelf</th>',
    ]
    for lv in LEVELS:
        out.append(f'<th scope="col" class="lv"><span>{lv.capitalize()}</span></th>')
    out.append('<th scope="col" class="tot"><span>Volumes</span></th>')
    out.append("</tr></thead>")
    out.append("<tbody>")
    for code, name, subject in SHELVES:
        row = sum(COUNTS[lv].get(code, 0) for lv in LEVELS)
        out.append(
            f'<tr><th scope="row"><span class="code">{code}</span> '
            f'<span class="name">{name}</span><span class="subj">{subject}</span></th>'
        )
        for lv in LEVELS:
            n = COUNTS[lv].get(code, 0)
            if n:
                out.append(f'<td><span class="dot d{bucket(n)}">{n}</span></td>')
            else:
                out.append('<td class="nil"><span class="vh">0</span></td>')
        out.append(f'<td class="tot">{row}</td></tr>')
    out.append("</tbody>")
    out.append('<tfoot><tr><th scope="row">All shelves</th>')
    for lv in LEVELS:
        out.append(f"<td>{sum(COUNTS[lv].values())}</td>")
    out.append(f'<td class="tot">{total}</td></tr></tfoot>')
    out.append("</table>")
    return "\n".join(out)


# ---------------------------------------------------------------- write


def replace(text: str, name: str, body: str) -> tuple[str, bool]:
    pat = re.compile(rf"(<!-- gen:{name} -->)(.*?)(<!-- /gen:{name} -->)", re.S)
    if not pat.search(text):
        return text, False
    return pat.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", text), True


def pages() -> list[Path]:
    """The pages of the shell, without the templates of the builder."""
    return sorted(p for p in SHELL.rglob("*.html") if "layout" not in p.relative_to(SHELL).parts)


def main() -> int:
    parts = {"linear-map": linear_map_svg(), "linear-map-readout": linear_map_readout(), "riemann": riemann_svg(),
             "riemann-readout": riemann_readout(), "shelf-map": shelf_map_table()}
    found: set[str] = set()
    stale: list[Path] = []
    for page in pages():
        text = page.read_text()
        new = text
        for name, body in parts.items():
            new, hit = replace(new, name, body)
            if hit:
                found.add(name)
        if new != text:
            stale.append(page)
            if "--check" not in sys.argv:
                page.write_text(new)
                print(f"wrote {page.relative_to(ROOT)}")
    lost = [n for n in parts if n not in found]
    if lost:
        print(f"no page of {SHELL} has the marker gen:{', gen:'.join(lost)}")
        return 1
    if "--check" in sys.argv:
        if stale:
            print(f"{', '.join(str(p.relative_to(ROOT)) for p in stale)} not current: run mhb site gen")
            return 1
        print("the computed parts of shell/ are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
