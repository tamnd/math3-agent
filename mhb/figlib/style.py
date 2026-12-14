"""The look of every figure: the palette, the series colours, the line weights, the sizes and the fonts.

The palette follows the site and the PDF: ink for text, axes and points, muted grey for constructions, a light grey for
grids, and one accent, the hue of the shelf (mhb.util.shelf_hue), for the main object of a figure. Regions are light
tints of a colour, never a new colour. A figure that shows several series of data uses the series colours in their
fixed order instead of the accent; it does not mix the two.

`check_series()` is the test of the series colours: each colour has a contrast of at least 3:1 on white (the WCAG
formula), and each pair stays apart for a reader with protanopia, deuteranopia or tritanopia (the simulation of
Machado, Oliveira and Fernandes, 2009, at full severity, then the CIE 1976 colour difference in CIELAB). The tests in
tests/test_figlib.py run it.
"""

from __future__ import annotations

import glob
import math
import os

from ..util import shelf_hue

INK, MUTED, LIGHT, WHITE = "1F2328", "6B7280", "C9CED6", "FFFFFF"

# The series colours, in this order. The order is fixed so that "the second series" has the same colour in every
# volume. Each has 3:1 contrast on white, and every pair stays apart (delta E >= SEPARATION) for the three kinds of
# colour blindness. (A violet 7C3AED in fourth place failed: deutan vision sees it 6.7 from the blue.) Two series in
# one figure also differ by dash pattern or marker (SERIES_DASH), so they read in grey print too.
SERIES = ["1D4ED8", "B45309", "0D9488", "86198F", "BE123C"]
SERIES_DASH = ["solid", "dashed", "dotted", "dash dot", "densely dashed"]
SEPARATION = 15.0

# Line weights in points (1/72 inch).
CURVE = 1.2      # the main curve or object of a figure
VECTOR = 0.8     # arrows; a second curve
AXIS = 0.5       # axes and ticks
CTRL = 0.5       # helper lines, dashed
CONSTR = 0.4     # construction lines, grey
GRID = 0.4       # grids, light grey
CHILD = 0.8      # outlines of the friendly objects of the school kit

# Tints for regions: k is the share of white, so 0.85 is a light tint and 0.6 a medium one.
REGION = 0.85
REGION_STRONG = 0.65

# Sizes in inches. The text block of the PDF (tex/math3.sty) is 7 - 0.85 - 0.8 = 5.35 inches wide.
TEXT_WIDTH = 5.35
FULL = 5.3            # a figure across the text block
WIDE = 4.25           # 0.8 of it, the default width of a ::: figure block
HALF = 2.6            # two figures side by side
MARGIN = 1.5
MAX_HEIGHT = 3.6      # a figure and its caption leave room for text on the page

DPI = 300

# The accent of the volume that is being drawn. mhb.figs sets it with use_volume() before it runs the programs.
_accent = {"hex": shelf_hue("A")}


def use_volume(code: str):
    _accent["hex"] = shelf_hue(code)


def accent() -> str:
    return _accent["hex"]


NAMES = {"ink": INK, "muted": MUTED, "grey": MUTED, "light": LIGHT, "white": WHITE,
         **{f"series{i + 1}": c for i, c in enumerate(SERIES)}}


def hexof(name: str) -> str:
    """The hex colour (no #) of a palette name, "accent", or a hex colour."""
    if name == "accent":
        return accent()
    if name in NAMES:
        return NAMES[name]
    h = name.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"not a colour of the palette: {name}")
    return h.upper()


def rgb(name: str) -> tuple[float, float, float]:
    h = hexof(name)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def tint(name: str, k: float) -> str:
    """The colour mixed with white: k = 0 is the colour, k = 1 is white."""
    return "".join(f"{round(255 * (c + (1 - c) * k)):02X}" for c in rgb(name))


def shade(name: str, k: float) -> str:
    """The colour mixed with black: k = 0 is the colour, k = 1 is black."""
    return "".join(f"{round(255 * c * (1 - k)):02X}" for c in rgb(name))


def preamble_colours(code: str) -> str:
    """The \\definecolor lines of the standalone document of a volume."""
    lines = [f"\\definecolor{{ink}}{{HTML}}{{{INK}}}", f"\\definecolor{{muted}}{{HTML}}{{{MUTED}}}",
             f"\\definecolor{{light}}{{HTML}}{{{LIGHT}}}", f"\\definecolor{{accent}}{{HTML}}{{{shelf_hue(code)}}}"]
    lines += [f"\\definecolor{{series{i + 1}}}{{HTML}}{{{c}}}" for i, c in enumerate(SERIES)]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------- colour checks
def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c: float) -> float:
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def luminance(name: str) -> float:
    r, g, b = (_lin(c) for c in rgb(name))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str = WHITE) -> float:
    """The WCAG contrast ratio of two colours, from 1 to 21."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# Machado, Oliveira and Fernandes (2009), severity 1.0, on linear RGB.
CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def simulate(name: str, kind: str) -> str:
    """The colour as a reader with protanopia, deuteranopia or tritanopia sees it (kind protan, deutan, tritan)."""
    lin = [_lin(c) for c in rgb(name)]
    m = CVD[kind]
    out = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return "".join(f"{round(255 * _gam(c)):02X}" for c in out)


def lab(name: str) -> tuple[float, float, float]:
    """CIELAB (D65) of a colour."""
    r, g, b = (_lin(c) for c in rgb(name))
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: str, b: str) -> float:
    return math.dist(lab(a), lab(b))


def check_series(colours=None, separation: float = SEPARATION, min_contrast: float = 3.0) -> list[str]:
    """The faults of a list of series colours: too little contrast on white, or a pair that a colour blind reader
    cannot tell apart. An empty list means the colours pass."""
    colours = list(colours or SERIES)
    faults = []
    for c in colours:
        if contrast(c) < min_contrast:
            faults.append(f"{c}: contrast {contrast(c):.2f} on white is below {min_contrast}")
    for kind in ("normal", *CVD):
        seen = [c if kind == "normal" else simulate(c, kind) for c in colours]
        for i in range(len(colours)):
            for j in range(i + 1, len(colours)):
                d = delta_e(seen[i], seen[j])
                if d < separation:
                    faults.append(f"{colours[i]} and {colours[j]}: delta E {d:.1f} for {kind} vision")
    return faults


# ---------------------------------------------------------------------------------------------- fonts
def font(name: str) -> str | None:
    """The path of a font of the book (LibertinusSerif-Regular.otf, ...): in the cache of Tectonic, or in the font
    folders of the system."""
    roots = [os.environ.get("XDG_CACHE_HOME", "~/.cache"), "~/.cache", "~/Library/Caches"]
    for r in roots:
        for sub in ("Tectonic", "tectonic", "TectonicProject.Tectonic"):
            for d in glob.glob(os.path.join(os.path.expanduser(r), sub, "bundles", "data", "*")):
                f = os.path.join(d, name)
                if os.path.exists(f):
                    return f
    for d in ("/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/Library/Fonts"):
        hits = glob.glob(os.path.join(os.path.expanduser(d), "**", name), recursive=True)
        if hits:
            return hits[0]
    return None
