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

A fault is reported when its area is above the limit of its kind (LIMIT). The score of a fault is its area in pt^2;
the score of a picture is the sum of its faults. The location is the box of the fault in the coordinates of the
viewBox (pt, y down), so a writer can find the label in a PNG of the picture.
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
LIMIT = {"text-drawing": 0.6, "text-text": 0.3, "outside": 2.0}   # pt^2 above which a fault is reported
RULE = 1.0          # pt: a short level line thinner than this, over glyphs of its colour, is a TeX rule


@dataclass
class Fault:
    kind: str           # text-drawing, text-text or outside
    score: float        # the area of the fault in pt^2
    x: float            # the box of the fault, in pt of the viewBox, y down
    y: float
    w: float
    h: float

    def where(self) -> str:
        return f"{self.x:.1f},{self.y:.1f} {self.w:.1f}x{self.h:.1f}"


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


class Picture:
    """An SVG of pdftocairo, read into its glyphs and its drawing."""

    def __init__(self, svg: str, scale: float = SCALE):
        self.scale = scale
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

    def drawing_svg(self) -> str:
        """The picture without its text, on the canvas with the margin, with the clips at the page edge moved out
        to the canvas edge, and without the TeX rules (fraction bars, roots) that belong to the labels."""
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
        for p in list(root.iter(f"{{{SVG}}}path")):
            par = parents.get(p)
            if par is not None and par.tag != f"{{{SVG}}}clipPath" and self.is_rule(p):
                par.remove(p)
        root.set("viewBox", f"{x0 - MARGIN} {y0 - MARGIN} {w + 2 * MARGIN} {h + 2 * MARGIN}")
        root.set("width", str(self.width))
        root.set("height", str(self.height))
        return ET.tostring(root, encoding="unicode")

    def is_rule(self, p) -> bool:
        """Whether a path is a rule that TeX draws as part of a label: a fraction bar, the bar of a root or an
        overline. pdftocairo writes it as a short level line, thinner than RULE, in the colour of the text, with
        glyphs of that colour just below it that it spans."""
        width = float(p.get("stroke-width") or 0)
        if not 0 < width < RULE or p.get("fill") not in (None, "none") or p.get("stroke-dasharray"):
            return False
        m = re.fullmatch(r"\s*M ([-\d.e]+) ([-\d.e]+) L ([-\d.e]+) ([-\d.e]+)\s*", p.get("d", ""))
        if not m:
            return False
        ax, ay, bx, by = (float(v) for v in m.groups())
        t = p.get("transform", "")
        if t:
            tm = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", t)
            if not tm:
                return False
            a, b, c, d, e, f = (float(v) for v in tm.group(1).replace(",", " ").split())
            if abs(b) > 1e-6 or abs(c) > 1e-6:
                return False
            ax, ay, bx, by = a * ax + e, d * ay + f, a * bx + e, d * by + f
        if abs(ay - by) > 0.01:
            return False
        x0, x1, y = min(ax, bx), max(ax, bx), ay
        if not 0 < x1 - x0 < 40:
            return False
        colour = p.get("stroke", "")
        under = [g for g in self.glyphs if g.fill == colour and g.x0 >= x0 - 1.0 and g.x1 <= x1 + 1.0
                 and y < g.y0 + 0.5 and g.y0 - y < 5.0]
        if not under:
            return False
        return max(g.x1 for g in under) - min(g.x0 for g in under) >= 0.4 * (x1 - x0)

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


def _add(out: np.ndarray, ox: int, oy: int, g: Glyph) -> None:
    """Add 1 to the pixels of glyph g in `out` (a window of the canvas at (ox, oy)), to count the glyphs on a pixel."""
    x, y = g.ox - ox, g.oy - oy
    h, w = g.mask.shape
    H, W = out.shape
    sx, sy = max(0, -x), max(0, -y)
    ex, ey = min(w, W - x), min(h, H - y)
    if ex > sx and ey > sy:
        out[y + sy:y + ey, x + sx:x + ex] += g.mask[sy:ey, sx:ex]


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


def lint_svg(svg: str, scale: float = SCALE, limits: dict | None = None) -> list[Fault]:
    """The layout faults of one SVG picture, the biggest first."""
    limits = {**LIMIT, **(limits or {})}
    pic = Picture(svg, scale)
    rgba = render(pic.drawing_svg()).astype(np.int16)
    H, W = pic.height, pic.width
    if rgba.shape[:2] != (H, W):        # rsvg rounds the size its own way: crop or pad to the canvas
        fix = np.zeros((H, W, 4), dtype=np.int16)
        h, w = min(H, rgba.shape[0]), min(W, rgba.shape[1])
        fix[:h, :w] = rgba[:h, :w]
        rgba = fix
    alpha = rgba[..., 3:4] / 255.0
    rgb = (rgba[..., :3] * alpha + 255 * (1 - alpha)).astype(np.int16)     # on white paper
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
        for g in gs:
            _add(count, x0, y0, g)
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
        bg = _background(rgb[win], far)
        drawn = np.abs(rgb[win] - bg).max(axis=2) >= INK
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
                print(f"  {f.kind} {f.score} pt^2 at {f.where()}")
    n = len(paths)
    print(f"mhb figlint: {n} picture{'' if n == 1 else 's'}, {len(rows)} with faults, {errors} not read, "
          f"{time.time() - t0:.1f} s", file=sys.stderr)
    return 1 if rows or errors else 0
