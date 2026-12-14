"""Figures in space: a camera that projects to the page, and the depth order of planes, segments and arrows.

The camera looks at a target from an azimuth and an elevation in degrees, with z up. It is orthographic: parallel
lines stay parallel, which is what a reader of a textbook expects. `Camera.project` gives page coordinates and
`Camera.depth` grows toward the eye.

Planes cut each other, so no single order of whole polygons is right: in a picture of three planes through one
point, each plane is in front of the others in some part. `order()` builds a binary space partition with the planes
of the polygons as cuts (the method of Fuchs, Kedem and Naylor, 1980): each polygon and segment is cut where it
crosses another plane, and the pieces come out from back to front. Light translucent fills drawn in that order show
every meeting line at its true depth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

EPS = 1e-9


class Camera:
    def __init__(self, azimuth: float = -55.0, elevation: float = 22.0, target=(0, 0, 0)):
        a, e = math.radians(azimuth), math.radians(elevation)
        self.target = np.asarray(target, float)
        # the direction from the target to the eye
        self.eye = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        self.right = np.cross([0.0, 0.0, 1.0], self.eye)
        self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.eye, self.right)

    def project(self, p) -> np.ndarray:
        p = np.asarray(p, float) - self.target
        return np.stack([p @ self.right, p @ self.up], axis=-1)

    def depth(self, p) -> np.ndarray:
        """Larger is nearer the eye."""
        return (np.asarray(p, float) - self.target) @ self.eye


@dataclass
class Poly3:
    pts: np.ndarray
    style: dict = field(default_factory=dict)


@dataclass
class Seg3:
    p: np.ndarray
    q: np.ndarray
    style: dict = field(default_factory=dict)
    tip: bool = False          # an arrow tip at q (only the piece that ends at the true end keeps it)


def _plane(poly: np.ndarray) -> tuple[np.ndarray, float]:
    c = poly.mean(axis=0)
    n = np.zeros(3)
    for i in range(len(poly)):   # Newell's method: right for any planar polygon
        a, b = poly[i], poly[(i + 1) % len(poly)]
        n += np.cross(a - c, b - c)
    n /= np.linalg.norm(n)
    return n, float(n @ c)


def split_polygon(poly: np.ndarray, n, d, eps: float = 1e-7):
    """The parts of a convex polygon on the back (n . x < d) and on the front of a plane."""
    s = poly @ n - d
    back, front = [], []
    m = len(poly)
    for i in range(m):
        a, b = poly[i], poly[(i + 1) % m]
        sa, sb = s[i], s[(i + 1) % m]
        if sa <= eps:
            back.append(a)
        if sa >= -eps:
            front.append(a)
        if (sa < -eps and sb > eps) or (sa > eps and sb < -eps):
            x = a + sa / (sa - sb) * (b - a)
            back.append(x)
            front.append(x)
    b = np.array(back) if len(back) >= 3 else None
    f = np.array(front) if len(front) >= 3 else None
    return b, f


@dataclass
class _Node:
    n: np.ndarray
    d: float
    polys: list = field(default_factory=list)
    segs: list = field(default_factory=list)
    back: _Node | None = None
    front: _Node | None = None
    back_segs: list = field(default_factory=list)     # segments in the empty cell behind, when back is None
    front_segs: list = field(default_factory=list)


def _build(polys: list[Poly3], eps: float) -> _Node | None:
    if not polys:
        return None
    first, rest = polys[0], polys[1:]
    n, d = _plane(first.pts)
    node = _Node(n, d, [first])
    back, front = [], []
    for p in rest:
        s = p.pts @ n - d
        if np.all(np.abs(s) <= eps):
            node.polys.append(p)
        elif np.all(s <= eps):
            back.append(p)
        elif np.all(s >= -eps):
            front.append(p)
        else:
            b, f = split_polygon(p.pts, n, d, eps)
            if b is not None:
                back.append(Poly3(b, p.style))
            if f is not None:
                front.append(Poly3(f, p.style))
    node.back, node.front = _build(back, eps), _build(front, eps)
    return node


def _insert(node: _Node, seg: Seg3, eps: float):
    sp, sq = seg.p @ node.n - node.d, seg.q @ node.n - node.d
    if abs(sp) <= eps and abs(sq) <= eps:
        node.segs.append(seg)
        return
    if sp <= eps and sq <= eps:
        parts = [(seg, True)]
    elif sp >= -eps and sq >= -eps:
        parts = [(seg, False)]
    else:
        x = seg.p + sp / (sp - sq) * (seg.q - seg.p)
        parts = [(Seg3(seg.p, x, seg.style, False), sp < 0), (Seg3(x, seg.q, seg.style, seg.tip), sq < 0)]
    for part, behind in parts:
        child = node.back if behind else node.front
        if child is None:
            (node.back_segs if behind else node.front_segs).append(part)
        else:
            _insert(child, part, eps)


def _walk(node: _Node | None, eye: np.ndarray, out: list):
    if node is None:
        return
    if node.n @ eye > 0:      # the eye is in front: draw the back first
        far, near, far_segs, near_segs = node.back, node.front, node.back_segs, node.front_segs
    else:
        far, near, far_segs, near_segs = node.front, node.back, node.front_segs, node.back_segs
    # A segment in the plane of the node (an edge, or a line where planes meet) goes with the near side, so that the
    # polygons that only touch it do not cover it; the polygons truly in front of it still do.
    for seg in node.segs:
        if near is None:
            near_segs.append(seg)
        else:
            _insert(near, seg, 1e-7)
    node.segs = []
    _walk(far, eye, out)
    out.extend(far_segs)
    out.extend(node.polys)
    out.extend(near_segs)
    _walk(near, eye, out)


def order(polys: list[Poly3], segs: list[Seg3], cam: Camera, eps: float = 1e-7) -> list:
    """The polygons and segments, cut where they cross the planes of the polygons, from back to front."""
    root = _build(list(polys), eps)
    if root is None:   # no planes: segments by the depth of their middles
        return sorted(segs, key=lambda s: float(cam.depth((s.p + s.q) / 2)))
    for s in segs:
        _insert(root, s, eps)
    out: list = []
    _walk(root, cam.eye, out)
    return out


def box_edges(lo, hi) -> list[tuple[np.ndarray, np.ndarray]]:
    """The 12 edges of the box [lo, hi]."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    C = [np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return [(C[i], C[j]) for i in range(8) for j in range(i + 1, 8) if np.count_nonzero(np.abs(C[i] - C[j]) > EPS) == 1]


def best_view(normals, elevations=range(12, 37, 2), azimuths=range(-180, 180, 2)) -> tuple[float, float]:
    """The (azimuth, elevation) that shows the planes with these normals least edge-on: it makes the smallest of
    |cos| of the angles between the normals and the line of sight as large as it can be. Use it for the view= of a
    figure of planes, so that no plane is seen as a thin sliver."""
    ns = [n / np.linalg.norm(n) for n in (np.asarray(n, float) for n in normals)]
    best = (-1.0, 0.0, 0.0)
    for e in elevations:
        for a in azimuths:
            eye = Camera(a, e).eye
            score = min(abs(n @ eye) for n in ns)
            if score > best[0] + 1e-12:
                best = (score, float(a), float(e))
    return best[1], best[2]
