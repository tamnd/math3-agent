"""Draw the figures: figs/<code>/<name>.py to .cache/figs/<code>/<name>.pdf and <name>.svg.

A figure program is a Python file with one of two functions:

    def tikz() -> str            the body of a tikzpicture, in the fonts and colours of the book
    def draw(base: str) -> None  writes base.pdf and base.svg (or base.png) itself, for example with matplotlib

The TikZ figures of a volume are compiled in one standalone document with Tectonic, one figure per page. pdfseparate
splits the pages into <name>.pdf, and pdftocairo makes <name>.svg for the EPUB. The cache keeps <name>.hash, the
sha256 of the program and of the preamble, so a figure is drawn again only when its program or the style changes.
"""

from __future__ import annotations

import glob
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .util import shelf_hue

FONT = r"""\usepackage{fontspec}
\usepackage{amsmath}
\usepackage[warnings-off={mathtools-colon,mathtools-overbracket}]{unicode-math}
\setmainfont{LibertinusSerif}[Extension=.otf,UprightFont=*-Regular,ItalicFont=*-Italic,BoldFont=*-Bold,BoldItalicFont=*-BoldItalic]
\setsansfont{LibertinusSans}[Extension=.otf,UprightFont=*-Regular,ItalicFont=*-Italic,BoldFont=*-Bold]
\setmathfont{LibertinusMath-Regular.otf}
"""


def preamble(code: str) -> str:
    return ("\\documentclass[tikz,border=2pt]{standalone}\n" + FONT + "\\usepackage{xcolor}\n"
            "\\usetikzlibrary{arrows.meta,calc,positioning}\n"
            "\\definecolor{ink}{HTML}{1F2328}\n\\definecolor{muted}{HTML}{6B7280}\n"
            f"\\definecolor{{accent}}{{HTML}}{{{shelf_hue(code)}}}\n")


def document(code: str, pictures: list[str]) -> str:
    pics = [p if "\\begin{tikzpicture}" in p else f"\\begin{{tikzpicture}}\n{p}\n\\end{{tikzpicture}}"
            for p in pictures]
    return preamble(code) + "\\begin{document}\n" + "\n".join(pics) + "\n\\end{document}\n"


@dataclass
class Program:
    code: str      # the volume
    name: str
    path: str


def programs(root: str, code: str = "all") -> list[Program]:
    out = []
    for d in sorted(glob.glob(os.path.join(root, "figs", "*"))):
        c = os.path.basename(d)
        if not os.path.isdir(d) or (code != "all" and c not in code.split(",")):
            continue
        for f in sorted(glob.glob(os.path.join(d, "*.py"))):
            if not os.path.basename(f).startswith("_"):
                out.append(Program(c, os.path.basename(f)[:-3], f))
    return out


def cache_dir(root: str, code: str) -> str:
    return os.path.join(root, ".cache", "figs", code)


def stamp(p: Program) -> str:
    h = hashlib.sha256(open(p.path, "rb").read())
    h.update(preamble(p.code).encode())
    return h.hexdigest()


def current(root: str, p: Program) -> bool:
    """The cache has the figure, drawn from this program and this style."""
    base = os.path.join(cache_dir(root, p.code), p.name)
    have = os.path.exists(base + ".pdf") or os.path.exists(base + ".png")
    return have and os.path.exists(base + ".hash") and open(base + ".hash").read() == stamp(p)


def _load(p: Program):
    spec = importlib.util.spec_from_file_location(f"mhbfig_{p.code}_{p.name}", p.path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def compile_tikz(code: str, items: list[tuple[str, str]], outdir: str, jobs: int = 4) -> list[str]:
    """Compile the pictures [(name, tikz)] of one volume into outdir; give back the names that failed."""
    if not items:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        open(os.path.join(tmp, "f.tex"), "w").write(document(code, [t for _, t in items]))
        r = subprocess.run(["tectonic", "-X", "compile", "f.tex"], cwd=tmp, capture_output=True, text=True)
        if r.returncode:
            if len(items) == 1:
                print(f"figure {items[0][0]} failed:\n{(r.stdout + r.stderr)[-3000:]}", file=sys.stderr)
                return [items[0][0]]
            bad = []   # find the bad figures one by one
            for it in items:
                bad += compile_tikz(code, [it], outdir, jobs)
            return bad
        subprocess.run(["pdfseparate", "f.pdf", "p-%d.pdf"], cwd=tmp, check=True)
        for i, (name, _) in enumerate(items, 1):
            shutil.move(os.path.join(tmp, f"p-{i}.pdf"), os.path.join(outdir, f"{name}.pdf"))

    def svg(name):
        subprocess.run(["pdftocairo", "-svg", os.path.join(outdir, f"{name}.pdf"),
                        os.path.join(outdir, f"{name}.svg")], check=True)

    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(svg, [n for n, _ in items]))
    return []


def trim(png: str, pad: int = 24):
    """Cut the white margin of a raster figure, and keep a pad of white pixels round the drawing."""
    from PIL import Image, ImageChops
    im = Image.open(png).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if not box:
        return
    x0, y0, x1, y1 = box
    im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad))).save(
        png, dpi=(300, 300))


def run(root: str, code: str = "all", only: str = "", jobs: int = 4, force: bool = False) -> tuple[int, list[str]]:
    """Draw the figures that are not current in the cache. Give back the number drawn and the names that failed."""
    tikz: dict[str, list[tuple[Program, str]]] = {}
    drawn, failed = 0, []
    for p in programs(root, code):
        if only and only not in p.name:
            continue
        if not force and current(root, p):
            continue
        out = cache_dir(root, p.code)
        os.makedirs(out, exist_ok=True)
        try:
            mod = _load(p)
            if hasattr(mod, "tikz"):
                tikz.setdefault(p.code, []).append((p, str(mod.tikz())))
                continue
            if not hasattr(mod, "draw"):
                raise ValueError("the program has no function tikz() or draw(base)")
            mod.draw(os.path.join(out, p.name))
        except Exception as e:   # a broken program: report it and go on
            print(f"figure {p.code}/{p.name}: {type(e).__name__}: {e}", file=sys.stderr)
            failed.append(f"{p.code}/{p.name}")
            continue
        open(os.path.join(out, p.name + ".hash"), "w").write(stamp(p))
        drawn += 1
    for c, items in tikz.items():
        out = cache_dir(root, c)
        bad = set(compile_tikz(c, [(p.name, t) for p, t in items], out, jobs))
        for p, _ in items:
            if p.name in bad:
                failed.append(f"{c}/{p.name}")
            else:
                open(os.path.join(out, p.name + ".hash"), "w").write(stamp(p))
                drawn += 1
    return drawn, failed
