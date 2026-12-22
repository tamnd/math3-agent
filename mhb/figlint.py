"""mhb figlint: find layout faults in the SVG pictures of figs/, for a writer to look at first.

Each picture of the handbook is the output of pdftocairo: the drawing is a list of <path> elements, and the text is
a list of <use> elements that place glyph outlines (<g id="glyph-..."> in <defs>). figlint splits the two:

- the drawing, with the text taken out, is rendered by rsvg-convert (or cairosvg) on a canvas a margin larger than
  the viewBox, with the clips at the page edge moved out, so that a drawing that runs past the edge shows;
- each glyph is rasterized here from its outline, at the same scale, and the glyphs are grouped into labels: a label
  is a run of glyphs, in the order of the file, where each glyph starts near the end of the one before.

Then it measures, in square points (pt^2) of the picture:

- ``text-drawing``: the ink of a label, grown by GROW, on the drawing pixels that differ from the background of the
  label. The background is the most common colour of the drawing round the label, so a label on a tinted region or
  on a white box (a halo) is clean, and a line, a curve, an arrow, a point or a region edge under the label counts.
- ``text-text``: the ink of two labels, each grown by GROW, that overlap: the two labels touch or cover each other.
- ``outside``: ink of the drawing or of a label outside the viewBox (beyond EDGE), which the picture cuts off.
- ``fill-axis``: a fill drawn after an axis, that hides a part of it. An axis is a long dark straight line, level or
  upright, at most AXIS_W wide, at least AXIS_MIN of the width or height of the picture; figlint draws it again on top
  and measures the length of the axis where it changes to the colour of a later fill, in runs of at least RUN pt, and
  the drawing SIDE pt away on both sides has one colour that is not white. So a region that only ends at the axis (a
  bar on it, with its ticks below), a curve or a point on the axis (a round fill at most DOT pt wide, as TikZ draws
  a dot: four curves), a fill over an end of the line (a node at the end of an edge of a graph) and a white fill (a
  halo, a hollow point) do not count. Its score is that length in pt, not
  an area.

A fault is reported when its score is above the limit of its kind (LIMIT). The score of a fault is its area in pt^2
(its length in pt for fill-axis); the score of a picture is the sum of its faults. The location is the box of the
fault in the coordinates of the viewBox (pt, y down), so a writer can find the label in a PNG of the picture.
"""

from __future__ import annotations

import copy
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass

import numpy as np

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)

SCALE = 4.0         # pixels per pt
MARGIN = 12.0       # pt of canvas round the viewBox, to see what runs outside
GROW = 0.5          # pt by which a label grows before it is compared: closer than this counts as touching
NEAR = 1.25         # pt: drawing between GROW and NEAR from a label counts at the weight NEAR_WEIGHT (crowding)
NEAR_WEIGHT = 0.25
EDGE = 0.75         # pt outside the viewBox that does not count (line caps, antialiasing)
INK = 80            # the least difference of a channel (0 to 255) from the background that counts as drawn
CHAIN = 2.6         # pt: two glyphs this close, and at most WINDOW apart in the file, are in one label
WINDOW = 16
# the score above which a fault is reported: an area in pt^2, but a length in pt for fill-axis
LIMIT = {"text-drawing": 0.6, "text-text": 0.3, "outside": 2.0, "fill-axis": 3.0}
CELLS = 40          # a picture with this many filled cells with a thin outline has a mesh
CELL_W = 0.8        # pt: the outline of a cell of a mesh is at most this wide, a line of it at most half that
STYLE = 10          # an outline style of this many cells of a mesh is the texture of the mesh
AXIS_W = 1.2        # pt: an axis is a line at most this wide (a thick bar of a drawing is not an axis)
AXIS_MIN = 0.25     # an axis is at least this part of the width (or height) of the picture
PAPER = 245         # a pixel with each channel at least this is white paper (or a halo)
HUE = 16            # the most difference of a channel between the two sides of an axis under one fill
PIECE = 0.3         # pt: the pieces of one sign share a centre line or an edge to this much
BAR = 1.0           # pt: the thickness of the bar of an arrow or the repeated piece of a bracket at most
END = 1.0           # pt: a fill over the end of a line (a node at the end of an edge) does not hide an axis
RUN = 6.0           # pt: the shortest piece of an axis under a fill that counts (a point on an axis does not)
DOT = 12.0          # pt: a round fill at most this wide is a point, and a point on an axis does not hide it
SIDE = 1.5          # pt: a fill hides an axis where the drawing this far on both sides of it has its colour
RULE = 1.0          # pt: a short level line thinner than this, over glyphs of its colour, is a TeX rule


@dataclass
class Fault:
    kind: str           # text-drawing, text-text, outside or fill-axis
    score: float        # the area of the fault in pt^2 (the length in pt for fill-axis)
    x: float            # the box of the fault, in pt of the viewBox, y down
    y: float
    w: float
    h: float

    def where(self) -> str:
        return f"{self.x:.1f},{self.y:.1f} {self.w:.1f}x{self.h:.1f}"

    def unit(self) -> str:
        return "pt" if self.kind == "fill-axis" else "pt^2"


# ---------------------------------------------------------------- outlines

_TOKEN = re.compile(r"[MLHVCQZmlhvcqz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")


def contours(d: str, steps: int = 6) -> list[list[tuple[float, float]]]:
    """The closed polygons of an SVG path (absolute M, L, H, V, C, Q, Z, as pdftocairo writes them), with each
    curve cut into `steps` lines."""
    out: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    toks = _TOKEN.findall(d)
    i, cmd = 0, "M"
    x = y = 0.0

    def num() -> float:
        nonlocal i
        i += 1
        return float(toks[i - 1])

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if len(cur) > 2:
                    out.append(cur)
                cur = []
                continue
        if cmd in "Mm":
            if len(cur) > 2:
                out.append(cur)
            x, y = num(), num()
            cur = [(x, y)]
            cmd = "L"
        elif cmd in "Ll":
            x, y = num(), num()
            cur.append((x, y))
        elif cmd in "Hh":
            x = num()
            cur.append((x, y))
        elif cmd in "Vv":
            y = num()
            cur.append((x, y))
        elif cmd in "Cc":
            x1, y1, x2, y2, x3, y3 = (num() for _ in range(6))
            for k in range(1, steps + 1):
                t = k / steps
                u = 1 - t
                cur.append((u**3 * x + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                            u**3 * y + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3))
            x, y = x3, y3
        elif cmd in "Qq":
            x1, y1, x2, y2 = (num() for _ in range(4))
            for k in range(1, steps + 1):
                t = k / steps
                u = 1 - t
                cur.append((u * u * x + 2 * u * t * x1 + t * t * x2, u * u * y + 2 * u * t * y1 + t * t * y2))
            x, y = x2, y2
        else:
            i += 1      # a command figlint does not know: skip its number
    if len(cur) > 2:
        out.append(cur)
    return out


def _area(c) -> float:
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1], strict=True))


@dataclass
class Glyph:
    x0: float           # the box of the outline, in pt of the viewBox
    y0: float
    x1: float
    y1: float
    mask: np.ndarray    # bool, the pixels of the box at SCALE, from (floor(x0*S), floor(y0*S))
    ox: int             # the pixel of mask[0, 0] on the canvas (with the margin)
    oy: int
    fill: str


def raster(polys, ox: float, oy: float, scale: float):
    """The pixels of a glyph outline placed at (ox, oy), with the nonzero rule as TeX fonts need it: the contours
    that turn like the biggest one fill, the others cut holes. Returns (mask, px, py) or None."""
    from PIL import Image, ImageDraw
    if not polys:
        return None
    pts = [[((px + ox) * scale, (py + oy) * scale) for px, py in c] for c in polys]
    xs = [p[0] for c in pts for p in c]
    ys = [p[1] for c in pts for p in c]
    px, py = math.floor(min(xs)), math.floor(min(ys))
    w, h = math.ceil(max(xs)) - px + 1, math.ceil(max(ys)) - py + 1
    if w <= 0 or h <= 0 or w * h > 4_000_000:
        return None
    areas = [_area(c) for c in pts]
    sign = 1 if areas[max(range(len(areas)), key=lambda k: abs(areas[k]))] >= 0 else -1
    fill, hole = Image.new("1", (w, h), 0), Image.new("1", (w, h), 0)
    df, dh = ImageDraw.Draw(fill), ImageDraw.Draw(hole)
    for c, a in zip(pts, areas, strict=True):
        q = [(x - px, y - py) for x, y in c]
        (df if a * sign >= 0 else dh).polygon(q, fill=1)
    m = np.array(fill, dtype=bool) & ~np.array(hole, dtype=bool)
    return m, px, py


# ---------------------------------------------------------------- the picture

def _href(e) -> str:
    return e.get(f"{{{XLINK}}}href") or e.get("href") or ""


def _fill_of(parents, e) -> str:
    while e is not None:
        f = e.get("fill")
        if f:
            return f
        e = parents.get(e)
    return "#000000"


def _rgb(c: str) -> tuple[int, int, int]:
    c = c.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    if re.fullmatch(r"#[0-9a-fA-F]{3}", c):
        return tuple(int(ch * 2, 16) for ch in c[1:])
    m = re.fullmatch(r"rgb\(\s*([\d.]+)%?,\s*([\d.]+)%?,\s*([\d.]+)%?\s*\)", c)
    if m:
        v = [float(g) for g in m.groups()]
        return tuple(int(round(x * 2.55)) if "%" in c else int(x) for x in v)
    return {"white": (255, 255, 255), "black": (0, 0, 0)}.get(c, (0, 0, 0))


_RECT = re.compile(r"^\s*M ([-\d.e]+) ([-\d.e]+) L ([-\d.e]+) ([-\d.e]+) L ([-\d.e]+) ([-\d.e]+) "
                   r"L ([-\d.e]+) ([-\d.e]+) Z(?: M [-\d.e]+ [-\d.e]+)?\s*$")


def _rect(d: str):
    """The box (x0, y0, x1, y1) of a path that is an axis-parallel rectangle, else None."""
    m = _RECT.match(d)
    if not m:
        return None
    v = [float(g) for g in m.groups()]
    xs, ys = v[0::2], v[1::2]
    if len(set(round(x, 2) for x in xs)) > 2 or len(set(round(y, 2) for y in ys)) > 2:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _line(p, parents=None):
    """The ends (ax, ay, bx, by) in the viewBox of a path that is one straight segment, else None. Only one transform
    counts, of the path or of the nearest group that sets it (compact_svg moves it to a group): pdftocairo puts no
    transform on the groups round a line."""
    m = re.fullmatch(r"\s*M ([-\d.e]+) ([-\d.e]+) L ([-\d.e]+) ([-\d.e]+)\s*", p.get("d", ""))
    if not m:
        return None
    ax, ay, bx, by = (float(v) for v in m.groups())
    t = _attr(parents or {}, p, "transform")
    if t:
        tm = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", t)
        if not tm:
            return None
        a, b, c, d, e, f = (float(v) for v in tm.group(1).replace(",", " ").split())
        ax, ay, bx, by = a * ax + c * ay + e, b * ax + d * ay + f, a * bx + c * by + e, b * bx + d * by + f
    return ax, ay, bx, by


_DOT = re.compile(r"\s*M [-\d.e]+ [-\d.e]+(?: C(?: [-\d.e]+){6}){4} Z(?: M [-\d.e]+ [-\d.e]+)?\s*")


def _dot(p, parents=None):
    """The centre and radius (x, y, r) in the viewBox of a path that is a round dot, as TikZ draws a filled circle
    (four curves), at most DOT wide; else None. The transform counts as in _line."""
    d = p.get("d", "")
    if not _DOT.fullmatch(d):
        return None
    v = [float(x) for x in re.findall(r"-?[\d.]+(?:e-?\d+)?", d.split("Z")[0])]
    xs, ys = v[0::2], v[1::2]
    t = _attr(parents or {}, p, "transform")
    if t:
        tm = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", t)
        if not tm:
            return None
        a, b, c, e, f, g = (float(x) for x in tm.group(1).replace(",", " ").split())
        xs, ys = ([a * x + c * y + f for x, y in zip(xs, ys, strict=True)],
                  [b * x + e * y + g for x, y in zip(xs, ys, strict=True)])
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if not 0 < w <= DOT or abs(w - h) > 0.1 * w:
        return None
    return (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, w / 2


def _runs(a: np.ndarray, n: int, end: int = 0) -> np.ndarray:
    """a (bool, 1D) with only its runs of True of length at least n that keep `end` away from each end of a."""
    out = np.zeros_like(a)
    d = np.diff(np.concatenate(([0], a.astype(np.int8), [0])))
    for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0], strict=True):
        if e - s >= n and s > end and e < len(a) - end:
            out[s:e] = True
    return out


def _attr(parents, e, name: str) -> str:
    """The value of a presentation attribute of e, from e or the nearest group round it that sets it."""
    while e is not None:
        v = e.get(name)
        if v is not None:
            return v
        e = parents.get(e)
    return ""


class Picture:
    """An SVG of pdftocairo, read into its glyphs and its drawing."""

    def __init__(self, svg: str, scale: float = SCALE):
        self.scale = scale
        self._cells = None
        self.root = ET.fromstring(svg)
        vb = self.root.get("viewBox")
        if vb:
            self.vb = [float(v) for v in vb.replace(",", " ").split()]
        else:
            w = float(re.sub(r"[a-z]+$", "", self.root.get("width", "100")))
            h = float(re.sub(r"[a-z]+$", "", self.root.get("height", "100")))
            self.vb = [0.0, 0.0, w, h]
        self.parents = {c: p for p in self.root.iter() for c in p}
        outlines = {}
        for g in self.root.iter(f"{{{SVG}}}g"):
            gid = g.get("id") or ""
            if gid.startswith("glyph"):
                outlines[gid] = [c for p in g.iter(f"{{{SVG}}}path") for c in contours(p.get("d", ""))]
        self.uses = [u for u in self.root.iter(f"{{{SVG}}}use") if _href(u).lstrip("#") in outlines]
        mx, my = self.vb[0] - MARGIN, self.vb[1] - MARGIN
        self.width = int(round((self.vb[2] + 2 * MARGIN) * scale))
        self.height = int(round((self.vb[3] + 2 * MARGIN) * scale))
        self.glyphs: list[Glyph] = []
        # a glyph drawn again at the same place (a label drawn twice) covers itself: keep the last, which is on top
        last = {(_href(u), u.get("x"), u.get("y")): i for i, u in enumerate(self.uses)}
        for i, u in enumerate(self.uses):
            if last[(_href(u), u.get("x"), u.get("y"))] != i:
                continue
            polys = outlines[_href(u).lstrip("#")]
            ux, uy = float(u.get("x", 0)), float(u.get("y", 0))
            r = raster(polys, ux - mx, uy - my, scale)
            if r is None or not r[0].any():
                continue
            m, px, py = r
            xs = [x for c in polys for x, _ in c]
            ys = [y for c in polys for _, y in c]
            self.glyphs.append(Glyph(min(xs) + ux, min(ys) + uy, max(xs) + ux, max(ys) + uy, m, px, py,
                                     _fill_of(self.parents, u)))

    def to_px(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.vb[0] + MARGIN) * self.scale, (y - self.vb[1] + MARGIN) * self.scale

    def to_pt(self, px: float, py: float) -> tuple[float, float]:
        return px / self.scale + self.vb[0] - MARGIN, py / self.scale + self.vb[1] - MARGIN

    def drawing_svg(self, top=None, smooth: bool = False) -> str:
        """The picture without its text, on the canvas with the margin, with the clips at the page edge moved out
        to the canvas edge, and without the TeX rules (fraction bars, roots) that belong to the labels. `top`, a
        path of the picture, is drawn again at the end, over everything (in the groups round it, with no clip).
        With smooth, the outline of each cell of a mesh (cells()) takes the colour of the cell, and its lines go."""
        root = copy.deepcopy(self.root)
        parents = {c: p for p in root.iter() for c in p}
        used = {id(u) for u in self.uses}
        old = {id(a): b for a, b in zip(self.root.iter(), root.iter(), strict=True)}
        for u in self.root.iter(f"{{{SVG}}}use"):
            if id(u) in used:
                e = old[id(u)]
                parents[e].remove(e)
        x0, y0, w, h = self.vb
        x1, y1 = x0 + w, y0 + h
        for cp in root.iter(f"{{{SVG}}}clipPath"):
            for p in cp.iter(f"{{{SVG}}}path"):
                r = _rect(p.get("d", ""))
                if r is None:
                    continue
                a, b, c, d = r
                a = x0 - MARGIN if a <= x0 + 1.5 else a
                b = y0 - MARGIN if b <= y0 + 1.5 else b
                c = x1 + MARGIN if c >= x1 - 1.5 else c
                d = y1 + MARGIN if d >= y1 - 1.5 else d
                p.set("d", f"M {a} {b} L {c} {b} L {c} {d} L {a} {d} Z")
        for p in list(self.root.iter(f"{{{SVG}}}path")):   # is_rule reads the groups round the path in self.root
            par = self.parents.get(p)
            if par is not None and par.tag != f"{{{SVG}}}clipPath" and self.is_rule(p):
                parents[old[id(p)]].remove(old[id(p)])
        if smooth and self.cells():
            for p in self.root.iter(f"{{{SVG}}}path"):
                kind = self._texture(p)
                if kind:
                    old[id(p)].set("stroke", _attr(self.parents, p, "fill") if kind == "cell" else "none")
        if top is not None:
            node, up = copy.deepcopy(top), self.parents.get(top)
            while up is not None and up is not self.root:
                g = ET.Element(up.tag, {k: v for k, v in up.attrib.items() if k != "clip-path"})
                g.append(node)
                node, up = g, self.parents.get(up)
            root.append(node)
        root.set("viewBox", f"{x0 - MARGIN} {y0 - MARGIN} {w + 2 * MARGIN} {h + 2 * MARGIN}")
        root.set("width", str(self.width))
        root.set("height", str(self.height))
        return ET.tostring(root, encoding="unicode")

    def cells(self) -> list:
        """The texture of a mesh (a surface in space): the cells, closed paths with a fill and a thin outline, and its
        lines, thin paths with no fill. A picture has a mesh when it has at least CELLS cells; then each outline
        style (colour and width) of at least STYLE cells, and each style of at least CELLS lines, is texture. Else
        none: the outline of a region and a curve are lines of the drawing."""
        if self._cells is None:
            cells, lines = Counter(), Counter()
            for p in self.root.iter(f"{{{SVG}}}path"):
                if any(a.tag in (f"{{{SVG}}}clipPath", f"{{{SVG}}}defs") for a in self._ups(p)):
                    continue
                fill, stroke = _attr(self.parents, p, "fill"), _attr(self.parents, p, "stroke")
                width = float(_attr(self.parents, p, "stroke-width") or 1)
                if stroke in ("", "none") or width > CELL_W:
                    continue
                if fill not in ("", "none") and "Z" in p.get("d", ""):
                    cells[(stroke, width)] += 1
                elif fill == "none" and width <= CELL_W / 2:
                    lines[(stroke, width)] += 1
            self._cells = set()
            if sum(cells.values()) >= CELLS:
                self._cells = {("cell", k) for k, n in cells.items() if n >= STYLE}
                self._cells |= {("line", k) for k, n in lines.items() if n >= CELLS}
        return sorted(self._cells)

    def _texture(self, p) -> str:
        """"cell" or "line" when p is a part of the texture of a mesh (cells()), else ""."""
        if not self._cells:
            return ""
        fill, stroke = _attr(self.parents, p, "fill"), _attr(self.parents, p, "stroke")
        key = (stroke, float(_attr(self.parents, p, "stroke-width") or 1))
        if fill not in ("", "none") and "Z" in p.get("d", "") and ("cell", key) in self._cells:
            return "cell"
        if fill == "none" and ("line", key) in self._cells:
            return "line"
        return ""

    def is_rule(self, p) -> bool:
        """Whether a path is a rule that TeX draws as part of a label: a fraction bar, the bar of a root or an
        overline. pdftocairo writes it as a short level line, thinner than RULE, in the colour of the text, with
        glyphs of that colour just below it that it spans, or (a fraction over a short denominator) just above and
        below it."""
        width = float(_attr(self.parents, p, "stroke-width") or 0)
        if not 0 < width < RULE or _attr(self.parents, p, "fill") not in ("", "none") \
                or _attr(self.parents, p, "stroke-dasharray"):
            return False
        line = _line(p, self.parents)
        if line is None:
            return False
        ax, ay, bx, by = line
        if abs(ay - by) > 0.01:
            return False
        x0, x1, y = min(ax, bx), max(ax, bx), ay
        if not 0 < x1 - x0 < 40:
            return False
        colour = _attr(self.parents, p, "stroke")
        near = [g for g in self.glyphs if g.fill == colour and g.x0 >= x0 - 1.0 and g.x1 <= x1 + 1.0]
        under = [g for g in near if y < g.y0 + 0.5 and g.y0 - y < 5.0]
        if not under:
            return False
        if max(g.x1 for g in under) - min(g.x0 for g in under) >= 0.4 * (x1 - x0):
            return True
        # a fraction with a short denominator: the numerator above and the denominator below span the bar
        over = [g for g in near if g.y1 < y + 0.5 and y - g.y1 < 5.0]
        both = over + under
        return bool(over) and max(g.x1 for g in both) - min(g.x0 for g in both) >= 0.8 * (x1 - x0)

    def axes(self) -> list:
        """The paths that look like axes (a long dark straight line, level or upright, with no dash) and that have an
        opaque fill after them in the file, which can hide them: (path, ends, the colours of the fills after it, the
        round dots (x, y, r) among these fills)."""
        order = [e for e in self.root.iter(f"{{{SVG}}}path")
                 if not any(a.tag in (f"{{{SVG}}}clipPath", f"{{{SVG}}}defs") for a in self._ups(e))]
        filled = [i for i, e in enumerate(order) if _attr(self.parents, e, "fill") not in ("", "none")
                  and float(_attr(self.parents, e, "fill-opacity") or 1) >= 0.9
                  and min(_rgb(_attr(self.parents, e, "fill"))) < PAPER]
        if not filled:
            return []
        out = []
        for i, e in enumerate(order[:filled[-1]]):
            if _attr(self.parents, e, "fill") not in ("none",) or _attr(self.parents, e, "stroke-dasharray"):
                continue
            stroke = _attr(self.parents, e, "stroke")
            if not stroke or stroke == "none" or max(_rgb(stroke)) > 110:
                continue
            if float(_attr(self.parents, e, "stroke-width") or 1) > AXIS_W:
                continue
            line = _line(e, self.parents)
            if line is None:
                continue
            ax, ay, bx, by = line
            w, h = abs(bx - ax), abs(by - ay)
            if (h < 0.5 and w >= AXIS_MIN * self.vb[2]) or (w < 0.5 and h >= AXIS_MIN * self.vb[3]):
                after = [order[j] for j in filled if j > i]
                dots = [d for d in (_dot(f, self.parents) for f in after) if d]
                out.append((e, line, {_rgb(_attr(self.parents, f, "fill")) for f in after}, dots))
        return out

    def _ups(self, e):
        e = self.parents.get(e)
        while e is not None:
            yield e
            e = self.parents.get(e)

    def labels(self) -> list[list[int]]:
        """The glyphs grouped into labels. Two glyphs are in one label when they are at most WINDOW glyphs apart in
        the order of the file and their boxes are within CHAIN pt: TeX writes a formula as one run of glyphs, and
        its scripts, limits, accents and the two rows of a binomial lie close together."""
        up = list(range(len(self.glyphs)))

        def top(i: int) -> int:
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i

        for i, g in enumerate(self.glyphs):
            for j in range(max(0, i - WINDOW), i):
                p = self.glyphs[j]
                if max(g.x0 - p.x1, p.x0 - g.x1) <= CHAIN and max(g.y0 - p.y1, p.y0 - g.y1) <= CHAIN:
                    up[top(i)] = top(j)
        out: dict[int, list[int]] = {}
        for i in range(len(self.glyphs)):
            out.setdefault(top(i), []).append(i)
        return sorted(out.values())


# ---------------------------------------------------------------- rendering

def _rsvg() -> str:
    for c in (shutil.which("rsvg-convert"), "/opt/homebrew/bin/rsvg-convert", "/usr/bin/rsvg-convert"):
        if c and os.path.exists(c):
            return c
    return ""


def render(svg: str) -> np.ndarray:
    """The RGBA pixels (uint8, height x width x 4) of an SVG, from rsvg-convert, else cairosvg."""
    from PIL import Image
    exe = _rsvg()
    if exe:
        r = subprocess.run([exe, "-f", "png"], input=svg.encode(), capture_output=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"rsvg-convert: {r.stderr.decode(errors='replace').strip()[:200]}")
        data = r.stdout
    else:
        try:
            import cairosvg
        except ImportError:
            raise RuntimeError("figlint needs rsvg-convert (librsvg) or the Python package cairosvg") from None
        data = cairosvg.svg2png(bytestring=svg.encode())
    return np.array(Image.open(io.BytesIO(data)).convert("RGBA"))


def _grow(m: np.ndarray, r: int) -> np.ndarray:
    """The mask grown by r pixels on each side (a square of side 2r+1); the result is 2r larger each way."""
    p = np.pad(m, r)
    if r <= 0:
        return p
    a = p.copy()
    for k in range(1, r + 1):
        a[:, k:] |= p[:, :-k]
        a[:, :-k] |= p[:, k:]
    b = a.copy()
    for k in range(1, r + 1):
        b[k:, :] |= a[:-k, :]
        b[:-k, :] |= a[k:, :]
    return b


def _place(out: np.ndarray, ox: int, oy: int, g: Glyph, grow: int = 0) -> None:
    """Set the pixels of glyph g (grown by `grow`) in `out`, a window whose pixel [0, 0] is (ox, oy) on the canvas."""
    m = _grow(g.mask, grow)
    x, y = g.ox - grow - ox, g.oy - grow - oy
    h, w = m.shape
    H, W = out.shape
    sx, sy = max(0, -x), max(0, -y)
    ex, ey = min(w, W - x), min(h, H - y)
    if ex > sx and ey > sy:
        out[y + sy:y + ey, x + sx:x + ex] |= m[sy:ey, sx:ex]


def _pieces(a: Glyph, b: Glyph) -> bool:
    """True when a and b are two pieces of one sign that TeX builds from parts that overlap: the bar and the head of
    a long arrow (an overrightarrow) or a long rule, side by side on one centre line, one of them a thin bar; or the
    top, the repeated middle and the bottom of a tall bracket (bmatrix), one over the other on one edge, one of them
    a thin bar."""
    if max(a.x0, b.x0) >= min(a.x1, b.x1) or max(a.y0, b.y0) >= min(a.y1, b.y1):
        return False
    if abs((a.y0 + a.y1) - (b.y0 + b.y1)) <= 2 * PIECE and min(a.y1 - a.y0, b.y1 - b.y0) <= BAR:
        return True
    return ((abs(a.x0 - b.x0) <= PIECE or abs(a.x1 - b.x1) <= PIECE)
            and min(a.x1 - a.x0, b.x1 - b.x0) <= 1.5 * BAR)


def _signs(gs: list[Glyph]) -> list[list[Glyph]]:
    """The glyphs of a label grouped into signs: the pieces of one arrow or one bracket go together."""
    up = list(range(len(gs)))

    def top(i: int) -> int:
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i

    for i in range(len(gs)):
        for j in range(i):
            if _pieces(gs[i], gs[j]):
                up[top(i)] = top(j)
    out: dict[int, list[Glyph]] = {}
    for i, g in enumerate(gs):
        out.setdefault(top(i), []).append(g)
    return list(out.values())


def _box(mask: np.ndarray, pic: Picture, off=(0, 0)) -> tuple[float, float, float, float]:
    ys, xs = np.nonzero(mask)
    x0, y0 = pic.to_pt(xs.min() + off[0], ys.min() + off[1])
    x1, y1 = pic.to_pt(xs.max() + 1 + off[0], ys.max() + 1 + off[1])
    return x0, y0, x1 - x0, y1 - y0


def _background(rgb: np.ndarray, sel: np.ndarray) -> np.ndarray:
    """The most common colour of rgb where sel is set, in steps of 8."""
    px = (rgb[sel] // 8).astype(np.int32)
    if len(px) == 0:
        return np.array([255, 255, 255])
    keys = px[:, 0] * 1024 + px[:, 1] * 32 + px[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    k = int(vals[counts.argmax()])
    return np.array([k // 1024, (k // 32) % 32, k % 32]) * 8 + 4


def _canvas(svg: str, H: int, W: int) -> np.ndarray:
    """The RGBA pixels (int16) of a drawing, cropped or padded to the canvas: rsvg rounds the size its own way."""
    rgba = render(svg).astype(np.int16)
    if rgba.shape[:2] != (H, W):
        fix = np.zeros((H, W, 4), dtype=np.int16)
        h, w = min(H, rgba.shape[0]), min(W, rgba.shape[1])
        fix[:h, :w] = rgba[:h, :w]
        rgba = fix
    return rgba


def _paper(rgba: np.ndarray) -> np.ndarray:
    """The RGB pixels (int16) of RGBA pixels on white paper."""
    a = rgba[..., 3:4] / 255.0
    return (rgba[..., :3] * a + 255 * (1 - a)).astype(np.int16)


def lint_svg(svg: str, scale: float = SCALE, limits: dict | None = None) -> list[Fault]:
    """The layout faults of one SVG picture, the biggest first."""
    limits = {**LIMIT, **(limits or {})}
    pic = Picture(svg, scale)
    H, W = pic.height, pic.width
    rgba = _canvas(pic.drawing_svg(), H, W)
    rgb = _paper(rgba)
    # the drawing under the labels: on a mesh, the outlines of its cells are a texture, not lines
    under = _paper(_canvas(pic.drawing_svg(smooth=True), H, W)) if pic.cells() else rgb
    faults: list[Fault] = []
    grow = max(1, int(round(GROW * scale)))
    near = max(grow, int(round(NEAR * scale)))
    area = 1.0 / (scale * scale)

    # inside: the viewBox on the canvas
    ix0, iy0 = pic.to_px(pic.vb[0], pic.vb[1])
    ix1, iy1 = pic.to_px(pic.vb[0] + pic.vb[2], pic.vb[1] + pic.vb[3])
    e = EDGE * scale
    inside = np.zeros((H, W), dtype=bool)
    inside[max(0, int(iy0 - e)):int(math.ceil(iy1 + e)), max(0, int(ix0 - e)):int(math.ceil(ix1 + e))] = True

    pad = int(2.0 * scale)        # the ring round a label where its background is read
    labs = []                     # (x0, y0, x1, y1, grown ink) of each label, in pixels of the canvas
    for lab in pic.labels():
        gs = [pic.glyphs[i] for i in lab]
        x0 = max(0, min(g.ox for g in gs) - grow - pad)
        y0 = max(0, min(g.oy for g in gs) - grow - pad)
        x1 = min(W, max(g.ox + g.mask.shape[1] for g in gs) + grow + pad)
        y1 = min(H, max(g.oy + g.mask.shape[0] for g in gs) + grow + pad)
        if x1 <= x0 or y1 <= y0:
            continue
        count = np.zeros((y1 - y0, x1 - x0), dtype=np.int16)
        big = np.zeros(count.shape, dtype=bool)
        far = np.zeros_like(big)
        for sign in _signs(gs):
            one = np.zeros(count.shape, dtype=bool)
            for g in sign:
                _place(one, x0, y0, g)
            count += one
        for g in gs:
            _place(big, x0, y0, g, grow)
            _place(far, x0, y0, g, near)
        ink = count > 0
        labs.append((x0, y0, x1, y1, big))

        # text on text inside a label: glyphs of one formula may lie close, but their ink must not cover each other
        both = count > 1
        n = int(both.sum())
        if n * area > limits["text-text"]:
            faults.append(Fault("text-text", round(n * area, 2), *_box(both, pic, (x0, y0))))
        win = (slice(y0, y1), slice(x0, x1))

        # text on the drawing: the grown ink on pixels that differ from the background under the label
        bg = _background(under[win], far)
        drawn = np.abs(under[win] - bg).max(axis=2) >= INK
        hit = big & drawn
        n = int(hit.sum()) + NEAR_WEIGHT * int((far & drawn & ~big).sum())
        if n * area > limits["text-drawing"] and not hit.any():
            hit = far & drawn
        if n * area > limits["text-drawing"]:
            faults.append(Fault("text-drawing", round(n * area, 2), *_box(hit, pic, (x0, y0))))

        # text outside the viewBox
        out = ink & ~inside[win]
        n = int(out.sum())
        if n * area > limits["outside"] / 4:
            faults.append(Fault("outside", round(n * area, 2), *_box(out, pic, (x0, y0))))

    # text on text: the grown ink of two labels that overlap
    for i, (ax0, ay0, ax1, ay1, abig) in enumerate(labs):
        for bx0, by0, bx1, by1, bbig in labs[i + 1:]:
            x0, y0, x1, y1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
            if x1 <= x0 or y1 <= y0:
                continue
            both = abig[y0 - ay0:y1 - ay0, x0 - ax0:x1 - ax0] & bbig[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0]
            n = int(both.sum())
            if n * area > limits["text-text"]:
                faults.append(Fault("text-text", round(n * area, 2), *_box(both, pic, (x0, y0))))

    # an axis under a fill: draw it again on top, and measure the length of it that changes where the drawing is
    # not white on both sides of it (a region that only ends at the axis covers half its width, and is not a fault)
    for e, (ax, ay, bx, by), fills, dots in pic.axes():
        rgb2 = _paper(_canvas(pic.drawing_svg(top=e), H, W))
        hid = (np.abs(rgb2 - rgb).max(axis=2) >= INK) & (rgb.min(axis=2) < PAPER)
        S, off = pic.scale, int(round(SIDE * pic.scale))
        level = abs(by - ay) < abs(bx - ax)
        a, b = sorted((ax, bx) if level else (ay, by))
        c = (ay + by) / 2 if level else (ax + bx) / 2
        o = pic.vb[0] - MARGIN if level else pic.vb[1] - MARGIN     # along
        q = pic.vb[1] - MARGIN if level else pic.vb[0] - MARGIN     # across
        n, cross = (W, H) if level else (H, W)
        i0, i1 = max(0, int((a - o) * S)), min(n, int((b - o) * S) + 1)
        k = int((c - q) * S)
        if not off <= k < cross - off or i1 <= i0:
            continue
        band = hid[k - 2:k + 3, i0:i1] if level else hid[i0:i1, k - 2:k + 3].T
        lo = rgb[k - off, i0:i1] if level else rgb[i0:i1, k - off]
        hi = rgb[k + off, i0:i1] if level else rgb[i0:i1, k + off]
        same = (lo.min(axis=1) < PAPER) & (hi.min(axis=1) < PAPER) & (np.abs(lo - hi).max(axis=1) <= HUE)
        mid = (rgb[k, i0:i1] if level else rgb[i0:i1, k])[:, None, :]
        tint = (np.abs(mid - np.array(sorted(fills))[None]).max(axis=2) <= HUE).any(axis=1)
        point = np.zeros(i1 - i0, dtype=bool)        # a dot on the axis is a point on it, not a fill that hides it
        for x, y, r in dots:
            along, off_axis = (x, y) if level else (y, x)
            if abs(off_axis - c) < r:
                point[max(0, int((along - r - o) * S) - i0):max(0, int((along + r - o) * S) + 1 - i0)] = True
        cut = _runs(band.any(axis=0) & same & tint & ~point, int(RUN * S), int(END * S))
        length = cut.sum() / S
        if length > limits["fill-axis"]:
            mask = np.zeros(hid.shape, dtype=bool)
            if level:
                mask[k - 2:k + 3, i0:i1] = cut
            else:
                mask[i0:i1, k - 2:k + 3] = cut[:, None]
            faults.append(Fault("fill-axis", round(float(length), 2), *_box(mask, pic)))

    # the drawing outside the viewBox
    drawn = (rgba[..., 3] > 64) & ~inside
    n = int(drawn.sum())
    if n * area > limits["outside"]:
        faults.append(Fault("outside", round(n * area, 2), *_box(drawn, pic)))
    faults.sort(key=lambda f: -f.score)
    return faults


# ---------------------------------------------------------------- the command

def figures(root: str, volume: str = "all", lang: str = "en", only: str = "") -> list[str]:
    """The SVG pictures of figs/<code>/ (English: name.svg; another language: name.<lang>.svg)."""
    from .figs import volume_codes
    out = []
    for code in volume_codes(root, volume):
        d = os.path.join(root, "figs", code)
        for f in sorted(os.listdir(d)):
            if not f.endswith(".svg") or only and only not in f:
                continue
            parts = f[:-4].split(".")
            if (lang == "en" and len(parts) == 1) or (lang != "en" and parts[-1] == lang and len(parts) == 2):
                out.append(os.path.join(d, f))
    return out


def lint_file(path: str) -> tuple[str, list[Fault], str]:
    """The faults of one file, and the error text when it could not be read or rendered."""
    try:
        with open(path, encoding="utf-8") as f:
            return path, lint_svg(f.read()), ""
    except (OSError, ET.ParseError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        return path, [], f"{type(e).__name__}: {e}"


def add_parser(sub, common) -> None:
    p = sub.add_parser("figlint", parents=[common], help="find layout faults in the SVG pictures: text on the "
                       "drawing, text on text, and ink outside the viewBox")
    p.add_argument("files", nargs="*", help="SVG files to check (default: the pictures of figs/ in the root)")
    p.add_argument("--volume", default="all")
    p.add_argument("--only", default="", help="check only the pictures whose names contain this text")
    p.add_argument("--lang", default="en", help="check the pictures of this language (as vi: name.vi.svg)")
    p.add_argument("--min-score", type=float, default=0.0, help="report only the pictures with at least this score")
    p.add_argument("--format", choices=("text", "tsv", "json"), default="text")
    p.add_argument("--jobs", type=int, default=0, help="the pictures checked at once (default the cores less two)")


def cmd_figlint(args) -> int:
    from .__main__ import find_root
    if args.files:
        paths, root = list(args.files), os.getcwd()
    else:
        root = find_root(args.root)
        paths = figures(root, args.volume, args.lang, args.only)
    if not paths:
        print("mhb figlint: no pictures to check", file=sys.stderr)
        return 0
    jobs = args.jobs or max(1, (os.cpu_count() or 2) - 2)
    t0 = time.time()
    if jobs == 1 or len(paths) == 1:
        results = [lint_file(p) for p in paths]
    else:
        with ProcessPoolExecutor(jobs) as pool:
            results = list(pool.map(lint_file, paths, chunksize=4))
    rows = []
    errors = 0
    for path, faults, err in results:
        rel = os.path.relpath(path, root)
        if err:
            errors += 1
            print(f"mhb figlint: {rel}: {err}", file=sys.stderr)
            continue
        score = round(sum(f.score for f in faults), 2)
        if faults and score >= args.min_score:
            rows.append((score, rel, faults))
    rows.sort(key=lambda r: (-r[0], r[1]))
    if args.format == "json":
        print(json.dumps([{"file": rel, "score": s, "faults": [asdict(f) for f in fs]} for s, rel, fs in rows],
                         indent=1))
    elif args.format == "tsv":
        print("volume\tfigure\tkind\tscore\tx\ty\tw\th")
        for _s, rel, fs in rows:
            vol = os.path.basename(os.path.dirname(rel))
            name = os.path.basename(rel)[:-4]
            for f in fs:
                print(f"{vol}\t{name}\t{f.kind}\t{f.score}\t{f.x:.1f}\t{f.y:.1f}\t{f.w:.1f}\t{f.h:.1f}")
    else:
        for s, rel, fs in rows:
            print(f"{rel}: score {s}")
            for f in fs:
                print(f"  {f.kind} {f.score} {f.unit()} at {f.where()}")
    n = len(paths)
    print(f"mhb figlint: {n} picture{'' if n == 1 else 's'}, {len(rows)} with faults, {errors} not read, "
          f"{time.time() - t0:.1f} s", file=sys.stderr)
    return 1 if rows or errors else 0
