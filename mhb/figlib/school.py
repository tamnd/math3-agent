"""The school kit: friendly, countable pictures for the S volumes.

Each helper draws on a Canvas, in the units of the canvas (think of one unit as about a centimetre), and gives back
what a figure needs next: the places of the things it drew, or its width. The number of things is a parameter and the
helper draws exactly that many, so a picture of 7 apples has 7 apples:

    ten_frame(c, 7)                    a ten frame with 7 counters
    tally(c, 8, at=(0, 0))             a group of five and 3 more marks
    machine(c, ["\\times 3", "+2"], ["n", "3n", "3n+2"])

The style: outlines in ink at 0.8 pt, fills in tints of the accent of the shelf, a second kind of thing in white with
a thick ring (so two kinds differ in grey too), and labels a size larger than in the other volumes. Call kid(c) to
set the label size of a canvas for the youngest readers.
"""

from __future__ import annotations

import math

import numpy as np

from . import style
from .geom import fmt
from .tikz import Canvas, tint

LINE = style.CHILD       # the outline of things
THIN = 0.5


def kid(c: Canvas, size: str = "large") -> Canvas:
    """Labels at 12 pt (large) or 10 pt (normalsize) for the youngest readers."""
    c.size = size
    return c


# ---------------------------------------------------------------------------------------------- counters and dots
def counter(c: Canvas, p, r: float = 0.3, kind: str = "full", color: str = "accent"):
    """A round counter. kind "full": filled with the colour; "ring": white with a thick ring and a dot (the second
    kind of a picture); "empty": a dashed place where a counter could go."""
    p = np.asarray(p, float)
    if kind == "full":
        c.circle(p, r, color="ink", width=THIN, fill=tint(color, 0.15))
    elif kind == "ring":
        c.circle(p, r, color="ink", width=1.1, fill="white")
        c.circle(p, 0.22 * r, color=None, fill="ink")
    elif kind == "empty":
        c.circle(p, r, color="muted", width=THIN, dash="densely dashed")
    else:
        raise ValueError(f"a counter is full, ring or empty, not {kind}")


DICE = {1: [(0, 0)], 2: [(-1, 1), (1, -1)], 3: [(-1, 1), (0, 0), (1, -1)], 4: [(-1, 1), (1, 1), (-1, -1), (1, -1)],
        5: [(-1, 1), (1, 1), (0, 0), (-1, -1), (1, -1)], 6: [(-1, 1), (1, 1), (-1, 0), (1, 0), (-1, -1), (1, -1)]}


def arrange(n: int, how: str = "row", step: float = 0.75, cols: int = 5) -> list[tuple[float, float]]:
    """The places of n things, with the first at (0, 0) and rows going down: "row" (one line), "grid" (rows of
    cols), "pairs" (two rows, so even and odd show), "dice" (the faces of a die, n <= 6, centred at 0), "ten"
    (the order of a ten frame)."""
    if how == "row":
        return [(i * step, 0.0) for i in range(n)]
    if how in ("grid", "ten"):
        cols = 5 if how == "ten" else cols
        return [((i % cols) * step, -(i // cols) * step) for i in range(n)]
    if how == "pairs":
        return [((i // 2) * step, -(i % 2) * step) for i in range(n)]
    if how == "dice":
        if not 1 <= n <= 6:
            raise ValueError("a die face has 1 to 6 dots")
        return [(x * step * 0.9, y * step * 0.9) for x, y in DICE[n]]
    raise ValueError(f"no arrangement {how}")


def dots(c: Canvas, n: int, at=(0, 0), how: str = "row", step: float = 0.75, r: float = 0.27, cols: int = 5,
         kinds: list[str] | None = None, color: str = "accent") -> list[np.ndarray]:
    """n counters in an arrangement (see arrange). kinds gives the kind of each counter (full, ring, empty)."""
    at = np.asarray(at, float)
    pts = [at + np.array(q) for q in arrange(n, how, step, cols)]
    for i, p in enumerate(pts):
        counter(c, p, r, kinds[i] if kinds else "full", color)
    return pts


def die(c: Canvas, n: int, at=(0, 0), size: float = 1.2):
    """A die face with n dots, centred at `at`."""
    at = np.asarray(at, float)
    h = size / 2
    c.rounded_rect(at[0] - h, at[1] - h, at[0] + h, at[1] + h, 0.18 * size, color="ink", width=LINE, fill="white")
    for x, y in DICE[n]:
        c.circle(at + np.array([x, y]) * size * 0.27, 0.09 * size, color=None, fill="ink")


def ten_frame(c: Canvas, n: int, at=(0, 0), cell: float = 0.8, second: int = 0, color: str = "accent") -> list:
    """A ten frame (2 rows of 5 boxes) with n counters, filled along the top row first. The last `second` of
    them are of the second kind (rings), to show n as a sum. Several frames for n > 10: call it once for each
    ten. Gives back the places of the counters. `at` is the top left corner."""
    if not 0 <= n <= 10:
        raise ValueError("a ten frame holds 0 to 10 counters")
    x0, y0 = at
    c.rounded_rect(x0, y0 - 2 * cell, x0 + 5 * cell, y0, 0.06 * cell, color="ink", width=LINE, fill="white")
    for k in range(1, 5):
        c.segment((x0 + k * cell, y0), (x0 + k * cell, y0 - 2 * cell), color="ink", width=THIN)
    c.segment((x0, y0 - cell), (x0 + 5 * cell, y0 - cell), color="ink", width=THIN)
    pts = []
    for i in range(n):
        p = (x0 + (i % 5 + 0.5) * cell, y0 - (i // 5 + 0.5) * cell)
        counter(c, p, 0.34 * cell, "ring" if i >= n - second else "full", color)
        pts.append(np.array(p))
    return pts


# ---------------------------------------------------------------------------------------------- tally marks
def tally(c: Canvas, n: int, at=(0, 0), h: float = 1.0, gap: float = 0.22, group: float = 0.45,
          color: str = "ink", gate: str = "accent", width: float = 1.6) -> float:
    """n tally marks: groups of four strokes with a fifth across them (in the colour `gate`), then the rest. `at` is
    the foot of the first stroke. Gives back the width."""
    x, y = at
    right = x
    for g in range(n // 5 + (1 if n % 5 else 0)):
        k = min(5, n - 5 * g)
        xs = [x + i * gap for i in range(min(k, 4))]
        for xi in xs:
            c.path([(xi, y), (xi, y + h)], color=color, width=width)
        if k == 5:
            c.path([(xs[0] - 0.6 * gap, y + 0.2 * h), (xs[-1] + 0.6 * gap, y + 0.8 * h)], color=gate,
                   width=width)
        right = xs[-1]
        x = xs[-1] + gap + group
    return right - at[0]


def tally_width(n: int, gap: float = 0.22, group: float = 0.45) -> float:
    """The width of n tally marks from the first stroke to the last (the fifth strokes stick out a little)."""
    groups = n // 5 + (1 if n % 5 else 0)
    if not groups:
        return 0.0
    last = min(4, n - 5 * (groups - 1))
    return (groups - 1) * (3 * gap + gap + group) + (last - 1) * gap


# ---------------------------------------------------------------------------------------------- base ten
def base_ten(c: Canvas, hundreds: int = 0, tens: int = 0, ones: int = 0, at=(0, 0), u: float = 0.22,
             gap: float = 0.35, color: str = "accent") -> float:
    """Base ten blocks standing on `at`: flats (10 x 10), rods (1 x 10) and unit cubes, each with its grid of unit
    squares. Gives back the width."""
    x, y = at
    fill = tint(color, 0.6)
    for _ in range(hundreds):
        c.polygon([(x, y), (x + 10 * u, y), (x + 10 * u, y + 10 * u), (x, y + 10 * u)], color="ink", width=LINE,
                  fill=fill)
        for k in range(1, 10):
            c.segment((x + k * u, y), (x + k * u, y + 10 * u), color="ink", width=0.25)
            c.segment((x, y + k * u), (x + 10 * u, y + k * u), color="ink", width=0.25)
        x += 10 * u + gap
    for _ in range(tens):
        c.polygon([(x, y), (x + u, y), (x + u, y + 10 * u), (x, y + 10 * u)], color="ink", width=LINE, fill=fill)
        for k in range(1, 10):
            c.segment((x, y + k * u), (x + u, y + k * u), color="ink", width=0.25)
        x += u + gap * 0.6
    if tens:
        x += gap * 0.4
    for i in range(ones):
        cx, cy = x + (i % 2) * (u + 0.12), y + (i // 2) * (u + 0.12)
        c.polygon([(cx, cy), (cx + u, cy), (cx + u, cy + u), (cx, cy + u)], color="ink", width=LINE, fill=fill)
    if ones:
        x += 2 * u + 0.12 + gap
    return x - gap - at[0]


# ---------------------------------------------------------------------------------------------- number lines
def number_track(c: Canvas, a: int, b: int, at=(0, 0), cell: float = 0.7, marked=(), color: str = "accent",
                 size: str = "normalsize") -> dict[int, np.ndarray]:
    """A number track: a row of squares with the numbers a to b. The squares of `marked` are tinted. Gives back
    the centre of each square by its number."""
    x0, y0 = at
    out = {}
    for i, k in enumerate(range(a, b + 1)):
        x = x0 + i * cell
        fill = tint(color, 0.7) if k in marked else "white"
        c.polygon([(x, y0), (x + cell, y0), (x + cell, y0 + cell), (x, y0 + cell)], color="ink", width=THIN,
                  fill=fill)
        out[k] = np.array([x + cell / 2, y0 + cell / 2])
        c.label(out[k], str(k), pos="center", size=size)
    return out


def jumps(c: Canvas, stops: list[float], y: float = 0.0, labels: list[str] | None = None, color: str = "accent",
          height: float = 0.55, below: bool = False):
    """Hops along a number line from each stop to the next: arcs with arrow tips, and a label over each hop."""
    s = -1 if below else 1
    for i in range(len(stops) - 1):
        a, b = stops[i], stops[i + 1]
        m = (a + b) / 2
        hgt = height * min(1.0, 0.35 + abs(b - a) * 0.25)
        t = np.linspace(0, 1, 40)
        pts = np.stack([a + (b - a) * t, y + s * 4 * hgt * t * (1 - t)], axis=1)
        c.path(pts[1:-1] if len(pts) > 2 else pts, color=color, width=1.0, arrow="->")
        if labels and labels[i]:
            c.label((m, y + s * hgt), labels[i], pos="below" if below else "above", color=color, gap=1.5)


def hundred_square(c: Canvas, at=(0, 0), cell: float = 0.55, start: int = 1, marked=(), color: str = "accent",
                   size: str = "footnotesize") -> dict[int, np.ndarray]:
    """A hundred square: 10 rows of 10 numbers from `start`, the first row on top. Squares of `marked` are tinted.
    Gives back the centre of each square by its number."""
    x0, y0 = at
    out = {}
    for i in range(100):
        k = start + i
        x, y = x0 + (i % 10) * cell, y0 - (i // 10 + 1) * cell
        if k in marked:
            c.polygon([(x, y), (x + cell, y), (x + cell, y + cell), (x, y + cell)], color=None,
                      fill=tint(color, 0.65))
        out[k] = np.array([x + cell / 2, y + cell / 2])
        c.label(out[k], str(k), pos="center", size=size)
    for k in range(11):
        w = LINE if k in (0, 10) else 0.3
        c.segment((x0 + k * cell, y0), (x0 + k * cell, y0 - 10 * cell), color="ink", width=w)
        c.segment((x0, y0 - k * cell), (x0 + 10 * cell, y0 - k * cell), color="ink", width=w)
    return out


# ---------------------------------------------------------------------------------------------- bar models
def bar(c: Canvas, parts: list[float], labels: list[str] | None = None, at=(0, 0), unit: float = 1.0,
        h: float = 0.7, fills: list[str] | None = None, total: str = "", math: bool = True) -> float:
    """A bar model: a bar cut into parts of the given sizes, each with its label inside, and the label of the whole
    over a brace above. Unknown parts are labelled with a letter or "?". Gives back the length."""
    x0, y0 = at
    x = x0
    for i, p in enumerate(parts):
        fill = fills[i] if fills else (tint("accent", 0.78) if i % 2 == 0 else "white")
        c.polygon([(x, y0), (x + p * unit, y0), (x + p * unit, y0 + h), (x, y0 + h)], color="ink", width=LINE,
                  fill=fill)
        if labels and labels[i]:
            c.label((x + p * unit / 2, y0 + h / 2), labels[i], pos="center", math=math)
        x += p * unit
    if total:
        c.brace((x0, y0 + h + 0.12), (x, y0 + h + 0.12), total, math=math)
    return x - x0


def compare_bars(c: Canvas, a: float, b: float, la: str, lb: str, names=("", ""), diff: str = "?", at=(0, 0),
                 unit: float = 1.0, h: float = 0.6, math: bool = True):
    """Two bars, one over the other, to compare a and b (a > b): the difference shows as a dashed box at the end of
    the shorter bar with its label `diff` under a brace."""
    x0, y0 = at
    gap = 0.35
    c.polygon([(x0, y0), (x0 + a * unit, y0), (x0 + a * unit, y0 + h), (x0, y0 + h)], color="ink", width=LINE,
              fill=tint("accent", 0.78))
    c.label((x0 + a * unit / 2, y0 + h / 2), la, pos="center", math=math)
    y1 = y0 - h - gap
    c.polygon([(x0, y1), (x0 + b * unit, y1), (x0 + b * unit, y1 + h), (x0, y1 + h)], color="ink", width=LINE,
              fill="white")
    c.label((x0 + b * unit / 2, y1 + h / 2), lb, pos="center", math=math)
    if a > b:
        c.polygon([(x0 + b * unit, y1), (x0 + a * unit, y1), (x0 + a * unit, y1 + h), (x0 + b * unit, y1 + h)],
                  color="muted", width=THIN, dash="dashed")
        c.brace((x0 + a * unit, y1 - 0.1), (x0 + b * unit, y1 - 0.1), diff, math=math)
    for y, name in ((y0, names[0]), (y1, names[1])):
        if name:
            c.text((x0 - 0.15, y + h / 2), name, pos="left")


# ---------------------------------------------------------------------------------------------- balance
def balance(c: Canvas, left: list[str], right: list[str], tilt: float = 0.0, at=(0, 0), arm: float = 2.2,
            box: float = 0.62, math: bool = True):
    """A balance scale with the things of `left` and `right` (labels, such as "x", "1") as boxes on its pans. tilt
    in degrees: positive when the left side is lower (heavier). `at` is the foot of the stand."""
    x, y = at
    top = np.array([x, y + 2.0])
    most = max(len(left), len(right), 1)
    arm = max(arm, most * (box + 0.06) / 2 + 0.5)          # the two pans keep clear of each other
    c.polygon([(x - 0.55, y), (x + 0.55, y), (x + 0.08, y + 0.25), (x - 0.08, y + 0.25)], color="ink", width=LINE,
              fill=tint("ink", 0.8))
    c.path([(x, y + 0.25), top], color="ink", width=2.0)
    t = np.radians(tilt)
    d = np.array([np.cos(t), -np.sin(t)])
    ends = [top - arm * d, top + arm * d]
    c.path([ends[0], ends[1]], color="ink", width=2.2)
    c.circle(top, 0.09, color="ink", width=THIN, fill="white")
    for end, things in zip(ends, (left, right), strict=True):
        pan_y = end[1] - 1.1
        n = len(things)
        half = max(0.95, n * (box + 0.06) / 2 + 0.12)      # the pan holds all its boxes
        for s in (-1, 1):
            c.path([end, (end[0] + s * (half - 0.2), pan_y)], color="muted", width=THIN)
        c.path([(end[0] - half, pan_y), (end[0] + half, pan_y)], color="ink", width=2.0)
        for i, t_ in enumerate(things):
            cx = end[0] + (i - (n - 1) / 2) * (box + 0.06)
            c.rounded_rect(cx - box / 2, pan_y + 0.04, cx + box / 2, pan_y + 0.04 + box, 0.06, color="ink",
                           width=THIN, fill=tint("accent", 0.6) if t_.strip() not in ("1",) else "white")
            c.label((cx, pan_y + 0.04 + box / 2), t_, pos="center", math=math)


# ---------------------------------------------------------------------------------------------- machines
def machine_box(c: Canvas, center, op: str, w: float = 1.4, h: float = 1.0, back: bool = False,
                color: str = "accent"):
    """One machine: a body with the operation on it, a funnel on the side where the number goes in, a chute where it
    comes out, a dial and two feet. A machine that undoes a step (back=True) is white and dashed and works from right
    to left."""
    cx, cy = center
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    c.rounded_rect(x0, y0, x1, y1, 0.12, color="ink", width=LINE, fill="white" if back else tint(color, 0.85),
                   dash="dashed" if back else "solid")
    fin, fout = (x1, x0) if back else (x0, x1)
    s = 1 if back else -1
    c.polygon([(fin, cy - 0.13), (fin + s * 0.24, cy - 0.27), (fin + s * 0.24, cy + 0.27), (fin, cy + 0.13)],
              color="ink", width=0.6, fill=tint("muted", 0.7))
    c.polygon([(fout, cy - 0.1), (fout - s * 0.16, cy - 0.1), (fout - s * 0.16, cy + 0.1), (fout, cy + 0.1)],
              color="ink", width=0.6, fill=tint("muted", 0.7))
    c.segment((cx, y1), (cx, y1 + 0.03), color="ink", width=THIN)
    c.circle((cx, y1 + 0.14), 0.11, color="ink", width=THIN, fill="white")
    c.segment((cx, y1 + 0.14), (cx + 0.07, y1 + 0.2), color="ink", width=THIN)
    for fx in (x0 + 0.24, x1 - 0.24):
        c.polygon([(fx - 0.09, y0 - 0.12), (fx + 0.09, y0 - 0.12), (fx + 0.09, y0), (fx - 0.09, y0)], color=None,
                  fill="ink")
    c.label((cx, cy), op, pos="center", size="large")


def machine(c: Canvas, steps: list[str], values: list[str], at=(0, 0), w: float = 1.4, gap: float = 1.2,
            under: list[str] | None = None, color: str = "accent", size: str = "large") -> list[float]:
    """A row of machines joined by belts: values[0] rides the belt into the first machine, values[i] the belt after
    step i, and values[-1] the belt out of the last one. Each value is written over its belt. With `under`, a second
    line of values (the numbers of one case) goes under the belts in the accent, so the rule and the case read in
    columns. Gives back the x of the middle of each belt."""
    if len(values) != len(steps) + 1 or (under and len(under) != len(values)):
        raise ValueError("a row of machines has one more value than steps")
    x, y = at
    mids = []
    for i in range(len(steps) + 1):
        a = x + i * (gap + w)
        b = a + gap
        c.arrow((a + (0.18 if i else 0.0), y), (b - (0.26 if i < len(steps) else 0.0), y), width=style.VECTOR)
        mids.append((a + b) / 2 + (0.05 if i else -0.05))
        if i < len(steps):
            machine_box(c, (b + w / 2, y), steps[i], w, color=color)
    for i, v in enumerate(values):
        c.label((mids[i], y + 0.06), v, pos="above", size=size, gap=1.5)
        if under:
            c.label((mids[i], y - 0.06), under[i], pos="below", size=size, color=color, gap=1.5)
    return mids


# ---------------------------------------------------------------------------------------------- arrays, fractions
def array(c: Canvas, rows: int, cols: int, at=(0, 0), step: float = 0.6, r: float = 0.2, ring_rows: int = 0,
          frame: bool = True, color: str = "accent") -> list[np.ndarray]:
    """A multiplication array: rows x cols counters, the first row on top. The last `ring_rows` rows are of the
    second kind, to show a sum of two arrays. A light frame goes round it."""
    x0, y0 = at
    pts = []
    for i in range(rows):
        for j in range(cols):
            p = (x0 + j * step, y0 - i * step)
            counter(c, p, r, "ring" if i >= rows - ring_rows else "full", color)
            pts.append(np.array(p))
    if frame:
        m = step / 2
        c.rounded_rect(x0 - m, y0 - (rows - 1) * step - m, x0 + (cols - 1) * step + m, y0 + m, 0.1,
                       color="muted", width=THIN)
    return pts


def fraction_strip(c: Canvas, n: int, k: int, at=(0, 0), length: float = 6.0, h: float = 0.7, label: bool = True,
                   color: str = "accent", size: str = "normalsize"):
    """A strip cut into n equal parts with the first k tinted; each part has the label 1/n when label is True."""
    x0, y0 = at
    u = length / n
    for i in range(n):
        x = x0 + i * u
        c.polygon([(x, y0), (x + u, y0), (x + u, y0 + h), (x, y0 + h)], color="ink", width=LINE,
                  fill=tint(color, 0.55) if i < k else "white")
        if label:
            c.label((x + u / 2, y0 + h / 2), f"\\tfrac{{1}}{{{n}}}", pos="center", size=size)


def fraction_circle(c: Canvas, n: int, k: int, at=(0, 0), r: float = 1.0, color: str = "accent", start: float = 90):
    """A circle cut into n equal sectors with k of them tinted, from the top and clockwise."""
    at = np.asarray(at, float)
    for i in range(n):
        a0 = start - 360 * (i + 1) / n
        a1 = start - 360 * i / n
        t = np.radians(np.linspace(a0, a1, max(6, int(90 / n) + 6)))
        pts = [at] + [at + r * np.array([math.cos(x), math.sin(x)]) for x in t]
        c.polygon(pts, color="ink", width=THIN if n > 1 else LINE, fill=tint(color, 0.55) if i < k else "white")
    c.circle(at, r, color="ink", width=LINE)


def coordinate_grid(c: Canvas, x0: int, x1: int, y0: int, y1: int, labels: bool = True, step: int = 1):
    """A grid of whole numbers with axes, for plotting points: the light grid at each unit, ticks with numbers."""
    xt = list(range(x0, x1 + 1, step))
    yt = list(range(y0, y1 + 1, step))
    c.axes(x0, x1, y0, y1, xticks=xt if labels else (), yticks=yt if labels else (), grid=True, over=0.5)


# ---------------------------------------------------------------------------------------------- icons
def car(c: Canvas, p, s: float = 1.0, color: str = "accent", left: bool = False):
    """A car of length s, standing on the point p (the middle of the road under it), facing right (or left)."""
    x, y = p
    f = -1 if left else 1

    def P(u, v):
        return (x + f * u * s, y + v * s)

    cabin = [P(-0.3, 0.3), P(-0.2, 0.5), P(0.1, 0.5), P(0.27, 0.3)]
    c.path(cabin, color="ink", width=LINE, closed=True, fill=tint(color, 0.45))
    c.rounded_rect(min(P(-0.5, 0)[0], P(0.5, 0)[0]), y + 0.1 * s, max(P(-0.5, 0)[0], P(0.5, 0)[0]), y + 0.32 * s,
                   0.07 * s, color="ink", width=LINE, fill=tint(color, 0.45))
    c.path([P(-0.235, 0.33), P(-0.17, 0.46), P(-0.04, 0.46), P(-0.04, 0.33)], color="ink", width=THIN,
           closed=True, fill="white")
    c.path([P(0.01, 0.33), P(0.01, 0.46), P(0.08, 0.46), P(0.19, 0.33)], color="ink", width=THIN, closed=True,
           fill="white")
    c.circle(P(0.44, 0.24), 0.035 * s, color="ink", width=0.3, fill="white")
    for u in (-0.28, 0.28):
        c.circle(P(u, 0.11), 0.11 * s, color=None, fill="ink")
        c.circle(P(u, 0.11), 0.045 * s, color=None, fill=tint("muted", 0.5))


def apple(c: Canvas, p, s: float = 1.0, color: str = "accent"):
    """An apple of width s with its centre at p."""
    x, y = p
    R = s / 2
    pts = []
    for t in np.linspace(0, 2 * math.pi, 72, endpoint=False):
        u, v = math.sin(t), math.cos(t)
        px = R * u * 1.02
        py = R * 0.92 * v - (0.2 * R * math.exp(-(u / 0.32) ** 2) if v > 0 else -0.08 * R * math.exp(-(u / 0.3) ** 2))
        pts.append((x + px, y + py))
    c.path(pts, color="ink", width=LINE, closed=True, fill=tint(color, 0.35))
    top = y + 0.92 * R - 0.2 * R
    c.path([(x, top), (x + 0.04 * s, top + 0.28 * R)], color="ink", width=1.2)
    t = np.linspace(0, 1, 12)
    leaf_a = [(x + 0.06 * s + 0.38 * R * q, top + 0.18 * R + 0.12 * R * math.sin(math.pi * q)) for q in t]
    leaf_b = [(x + 0.06 * s + 0.38 * R * q, top + 0.18 * R - 0.1 * R * math.sin(math.pi * q)) for q in t[::-1]]
    c.path(leaf_a + leaf_b, color="ink", width=THIN, closed=True, fill=tint(color, 0.8))
    c.path([(x - 0.42 * R, y + 0.1 * R), (x - 0.3 * R, y + 0.38 * R)], color="white", width=1.6)


def coin(c: Canvas, p, s: float = 1.0, value: str = "", color: str = "accent"):
    """A coin of diameter s at p, with its value written on it."""
    c.circle(p, s / 2, color="ink", width=LINE, fill=tint(color, 0.7))
    c.circle(p, 0.38 * s, color="ink", width=0.35)
    if value:
        c.label(p, value, pos="center", math=False, size="normalsize" if s < 1 else "large")


def road(c: Canvas, x0: float, x1: float, y: float = 0.0, width: float = 0.5):
    """A road from x0 to x1 with its middle at y: a grey band with a dashed white middle line. Cars stand at y."""
    c.region([(x0, y + width / 2), (x1, y + width / 2), (x1, y - width / 2), (x0, y - width / 2)], color="muted",
             k=0.72)
    c.path([(x0 + 0.1, y), (x1 - 0.1, y)], color="white", width=1.0, dash="dashed", layer=1)


__all__ = ["apple", "arrange", "array", "balance", "bar", "base_ten", "car", "coin", "compare_bars",
           "coordinate_grid", "counter", "die", "dots", "fraction_circle", "fraction_strip", "fmt", "hundred_square",
           "jumps", "kid", "machine", "machine_box", "number_track", "road", "tally", "tally_width", "ten_frame"]
