"""The covers of the volumes: one design for the whole series, drawn from the data of volume.yaml.

Each cover has the cloth colour of its shelf, a mathematical motif of the shelf drawn in thin cream lines with one
mark in gold, and the type: the series and the level at the top, the code in gold, the title and the author at the
bottom. The number of the volume changes the motif (the matrix of a lattice, the multiplier of a times table on a
circle, ...), so each volume of a shelf has its own picture. A school volume has a picture of its subject (SCHOOL: a
number line for S2, a fraction wall for S5, a balance for S11, ...), or a square of dots. The number also makes the
cloth a little darker (cloth), so two volumes of a shelf side by side differ.

The motif is a list of shapes (lines, circles, polygons) in a box of 700 by 1000 units, the page of the PDF at 7 by
10 inches. Two writers draw the same list:

    art_svg(code, title, level)       the picture without type, for the web: the type of the web cover is HTML
                                      over the picture, in the font of the site (cover_html, and shelf_css for the
                                      colours of a shelf)
    cover_png(vol, ...)               the whole cover with its type, with Pillow, for the PDF and the EPUB

A new volume gets its cover from its code, title and level, with no other input.
"""

from __future__ import annotations

import html
import math
import re
import textwrap

W, H = 700, 1000
BOX = (60, 130, 640, 610)          # the box of the motif: left, top, right, bottom

CREAM = "F6F1E4"
GOLD = "E9C46A"

# The cloth of each shelf: dark enough that cream type has a contrast of 4.5 or more.
CLOTH = {
    "S": "A63D2A",   # School: brick red
    "F": "1F3654",   # Foundations: navy
    "A": "0D5652",   # Algebra: deep teal
    "N": "6B1F2D",   # Analysis: burgundy
    "G": "2C5638",   # Geometry and topology: forest green
    "T": "7D5310",   # Number theory: ochre
    "D": "4B2A5A",   # Discrete mathematics: plum
    "P": "2A468A",   # Probability and statistics: cobalt
    "C": "2E383E",   # Computation and applications: graphite
    "X": "1E1C34",   # Frontiers: midnight
}
SHELF_NAMES = {"S": "School", "F": "Foundations", "A": "Algebra", "N": "Analysis", "G": "Geometry and topology",
               "T": "Number theory", "D": "Discrete mathematics", "P": "Probability and statistics",
               "C": "Computation and applications", "X": "Frontiers"}
SOURCE = "mhb/cover.py of tamnd/math3-agent"


def _rgb(hexs: str) -> tuple[int, int, int]:
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb) -> str:
    return "".join(f"{round(c):02X}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    """The colour t of the way from a to b."""
    return _hex(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b), strict=True))


def shelf_of(code: str) -> str:
    return (code[:1] or "A").upper()


def number_of(code: str) -> int:
    m = re.search(r"\d+", code)
    return int(m.group()) if m else 1


def cloth(code: str) -> str:
    """The cloth of a volume: the colour of its shelf, made a little darker by an amount that the number of the
    volume sets, so that two volumes of a shelf side by side are not the same colour. Darker only: the cream type
    keeps its contrast."""
    base = CLOTH.get(shelf_of(code), CLOTH["X"])
    t = (number_of(code) * 0.6180339887) % 1      # the golden ratio spreads the numbers over [0, 1)
    return mix(base, "000000", 0.3 * t)


def palette(code: str) -> dict[str, str]:
    """The colours of a cover: the cloth, the cream of the type, two strengths of line, and the gold."""
    bg = cloth(code)
    return {"bg": bg, "ink": CREAM, "line": mix(bg, CREAM, 0.62), "faint": mix(bg, CREAM, 0.26),
            "fill": mix(bg, CREAM, 0.12), "gold": GOLD}


def luminance(hexs: str) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in _rgb(hexs))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ------------------------------------------------------------------ the shapes

# A shape is a tuple: ("line", points, colour, width), ("circle", cx, cy, r, fill, stroke, width) or
# ("poly", points, fill, stroke, width). A colour is a role of palette() or None.

class Rng:
    """A small linear congruential generator, so that a motif is the same on every machine and in every run."""

    def __init__(self, seed: int):
        self.s = (seed * 2654435761 + 12345) % 2**32

    def __call__(self) -> float:
        self.s = (1664525 * self.s + 1013904223) % 2**32
        return self.s / 2**32


def _clip(p, q, box):
    """The part of the segment pq in the box (Liang and Barsky), or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - box[0]), (dx, box[2] - x0), (-dy, y0 - box[1]), (dy, box[3] - y0)):
        if pp == 0:
            if qq < 0:
                return None
            continue
        t = qq / pp
        if pp < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def _centre():
    return (BOX[0] + BOX[2]) / 2, (BOX[1] + BOX[3]) / 2


def _arc(x0, x1, y, h, up=True, k=24):
    """Half of an ellipse from (x0, y) to (x1, y), h high, above the line or below it."""
    cx, rx = (x0 + x1) / 2, (x1 - x0) / 2
    s = -1 if up else 1
    return [(cx - rx * math.cos(math.pi * i / k), y + s * h * math.sin(math.pi * i / k)) for i in range(k + 1)]


def school_dots(n: int) -> list:
    """Dots in a square, in L-shaped layers: 1 + 3 + 5 + ... = m^2. S1, Numbers to 100, has the hundred."""
    m = 10 if n == 1 else 4 + n % 7
    cx, cy = _centre()
    step = min(BOX[2] - BOX[0], BOX[3] - BOX[1]) / (m + 0.6)
    r = step * 0.28
    x0, y0 = cx - step * (m - 1) / 2, cy + step * (m - 1) / 2
    out = []
    for i in range(m):
        for j in range(m):
            layer = max(i, j)
            x, y = x0 + i * step, y0 - j * step
            role = "gold" if layer == m - 1 else "line" if layer % 2 == 0 else "faint"
            out.append(("circle", x, y, r, role, None, 0))
    return out


def school_jumps(n: int) -> list:
    """A number line from 0 to 20, jumps of 4 above it and jumps of 5 below it; they meet at 20, in gold."""
    x0, x1 = BOX[0] + 10, BOX[2] - 10
    y = (BOX[1] + BOX[3]) / 2 + 10
    u = (x1 - x0) / 20
    out = [("line", [(x0 - 10, y), (x1 + 10, y)], "line", 2.6)]
    for i in range(21):
        t = 16 if i % 5 == 0 else 9
        out.append(("line", [(x0 + i * u, y - t), (x0 + i * u, y + t)], "line" if i % 5 == 0 else "faint", 2))
    for a in range(0, 20, 4):
        out.append(("line", _arc(x0 + a * u, x0 + (a + 4) * u, y - 14, 120), "gold" if a == 16 else "line", 2.6))
    for a in range(0, 20, 5):
        out.append(("line", _arc(x0 + a * u, x0 + (a + 5) * u, y + 14, 110, up=False), "faint", 2.4))
    out.append(("circle", x0, y, 9, "ink", None, 0))
    out.append(("circle", x1, y, 11, "gold", None, 0))
    return out


def school_fractions(n: int) -> list:
    """A fraction wall: a whole, then halves, thirds, ... eighths, with one part of each row filled. The gold line
    at one half goes through 1/2, 2/4, 3/6 and 4/8."""
    x0, x1, top, bot = BOX[0] + 10, BOX[2] - 10, BOX[1], BOX[3]
    rows = 8
    gap = 8
    h = (bot - top - gap * (rows - 1)) / rows
    out = []
    for r in range(rows):
        k = r + 1
        y = top + r * (h + gap)
        w = (x1 - x0) / k
        for i in range(k):
            xa = x0 + i * w
            out.append(("poly", [(xa + 3, y), (xa + w - 3, y), (xa + w - 3, y + h), (xa + 3, y + h)],
                        "fill" if i == 0 else None, "line" if i == 0 else "faint", 2))
    xm = (x0 + x1) / 2
    out.append(("line", [(xm, top + h + gap - 14), (xm, bot + 14)], "gold", 3.4))
    return out


def school_percent(n: int) -> list:
    """A hundred squares, a percent of them filled, and the last filled square in gold."""
    cx, cy = _centre()
    m, p = 10, 37
    step = (BOX[3] - BOX[1]) / (m + 0.4)
    s = step * 0.84
    x0, y0 = cx - step * m / 2, cy - step * m / 2
    out = []
    for k in range(m * m):
        i, j = k % m, k // m
        x, y = x0 + i * step, y0 + j * step
        sq = [(x, y), (x + s, y), (x + s, y + s), (x, y + s)]
        if k < p - 1:
            out.append(("poly", sq, "line", None, 0))
        elif k == p - 1:
            out.append(("poly", sq, "gold", None, 0))
        else:
            out.append(("poly", sq, None, "faint", 1.8))
    return out


def school_ratio(n: int) -> list:
    """A double number line: 3 on the top line goes with 5 on the bottom line, and so on; the gold pair is 12 to 20.
    The bars between the lines grow in the same ratio."""
    x0, x1 = BOX[0] + 10, BOX[2] - 10
    ya, yb = BOX[1] + 70, BOX[3] - 70
    out = [("line", [(x0 - 10, ya), (x1 + 10, ya)], "line", 3), ("line", [(x0 - 10, yb), (x1 + 10, yb)], "line", 3)]
    ua, ub = (x1 - x0) / 15, (x1 - x0) / 25
    for i in range(16):
        t = 22 if i % 3 == 0 else 11
        out.append(("line", [(x0 + i * ua, ya - t), (x0 + i * ua, ya)], "line" if i % 3 == 0 else "faint", 2.4))
    for i in range(26):
        t = 22 if i % 5 == 0 else 11
        out.append(("line", [(x0 + i * ub, yb), (x0 + i * ub, yb + t)], "line" if i % 5 == 0 else "faint", 2.4))
    for k in range(1, 6):
        x = x0 + 3 * k * ua
        gold = k == 4
        hh = (yb - ya - 100) * k / 5
        out.append(("poly", [(x - 16, yb - 30), (x + 16, yb - 30), (x + 16, yb - 30 - hh), (x - 16, yb - 30 - hh)],
                    "gold" if gold else "fill", None if gold else "faint", 0 if gold else 2))
    for k in range(6):
        x = x0 + 3 * k * ua
        gold = k == 4
        out.append(("circle", x, ya, 12 if gold else 8, "gold" if gold else "ink", None, 0))
        out.append(("circle", x, yb, 12 if gold else 8, "gold" if gold else "ink", None, 0))
    return out


def school_balance(n: int) -> list:
    """A balance in equilibrium: on the left pan three boxes and one weight, on the right pan seven weights, so the
    box is two. The beam is gold."""
    cx = (BOX[0] + BOX[2]) / 2
    beam_y, pan_y, base = BOX[1] + 120, BOX[1] + 330, BOX[3]
    arm = 230
    out = [("poly", [(cx, beam_y), (cx - 80, base), (cx + 80, base)], "fill", "line", 2.6),
           ("line", [(cx - 160, base), (cx + 160, base)], "line", 2.6),
           ("line", [(cx - arm, beam_y), (cx + arm, beam_y)], "gold", 5),
           ("circle", cx, beam_y, 11, "gold", None, 0)]
    for side in (-1, 1):
        px = cx + side * arm
        out.append(("line", [(px, beam_y), (px - 70, pan_y)], "faint", 2))
        out.append(("line", [(px, beam_y), (px + 70, pan_y)], "faint", 2))
        out.append(("line", _arc(px - 95, px + 95, pan_y, 26, up=False), "line", 2.6))
        out.append(("line", [(px - 95, pan_y), (px + 95, pan_y)], "line", 2.6))
    lx, rx = cx - arm, cx + arm
    for i in range(3):                          # three boxes, the unknown
        x = lx - 86 + i * 46
        out.append(("poly", [(x, pan_y - 4), (x + 40, pan_y - 4), (x + 40, pan_y - 44), (x, pan_y - 44)],
                    "fill", "ink", 2.6))
    out.append(("circle", lx + 70, pan_y - 19, 15, "line", None, 0))
    for i in range(7):                          # seven weights
        x = rx - 72 + (i % 4) * 32 + (16 if i >= 4 else 0)
        y = pan_y - 19 - (i // 4) * 30
        out.append(("circle", x, y, 15, "line", None, 0))
    return out


def school_parabola(n: int) -> list:
    """Axes, a faint grid, and the parabola y = (x - 1)(x - 5); the roots and the vertex in gold."""
    x0, x1, top = BOX[0], BOX[2], BOX[1]
    u = (x1 - x0) / 10                          # x from -2 to 8
    ox, oy = x0 + 2 * u, top + 6 * u           # the origin; y from 6 down to about -4

    def p(x, y):
        return ox + x * u, oy - y * u
    out = []
    for k in range(-2, 9):
        s = _clip(p(k, -4), p(k, 6), BOX)
        if s and k:
            out.append(("line", list(s), "faint", 1.4))
    for k in range(-4, 7):
        s = _clip(p(-2, k), p(8, k), BOX)
        if s and k:
            out.append(("line", list(s), "faint", 1.4))
    out.append(("line", [p(-2, 0), p(8, 0)], "line", 2.6))
    out.append(("line", [p(0, -4.2), p(0, 6)], "line", 2.6))
    pts = []
    for i in range(201):
        x = -0.2 + 6.4 * i / 200
        y = (x - 1) * (x - 5)
        if -4.2 <= y <= 6:
            pts.append(p(x, y))
    out.append(("line", pts, "ink", 3.4))
    out.append(("line", [p(3, -4), p(3, 6)], "gold", 1.8))
    for x, y in ((1, 0), (5, 0), (3, -4)):
        out.append(("circle", *p(x, y), 10, "gold", None, 0))
    return out


def school_complex(n: int) -> list:
    """The complex plane: the axes, the unit circle, the powers of a number z on a spiral, and z itself as a gold
    arrow."""
    cx, cy = _centre()
    rad = 130
    out = [("line", [(BOX[0], cy), (BOX[2], cy)], "line", 2.4), ("line", [(cx, BOX[1]), (cx, BOX[3])], "line", 2.4),
           ("circle", cx, cy, rad, None, "line", 2.4)]
    r, a = 1.15, math.pi / 6
    pts = []
    for k in range(0, 15):
        m = r ** k
        if rad * m > 238:
            break
        pts.append((cx + rad * m * math.cos(a * k), cy - rad * m * math.sin(a * k)))
    sp = [(cx + rad * r ** t * math.cos(a * t), cy - rad * r ** t * math.sin(a * t))
          for t in (i / 10 for i in range(0, 10 * (len(pts) - 1) + 1))]
    out.append(("line", sp, "faint", 1.8))
    for q in pts[2:]:
        out.append(("circle", *q, 7, "ink", None, 0))
    zx, zy = pts[1]
    ang = math.atan2(zy - cy, zx - cx)
    head = [(zx, zy), (zx - 26 * math.cos(ang - 0.4), zy - 26 * math.sin(ang - 0.4)),
            (zx - 26 * math.cos(ang + 0.4), zy - 26 * math.sin(ang + 0.4))]
    out.append(("line", [(cx, cy), (zx - 10 * math.cos(ang), zy - 10 * math.sin(ang))], "gold", 4))
    out.append(("poly", head, "gold", None, 0))
    out.append(("circle", cx + rad, cy, 8, "ink", None, 0))
    out.append(("circle", cx, cy, 7, "ink", None, 0))
    return out


# The picture of each school volume, by its number; a volume with no picture of its own gets the square of dots.
SCHOOL = {1: school_dots, 2: school_jumps, 5: school_fractions, 6: school_percent, 9: school_ratio,
          11: school_balance, 15: school_parabola, 23: school_complex}


def motif_school(n: int) -> list:
    """The school shelf: a picture for each volume (SCHOOL), or the square of dots."""
    return SCHOOL.get(n, school_dots)(n)


def motif_foundations(n: int) -> list:
    """Overlapping circles, as sets in a Venn diagram, and a gold point in all of them."""
    k = 2 + n % 3
    cx, cy = _centre()
    rr = 165 if k == 2 else 145
    d = 85 if k == 2 else 90
    out = [("circle", cx, cy, 238, None, "faint", 2)]
    for i in range(k):
        a = -math.pi / 2 + 2 * math.pi * i / k + (math.pi / k if k == 2 else 0)
        out.append(("circle", cx + d * math.cos(a), cy + d * math.sin(a), rr, None, "line", 2.4))
    out.append(("circle", cx, cy, 11, "gold", None, 0))
    return out


def motif_algebra(n: int) -> list:
    """The square grid and its image under a matrix: a lattice of parallelograms, with the two columns in gold."""
    rng = Rng(n * 7 + 3)
    a, b = 1.25 + 0.5 * rng(), 0.25 + 0.45 * rng()
    c, d = 0.2 + 0.4 * rng(), 1.15 + 0.5 * rng()
    u = 62.0
    cx, cy = BOX[0] + 170, BOX[3] - 140
    box = BOX
    out = []

    def pt(x, y):
        return cx + u * (a * x + c * y), cy - u * (b * x + d * y)
    for k in range(-14, 15):
        for p, q in ((pt(k, -14), pt(k, 14)), (pt(-14, k), pt(14, k))):
            s = _clip(p, q, box)
            if s:
                out.append(("line", list(s), "line" if k == 0 else "faint", 2.6 if k == 0 else 1.6))
    out.append(("poly", [pt(0, 0), pt(1, 0), pt(1, 1), pt(0, 1)], "fill", "gold", 2.4))
    for p in (pt(1, 0), pt(0, 1)):
        out.append(("line", [pt(0, 0), p], "gold", 5))
        out.append(("circle", *p, 8, "gold", None, 0))
    out.append(("circle", *pt(0, 0), 7, "ink", None, 0))
    return out


def motif_analysis(n: int) -> list:
    """A curve over strips of a Riemann sum, lower strips filled and upper strips outlined, and a gold tangent."""
    strips = 6 + n % 7
    x0, x1, yb, top = BOX[0] + 20, BOX[2] - 20, BOX[3] - 20, BOX[1] + 30
    p = 2 + (n % 3) * 0.5

    def f(t):
        return t ** p

    def y(v):
        return yb - (yb - top) * v
    out = [("line", [(x0 - 10, yb), (x1 + 10, yb)], "line", 2)]
    w = (x1 - x0) / strips
    for i in range(strips):
        lo, hi = f(i / strips), f((i + 1) / strips)
        xa = x0 + i * w
        out.append(("poly", [(xa, yb), (xa + w, yb), (xa + w, y(hi)), (xa, y(hi))], None, "faint", 1.8))
        if lo > 0:
            out.append(("poly", [(xa, yb), (xa + w, yb), (xa + w, y(lo)), (xa, y(lo))], "fill", "line", 1.8))
    pts = [(x0 + (x1 - x0) * t / 80, y(f(t / 80))) for t in range(81)]
    out.append(("line", pts, "ink", 3.4))
    t = 0.62
    slope = p * t ** (p - 1)
    xa, xb = t - 0.3, t + 0.3
    out.append(("line", [(x0 + (x1 - x0) * xa, y(f(t) + slope * (xa - t))),
                         (x0 + (x1 - x0) * xb, y(f(t) + slope * (xb - t)))], "gold", 3.4))
    out.append(("circle", x0 + (x1 - x0) * t, y(f(t)), 9, "gold", None, 0))
    return out


def motif_geometry(n: int) -> list:
    """A torus in wire: its parallels and meridians, seen at a tilt that the number sets."""
    cx, cy = _centre()
    R, r = 190, 78
    tilt = 0.95 + 0.12 * (n % 4)
    st, ct = math.sin(tilt), math.cos(tilt)

    def proj(u, v):
        x = (R + r * math.cos(v)) * math.cos(u)
        y = (R + r * math.cos(v)) * math.sin(u)
        z = r * math.sin(v)
        return cx + x, cy + y * ct - z * st, y * st + z * ct
    out = []
    for k in range(10):                       # parallels
        v = 2 * math.pi * k / 10
        pts = [proj(2 * math.pi * i / 120, v) for i in range(121)]
        out.append(("line", [(x, y) for x, y, _ in pts], "gold" if k == 0 else "faint", 3 if k == 0 else 1.6))
    for k in range(24):                       # meridians
        u = 2 * math.pi * k / 24
        pts = [proj(u, 2 * math.pi * i / 60) for i in range(61)]
        out.append(("line", [(x, y) for x, y, _ in pts], "line", 1.6))
    return out


def motif_number(n: int) -> list:
    """A times table on a circle: m points, and a chord from k to q k mod m; the envelope is a cardioid or a
    nephroid, and so on."""
    cx, cy = _centre()
    rad = 232
    m = 120
    q = 2 + n % 6

    def p(k):
        a = math.pi / 2 + 2 * math.pi * k / m
        return cx + rad * math.cos(a), cy + rad * math.sin(a)
    out = [("circle", cx, cy, rad, None, "gold", 2.4)]
    for k in range(1, m):
        j = (q * k) % m
        if j != k:
            out.append(("line", [p(k), p(j)], "line", 1.1))
    return out


def motif_discrete(n: int) -> list:
    """A generalized Petersen graph: an outer polygon, an inner star, and the spokes. D1 has the Petersen graph."""
    k = 5 + (n - 1) % 4
    step = 2
    cx, cy = _centre()
    outer = [(cx + 232 * math.cos(a), cy + 232 * math.sin(a))
             for a in (-math.pi / 2 + 2 * math.pi * i / k for i in range(k))]
    inner = [(cx + 112 * math.cos(a), cy + 112 * math.sin(a))
             for a in (-math.pi / 2 + 2 * math.pi * i / k for i in range(k))]
    out = []
    for i in range(k):
        out.append(("line", [outer[i], outer[(i + 1) % k]], "line", 2.6))
        out.append(("line", [inner[i], inner[(i + step) % k]], "line", 2.6))
        out.append(("line", [outer[i], inner[i]], "faint" if i else "gold", 2.6 if i else 3.4))
    for i, (x, y) in enumerate(outer + inner):
        gold = i in (0, k)
        out.append(("circle", x, y, 13, "gold" if gold else "bg", None if gold else "ink", 0 if gold else 2.6))
    return out


def probability_galton(n: int) -> list:
    """A Galton board: rows of pegs, the path of one ball in gold, and the bins below it, filled as the binomial
    numbers, under the gold bell curve."""
    rows = 10
    cx = (BOX[0] + BOX[2]) / 2
    top, mid, bot = BOX[1] + 10, BOX[1] + 290, BOX[3]
    dx = (BOX[2] - BOX[0] - 40) / (rows + 1)
    dy = (mid - top) / rows

    def peg(r, k):
        return cx + (k - r / 2) * dx, top + r * dy
    out = []
    for r in range(rows):
        for k in range(r + 1):
            out.append(("circle", *peg(r, k), 5.5, "line", None, 0))
    rng = Rng(n * 13 + 1)
    k, path = 0, [(cx, top - 30)]
    for r in range(rows):
        x, y = peg(r, k)
        path.append((x, y - 11))
        k += 1 if rng() < 0.5 else 0
    path.append((cx + (k - rows / 2) * dx, mid + 4))
    biggest = math.comb(rows, rows // 2)
    for j in range(rows + 1):
        x = cx + (j - rows / 2) * dx
        h = (bot - mid - 40) * math.comb(rows, j) / biggest
        w = dx * 0.38
        out.append(("line", [(x - dx / 2, mid + 14), (x - dx / 2, bot)], "faint", 1.6))
        out.append(("poly", [(x - w, bot), (x + w, bot), (x + w, bot - h), (x - w, bot - h)],
                    "gold" if j == k else "line", None, 0))
    out.append(("line", [(cx + (rows + 1) / 2 * dx, mid + 14), (cx + (rows + 1) / 2 * dx, bot)], "faint", 1.6))
    out.append(("line", [(BOX[0] + 10, bot), (BOX[2] - 10, bot)], "line", 2.4))
    sd = math.sqrt(rows) / 2
    bell = [(cx + t * dx, bot - (bot - mid - 40) * math.exp(-t * t / (2 * sd * sd)))
            for t in (-rows / 2 - 0.5 + i * (rows + 1) / 120 for i in range(121))]
    out.append(("line", bell, "ink", 2.6))
    out.append(("line", path, "gold", 3))
    out.append(("circle", *path[0], 10, "gold", None, 0))
    return out


def probability_walks(n: int) -> list:
    """Random walks from one point, and the bell curve of where they end, in gold."""
    rng = Rng(n * 11 + 5)
    x0, x1 = BOX[0] + 10, BOX[2] - 120
    cy = (BOX[1] + BOX[3]) / 2
    steps, walks = 30, 9
    dx = (x1 - x0) / steps
    unit = 15.0
    out = []
    for _ in range(walks):
        y, pts = 0.0, [(x0, cy)]
        for i in range(steps):
            y += unit if rng() < 0.5 else -unit
            pts.append((x0 + (i + 1) * dx, cy - y))
        out.append(("line", pts, "line", 1.6))
    sd = unit * math.sqrt(steps)
    bell = [(x1 + 25 + 95 * math.exp(-((t - 100) / 100 * 3 * sd) ** 2 / (2 * sd * sd)),
             cy + (t - 100) / 100 * 3 * sd) for t in range(201)]
    out.append(("line", [(x1 + 25, bell[0][1]), (x1 + 25, bell[-1][1])], "faint", 1.6))
    out.append(("line", bell, "gold", 3.4))
    out.append(("circle", x0, cy, 8, "gold", None, 0))
    return out


def motif_probability(n: int) -> list:
    """The probability shelf: the Galton board for P1, random walks and their bell curve for the others."""
    return probability_galton(n) if n == 1 else probability_walks(n)


def motif_computation(n: int) -> list:
    """The level sets of a quadratic and the zigzag of gradient descent to its minimum."""
    cx, cy = _centre()
    rot = -0.35 - 0.12 * (n % 4)
    ratio = 0.36 + 0.05 * (n % 3)
    cr, sr = math.cos(rot), math.sin(rot)

    def at(u, v):
        return cx + u * cr - v * sr, cy + u * sr + v * cr
    out = []
    for k in range(1, 9):
        s = 31 * k
        pts = [at(s * math.cos(2 * math.pi * i / 144), s * ratio * math.sin(2 * math.pi * i / 144)) for i in range(145)]
        if all(BOX[0] - 40 < x < BOX[2] + 40 for x, _ in pts):
            out.append(("line", pts, "line" if k % 2 else "faint", 1.8))
    u, v = -235.0, 52.0                        # in the axes of the ellipses: slow along u, fast across
    path = []
    for _ in range(16):
        path.append(at(u, v))
        u, v = u * 0.78, v * -0.72
    out.append(("line", path, "gold", 3))
    for p in path[:-1]:
        out.append(("circle", *p, 6, "gold", None, 0))
    out.append(("circle", cx, cy, 8, "ink", None, 0))
    return out


def motif_frontiers(n: int) -> list:
    """A Lissajous figure, x = sin(a t), y = sin(b t + phase)."""
    cx, cy = _centre()
    a, b = 3 + n % 3, 4 + n % 4
    if a == b:
        b += 1
    pts = [(cx + 230 * math.sin(a * t / 600 * 2 * math.pi), cy + 232 * math.sin(b * t / 600 * 2 * math.pi + 0.6))
           for t in range(601)]
    return [("line", pts, "line", 1.8), ("circle", cx, cy, 230 * 0 + 9, "gold", None, 0)]


MOTIFS = {"S": motif_school, "F": motif_foundations, "A": motif_algebra, "N": motif_analysis, "G": motif_geometry,
          "T": motif_number, "D": motif_discrete, "P": motif_probability, "C": motif_computation,
          "X": motif_frontiers}


def motif(code: str) -> list:
    return MOTIFS.get(shelf_of(code), motif_frontiers)(number_of(code))


# ------------------------------------------------------------------ SVG

def _f(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _svg_shape(s, pal) -> str:
    kind = s[0]

    def col(role):
        return f"#{pal[role]}" if role else "none"
    if kind == "line":
        _, pts, c, w = s
        d = " ".join(f"{_f(x)},{_f(y)}" for x, y in pts)
        return f'<polyline points="{d}" fill="none" stroke="{col(c)}" stroke-width="{_f(w)}"/>'
    if kind == "circle":
        _, x, y, r, fill, stroke, w = s
        st = f' stroke="{col(stroke)}" stroke-width="{_f(w)}"' if stroke else ""
        return f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r)}" fill="{col(fill)}"{st}/>'
    _, pts, fill, stroke, w = s
    d = " ".join(f"{_f(x)},{_f(y)}" for x, y in pts)
    st = f' stroke="{col(stroke)}" stroke-width="{_f(w)}"' if stroke else ""
    return f'<polygon points="{d}" fill="{col(fill)}"{st}/>'


def art_svg(code: str, title: str = "", source: str = "") -> str:
    """The picture of the cover without type: the cloth and the motif, 700 by 1000. The site sets the type over it in
    HTML. `source` names the file of the volume, for the comment that says where the picture comes from."""
    pal = palette(code)
    body = "\n".join(_svg_shape(s, pal) for s in motif(code))
    where = f" from {source}" if source else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">\n'
            f"<!-- The cover of {html.escape(code)} {html.escape(title)}, drawn by {SOURCE}{html.escape(where)}. -->\n"
            f'<rect width="{W}" height="{H}" fill="#{pal["bg"]}"/>\n'
            f'<g stroke-linecap="round" stroke-linejoin="round">\n{body}\n</g>\n</svg>\n')


def cloth_class(code: str) -> str:
    """The class of the cloth of one volume on the site (cloth-S1): shelf_css gives it the colour of the cover."""
    return f"cloth-{code}"


def shelf_css(codes=()) -> str:
    """The colours for the site: .shelf-A { --cloth; --cloth-line } for each shelf, then .cloth-A1 { --cloth } for
    each volume of `codes`, the tint of its cover. A class and not a style attribute: the check of the site allows
    no style attribute outside KaTeX."""
    rows = [f".shelf-{k} {{ --cloth: #{v}; --cloth-line: #{mix(v, CREAM, 0.62)}; }}" for k, v in CLOTH.items()]
    rows += [f".{cloth_class(c)} {{ --cloth: #{cloth(c)}; }}" for c in dict.fromkeys(codes)
             if re.fullmatch(r"[A-Z][A-Z0-9]*", c)]
    return ("/* The cloth of each shelf, from mhb/cover.py of tamnd/math3-agent. Do not edit: mhb site pages writes "
            "it. */\n:root { --cloth-ink: #" + CREAM + "; --cloth-gold: #" + GOLD + "; }\n" + "\n".join(rows) + "\n")


def cover_html(code: str, title: str, level: str, art: str, series: str = "Math 3.0", author: str = "",
               lang: str = "") -> str:
    """The cover on the web: the picture, and the type in HTML over it. It is decoration next to the title of the
    volume, so the reader of a screen skips it."""
    la = f' lang="{lang}"' if lang else ""
    by = f'<span class="cover-author">{html.escape(author)}</span>' if author else ""
    return (f'<span class="cover shelf-{shelf_of(code)} {cloth_class(code)}" aria-hidden="true"{la}>'
            f'<img src="{art}" alt="" width="{W}" height="{H}" decoding="async">'
            f'<span class="cover-top"><span>{html.escape(series)}</span><span>{html.escape(level)}</span></span>'
            f'<span class="cover-code">{html.escape(code)}</span>'
            f'<span class="cover-title">{html.escape(title)}</span>{by}</span>')


# ------------------------------------------------------------------ PNG

def _draw_shapes(d, shapes, pal, k: float):
    def col(role):
        return "#" + pal[role] if role else None
    for s in shapes:
        kind = s[0]
        if kind == "line":
            _, pts, c, w = s
            d.line([(x * k, y * k) for x, y in pts], fill=col(c), width=max(1, round(w * k)), joint="curve")
            for x, y in (pts[0], pts[-1]):     # round caps
                r = w * k / 2
                d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=col(c))
        elif kind == "circle":
            _, x, y, r, fill, stroke, w = s
            d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=col(fill), outline=col(stroke),
                      width=max(1, round(w * k)) if stroke else 0)
        else:
            _, pts, fill, stroke, w = s
            d.polygon([(x * k, y * k) for x, y in pts], fill=col(fill))
            if stroke:
                d.line([(x * k, y * k) for x, y in pts + pts[:1]], fill=col(stroke), width=max(1, round(w * k)),
                       joint="curve")


def level_name(s, vol) -> str:
    """The level of a volume in the language of the book (strings.yaml level.<level>), else as volume.yaml has it."""
    try:
        return s(f"level.{vol.level}") if vol.level else ""
    except KeyError:
        return vol.level


def cover_png(vol, series: str, author: str, volume_line: str, version_line: str, path: str, w: int = 1400,
              h: int = 2000, level: str = "") -> str:
    """Draw the whole cover at 7 by 10 (the page of the PDF) into path: the picture of art_svg and the type."""
    from PIL import Image, ImageDraw, ImageFont

    from .fonts import _find, ensure_fonts
    ensure_fonts()
    pal = palette(vol.code)
    ss = 2                                     # draw at twice the size, then scale down, for smooth lines
    k = w / W * ss
    img = Image.new("RGB", (w * ss, h * ss), "#" + pal["bg"])
    d = ImageDraw.Draw(img)
    _draw_shapes(d, motif(vol.code), pal, k)

    def font(name: str, size: float):
        p = _find(name)
        return ImageFont.truetype(p, round(size * k)) if p else ImageFont.load_default(round(size * k))

    ink, line, gold = "#" + pal["ink"], "#" + pal["line"], "#" + pal["gold"]
    small = font("LibertinusSerif-Regular.otf", 22)
    top = " ".join(series.upper())
    d.text((70 * k, 78 * k), top, font=small, fill=line, anchor="ls")
    lv = (level or getattr(vol, "level", "")).upper()
    if lv:
        if d.textlength(top + "    " + " ".join(lv), font=small) < 560 * k:   # letter spaced when it fits
            lv = " ".join(lv)
        d.text((630 * k, 78 * k), lv, font=small, fill=line, anchor="rs")
    d.text((70 * k, 708 * k), vol.code, font=font("LibertinusSerif-Regular.otf", 88), fill=gold, anchor="ls")
    lines = textwrap.wrap(vol.title, 17) or [""]
    size = 54 if len(lines) <= 3 else 44
    y = 780
    for ln in lines[:4]:
        d.text((70 * k, y * k), ln, font=font("LibertinusSerif-Regular.otf", size), fill=ink, anchor="ls")
        y += size * 1.12
    d.text((70 * k, 932 * k), author, font=font("LibertinusSerif-Regular.otf", 26), fill=ink, anchor="ls")
    d.text((630 * k, 932 * k), version_line, font=font("LibertinusSerif-Italic.otf", 20), fill=line, anchor="rs")
    img = img.resize((w, h), Image.LANCZOS)
    img.save(path, dpi=(200, 200))
    return path
