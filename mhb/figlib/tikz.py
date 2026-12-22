"""The Canvas: shapes in the units of the mathematics, written as TikZ at print size.

A figure draws on a Canvas in its own units (the plane of the problem, or space through a camera). At the end the
canvas finds the box of everything drawn, scales it to the size of the figure, the same scale on both axes unless
aspect="auto", and writes TikZ in centimetres. Line widths, dot sizes, arrow tips and gaps of labels are in points, so
they keep their print size whatever the scale. Labels are TeX: math by default, in the fonts of the book.

Items go into layers, drawn in this order whatever the order of the calls: the back (grids), fills (regions), the
axes, the main lines (curves, segments, vectors), marks (points) and labels. So a grid never covers a curve, a region
never hides an axis, and a label is never under a line.

A label with pos="auto" (the default for points) is put where it is clearest: the canvas tries eight places round the
point and takes the one farthest from the lines and from the other labels, preferring above right.
"""

from __future__ import annotations

import math
import re

import numpy as np

from . import style
from .geom import fmt
from .space import Camera, Poly3, Seg3, order

BACK, FILL, MAIN, MARK, LABEL = range(5)
AXES = 1.5         # the lines of axes() and number_line(): over the fills, under the main lines (layer=0 to 4 keep
                   # their place in the programs that give the number)
CM = 2.54          # centimetres in an inch
PT = 2.54 / 72.27  # centimetres in a TeX point
HALO = ["fill=white", "fill opacity=0.85", "text opacity=1", "rounded corners=1pt"]   # a label on a white box
SCATTER = 500       # the dots of scatter() in one path of TikZ

SIZES = {"scriptsize": 7, "footnotesize": 8, "small": 9, "normalsize": 10, "large": 12, "Large": 14.4, "LARGE": 17.28}
DASH = {"solid": "", "dashed": "dash pattern=on 2.4pt off 1.8pt", "dotted": "dash pattern=on 0.5pt off 1.5pt",
        "dash dot": "dash pattern=on 2.4pt off 1.4pt on 0.5pt off 1.4pt",
        "densely dashed": "dash pattern=on 1.5pt off 1pt", "hidden": "dash pattern=on 0.6pt off 1.4pt"}
# the eight places of a label, by preference, as (angle, name)
PLACES = [(45, "above right"), (90, "above"), (0, "right"), (-45, "below right"), (135, "above left"),
          (180, "left"), (-90, "below"), (-135, "below left")]
NAMED = {name: a for a, name in PLACES} | {"center": None}


def tc(c) -> str:
    """A TikZ colour: a palette name (ink, muted, light, accent, series1..5, white), a mix as accent!20, or a hex
    colour "#1D4ED8"."""
    c = str(c)
    if c.startswith("#"):
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        return f"{{rgb,255:red,{r};green,{g};blue,{b}}}"
    if c == "grey":
        return "muted"
    return c


def tint(c: str, k: float = style.REGION) -> str:
    """A tint of a palette colour as TikZ: k is the share of white (0.85 is light)."""
    return f"{tc(c)}!{round(100 * (1 - k))}"


def tip(width: float) -> str:
    """The arrow tip of a line of this width: a Stealth tip that grows a little with the line."""
    length = 3.2 + 1.9 * width
    return f"Stealth[length={fmt(length, 2)}pt,width={fmt(0.72 * length, 2)}pt]"


def text_size(text: str, size: str = "small") -> tuple[float, float]:
    """An estimate of the width and height (cm) of a label, from its visible characters. Good enough to place labels
    and to keep them in the frame; TeX sets the real thing."""
    s = text.replace("$", "")
    s = re.sub(r"\\(mathbf|mathrm|mathit|mathsf|mathbb|mathcal|boldsymbol|text|textbf|textit|operatorname|left|right|"
               r"tfrac|dfrac|frac|sqrt|small|large|Large|bfseries|itshape|sffamily|footnotesize|normalsize|,|;|!|"
               r"quad|qquad)\b", "", s)
    s = re.sub(r"\\[a-zA-Z]+", "x", s)
    s = re.sub(r"\\.", "", s)
    sub = len(re.findall(r"[_^]\{[^}]*\}|[_^].", s))
    s = re.sub(r"[{}_^]", "", s)
    n = sum(0.45 if ch == " " else 1.0 for ch in s) - 0.3 * sub
    pt = SIZES.get(size, 9)
    return max(n, 1) * 0.52 * pt * PT + 3 * PT, 1.05 * pt * PT + 3 * PT


class Canvas:
    """One drawing: a figure, or one panel of a figure."""

    def __init__(self, aspect: str = "equal", camera: Camera | None = None):
        self.aspect = aspect
        self.camera = camera
        self.items: list[dict] = []
        self.window: tuple[float, float, float, float] | None = None
        self.caption = ""          # the words under a panel, after its letter: "(a) the hole"
        self.pad = 0.06            # inches round the drawing
        self.size = "small"        # the size of labels (9 pt); the school kit uses normalsize or large
        self._polys3: list[Poly3] = []
        self._segs3: list[Seg3] = []

    # ------------------------------------------------------------------------------------------ coordinates
    def P(self, p) -> np.ndarray:
        """A point of the page plane: 2D points as they are, 3D points through the camera."""
        p = np.asarray(p, dtype=float)
        if p.shape[-1] == 3:
            if self.camera is None:
                self.camera = Camera()
            return self.camera.project(p)
        return p

    def view(self, x0: float, x1: float, y0: float, y1: float):
        """Fix the window of the drawing instead of fitting it to the shapes. Lines outside are clipped."""
        self.window = (x0, x1, y0, y1)

    def _add(self, layer: float, kind: str, **kw):
        kw.update(layer=layer, kind=kind)
        self.items.append(kw)
        return kw

    # ------------------------------------------------------------------------------------------ lines
    def path(self, pts, color="ink", width: float = style.VECTOR, dash: str = "solid", closed: bool = False,
             fill=None, opacity: float | None = None, layer: int = MAIN, arrow: str = "", smooth: bool = False):
        """The basic shape: a polyline through pts. arrow is "", "->", "<-" or "<->". fill is a TikZ colour (use
        tint() for regions); color=None draws no line."""
        pts = self.P(pts)
        if len(pts) < 2:
            return None
        return self._add(layer, "path", pts=pts, color=color, width=width, dash=dash, closed=closed, fill=fill,
                         opacity=opacity, arrow=arrow, smooth=smooth)

    def segment(self, p, q, color="ink", width: float = style.VECTOR, dash: str = "solid", **kw):
        return self.path([p, q], color=color, width=width, dash=dash, **kw)

    def construction(self, p, q, dash: str = "solid"):
        """A thin grey helper line."""
        return self.path([p, q], color="muted", width=style.CONSTR, dash=dash)

    def helper(self, p, q):
        """A dashed grey line: a projection, a copy of a vector, a line to an axis."""
        return self.path([p, q], color="muted", width=style.CTRL, dash="dashed")

    def line(self, p, q, color="muted", width: float = style.CONSTR, dash: str = "solid"):
        """The whole line through p and q, clipped to the window (call view() first)."""
        from .geom import clip_line
        if self.window is None:
            raise ValueError("line() needs a window: call view(x0, x1, y0, y1) first, or use segment()")
        p, q = np.asarray(p, float), np.asarray(q, float)
        s = clip_line(p, q - p, self.window)
        if s is not None:
            self.path(list(s), color=color, width=width, dash=dash)

    def polyline(self, pts, color="ink", width: float = style.VECTOR, **kw):
        return self.path(pts, color=color, width=width, **kw)

    def curve(self, pts, color="accent", width: float = style.CURVE, dash: str = "solid", **kw):
        """A curve from computed samples: the main object of a figure, in the accent at 1.2 pt."""
        return self.path(pts, color=color, width=width, dash=dash, **kw)

    def function(self, f, x0: float, x1: float, n: int = 200, ymax: float | None = None, **kw):
        """The graph of y = f(x) on [x0, x1], cut where |y| > ymax."""
        from .geom import sample
        for piece in sample(f, x0, x1, n, ymax):
            self.curve(piece, **kw)

    def polygon(self, pts, fill=None, color="ink", width: float = style.VECTOR, **kw):
        return self.path(pts, color=color, width=width, closed=True, fill=fill, **kw)

    def region(self, pts, color="accent", k: float = style.REGION, edge=None, width: float = style.VECTOR):
        """A filled region: a light tint of a colour, under the lines. edge draws its boundary too."""
        return self.path(pts, color=edge, width=width, closed=True, fill=tint(color, k), layer=FILL)

    def circle(self, c, r: float, n: int = 144, **kw):
        """A circle. In the plane TikZ draws it as a circle (a few curves); the polygon of n points serves to fit
        the frame and to keep labels clear of it. In space it is the polygon through the camera."""
        c = np.asarray(c, dtype=float)
        a = np.linspace(0, 2 * math.pi, n, endpoint=False)
        kw.setdefault("closed", True)
        it = self.path(np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], axis=1), **kw)
        if it is not None and len(c) == 2:
            it["circle"] = (c, float(r))
        return it

    def arc(self, c, r: float, a0: float, a1: float, n: int = 60, **kw):
        """The arc of the circle (c, r) from a0 to a1 degrees, counterclockwise."""
        c = np.asarray(c, dtype=float)
        if a1 < a0:
            a1 += 360
        a = np.radians(np.linspace(a0, a1, n))
        return self.path(np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], axis=1), **kw)

    def rounded_rect(self, x0: float, y0: float, x1: float, y1: float, r: float, **kw):
        """A rectangle with round corners of radius r (in the units of the canvas)."""
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for t in np.radians(np.linspace(a0, a0 + 90, 7)):
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        kw.setdefault("closed", True)
        return self.path(pts, **kw)

    # ------------------------------------------------------------------------------------------ vectors
    def arrow(self, p, q, color="ink", width: float = style.VECTOR, label: str | None = None, pos="auto",
              dash: str = "solid", at: float = 1.0, both: bool = False, **kw):
        """An arrow from p to q. The label goes near the tip (at=1) or at the fraction `at` of the way."""
        it = self.path([p, q], color=color, width=width, dash=dash, arrow="<->" if both else "->", **kw)
        if label:
            pp, qq = np.asarray(p, float), np.asarray(q, float)
            self.label(pp + at * (qq - pp), label, pos=pos, color=color, avoid_dir=(pp, qq))
        return it

    def vector(self, p, v, **kw):
        """The vector v drawn from the point p."""
        p = np.asarray(p, dtype=float)
        return self.arrow(p, p + np.asarray(v, dtype=float), **kw)

    # ------------------------------------------------------------------------------------------ points and labels
    def point(self, p, label: str | None = None, pos="auto", color="ink", hollow: bool = False, r: float = 1.7,
              lcolor=None, size: str = "", halo: bool = False, gap: float | None = None):
        """A dot (r in points), with an optional label in math, `gap` points from the dot (r + 1.6 by default), on a
        white box with halo=True."""
        q = self.P(p)
        self._add(MARK, "dot", p=q, color=color, hollow=hollow, r=r)
        if label:
            self.label(p, label, pos=pos, color=lcolor or color, size=size, gap=r + 1.6 if gap is None else gap,
                       halo=halo)

    def points(self, pts, labels=None, pos="auto", **kw):
        for i, p in enumerate(pts):
            self.point(p, labels[i] if labels else None, pos=pos[i] if isinstance(pos, (list, tuple)) else pos, **kw)

    def scatter(self, pts, color="ink", r: float = 1.0):
        """Many dots of radius r (in points), for a cloud of data: each dot is a line of no length with a round cap,
        in one path for SCATTER dots, so a dot costs about 30 bytes of SVG and not about 200 as with point(), and
        TeX draws tens of thousands of them. The dots are in the layer of the points, and labels keep clear of them.
        Use point() for a dot with a label or a hollow dot."""
        if len(pts):
            self._add(MARK, "scatter", pts=self.P(np.asarray(pts, dtype=float).reshape(len(pts), -1)), color=color,
                      r=r)

    def label(self, p, text: str, pos="auto", color="ink", size: str = "", math: bool = True, gap: float = 2.2,
              halo: bool = False, avoid_dir=None, box: tuple[float, float] | None = None):
        """A label at p. pos is "auto", a name (above, below right, ...), "center", or an angle in degrees (the
        direction from p to the label). Math by default: label(p, r"\\mathbf{v}"). box is the size (w, h) in cm
        of a label whose size the canvas cannot guess from its text, such as a matrix."""
        t = f"${text}$" if math and text and not text.startswith("$") else text
        self._add(LABEL, "label", p=self.P(p), text=t, pos=pos, color=color, size=size or self.size, gap=gap,
                  halo=halo, box=box)

    def text(self, p, words: str, pos="center", **kw):
        """Words (not math) at p."""
        kw.setdefault("math", False)
        self.label(p, words, pos=pos, **kw)

    # ------------------------------------------------------------------------------------------ marks
    def angle(self, v, a, b, label: str | None = None, r: float = 11.0, color="ink", fill: bool = False,
              width: float = style.CTRL, halo: bool = False):
        """The mark of the angle at v from the ray toward a to the ray toward b, counterclockwise; r in points. The
        label is on a white box with halo=True."""
        self._add(MAIN, "angle", v=self.P(v), a=self.P(a), b=self.P(b), r=r, color=color, label=label,
                  fill=fill, width=width, halo=halo)

    def right_angle(self, v, a, b, s: float = 5.5, color="ink", width: float = style.CTRL):
        """The square mark of a right angle at v between the rays toward a and b; s in points."""
        self._add(MAIN, "right", v=self.P(v), a=self.P(a), b=self.P(b), s=s, color=color, width=width)

    def brace(self, p, q, label: str = "", color="ink", math: bool = True, amplitude: float = 4.0, size: str = "",
              halo: bool = False):
        """A curly brace from p to q, with the tip on the left of the direction p to q, and its label beyond the
        tip (on a white box with halo=True). Swap p and q to put it on the other side."""
        t = f"${label}$" if math and label else label
        self._add(MAIN, "brace", p=self.P(p), q=self.P(q), text=t, color=color, amp=amplitude,
                  size=size or self.size, halo=halo)

    def tick(self, p, direction=(0, 1), length: float = 3.0, color="ink", width: float = style.AXIS):
        """A short mark at p across the direction, length in points."""
        self._add(MAIN, "tick", p=self.P(p), d=np.asarray(direction, float), length=length, color=color,
                  width=width)

    def equal_marks(self, p, q, n: int = 1, color="ink"):
        """n small strokes across the segment pq: the mark of equal lengths."""
        self._add(MAIN, "hash", p=self.P(p), q=self.P(q), n=n, color=color)

    # ------------------------------------------------------------------------------------------ axes and grids
    def grid(self, x0: float, x1: float, y0: float, y1: float, step: float = 1.0, color="light",
             width: float = style.GRID):
        for x in _range(x0, x1, step):
            self.path([(x, y0), (x, y1)], color=color, width=width, layer=BACK)
        for y in _range(y0, y1, step):
            self.path([(x0, y), (x1, y)], color=color, width=width, layer=BACK)

    def axes(self, x0: float, x1: float, y0: float, y1: float, xlabel: str = "x", ylabel: str = "y",
             xticks=None, yticks=None, xticklabels=None, yticklabels=None, grid: bool | float = False,
             origin=(0.0, 0.0), zero: str = "0", over: float = 0.35, halo=(), bare=()):
        """Axes with arrows over [x0, x1] x [y0, y1]. xticks and yticks are lists, or None for nice steps, or ()
        for none. grid=True draws the light grid at the ticks (or at a given step). The axes go `over` units past
        the range so that the arrow tips do not sit on the last tick. The letter of the y axis is above its tip.
        halo names the tick numbers that get a white box, as "x4", "y-1" or "0" (the number at the origin), or
        halo=True for all of them and the letters; bare names the numbers to leave out (the tick stays)."""
        from .geom import ticks as nice
        ox, oy = origin
        xt = nice(x0, x1) if xticks is None else list(xticks)
        yt = nice(y0, y1) if yticks is None else list(yticks)
        if grid:
            if grid is True:
                for x in xt:
                    self.path([(x, y0), (x, y1)], color="light", width=style.GRID, layer=BACK)
                for y in yt:
                    self.path([(x0, y), (x1, y)], color="light", width=style.GRID, layer=BACK)
            else:
                self.grid(x0, x1, y0, y1, float(grid))
        self.path([(x0, oy), (x1 + over, oy)], color="ink", width=style.AXIS, arrow="->", layer=AXES)
        self.path([(ox, y0), (ox, y1 + over)], color="ink", width=style.AXIS, arrow="->", layer=AXES)
        every = halo is True
        halo = (halo,) if isinstance(halo, str) else () if every else tuple(halo)
        bare = (bare,) if isinstance(bare, str) else tuple(bare)
        if xlabel:
            self.label((x1 + over, oy), xlabel, pos="below left" if y0 < oy else "right", gap=2, halo=every)
        if ylabel:
            self.label((ox, y1 + over), ylabel, pos="above", gap=2, halo=every)
        for i, x in enumerate(xt):
            if abs(x - ox) < 1e-9 and y0 < oy:
                continue
            self.tick((x, oy), (0, 1))
            lab = xticklabels[i] if xticklabels else fmt(x)
            if lab != "" and f"x{fmt(x)}" not in bare:
                self.label((x, oy), lab, pos="below", size="footnotesize", gap=2.6,
                           halo=every or f"x{fmt(x)}" in halo)
        for i, y in enumerate(yt):
            if abs(y - oy) < 1e-9 and x0 < ox:
                continue
            self.tick((ox, y), (1, 0))
            lab = yticklabels[i] if yticklabels else fmt(y)
            if lab != "" and f"y{fmt(y)}" not in bare:
                self.label((ox, y), lab, pos="left", size="footnotesize", gap=2.6,
                           halo=every or f"y{fmt(y)}" in halo)
        if zero and x0 < ox and y0 < oy and "0" not in bare:
            self.label((ox, oy), zero, pos="below left", size="footnotesize", gap=2.6, halo=every or "0" in halo)

    def number_line(self, a: float, b: float, step: float = 1.0, y: float = 0.0, labels=True, every: int = 1,
                    over: float = 0.4, arrows: str = "<->", size: str = "footnotesize", color="ink",
                    halo: bool = False):
        """A number line from a to b at height y, a tick at each step and a number at every `every`-th tick. The
        numbers are on a white box with halo=True, so that a point or a region drawn on the line keeps them clear."""
        self.path([(a - over, y), (b + over, y)], color=color, width=style.AXIS, arrow=arrows, layer=AXES)
        for k, x in enumerate(_range(a, b, step)):
            self.tick((x, y), (0, 1), length=4.0 if k % every == 0 else 2.5)
            if labels and k % every == 0:
                self.label((x, y), fmt(x), pos="below", size=size, gap=3, halo=halo)

    # ------------------------------------------------------------------------------------------ space
    def polygon3(self, pts, fill="accent", k: float = 0.8, opacity: float = 0.75, edge="muted",
                 width: float = style.CONSTR):
        """A flat polygon in space (a patch of a plane), filled with a light tint and drawn in depth order with the
        other polygons and segments in space."""
        pts = np.asarray(pts, float)
        self._polys3.append(Poly3(pts, {"fill": tint(fill, k), "opacity": opacity}))
        if edge:
            for i in range(len(pts)):
                self.segment3(pts[i], pts[(i + 1) % len(pts)], color=edge, width=width)

    def segment3(self, p, q, color="ink", width: float = style.VECTOR, dash: str = "solid", arrow: bool = False):
        """A segment in space, in depth order with the polygons in space. arrow=True puts a tip at q."""
        self._segs3.append(Seg3(np.asarray(p, float), np.asarray(q, float),
                                {"color": color, "width": width, "dash": dash}, arrow))

    def arrow3(self, p, q, color="ink", width: float = style.VECTOR, label: str | None = None, pos="auto",
               halo: bool = False):
        """An arrow in space from p to q, with an optional label at its tip (on a white box with halo=True)."""
        self.segment3(p, q, color=color, width=width, arrow=True)
        if label:
            self.label(q, label, pos=pos, color=color, halo=halo)

    def axes3(self, length=1.0, labels=("x", "y", "z"), origin=(0, 0, 0), color="muted"):
        o = np.asarray(origin, float)
        L = length if isinstance(length, (tuple, list)) else (length,) * 3
        for k in range(3):
            e = np.zeros(3)
            e[k] = L[k]
            self.arrow3(o, o + e, color=color, width=style.AXIS, label=labels[k] if labels else None)

    # ------------------------------------------------------------------------------------------ escape hatch
    def raw(self, tikz: str, layer: int = MAIN):
        """TikZ code in page coordinates (centimetres from the lower left of the panel)."""
        self._add(layer, "raw", code=tikz)

    # ------------------------------------------------------------------------------------------ output
    def _space(self):
        """Turn the polygons and segments in space into page items, in depth order."""
        if not (self._polys3 or self._segs3):
            return []
        if self.camera is None:
            self.camera = Camera()
        out = []
        for it in order(self._polys3, self._segs3, self.camera):
            if isinstance(it, Poly3):
                out.append(dict(layer=FILL, kind="path", pts=self.camera.project(it.pts), color=None,
                                width=0.0, dash="solid", closed=True, fill=it.style["fill"],
                                opacity=it.style["opacity"], arrow="", smooth=False, z=True))
            else:
                s = it.style
                out.append(dict(layer=FILL, kind="path", pts=self.camera.project(np.array([it.p, it.q])),
                                color=s["color"], width=s["width"], dash=s["dash"], closed=False, fill=None,
                                opacity=None, arrow="->" if it.tip else "", smooth=False, z=True))
        return out

    def all_items(self) -> list[dict]:
        items = [it for it in self.items if it["kind"] != "raw" or True]
        space = self._space()
        # the space items keep their depth order inside the fill layer, after the 2D fills
        return sorted(items, key=lambda it: it["layer"]) if not space else _merge(items, space)

    def bbox(self, items=None) -> tuple[float, float, float, float]:
        if self.window:
            return self.window
        xs, ys = [], []
        for it in items if items is not None else self.all_items():
            if it["kind"] == "path":
                xs += list(it["pts"][:, 0])
                ys += list(it["pts"][:, 1])
            elif it["kind"] in ("dot", "label", "angle", "right", "tick"):
                p = it["p"] if "p" in it else it["v"]
                xs.append(p[0])
                ys.append(p[1])
            elif it["kind"] == "scatter":
                xs += list(it["pts"][:, 0])
                ys += list(it["pts"][:, 1])
            elif it["kind"] in ("brace", "hash"):
                xs += [it["p"][0], it["q"][0]]
                ys += [it["p"][1], it["q"][1]]
        if not xs:
            return (0.0, 1.0, 0.0, 1.0)
        return (min(xs), max(xs), min(ys), max(ys))

    def scale_for(self, width: float, height: float) -> tuple[float, float]:
        """The scales (cm per unit) that fit the drawing, with its labels, into width x height inches."""
        items = self.all_items()
        x0, x1, y0, y1 = self.bbox(items)
        dx, dy = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
        W, H = (width - 2 * self.pad) * CM, (height - 2 * self.pad) * CM
        sx, sy = W / dx, H / dy
        if self.aspect == "equal":
            sx = sy = min(sx, sy)
        # the labels stick out of the box of the shapes: measure how far, and fit again
        for _ in range(2):
            ex = _overhang(items, (x0, x1, y0, y1), sx, sy)
            W2, H2 = max(W - ex[0] - ex[1], 0.3 * W), max(H - ex[2] - ex[3], 0.3 * H)
            sx2, sy2 = W2 / dx, H2 / dy
            if self.aspect == "equal":
                sx2 = sy2 = min(sx2, sy2)
            sx, sy = min(sx, sx2) if self.aspect == "equal" else sx2, min(sy, sy2) if self.aspect == "equal" else sy2
        return sx, sy

    def used(self, width: float, height: float, scale: tuple[float, float] | None = None) -> tuple[float, float]:
        """The width and height (inches) that the drawing and its labels take at this scale."""
        items = self.all_items()
        x0, x1, y0, y1 = self.bbox(items)
        sx, sy = scale or self.scale_for(width, height)
        ex = _overhang(items, (x0, x1, y0, y1), sx, sy)
        return ((x1 - x0) * sx + ex[0] + ex[1]) / CM, ((y1 - y0) * sy + ex[2] + ex[3]) / CM

    def picture(self, width: float, height: float) -> str:
        """The whole tikzpicture of this one canvas, for an old-style tikz() function."""
        return render([self], width, height)

    def tikz(self, width: float, height: float, scale: tuple[float, float] | None = None) -> str:
        """The TikZ body (no tikzpicture environment), at width x height inches, with the lower left at (0, 0)."""
        items = self.all_items()
        x0, x1, y0, y1 = self.bbox(items)
        sx, sy = scale or self.scale_for(width, height)
        ex = _overhang(items, (x0, x1, y0, y1), sx, sy)
        W, H = width * CM, height * CM
        used_w = (x1 - x0) * sx + ex[0] + ex[1]
        used_h = (y1 - y0) * sy + ex[2] + ex[3]
        ox = (W - used_w) / 2 + ex[0]
        oy = (H - used_h) / 2 + ex[2]

        def T(p) -> np.ndarray:
            return np.array([ox + (p[0] - x0) * sx, oy + (p[1] - y0) * sy])

        return _write(items, T, self.window and (T((x0, y0)), T((x1, y1))))


# ------------------------------------------------------------------------------------------------ helpers
def _range(a: float, b: float, step: float) -> list[float]:
    k0, k1 = math.ceil(a / step - 1e-9), math.floor(b / step + 1e-9)
    return [round(k * step, 10) for k in range(k0, k1 + 1)]


def _merge(items: list[dict], space: list[dict]) -> list[dict]:
    """The items sorted by layer, with the items in space after the 2D fills and axes and before the main lines."""
    out = [it for it in items if it["layer"] <= AXES]
    out = sorted(out, key=lambda it: it["layer"]) + space
    return out + sorted([it for it in items if it["layer"] > AXES], key=lambda it: it["layer"])


def _dir(name_or_angle):
    if isinstance(name_or_angle, (int, float)):
        a = math.radians(name_or_angle)
        return math.cos(a), math.sin(a)
    a = NAMED.get(name_or_angle)
    if a is None:
        return 0.0, 0.0
    a = math.radians(a)
    return math.cos(a), math.sin(a)


def _anchor(dx: float, dy: float) -> str:
    """The anchor of a node that sits in the direction (dx, dy) from its point."""
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return "center"
    a = math.degrees(math.atan2(-dy, -dx)) % 360
    names = ["east", "north east", "north", "north west", "west", "south west", "south", "south east"]
    return names[int(((a + 22.5) % 360) // 45)]


def _label_box(p, dx, dy, gap_cm, w, h):
    """The box (x0, y0, x1, y1) of a label of size w x h put in the direction (dx, dy) from p."""
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return (p[0] - w / 2, p[1] - h / 2, p[0] + w / 2, p[1] + h / 2)
    n = math.hypot(dx, dy)
    ax = 0 if abs(dx / n) < 0.38 else (1 if dx > 0 else -1)
    ay = 0 if abs(dy / n) < 0.38 else (1 if dy > 0 else -1)
    cx = p[0] + gap_cm * dx / n + ax * w / 2
    cy = p[1] + gap_cm * dy / n + ay * h / 2
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _overhang(items, box, sx, sy) -> tuple[float, float, float, float]:
    """How far (cm) the labels reach past the box of the shapes: left, right, bottom, top."""
    x0, x1, y0, y1 = box
    L = R = B = Tp = 0.0
    for it in items:
        if it["kind"] not in ("label", "brace", "angle"):
            continue
        if it["kind"] == "label":
            p = np.array([(it["p"][0] - x0) * sx, (it["p"][1] - y0) * sy])
            w, h = it["box"] or text_size(it["text"], it["size"])
            pos = it["pos"]
            if pos == "auto":    # the worst case of the places a label can take
                bx = (p[0] - w - 0.1, p[1] - h - 0.1, p[0] + w + 0.1, p[1] + h + 0.1)
                bx = (min(bx[0], p[0]), bx[1], bx[2], bx[3])
                bx = (p[0] - 0.05, p[1] - 0.05, p[0] + w + 0.1, p[1] + h + 0.1)
            else:
                dx, dy = _dir(pos)
                bx = _label_box(p, dx, dy, it["gap"] * PT, w, h)
        elif it["kind"] == "brace":
            p = np.array([(it["p"][0] - x0) * sx, (it["p"][1] - y0) * sy])
            q = np.array([(it["q"][0] - x0) * sx, (it["q"][1] - y0) * sy])
            d = q - p
            nrm = np.array([-d[1], d[0]]) / (np.linalg.norm(d) or 1)
            m = (p + q) / 2 + nrm * (it["amp"] + 3) * PT
            w, h = text_size(it["text"], it.get("size", "small")) if it["text"] else (0, 0)
            bx = _label_box(m, nrm[0], nrm[1], 1.5 * PT, w, h)
        else:
            continue
        W, H = (x1 - x0) * sx, (y1 - y0) * sy
        L, R = max(L, -bx[0]), max(R, bx[2] - W)
        B, Tp = max(B, -bx[1]), max(Tp, bx[3] - H)
    return L, R, B, Tp


def _seg_box_dist(a, b, box) -> float:
    """The distance from the segment ab to the box (0 when they meet)."""
    x0, y0, x1, y1 = box
    if _seg_hits_box(a, b, box):
        return 0.0
    def pd(p):
        dx = max(x0 - p[0], 0, p[0] - x1)
        dy = max(y0 - p[1], 0, p[1] - y1)
        return math.hypot(dx, dy)

    def ps(p):
        d = b - a
        L = d @ d
        t = 0.0 if L < 1e-18 else max(0.0, min(1.0, ((p - a) @ d) / L))
        return float(np.linalg.norm(a + t * d - p))
    corners = [np.array(c) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return min(pd(a), pd(b), *(ps(c) for c in corners))


def _seg_hits_box(a, b, box) -> bool:
    x0, y0, x1, y1 = box
    t0, t1 = 0.0, 1.0
    d = b - a
    for p, q, lo, hi in ((a[0], d[0], x0, x1), (a[1], d[1], y0, y1)):
        if abs(q) < 1e-12:
            if p < lo or p > hi:
                return False
            continue
        u, v = (lo - p) / q, (hi - p) / q
        t0, t1 = max(t0, min(u, v)), min(t1, max(u, v))
        if t0 > t1:
            return False
    return True


def _boxes_meet(a, b, m: float = 0.0) -> bool:
    return not (a[2] + m < b[0] or b[2] + m < a[0] or a[3] + m < b[1] or b[3] + m < a[1])


def _place(it, T, segs, dots, placed, frame):
    """The best of the eight places for an automatic label: far from the lines, the dots and the other labels."""
    p = T(it["p"])
    w, h = it["box"] or text_size(it["text"], it["size"])
    g = it["gap"] * PT
    best = None
    for rank, (a, _) in enumerate(PLACES):
        dx, dy = math.cos(math.radians(a)), math.sin(math.radians(a))
        box = _label_box(p, dx, dy, g, w, h)
        clear = min([_seg_box_dist(s, t, box) for s, t in segs] or [1.0])
        cost = -min(clear, 0.18) * 10 + 0.012 * rank
        if clear <= 1e-9:
            cost += 2.0 + sum(1 for s, t in segs if _seg_hits_box(s, t, box)) * 0.5
        for q, r in dots:
            if np.linalg.norm(q - p) > 1e-6 and _boxes_meet(box, (q[0] - r, q[1] - r, q[0] + r, q[1] + r)):
                cost += 3.0
        for o in placed:
            if _boxes_meet(box, o, 0.04):
                cost += 6.0
        if frame and (box[0] < frame[0] or box[2] > frame[2] or box[1] < frame[1] or box[3] > frame[3]):
            cost += 1.0
        if best is None or cost < best[0]:
            best = (cost, a, box)
    return best[1], best[2]


def _opts(it) -> str:
    o = []
    if it["color"] is not None:
        o.append(f"draw={tc(it['color'])}")
        o.append(f"line width={fmt(it['width'], 2)}pt")
        if DASH.get(it["dash"], it["dash"]):
            o.append(DASH.get(it["dash"], it["dash"]))
        if it["arrow"]:
            t = tip(it["width"])
            o.append({"->": f"-{{{t}}}", "<-": f"{{{t}}}-", "<->": f"{{{t}}}-{{{t}}}"}[it["arrow"]])
    else:
        o.append("draw=none")
    if it["fill"] is not None:
        o.append(f"fill={tc(it['fill'])}")
        if it["opacity"] is not None and it["opacity"] < 1:
            o.append(f"fill opacity={fmt(it['opacity'], 2)}")
    return ",".join(o)


def _c(p) -> str:
    return f"({fmt(p[0])},{fmt(p[1])})"


def _write(items, T, clip) -> str:
    out: list[str] = []
    segs: list[tuple[np.ndarray, np.ndarray]] = []
    dots: list[tuple[np.ndarray, float]] = []
    clipped = [] if clip else None
    for it in items:
        k = it["kind"]
        line = None
        if k == "path":
            pts = [T(p) for p in it["pts"]]
            if it["color"] is not None:
                segs += list(zip(pts[:-1], pts[1:], strict=True))
                if it["closed"]:
                    segs.append((pts[-1], pts[0]))
            if it.get("circle"):
                c, r = it["circle"]
                o = T(c)
                rx, ry = np.linalg.norm(T(c + (r, 0)) - o), np.linalg.norm(T(c + (0, r)) - o)
                shape = (f"circle ({fmt(rx)})" if abs(rx - ry) < 1e-6 else
                         f"ellipse [x radius={fmt(rx)}, y radius={fmt(ry)}]")
                line = f"\\path[{_opts(it)}] {_c(o)} {shape};"
            elif it["smooth"]:
                body = "plot[smooth] coordinates {" + " ".join(_c(p) for p in pts) + "}"
                line = f"\\path[{_opts(it)}] {body};"
            else:
                body = " -- ".join(_c(p) for p in pts)
                line = f"\\path[{_opts(it)}] {body}{' -- cycle' if it['closed'] else ''};"
        elif k == "dot":
            p = T(it["p"])
            dots.append((p, it["r"] * PT))
            if it["hollow"]:
                line = (f"\\path[draw={tc(it['color'])},fill=white,line width=0.6pt] {_c(p)} "
                        f"circle ({fmt(it['r'], 2)}pt);")
            else:
                line = f"\\fill[{tc(it['color'])}] {_c(p)} circle ({fmt(it['r'], 2)}pt);"
        elif k == "scatter":
            ps = [T(p) for p in it["pts"]]
            dots += [(p, it["r"] * PT) for p in ps]
            o = f"{tc(it['color'])},line width={fmt(2 * it['r'], 2)}pt,line cap=round"
            line = "\n".join(f"\\draw[{o}] " + " ".join(f"{_c(p)} -- ++(0,0)" for p in ps[i:i + SCATTER]) + ";"
                              for i in range(0, len(ps), SCATTER))
        elif k == "angle":
            v, a, b = T(it["v"]), T(it["a"]), T(it["b"])
            t0 = math.degrees(math.atan2(*(a - v)[::-1]))
            t1 = math.degrees(math.atan2(*(b - v)[::-1]))
            while t1 < t0:
                t1 += 360
            r = it["r"] * PT
            arc = [v + r * np.array([math.cos(math.radians(t)), math.sin(math.radians(t))])
                   for t in np.linspace(t0, t1, 24)]
            if it["fill"]:
                out.append(f"\\fill[{tint(it['color'], 0.75)}] {_c(v)} -- " + " -- ".join(_c(p) for p in arc)
                           + " -- cycle;")
            line = (f"\\draw[{tc(it['color'])},line width={fmt(it['width'], 2)}pt] "
                    + " -- ".join(_c(p) for p in arc) + ";")
            if it["label"]:
                mid = math.radians((t0 + t1) / 2)
                d = np.array([math.cos(mid), math.sin(mid)])
                lab = f"${it['label']}$" if not it["label"].startswith("$") else it["label"]
                anchor = _anchor(*d)
                q = v + d * (r + 1.8 * PT)
                halo = "".join("," + h for h in HALO) if it.get("halo") else ""
                out.append(f"\\node[anchor={anchor},inner sep=1pt,font=\\small,text={tc(it['color'])}{halo}] "
                           f"at {_c(q)} {{{lab}}};")
        elif k == "right":
            v, a, b = T(it["v"]), T(it["a"]), T(it["b"])
            s = it["s"] * PT
            u = (a - v) / np.linalg.norm(a - v)
            w = (b - v) / np.linalg.norm(b - v)
            line = (f"\\draw[{tc(it['color'])},line width={fmt(it['width'], 2)}pt] {_c(v + s * u)} -- "
                    f"{_c(v + s * u + s * w)} -- {_c(v + s * w)};")
        elif k == "tick":
            p = T(it["p"])
            d = it["d"] / np.linalg.norm(it["d"]) * it["length"] / 2 * PT
            line = (f"\\draw[{tc(it['color'])},line width={fmt(it['width'], 2)}pt] {_c(p - d)} -- {_c(p + d)};")
        elif k == "hash":
            p, q = T(it["p"]), T(it["q"])
            m, d = (p + q) / 2, (q - p) / np.linalg.norm(q - p)
            nrm = np.array([-d[1], d[0]])
            parts = []
            for i in range(it["n"]):
                c = m + d * (i - (it["n"] - 1) / 2) * 2.2 * PT
                parts.append(f"{_c(c - nrm * 3 * PT)} -- {_c(c + nrm * 3 * PT)}")
            line = f"\\draw[{tc(it['color'])},line width=0.6pt] " + " ".join(parts) + ";"
        elif k == "brace":
            p, q = T(it["p"]), T(it["q"])
            d = q - p
            nrm = np.array([-d[1], d[0]]) / np.linalg.norm(d)
            line = (f"\\draw[{tc(it['color'])},line width=0.6pt,decorate,decoration={{brace,amplitude="
                    f"{fmt(it['amp'], 2)}pt}}] {_c(p)} -- {_c(q)};")
            if it["text"]:
                m = (p + q) / 2 + nrm * (it["amp"] + 2.2) * PT
                font = it.get("size", "small")
                o = [f"anchor={_anchor(*nrm)}", "inner sep=1pt", f"font=\\{font}"] + (HALO if it.get("halo") else [])
                out.append(f"\\node[{','.join(o)}] at {_c(m)} {{{it['text']}}};")
        elif k == "label":
            continue
        elif k == "raw":
            line = it["code"]
        if line:
            if clipped is not None and it["layer"] in (BACK, FILL, AXES, MAIN) and k in ("path", "angle"):
                clipped.append(line)
            else:
                out.append(line)
    # the labels last, each placed against everything drawn and the labels before it
    frame = None
    if clip:
        (fx0, fy0), (fx1, fy1) = clip
        frame = (fx0 - 0.3, fy0 - 0.3, fx1 + 0.3, fy1 + 0.3)
    placed: list[tuple] = []
    labels = []
    for it in items:
        if it["kind"] != "label":
            continue
        p = T(it["p"])
        w, h = it["box"] or text_size(it["text"], it["size"])
        if it["pos"] == "auto":
            a, box = _place(it, T, segs, dots, placed, frame)
            dx, dy = math.cos(math.radians(a)), math.sin(math.radians(a))
        else:
            dx, dy = _dir(it["pos"])
            box = _label_box(p, dx, dy, it["gap"] * PT, w, h)
        placed.append(box)
        n = math.hypot(dx, dy)
        q = p if n < 1e-9 else p + np.array([dx, dy]) / n * it["gap"] * PT
        anchor = _anchor(dx, dy)
        o = [f"anchor={anchor}", "inner sep=1.5pt", f"font=\\{it['size']}", f"text={tc(it['color'])}"]
        if it["halo"]:
            o += HALO
        labels.append(f"\\node[{','.join(o)}] at {_c(q)} {{{it['text']}}};")
    head = []
    if clipped:
        (fx0, fy0), (fx1, fy1) = clip
        head = [f"\\begin{{scope}}\\clip {_c((fx0 - 0.02, fy0 - 0.02))} rectangle {_c((fx1 + 0.02, fy1 + 0.02))};",
                *clipped, "\\end{scope}"]
    return "\n".join(head + out + labels)


# ------------------------------------------------------------------------------------------------ panels
def render(canvases: list[Canvas], width: float, height: float, cols: int | None = None, captions: bool | None = None,
           share: bool = True, gap: float = 0.2, ratios: tuple[float, ...] | None = None) -> str:
    """A tikzpicture with the canvases as panels in a grid (one row unless cols is given), and the captions (a),
    (b), ... under the panels. With share=True all panels use the same scale, so that a sequence of steps keeps its
    size from panel to panel. ratios gives the widths of the columns, as (3, 1) for a first column three times as
    wide as the second. The panels of a row are centred on the tallest one, and the captions of a row are on one
    line just under it."""
    n = len(canvases)
    cols = cols or n
    rows = math.ceil(n / cols)
    captions = n > 1 if captions is None else captions
    caph = 0.24 if captions else 0.0
    ratios = tuple(ratios or (1,) * cols)
    if len(ratios) != cols:
        raise ValueError(f"ratios has {len(ratios)} widths for {cols} columns")
    ws = [(width - gap * (cols - 1)) * q / sum(ratios) for q in ratios]
    xs = [sum(ws[:k]) + gap * k for k in range(cols)]
    h = (height - (gap * 0.6 + caph) * (rows - 1)) / rows - caph
    scales = [c.scale_for(ws[i % cols], h) for i, c in enumerate(canvases)]
    if share and n > 1 and all(c.aspect == "equal" for c in canvases):
        s = min(sx for sx, _ in scales)
        scales = [(s, s)] * n
    used = [c.used(ws[i % cols], h, scales[i]) for i, c in enumerate(canvases)]
    heights = [max(used[i][1] for i in range(r * cols, min(n, (r + 1) * cols))) for r in range(rows)]
    parts = ["\\begin{tikzpicture}"]
    top = 0.0
    for r in range(rows):
        rh = heights[r]
        y = -(top + rh + caph)            # the bottom of the captions of the row, in inches
        for k in range(cols):
            i = r * cols + k
            if i >= n:
                break
            c = canvases[i]
            x, w = xs[k], ws[k]
            parts.append(f"\\begin{{scope}}[shift={{({fmt(x * CM)},{fmt((y + caph) * CM)})}}]")
            parts.append(c.tikz(w, rh, scales[i]))
            parts.append("\\end{scope}")
            if captions:
                letter = f"({'abcdefghijklmnopqrstuvwxyz'[i]})"
                text = f"{letter}~{c.caption}" if c.caption else letter
                parts.append(f"\\node[font=\\small,anchor=base,text=ink] at ({fmt((x + w / 2) * CM)},"
                             f"{fmt((y + 0.06) * CM)}) {{{text}}};")
        top += rh + caph + gap * 0.6
    parts.append("\\end{tikzpicture}")
    return "\n".join(parts)
