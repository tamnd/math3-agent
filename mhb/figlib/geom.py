"""The geometry behind the figures, with NumPy: points, lines, planes, clipping, exact row reduction and nice ticks.

A figure computes what it shows with these functions and checks the result against the definition before it draws
(an intersection point lies on both lines, a meeting point satisfies all three equations). Each function is short and
follows the textbook method, so that a reader of the program can follow it.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np

EPS = 1e-9


def A(p) -> np.ndarray:
    return np.asarray(p, dtype=float)


def unit(v) -> np.ndarray:
    v = A(v)
    n = np.linalg.norm(v)
    if n < EPS:
        raise ValueError("the zero vector has no direction")
    return v / n


def perp(v) -> np.ndarray:
    """The vector v turned a quarter turn counterclockwise (plane)."""
    v = A(v)
    return np.array([-v[1], v[0]])


def rotate(v, deg: float) -> np.ndarray:
    a = math.radians(deg)
    v = A(v)
    return np.array([v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a)])


def angle_of(v) -> float:
    """The direction of a plane vector in degrees, from 0 to 360."""
    v = A(v)
    return math.degrees(math.atan2(v[1], v[0])) % 360


def angle_between(u, v) -> float:
    """The angle between two vectors in degrees, from 0 to 180."""
    u, v = unit(u), unit(v)
    return math.degrees(math.acos(float(np.clip(u @ v, -1, 1))))


def orient(a, b, c) -> float:
    """Twice the signed area of the triangle abc: positive when a, b, c turn counterclockwise."""
    a, b, c = A(a), A(b), A(c)
    return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def intersect_lines(p, u, q, v):
    """The point where the lines p + s u and q + t v meet (plane), or None when they are parallel."""
    p, u, q, v = A(p), A(u), A(q), A(v)
    d = u[0] * v[1] - u[1] * v[0]
    if abs(d) < EPS:
        return None
    w = q - p
    s = (w[0] * v[1] - w[1] * v[0]) / d
    return p + s * u


def clip_line(p, u, box) -> tuple[np.ndarray, np.ndarray] | None:
    """The part of the line p + t u inside the box (x0, x1, y0, y1), by the method of Liang and Barsky."""
    p, u = A(p), A(u)
    x0, x1, y0, y1 = box
    t0, t1 = -math.inf, math.inf
    for pk, uk, lo, hi in ((p[0], u[0], x0, x1), (p[1], u[1], y0, y1)):
        if abs(uk) < EPS:
            if pk < lo - EPS or pk > hi + EPS:
                return None
            continue
        a, b = (lo - pk) / uk, (hi - pk) / uk
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    if t0 > t1:
        return None
    return p + t0 * u, p + t1 * u


def line_of_equation(a: float, b: float, c: float) -> tuple[np.ndarray, np.ndarray]:
    """A point and a direction of the line a x + b y = c."""
    n = A((a, b))
    p = n * c / (n @ n)
    return p, perp(n)


# ------------------------------------------------------------------------------------------------ space
def plane_basis(n) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors that span the plane with normal n, at right angles to each other."""
    n = unit(n)
    e = np.eye(3)[int(np.argmin(np.abs(n)))]
    u = unit(np.cross(n, e))
    return u, np.cross(n, u)


def plane_point(n, d) -> np.ndarray:
    """The point of the plane n . x = d nearest to the origin."""
    n = A(n)
    return n * d / (n @ n)


def project_to_plane(x, n, d) -> np.ndarray:
    n, x = A(n), A(x)
    return x - (n @ x - d) / (n @ n) * n


def plane_patch(n, d, center, half: float | tuple[float, float] = 1.0, along=None) -> np.ndarray:
    """A rectangle of the plane n . x = d around the foot of `center`, with half sides `half`. With `along`, one
    side is parallel to that direction (the meeting line of planes reads best when the patches line up with it)."""
    n = A(n)
    c = project_to_plane(center, n, d)
    if along is not None:
        u = unit(A(along) - (A(along) @ n) / (n @ n) * n)
        v = unit(np.cross(n, u))
    else:
        u, v = plane_basis(n)
    hu, hv = (half, half) if isinstance(half, (int, float)) else half
    return np.array([c - hu * u - hv * v, c + hu * u - hv * v, c + hu * u + hv * v, c - hu * u + hv * v])


def plane_in_box(n, d, lo, hi) -> np.ndarray:
    """The polygon where the plane n . x = d cuts the box [lo, hi], in order round its centre (empty if none)."""
    n, lo, hi = A(n), A(lo), A(hi)
    corners = [np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    pts = []
    for i in range(8):
        for j in range(i + 1, 8):
            a, b = corners[i], corners[j]
            if np.count_nonzero(np.abs(a - b) > EPS) != 1:
                continue
            fa, fb = n @ a - d, n @ b - d
            if abs(fa) < EPS:
                pts.append(a)
            if fa * fb < -EPS * EPS:
                pts.append(a + fa / (fa - fb) * (b - a))
    if len(pts) < 3:
        return np.zeros((0, 3))
    P = np.unique(np.round(np.array(pts), 9), axis=0)
    c = P.mean(axis=0)
    u, v = plane_basis(n)
    order = np.argsort([math.atan2((p - c) @ v, (p - c) @ u) for p in P])
    return P[order]


def meet_of_planes(n1, d1, n2, d2) -> tuple[np.ndarray, np.ndarray] | None:
    """A point and the direction of the line where two planes meet, or None when they are parallel."""
    n1, n2 = A(n1), A(n2)
    v = np.cross(n1, n2)
    if np.linalg.norm(v) < EPS:
        return None
    # the point of the line nearest to the origin solves n1 . x = d1, n2 . x = d2, v . x = 0
    p = np.linalg.solve(np.array([n1, n2, v]), np.array([d1, d2, 0.0]))
    return p, v


def clip_segment_to_polygon(p, v, poly) -> tuple[np.ndarray, np.ndarray] | None:
    """The part of the line p + t v (in the plane of the convex polygon poly) that lies inside poly."""
    p, v, poly = A(p), A(v), A(poly)
    c = poly.mean(axis=0)
    n = np.cross(poly[1] - poly[0], poly[2] - poly[0])
    t0, t1 = -math.inf, math.inf
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        m = np.cross(n, b - a)            # points into the polygon (or out of it: fixed with the centre)
        if m @ (c - a) < 0:
            m = -m
        den, num = m @ v, m @ (p - a)
        if abs(den) < EPS:
            if num < -EPS:
                return None
            continue
        t = -num / den
        if den > 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
    if t0 > t1 - EPS:
        return None
    return p + t0 * v, p + t1 * v


# ------------------------------------------------------------------------------------------------ exact algebra
def Q(x) -> Fraction:
    return x if isinstance(x, Fraction) else Fraction(x).limit_denominator(10 ** 6)


def rank(M) -> int:
    return sum(1 for row in rref(M) if any(x != 0 for x in row))


def rref_steps(M) -> list[tuple[str, list[list[Fraction]]]]:
    """Gauss-Jordan elimination in exact fractions. Each step is (the row operation in TeX, the matrix after it); the
    first step is ("", M). Row operations: swap, scale a row to make the pivot 1, add a multiple of the pivot row."""
    R = [[Q(x) for x in row] for row in M]
    steps = [("", [r[:] for r in R])]
    m, n = len(R), len(R[0])
    r = 0
    for c in range(n):
        piv = next((i for i in range(r, m) if R[i][c] != 0), None)
        if piv is None:
            continue
        if piv != r:
            R[r], R[piv] = R[piv], R[r]
            steps.append((f"R_{{{r + 1}}} \\leftrightarrow R_{{{piv + 1}}}", [x[:] for x in R]))
        if R[r][c] != 1:
            k = R[r][c]
            R[r] = [x / k for x in R[r]]
            f = {1: "", -1: "-"}.get(1 / k, tex_frac(1 / k) + r"\,")
            steps.append((f"R_{{{r + 1}}} \\to {f}R_{{{r + 1}}}", [x[:] for x in R]))
        for i in range(m):
            if i != r and R[i][c] != 0:
                k = R[i][c]
                R[i] = [a - k * b for a, b in zip(R[i], R[r], strict=True)]
                sign = "-" if k > 0 else "+"
                coef = "" if abs(k) == 1 else tex_frac(abs(k))
                steps.append((f"R_{{{i + 1}}} \\to R_{{{i + 1}}} {sign} {coef}R_{{{r + 1}}}", [x[:] for x in R]))
        r += 1
        if r == m:
            break
    return steps


def rref(M) -> list[list[Fraction]]:
    return rref_steps(M)[-1][1]


def tex_frac(x) -> str:
    """A fraction in TeX: 3, -2, \\tfrac{1}{2}, -\\tfrac{3}{4}."""
    x = Q(x)
    if x.denominator == 1:
        return str(x.numerator)
    s = "-" if x < 0 else ""
    return f"{s}\\tfrac{{{abs(x.numerator)}}}{{{x.denominator}}}"


def solve_kind(rows) -> str:
    """For an augmented matrix [A | b]: "one" (exactly one solution), "many" or "none"."""
    R = rref(rows)
    n = len(rows[0]) - 1
    for row in R:
        if all(x == 0 for x in row[:n]) and row[n] != 0:
            return "none"
    return "one" if rank([row[:n] for row in rows]) == n else "many"


# ------------------------------------------------------------------------------------------------ ticks
def nice_step(span: float, target: int = 5) -> float:
    """A step of 1, 2 or 5 times a power of 10 that cuts the span into about `target` parts (Heckbert, 1990)."""
    raw = span / max(target, 1)
    e = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if m * e >= raw - 1e-12:
            return m * e
    return 10 * e


def ticks(lo: float, hi: float, target: int = 5, step: float | None = None) -> list[float]:
    s = step or nice_step(hi - lo, target)
    k0, k1 = math.ceil(lo / s - 1e-9), math.floor(hi / s + 1e-9)
    return [round(k * s, 10) for k in range(k0, k1 + 1)]


def fmt(x: float, nd: int = 3) -> str:
    """A number as short as it can be: 2, 0.5, -1.25."""
    s = f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def sample(f, x0: float, x1: float, n: int = 200, ymax: float | None = None) -> list[np.ndarray]:
    """Sample y = f(x) on [x0, x1]. With ymax, cut the graph where |y| > ymax (near a pole), so the pieces come back
    as a list of arrays of points."""
    xs = np.linspace(x0, x1, n + 1)
    pieces, cur = [], []
    for x in xs:
        try:
            y = float(f(x))
        except (ZeroDivisionError, ValueError, OverflowError):
            y = math.nan
        if math.isnan(y) or (ymax is not None and abs(y) > ymax):
            if len(cur) > 1:
                pieces.append(np.array(cur))
            cur = []
            continue
        cur.append((x, y))
    if len(cur) > 1:
        pieces.append(np.array(cur))
    return pieces
