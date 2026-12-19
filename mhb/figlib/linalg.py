"""The linear algebra kit: arrows in the plane and in space, the parallelogram rule, combinations on a grid, the
image of the unit square, planes that meet, row reduction, and the complex plane.

Every helper computes what it draws from the numbers it gets (the sum of two vectors, the meeting set of three
planes from the ranks, the steps of elimination in exact fractions), so the picture cannot disagree with the text.

    parallelogram(c, (2, 0.5), (0.8, 1.6))
    planes_meet(c, [(1, 1, 1, 6), (2, 1, -1, 1), (1, -1, 2, 5)])        a canvas with a camera (view= in @figure)
    row_reduction(c, [[1, 2, 5], [3, 4, 6]])
"""

from __future__ import annotations

import math

import numpy as np

from . import style
from .geom import (
    A,
    clip_segment_to_polygon,
    meet_of_planes,
    plane_in_box,
    plane_patch,
    rref_steps,
    solve_kind,
    tex_frac,
    ticks,
    unit,
)
from .space import box_edges
from .tikz import Canvas

# three light tints, told apart by hue and lightness; the accent with greys only, as the style asks
PLANE_FILLS = [("accent", 0.86), ("muted", 0.7), ("ink", 0.9)]


# ---------------------------------------------------------------------------------------------- the plane
def parallelogram(c: Canvas, u, v, o=(0, 0), labels=(r"\mathbf{u}", r"\mathbf{v}", r"\mathbf{u}+\mathbf{v}"),
                  fill: bool = True, color: str = "accent"):
    """The parallelogram rule: u and v from o, their copies dashed, and u + v along the diagonal in the accent."""
    o, u, v = A(o), A(u), A(v)
    if fill:
        c.region([o, o + u, o + u + v, o + v], color=color, k=0.88)
    c.helper(o + u, o + u + v)
    c.helper(o + v, o + u + v)
    c.arrow(o, o + u, label=labels[0], at=0.55)
    c.arrow(o, o + v, label=labels[1], at=0.55)
    c.arrow(o, o + u + v, label=labels[2], color=color, width=style.CURVE)
    return o + u + v


def lattice(c: Canvas, u, v, i0: int, i1: int, j0: int, j1: int, o=(0, 0), color: str = "light",
            width: float = style.GRID):
    """The grid of the points o + i u + j v: the lines of constant i and of constant j."""
    o, u, v = A(o), A(u), A(v)
    for i in range(i0, i1 + 1):
        c.path([o + i * u + j0 * v, o + i * u + j1 * v], color=color, width=width, layer=0)
    for j in range(j0, j1 + 1):
        c.path([o + i0 * u + j * v, o + i1 * u + j * v], color=color, width=width, layer=0)


def combination(c: Canvas, u, v, a: float, b: float, grid=(-1, 4, -1, 3), labels=(r"\mathbf{u}", r"\mathbf{v}"),
                color: str = "accent", name: str = ""):
    """The combination a u + b v on the skew grid of u and v: u and v from the origin, the path a u then b v along
    the grid, and the result in the accent. name labels the result (default a u + b v)."""
    u, v = A(u), A(v)
    lattice(c, u, v, *grid)
    w = a * u + b * v
    c.arrow((0, 0), u, label=labels[0], at=0.6)
    c.arrow((0, 0), v, label=labels[1], at=0.6)
    if abs(a) > 1e-12 and abs(b) > 1e-12:
        c.helper((0, 0), a * u)
        c.helper(a * u, w)
    if not name:
        coef = {1: "", -1: "-"}
        sa = coef.get(a, tex_frac(a))
        sb = coef.get(abs(b), tex_frac(abs(b)))
        name = f"{sa}{labels[0]} {'+' if b >= 0 else '-'} {sb}{labels[1]}"
    c.arrow((0, 0), w, label=name, color=color, width=style.CURVE)
    c.point((0, 0), "0", pos="below left")
    return w


def unit_square(c: Canvas, M=None, o=(0, 0), names=(r"\mathbf{e}_1", r"\mathbf{e}_2"), color: str = "accent",
                grid: tuple[int, int, int, int] | None = None, area: bool = True):
    """The unit square (M None) or its image under the 2 x 2 matrix M: the parallelogram spanned by M e1 and M e2,
    tinted, with the two column vectors and, with area=True, its signed area det M written inside."""
    M = np.eye(2) if M is None else np.asarray(M, float)
    o = A(o)
    a, b = M[:, 0], M[:, 1]
    if grid:
        c.grid(*grid)
    pts = [o, o + a, o + a + b, o + b]
    c.region(pts, color=color, k=0.8, edge="ink", width=style.CTRL)
    tag = "" if M is None or np.allclose(M, np.eye(2)) else "A"
    for v, w, name in ((a, b, names[0]), (b, a, names[1])):    # each name on the side away from the other vector
        n = unit(np.array([-v[1], v[0]]))
        d = (-n if n @ w > 0 else n) + 0.6 * unit(v)
        c.arrow(o, o + v, label=f"{tag}{name}", color="ink", width=style.VECTOR,
                pos=math.degrees(math.atan2(d[1], d[0])))
    det = float(np.linalg.det(M))
    if area and tag:
        c.label(o + (a + b) / 2, rf"\det A = {_num(det)}", pos="center", size="small")
    return det


def _num(x: float) -> str:
    return tex_frac(x) if abs(x - round(x)) > 1e-9 else str(int(round(x)))


# ---------------------------------------------------------------------------------------------- space
def arrow3(c: Canvas, p, q, label: str | None = None, color: str = "ink", width: float = style.VECTOR, pos="auto",
           halo: bool = False):
    c.arrow3(p, q, color=color, width=width, label=label, pos=pos, halo=halo)


def planes_meet(c: Canvas, rows, half: float = 1.9, center=(0, 0, 0), color: str = "accent",
                fills=PLANE_FILLS, pair_lines: bool = True, point_label: str | None = None,
                box: bool = True, edges=("muted",)) -> str:
    """Three planes n . x = d (rows of [a, b, c, d]) as patches around their meeting set, in depth order, with
    the meeting set in the accent: a point, a line, or (when there is none) the lines where pairs meet in ink.
    The kind comes from the ranks of the coefficient matrix and the augmented matrix, in exact arithmetic. With
    box=True each plane is cut by the cube of half side half round center, and the cube is drawn in light lines;
    with box=False each plane is a square patch round the meeting set. edges are the colours of the outlines of the
    planes, in turn. Gives back "one", "many" or "none"."""
    N = [A(r[:3]) for r in rows]
    D = [float(r[3]) for r in rows]
    kind = solve_kind([list(r) for r in rows])
    along = None
    pairs = []
    for i in range(3):
        for j in range(i + 1, 3):
            m = meet_of_planes(N[i], D[i], N[j], D[j])
            if m is not None:
                pairs.append((i, j, m[0], unit(m[1])))
    if kind == "one":
        centre = np.linalg.solve(np.array(N), np.array(D))
    elif kind == "many":
        p, v = pairs[0][2], pairs[0][3]
        centre = p + ((A(center) - p) @ v) * v
        along = v
    else:
        dirs = [v for *_, v in pairs]
        if dirs and all(abs(abs(d @ dirs[0]) - 1) < 1e-9 for d in dirs):
            along = dirs[0]
        pts = [p + ((A(center) - p) @ v) * v for _, _, p, v in pairs] or [A(center)]
        centre = np.mean(pts, axis=0)
    patches = []
    if box:
        for p, q in box_edges(A(center) - half, A(center) + half):
            c.segment3(p, q, color="light", width=style.GRID)
    for k in range(3):
        fc, fk = fills[k % len(fills)]
        if box:
            poly = plane_in_box(N[k], D[k], A(center) - half, A(center) + half)
        else:
            poly = plane_patch(N[k], D[k], centre, half, along)
        patches.append(poly)
        c.polygon3(poly, fill=fc, k=fk, opacity=0.8, edge=edges[k % len(edges)])
    if kind == "many":
        seg = _clip_all(pairs[0][2], pairs[0][3], patches)
        if seg:
            c.segment3(*seg, color=color, width=style.CURVE + 0.4)
    elif pair_lines or kind == "none":
        for i, j, p, v in pairs:
            seg = _clip_all(p, v, [patches[i], patches[j]])
            if seg:
                c.segment3(*seg, color="ink" if kind == "none" else "muted",
                           width=style.VECTOR + 0.2 if kind == "none" else style.VECTOR - 0.1)
    if kind == "one":
        c.point(centre, point_label, color=color, r=2.6)
    return kind


def _clip_all(p, v, polys):
    """The part of the line p + t v inside all the polygons (each in a plane that holds the line)."""
    lo, hi = -math.inf, math.inf
    for poly in polys:
        s = clip_segment_to_polygon(p, v, poly)
        if s is None:
            return None
        t0, t1 = sorted(((s[0] - p) @ v / (v @ v), (s[1] - p) @ v / (v @ v)))
        lo, hi = max(lo, t0), min(hi, t1)
    if lo >= hi:
        return None
    return p + lo * v, p + hi * v


# ---------------------------------------------------------------------------------------------- row reduction
def matrix_tex(M, aug: bool = True) -> str:
    """A matrix in TeX with exact entries, with a bar before the last column when aug is True."""
    n = len(M[0])
    spec = "r" * (n - 1) + "|r" if aug else "r" * n
    body = r" \\ ".join(" & ".join(tex_frac(x) for x in row) for row in M)
    return rf"\left[\begin{{array}}{{{spec}}}{body}\end{{array}}\right]"


def row_reduction(c: Canvas, M, steps=None, aug: bool = True, per_row: int = 3, at=(0, 0),
                  last_color: str = "accent") -> list:
    """The steps of Gauss-Jordan elimination as a table: each matrix, and an arrow to the next with the row
    operation over it. The steps come from geom.rref_steps (exact fractions) unless given. Rows of the table hold
    per_row matrices; the last matrix is in the accent. TeX sets the table as one array, so the matrices never
    overlap, whatever the scale of the canvas. Gives back the steps."""
    steps = steps or rref_steps(M)
    cells = []
    for k, (op, m) in enumerate(steps):
        tex = matrix_tex(m, aug)
        if k == len(steps) - 1:
            tex = rf"{{\color{{{last_color}}}{tex}}}"
        cells.append((op if k else "", tex))
    rows = [cells[i:i + per_row] for i in range(0, len(cells), per_row)]
    lines = []
    for r in rows:
        parts = [(rf"\xrightarrow{{{op}}}" if op else "") + tex for op, tex in r]
        lines.append(r"\;".join(parts))
    body = r"\\[6pt]".join(lines)
    cols = min(per_row, len(cells))
    w = cols * (0.7 * len(M[0]) + 0.5) + (cols - (0 if len(rows) > 1 else 1)) * 1.6
    h = len(rows) * (0.45 * len(M) + 0.5)
    c.label(at, rf"\begin{{array}}{{@{{}}l@{{}}}}{body}\end{{array}}", pos="center", math=True, size="small",
            box=(w, h))
    return steps


# ---------------------------------------------------------------------------------------------- complex plane
def complex_plane(c: Canvas, z: complex, r_max: float | None = None, name: str = "z", polar: bool = True,
                  parts: bool = True, color: str = "accent"):
    """The complex plane with the point z: axes Re and Im, the arrow from 0 to z in the accent, with polar=True its
    modulus |z| along the arrow and its argument as an angle mark, and with parts=True dashed lines to the axes
    with the real and imaginary parts."""
    a, b = z.real, z.imag
    R = r_max or max(abs(a), abs(b), 1.0) * 1.25
    xt = [t for t in ticks(-R, R) if t != 0]
    c.axes(-R, R, -R, R, xlabel=r"\mathrm{Re}", ylabel=r"\mathrm{Im}", xticks=xt, yticks=xt, zero="0",
           xticklabels=[_num(t) for t in xt], yticklabels=[f"{_num(t)}i" if t not in (1, -1) else
                                                          ("i" if t == 1 else "-i") for t in xt])
    if parts:
        c.helper((a, b), (a, 0))
        c.helper((a, b), (0, b))
    c.arrow((0, 0), (a, b), color=color, width=style.CURVE)
    im = "" if abs(abs(b) - 1) < 1e-12 else _num(abs(b))
    c.point((a, b), f"{name} = {_num(a)} {'+' if b >= 0 else '-'} {im}i" if name else None, color=color)
    if polar:
        mod = math.hypot(a, b)
        th = math.degrees(math.atan2(b, a))
        mid = np.array([a, b]) / 2
        nrm = np.array([-b, a]) / (mod or 1)
        c.label(mid + 0.02 * nrm, f"|{name}|", pos=math.degrees(math.atan2(nrm[1], nrm[0])), size="small")
        c.angle((0, 0), (1, 0), (a, b), r"\theta", r=14)
        if th < 0:
            c.items[-1]["a"], c.items[-1]["b"] = c.items[-1]["b"], c.items[-1]["a"]
    return math.hypot(a, b), math.atan2(b, a)


__all__ = ["arrow3", "combination", "complex_plane", "lattice", "matrix_tex", "parallelogram", "planes_meet",
           "row_reduction", "unit_square"]
