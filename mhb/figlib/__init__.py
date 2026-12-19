"""The figure library of Math 3.0: the style of the book, a TikZ canvas, figures in space, and kits of figures for
the school volumes and for linear algebra.

A figure program in figs/<code>/ either keeps the old form (a function tikz() that gives back TikZ, or draw(base))
or registers figures with the decorator, several in one module if it likes:

    from mhb.figlib import FULL, figure

    @figure("a1-sum-rule", size=(FULL, 2.0), panels=2)
    def sum_rule(a, b):
        a.arrow((0, 0), (2, 1), label=r"\\mathbf{u}")
        a.caption = "two arrows"
        ...

The function gets one Canvas for each panel (or a matplotlib Figure with backend="mpl"). Sizes are in inches at print
size; the text block of the book is 5.35 in wide. `mhb figs` draws each figure into figs/<code>/<name>.svg beside the
program, and into .cache/figs/<code>/ for the build. See docs/figures.md.
"""

from __future__ import annotations

import contextlib
import inspect
import re
from dataclasses import dataclass, field

from . import geom, style
from .geom import fmt
from .space import Camera
from .style import FULL, HALF, MARGIN, MAX_HEIGHT, TEXT_WIDTH, WIDE
from .tikz import AXES, BACK, FILL, HALO, LABEL, MAIN, MARK, Canvas, render, tint

__all__ = ["AXES", "BACK", "Camera", "Canvas", "FILL", "FULL", "Fig", "HALF", "HALO", "LABEL", "MAIN", "MARGIN", "MARK",
           "MAX_HEIGHT", "TEXT_WIDTH", "WIDE", "drawing_in", "figure", "fmt", "geom", "lang", "make", "picture",
           "render", "style", "tint"]


@dataclass
class Fig:
    name: str
    fn: object
    size: tuple[float, float] = (WIDE, 2.2)
    panels: int = 1
    cols: int | None = None
    aspect: str = "equal"
    view: tuple[float, float] | None = None     # (azimuth, elevation) of the camera, for figures in space
    target: tuple[float, float, float] = (0.0, 0.0, 0.0)
    share: bool = True
    ratios: tuple[float, ...] | None = None
    backend: str = "tikz"
    alt: str = ""
    painter: bool = False                       # the painter's order in space (space.painter), not the partition
    labels: list[str] = field(default_factory=list)   # set by make(): the labels the figure drew

    @property
    def function(self) -> str:
        return getattr(self.fn, "__name__", "")


# mhb.figs sets this to a list before it runs a module, and reads the figures the module registered
_collect: list[Fig] | None = None
_registry: dict[str, Fig] = {}
_lang = "en"


def lang() -> str:
    """The language the figure is drawn in: "en", or the code of a translation, as "vi" under `mhb figs --lang vi`.
    Read it in the figure function (or in tikz() or draw(base)), not at the top of the module: the module runs once,
    and its figures are drawn again for each language."""
    return _lang


@contextlib.contextmanager
def drawing_in(code: str):
    """lang() is `code` inside the block (mhb figs draws a translated picture in it)."""
    global _lang
    old, _lang = _lang, code
    try:
        yield
    finally:
        _lang = old


def figure(name: str, size: tuple[float, float] = (WIDE, 2.2), panels: int = 1, cols: int | None = None,
           aspect: str = "equal", view: tuple[float, float] | None = None, target=(0.0, 0.0, 0.0),
           share: bool = True, ratios: tuple[float, ...] | None = None, backend: str = "tikz", alt: str = "",
           painter: bool = False):
    """Register the decorated function as the figure `name`. The name is the one a text uses in {fig=name}: the
    code of the volume in lower case, a hyphen, and words (s1-tally-cars). size is (width, height) in inches; a
    figure is at most 3.6 in high. panels is the number of canvases the function gets, in `cols` columns (one row by
    default) with relative widths `ratios`; share=True draws them at one scale. With view=(azimuth, elevation) the
    canvases get a camera, for figures in space. painter=True draws the polygons and segments in space in the
    painter's order, for a curved surface of many cells (see space.painter); the default cuts them where they cross,
    which is right for planes. alt is the text for readers who cannot see the picture."""
    if size[1] > MAX_HEIGHT + 1e-9:
        raise ValueError(f"figure {name}: the height {size[1]} in is more than {MAX_HEIGHT} in")
    if size[0] > TEXT_WIDTH + 1e-9:
        raise ValueError(f"figure {name}: the width {size[0]} in is more than the text block, {TEXT_WIDTH} in")
    if backend not in ("tikz", "mpl"):
        raise ValueError(f"figure {name}: the backend is tikz or mpl, not {backend}")

    def wrap(fn):
        f = Fig(name, fn, tuple(size), panels, cols, aspect, view, tuple(target), share, ratios, backend, alt,
                painter)
        if _collect is not None:
            _collect.append(f)
        _registry[name] = f
        return fn

    return wrap


def _canvases(f: Fig) -> list[Canvas]:
    out = []
    for _ in range(f.panels):
        c = Canvas(aspect=f.aspect)
        c.painter = f.painter
        if f.view:
            c.camera = Camera(f.view[0], f.view[1], f.target)
        out.append(c)
    return out


def make(f: Fig) -> str:
    """The TikZ picture of a registered figure (tikz backend)."""
    cs = _canvases(f)
    params = list(inspect.signature(f.fn).parameters.values())
    one = len(params) == 1 and params[0].kind != inspect.Parameter.VAR_POSITIONAL
    got = f.fn(cs) if one and f.panels > 1 else f.fn(*cs)
    if isinstance(got, str):          # the function wrote its own TikZ
        return got
    f.labels = [it["text"] for c in cs for it in c.items if it["kind"] == "label"]
    out = render(cs, f.size[0], f.size[1], cols=f.cols, share=f.share, ratios=f.ratios)
    if re.search(r"\baccent\b", out) and re.search(r"\bseries\d", out):
        raise ValueError(f"figure {f.name} uses both the accent and the series colours: use one or the other")
    return out


def picture(canvas: Canvas | list[Canvas], width: float = WIDE, height: float = 2.2, **kw) -> str:
    """The TikZ picture of one canvas or a list of panels, for an old-style tikz() function."""
    cs = canvas if isinstance(canvas, list) else [canvas]
    return render(cs, width, height, **kw)
