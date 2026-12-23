"""Draw the figures: figs/<code>/<name>.py to figs/<code>/<name>.svg beside the program, and to
.cache/figs/<code>/<name>.pdf and <name>.svg for the build.

A figure program is a Python file in one of three forms:

    def tikz() -> str            the body of a tikzpicture, in the fonts and colours of the book
    def draw(base: str) -> None  writes base.pdf and base.svg (or base.png) itself, for example with matplotlib
    @figure("name", size=...)    one or more figures of the library mhb.figlib (see docs/figures.md)

The first two forms make one figure, named after the file. A module with the decorator makes one figure for each
decorated function, named in the decorator. Files whose names start with "_" are helpers.

The TikZ figures of a volume are compiled in one standalone document with Tectonic, one figure per page. pdfseparate
splits the pages into <name>.pdf, and pdftocairo makes <name>.svg. The cache keeps <name>.hash, the sha256 of the
program, of the helpers of its folder, of the preamble and of the library, so a figure is drawn again only when one
of them changes. Each drawing also goes to a store outside the clone, keyed by that hash (store_dir()), so that
each clone of the handbook on a computer takes the figures that did not change from there.

The picture beside the program, figs/<code>/<name>.svg, is the SVG of the cache made small (numbers rounded) and
stamped with a <metadata id="m3-figure"> element: the name, the source path, the function, the labels of the
figure blocks that use it, and the sha256 of its source (the program and the helpers). The PDF of the cache carries
the same record in its document information (M3Figure, and the source in Subject). Two runs give the same bytes.
F003 of `mhb check` compares the sha256 of the picture with the source.
"""

from __future__ import annotations

import ast
import contextlib
import functools
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

FONT = r"""\usepackage{fontspec}
\usepackage{amsmath}
\usepackage[warnings-off={mathtools-colon,mathtools-overbracket}]{unicode-math}
\setmainfont{LibertinusSerif}[Extension=.otf,UprightFont=*-Regular,ItalicFont=*-Italic,BoldFont=*-Bold,BoldItalicFont=*-BoldItalic]
\setsansfont{LibertinusSans}[Extension=.otf,UprightFont=*-Regular,ItalicFont=*-Italic,BoldFont=*-Bold]
\setmathfont{LibertinusMath-Regular.otf}
"""
META = "m3-figure"      # the id of the <metadata> element of the SVG, and (as M3Figure) the key of the PDF


def preamble(code: str) -> str:
    from .figlib.style import preamble_colours

    return ("\\documentclass[tikz,border=2pt]{standalone}\n" + FONT + "\\usepackage{xcolor}\n"
            "\\usetikzlibrary{arrows.meta,calc,positioning,decorations.pathreplacing}\n" + preamble_colours(code))


def document(code: str, pictures: list[str]) -> str:
    pics = [p if "\\begin{tikzpicture}" in p else f"\\begin{{tikzpicture}}\n{p}\n\\end{{tikzpicture}}"
            for p in pictures]
    return preamble(code) + "\\begin{document}\n" + "\n".join(pics) + "\n\\end{document}\n"


@dataclass
class Program:
    code: str      # the volume
    name: str      # the name of the figure
    path: str
    function: str = ""     # the decorated function, in the decorator form
    line: int = 1          # the line of the decorator, or 1

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    def source(self, root: str) -> str:
        """The place of the program from the root of the handbook, as path:line, with the function in the decorator
        form: figs/A1/a1-planes.py:12 (function planes)."""
        rel = os.path.relpath(self.path, root).replace(os.sep, "/")
        return f"{rel}:{self.line}" + (f" (function {self.function})" if self.function else "")


PROGRAM = re.compile(r"^(?:@(?:\w+\.)?figure\(|def (?:tikz|draw)\()", re.M)
DECORATOR = re.compile(r"""^@(?:\w+\.)?figure\(\s*["']([A-Za-z0-9][\w-]*)["'][^\n]*\n(?:@[^\n]*\n)*def\s+(\w+)""", re.M)


def scan(path: str, code: str) -> list[Program]:
    """The figures of one program file, from its text (no Python runs): the decorated functions, or the file."""
    text = open(path, encoding="utf-8").read()
    found = [Program(code, m.group(1), path, m.group(2), text.count("\n", 0, m.start()) + 1)
             for m in DECORATOR.finditer(text)]
    return found or [Program(code, os.path.basename(path)[:-3], path)]


def programs(root: str, code: str = "all") -> list[Program]:
    out = []
    for d in sorted(glob.glob(os.path.join(root, "figs", "*"))):
        c = os.path.basename(d)
        if not os.path.isdir(d) or (code != "all" and c not in code.split(",")):
            continue
        files = sorted(glob.glob(os.path.join(d, "*.py")))
        imported = set().union(*(_imports(f) for f in files)) if files else set()
        for f in files:
            name = os.path.basename(f)[:-3]
            if name.startswith("_") or (name in imported and not PROGRAM.search(open(f, encoding="utf-8").read())):
                continue                    # a helper module of the folder, not a figure
            out += scan(f, c)
    return out


def known(root: str, code: str) -> set[str]:
    """The names of the figures of volume `code`."""
    return {p.name for p in programs(root, code)}


def cache_dir(root: str, code: str) -> str:
    return os.path.join(root, ".cache", "figs", code)


def store_dir() -> str:
    """The store of drawn figures that every clone of the handbook on this computer shares: $MHB_FIG_DIR, else
    $XDG_CACHE_HOME/mhb/figs (~/.cache/mhb/figs). An entry is <stamp[:2]>/<stamp>/ with the drawing (fig.pdf, fig.svg
    or fig.png) as the program gave it, before the record of the labels goes into the PDF. The stamp has the name of
    the figure, its program and helpers, the preamble, mhb.figlib and the renderer, so a clone that is new, or that
    lost its .cache/, takes each figure that did not change from the store."""
    return os.environ.get("MHB_FIG_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "figs")


FIG_EXTS = (".pdf", ".svg", ".png")
JOBS = max(1, os.cpu_count() or 4)      # the drawings at once: tectonic and matplotlib use one core each


_CLONE = None


def copy(src: str, dst: str) -> None:
    """Copy src to dst. On macOS (APFS) the copy is a clone: it shares the blocks of src until one of the two
    changes, so a clone of the handbook that takes its figures from the store takes no new space for them, and the
    books of a release (release.py) take none for their copies of the books store."""
    global _CLONE
    if sys.platform == "darwin":
        if _CLONE is None:
            try:
                import ctypes
                _CLONE = ctypes.CDLL(None, use_errno=True).clonefile
            except (OSError, AttributeError):
                _CLONE = False
        if _CLONE:
            with contextlib.suppress(FileNotFoundError):
                os.remove(dst)
            if _CLONE(os.fsencode(src), os.fsencode(dst), 0) == 0:
                return
    shutil.copyfile(src, dst)


def to_store(base: str, key: str) -> None:
    """Keep the drawing base.pdf/.svg/.png under its stamp in the store (once; a failure to write is no fault)."""
    d = os.path.join(store_dir(), key[:2], key)
    have = [e for e in FIG_EXTS if os.path.exists(base + e)]
    if os.path.isdir(d):
        with contextlib.suppress(OSError):
            os.utime(d)      # in use: the prune keeps it
        return
    if not have:
        return
    try:
        os.makedirs(os.path.dirname(d), exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=".new-", dir=os.path.dirname(d))
        for e in have:
            copy(base + e, os.path.join(tmp, "fig" + e))
        os.rename(tmp, d)
    except OSError:
        shutil.rmtree(locals().get("tmp", ""), ignore_errors=True)


def _alias(key: str, olds: list[str]) -> None:
    """When the store has no entry for the stamp `key`, give it a copy (a clone on macOS) of the entry of the first
    of the stamps `olds` that has one: the same drawing under the stamp of an older mhb (_old_stamps). So a new stamp
    formula draws no figure again. A failure to write is no fault: the figure is drawn."""
    d = os.path.join(store_dir(), key[:2], key)
    if os.path.isdir(d):
        return
    for o in olds:
        src = os.path.join(store_dir(), o[:2], o)
        if not os.path.isdir(src):
            continue
        try:
            os.makedirs(os.path.dirname(d), exist_ok=True)
            tmp = tempfile.mkdtemp(prefix=".new-", dir=os.path.dirname(d))
            for e in os.listdir(src):
                copy(os.path.join(src, e), os.path.join(tmp, e))
            os.rename(tmp, d)
        except OSError:      # another process wrote it first, or no room
            shutil.rmtree(locals().get("tmp", ""), ignore_errors=True)
        return


def from_store(base: str, key: str, olds=None) -> bool:
    """Copy the drawing of the stamp from the store to base.*; False when the store does not have it. `olds` is a
    function that gives the stamps of the figure under an older mhb with the same drawings (_old_stamps), called only
    when the stamp has no entry; the entry of one of them serves then."""
    d = os.path.join(store_dir(), key[:2], key)
    if olds is not None and not os.path.isdir(d):
        _alias(key, olds())
    files = [e for e in FIG_EXTS if os.path.exists(os.path.join(d, "fig" + e))]
    if not any(e in files for e in (".pdf", ".png")):
        return False
    os.makedirs(os.path.dirname(base), exist_ok=True)
    for e in FIG_EXTS:
        if e in files:
            copy(os.path.join(d, "fig" + e), base + e)
        elif os.path.exists(base + e):
            os.remove(base + e)
    with contextlib.suppress(OSError):
        os.utime(d)          # in use: the prune keeps it
    return True


def prune_store(days: int = 14, before: float = 0) -> int:
    """Remove the entries of the store that no run used in `days` days (or since the time `before`); give back the
    count removed."""
    import time
    root, n = store_dir(), 0
    cut = before or time.time() - days * 86400
    for top in glob.glob(os.path.join(root, "??")):
        for d in glob.glob(os.path.join(top, "*")):
            if os.path.isdir(d) and os.path.getmtime(d) < cut:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
    return n


_IMPORTS: dict[tuple, frozenset[str]] = {}


def _imports(path: str) -> frozenset[str]:
    """The top modules a Python file imports (by its text; a file that does not parse imports nothing). Kept in a
    process by the path, size and time of the file: a check asks for the same helpers thousands of times."""
    try:
        st = os.stat(path)
    except OSError:
        return frozenset()
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if key not in _IMPORTS:
        _IMPORTS[key] = _parse_imports(path)
    return _IMPORTS[key]


def _parse_imports(path: str) -> frozenset[str]:
    try:
        tree = ast.parse(open(path, "rb").read(), path)
    except (SyntaxError, ValueError):
        return frozenset()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module.split(".")[0])
    return frozenset(out)


def helpers(p: Program, every: bool = False) -> list[str]:
    """The other Python files of the folder that the picture depends on: each module of the folder that the program
    imports (_s6.py or header.py, say), and the modules those import in turn. A new helper changes only the hashes
    of the figures that import it. With `every`, all the helpers _*.py of the folder too, as mhb 0.2.16 and before
    did (see legacy_hash)."""
    out = set(glob.glob(os.path.join(p.folder, "_*.py"))) if every else set()
    todo = [p.path, *out]
    while todo:
        for m in _imports(todo.pop()):
            f = os.path.join(p.folder, m + ".py")
            if os.path.isfile(f) and f not in out and os.path.abspath(f) != os.path.abspath(p.path):
                out.add(f)
                todo.append(f)
    return sorted(out)


def source_hash(p: Program, every: bool = False) -> str:
    """The sha256 of the program file and of the helpers that it imports (see helpers()): what the picture beside it
    is from."""
    h = hashlib.sha256(open(p.path, "rb").read())
    for f in helpers(p, every):
        h.update(os.path.basename(f).encode() + b"\0" + open(f, "rb").read())
    return h.hexdigest()


def legacy_hash(p: Program) -> str:
    """The source_hash of mhb 0.2.16 and before, with all the helpers _*.py of the folder. The record of a picture
    with this hash is still current, so the pictures need no new commit; `mhb figs` writes the new hash."""
    return source_hash(p, every=True)


FIGLIB_DRAWING = 1
"""The version of the drawings of mhb.figlib, in the stamp of each figure that uses it. Raise it by one when a change
of figlib changes a drawing that exists (a new default, a new style or font, a fix of a mark). A change that only adds
(a new function, or an option that is off by default) keeps it, and no figure is drawn again. Before mhb 0.2.47 the
stamp had the sha256 of the source of figlib, so each new feature drew all the figures that use figlib again (9558 of
10033 programs of the handbook with 0.2.46)."""

OLD_LIBRARIES = {
    # the figlib part of the stamp of an older mhb (the sha256 of the source of figlib) and the FIGLIB_DRAWING of its
    # drawings: a store entry under that stamp is the drawing of this mhb too while the numbers agree (_alias)
    "a54bfaf678385bceb9332b92c3de45b5484b0029382766fe058b59ca768ca97c": 1,     # mhb 0.2.43 to 0.2.45
    "4b0b7acbc2328a21336175436e5994c59a643e2490590065c48c0b91e279b73a": 1,     # mhb 0.2.46
}


def _library() -> str:
    """The figlib part of the stamp."""
    return f"figlib drawing {FIGLIB_DRAWING}"


def uses_figlib(p: Program) -> bool:
    """The program, or one of its helpers, imports mhb.figlib."""
    return any(re.search(r"\bmhb\.figlib\b|\bfrom\s+mhb\s+import\b[^\n]*\bfiglib\b", open(f, encoding="utf-8").read())
               for f in [p.path, *helpers(p)])


_RENDERER: list[str] = []
# the counts of this process, for the summary of a publish; "loaded": the program files that ran only for an alt
COUNTS = {"drawn": 0, "reused": 0, "failed": 0, "loaded": 0}


def renderer() -> str:
    """The versions of the programs that draw: tectonic (TikZ) and matplotlib."""
    if not _RENDERER:
        out = []
        try:
            out.append(subprocess.run(["tectonic", "--version"], capture_output=True, text=True).stdout.strip())
        except OSError:
            out.append("no tectonic")
        try:
            from importlib.metadata import version
            out.append("matplotlib " + version("matplotlib"))
        except Exception:       # noqa: BLE001 - no matplotlib: the programs that need it fail on their own
            out.append("no matplotlib")
        _RENDERER.append("; ".join(out))
    return _RENDERER[0]


def stamp(p: Program, library: str = "") -> str:
    """What the cached drawing is from: the program and its helpers, its name, the preamble of the volume, the version
    of the drawings of mhb.figlib (FIGLIB_DRAWING) when the program uses it, and the versions of tectonic and
    matplotlib. A change of any of them draws the figure again. The files of figs/<code>/data/ are in the stamp too;
    for data elsewhere, `mhb figs --force` draws again. `library` is the figlib part of an older mhb (_old_stamps)."""
    h = hashlib.sha256(source_hash(p).encode())
    h.update(renderer().encode())
    for f in sorted(glob.glob(os.path.join(p.folder, "data", "**", "*"), recursive=True)):
        if os.path.isfile(f):
            h.update(os.path.relpath(f, p.folder).encode() + b"\0" + open(f, "rb").read())
    h.update(p.name.encode())
    h.update(preamble(p.code).encode())
    if uses_figlib(p):
        h.update((library or _library()).encode())
    return h.hexdigest()


def _old_stamps(p: Program, side: str = "") -> list[str]:
    """The stamps of the figure (of its picture for the sidecar `side`) under the figlib part of an older mhb whose
    drawings are those of this mhb (OLD_LIBRARIES)."""
    if not uses_figlib(p):
        return []
    libs = [k for k, v in OLD_LIBRARIES.items() if v == FIGLIB_DRAWING]
    return [lang_stamp(p, side, k) if side else stamp(p, k) for k in libs]


def current(root: str, p: Program) -> bool:
    """The cache has the figure, drawn from this program and this style."""
    base = os.path.join(cache_dir(root, p.code), p.name)
    have = os.path.exists(base + ".pdf") or os.path.exists(base + ".png")
    return have and os.path.exists(base + ".hash") and open(base + ".hash").read() == stamp(p)


def _load(path: str, code: str):
    """Run a program file; give back the module and the figures it registered with the decorator."""
    from . import figlib
    from .figlib import style

    style.use_volume(code)
    name = "mhbfig_" + re.sub(r"\W", "_", os.path.relpath(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    figlib._collect = []
    sys.path.insert(0, os.path.dirname(path))      # the helpers _*.py of the folder
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True     # no __pycache__ in figs/
    try:
        spec.loader.exec_module(mod)
        return mod, {f.name: f for f in figlib._collect}
    finally:
        folder = os.path.dirname(os.path.abspath(path))
        sys.path.remove(os.path.dirname(path))
        sys.dont_write_bytecode = keep
        figlib._collect = None
        # the helpers of this folder leave sys.modules: figs/P1/c12kit.py is not figs/A1/c12kit.py
        for k, m in list(sys.modules.items()):
            f = getattr(m, "__file__", None)
            if f and os.path.dirname(os.path.abspath(f)) == folder:
                del sys.modules[k]


def compile_tikz(code: str, items: list[tuple[str, str]], outdir: str, jobs: int = JOBS) -> list[str]:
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


# ---------------------------------------------------------------------------------------------- where figures are used
@dataclass
class Use:
    label: str       # fig:x, or "" for a figure block with no label
    path: str        # from the root of the handbook
    line: int


FIGURE = re.compile(r"^:::+\s*figure\b(?:\s+(fig:[\w-]+))?[^\n{]*\{([^}\n]*)\}", re.M)
FIGNAME = re.compile(r"(?:^|\s)fig=([\w-]+)")


def uses(root: str, code: str = "all") -> dict[str, list[Use]]:
    """For each figure name, the figure blocks of the text that use it: `::: figure fig:x {fig=name}`."""
    out: dict[str, list[Use]] = {}
    pattern = ["*"] if code == "all" else [f"{c.strip()}-*" for c in code.split(",")]
    for vol in sorted(x for pat in pattern for x in glob.glob(os.path.join(root, "content", pat))):
        for f in sorted(glob.glob(os.path.join(vol, "**", "*.md"), recursive=True)):
            text = open(f, encoding="utf-8").read()
            rel = os.path.relpath(f, root).replace(os.sep, "/")
            for m in FIGURE.finditer(text):
                n = FIGNAME.search(m.group(2))
                if n:
                    line = text.count("\n", 0, m.start()) + 1
                    out.setdefault(n.group(1), []).append(Use(m.group(1) or "", rel, line))
    return out


# ---------------------------------------------------------------------------------------------- the picture beside it
@dataclass
class Record:
    name: str
    source: str
    function: str
    labels: list[str] = field(default_factory=list)
    sha256: str = ""
    alt: str = ""

    def json(self) -> str:
        d = {"name": self.name, "source": self.source, "function": self.function, "labels": self.labels,
             "sha256": self.sha256}
        if self.alt:
            d["alt"] = self.alt
        return json.dumps(d, ensure_ascii=False, separators=(", ", ": "))


def record(root: str, p: Program, used: dict[str, list[Use]], alt: str = "") -> Record:
    labels = sorted({u.label for u in used.get(p.name, []) if u.label})
    rel = os.path.relpath(p.path, root).replace(os.sep, "/")
    return Record(p.name, rel, p.function, labels, source_hash(p), alt)


NUM = re.compile(r"-?\d+\.\d+")
METAEL = re.compile(r'<!-- figure [^\n]*-->\n<metadata id="' + META + r'">[^<]*</metadata>\n')


def _round(m: re.Match, nd: int) -> str:
    s = f"{float(m.group(0)):.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def small_svg(svg: str) -> str:
    """The SVG of pdftocairo made smaller: numbers of paths to 2 decimals (1/100 pt), others to 3, colours as
    #rrggbb, no attributes that repeat a default, and no blank space between elements."""
    def attr(m: re.Match) -> str:
        nd = 2 if m.group(1) == "d" else 3
        return f'{m.group(1)}="' + NUM.sub(lambda k: _round(k, nd), m.group(2)) + '"'

    svg = re.sub(r'\b(d|transform|x|y|width|height|viewBox|points|stroke-width|stroke-dasharray|stroke-miterlimit|'
                 r'x1|y1|x2|y2|cx|cy|r|rx|ry)="([^"]*)"', attr, svg)
    svg = re.sub(r">\s+<", ">\n<", svg)
    # colours as #rrggbb, and no attribute that only repeats the default of SVG
    svg = re.sub(r"rgb\(\s*([\d.]+)%,\s*([\d.]+)%,\s*([\d.]+)%\)",
                 lambda m: "#" + "".join(f"{round(float(x) * 2.55):02x}" for x in m.groups()), svg)
    svg = re.sub(r' (?:stroke-linecap="butt"|stroke-linejoin="miter"|stroke-opacity="1"|fill-opacity="1"|'
                 r'fill-rule="nonzero")(?=[\s/>])', "", svg)
    # the size in points, as the newer pdftocairo writes it (a bare number would be read as pixels)
    svg = re.sub(r'(<svg\b[^>]*?\b(?:width|height)="[\d.]+)(")', r"\1pt\2", svg, count=1)
    svg = re.sub(r'(<svg\b[^>]*?\b(?:width|height)="[\d.]+)(")', r"\1pt\2", svg, count=1)
    return svg.strip() + "\n"


COMPACT = 100_000     # bytes: beside() writes a picture over this size with compact_svg
# the attributes that a <g> passes on to the paths in it just as they are (opacity and clip-path are not: on a group
# they act on the group as a whole)
INHERIT = ("fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-miterlimit",
           "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "stroke-dashoffset", "clip-rule", "transform")
PATHEL = re.compile(r'<path((?: [\w:-]+="[^"]*")*)\s*/>')
ATTR = re.compile(r'([\w:-]+)="([^"]*)"')
CLIP = re.compile(r'<clipPath id="([^"]+)">\n(.*?)\n</clipPath>\n', re.S)


def compact_svg(svg: str) -> str:
    """The SVG of small_svg with the same picture in fewer bytes. pdftocairo writes the colour, the width, the mitre
    limit and the transform on every path: a run of paths side by side that share some of these gets one <g> with
    them, and the paths keep only the rest (a <g> passes these attributes on as they are, so each pixel stays the
    same). A clip path with the same shape as an earlier one is left out and its uses point to the earlier one. The
    move at the end of a closed path ("Z M x y") draws nothing and goes. Nothing in <defs> changes but the clips."""
    keep: dict[str, str] = {}
    alias: dict[str, str] = {}

    def clip(m: re.Match) -> str:
        if m.group(2) in keep:
            alias[m.group(1)] = keep[m.group(2)]
            return ""
        keep[m.group(2)] = m.group(1)
        return m.group(0)

    svg = CLIP.sub(clip, svg)
    if alias:
        svg = re.sub(r'url\(#([^)]+)\)', lambda m: f"url(#{alias.get(m.group(1), m.group(1))})", svg)
    out: list[str] = []
    run: list[list[tuple[str, str]]] = []

    def flush():
        _group(run, out)
        run.clear()

    defs = False
    for line in svg.split("\n"):
        m = None if defs else PATHEL.fullmatch(line)
        if m:
            attrs = ATTR.findall(m.group(1))
            if dict(attrs).get("stroke-linecap", "butt") == "butt":   # a lone move draws a cap of another kind
                attrs = [(k, re.sub(r"Z M [-\d.]+ [-\d.]+\s*$", "Z", v) if k == "d" else v) for k, v in attrs]
            run.append(attrs)
            continue
        flush()
        out.append(line)
        if line.startswith("<defs"):
            defs = not line.endswith("/>")
        elif line.startswith("</defs>"):
            defs = False
    flush()
    return "\n".join(out)


def _group(rows: list[list[tuple[str, str]]], out: list[str]):
    """Write the paths `rows` (lists of attributes) into out: each run of paths side by side that share attributes
    of INHERIT goes into a <g> with them, and inside it the same again with the attributes that are left."""
    i = 0
    while i < len(rows):
        shared = {a for a in rows[i] if a[0] in INHERIT}
        j = i + 1
        while j < len(rows) and shared & set(rows[j]):
            shared &= set(rows[j])
            j += 1
        size = sum(len(k) + len(v) + 4 for k, v in shared)
        if size * (j - i - 1) > 9:
            keys = [a for a in rows[i] if a in shared]
            out.append("<g " + " ".join(f'{k}="{v}"' for k, v in keys) + ">")
            _group([[a for a in r if a not in shared] for r in rows[i:j]], out)
            out.append("</g>")
        else:
            out.extend(_path(r) for r in rows[i:j])
        i = j


def _path(attrs: list[tuple[str, str]]) -> str:
    return "<path" + "".join(f' {k}="{v}"' for k, v in attrs) + "/>"


def stamp_svg(svg: str, rec: Record) -> str:
    """The SVG with the record of the figure as a comment and a <metadata> element after the opening <svg> tag (any
    old record is replaced)."""
    svg = METAEL.sub("", svg)
    m = re.search(r"<svg\b[^>]*>\n?", svg)
    if not m:
        raise ValueError("not an SVG")
    where = f"{rec.source}, function {rec.function}" if rec.function else rec.source
    labels = ", ".join(rec.labels) or "no label"
    text = rec.json().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    head = (f"<!-- figure {rec.name} from {where}; {labels} -->\n"
            f'<metadata id="{META}">{text}</metadata>\n')
    end = m.end()
    return svg[:end] + ("" if svg[end - 1] == "\n" else "\n") + head + svg[end:]


def read_record(path: str) -> dict | None:
    """The record of a picture beside a program (SVG metadata or PNG text chunk), or None."""
    if path.endswith(".png"):
        try:
            from PIL import Image
            return json.loads(Image.open(path).text.get(META, "null"))
        except (OSError, ValueError):
            return None
    try:
        text = open(path, encoding="utf-8").read(400_000)
    except OSError:
        return None
    m = re.search(r'<metadata id="' + META + r'">([^<]*)</metadata>', text)
    if not m:
        return None
    try:
        return json.loads(m.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
    except ValueError:
        return None


def pdf_info(path: str, rec: Record):
    """Add the record to the document information of a PDF, as an incremental update: Title is the name, Subject
    the source, Keywords the labels, and M3Figure the record in JSON."""
    data = open(path, "rb").read()
    m = list(re.finditer(rb"startxref\s+(\d+)", data))
    if not m:
        return
    prev = int(m[-1].group(1))
    size = max(int(x) for x in re.findall(rb"/Size\s+(\d+)", data))
    root = re.findall(rb"/Root\s+(\d+\s+\d+\s+R)", data)
    if not root:
        return

    def s(t: str) -> bytes:
        b = t.encode("utf-16-be")
        return b"<FEFF" + b.hex().upper().encode() + b">"

    src = f"{rec.source}:{rec.function}" if rec.function else rec.source
    obj = (f"{size} 0 obj\n<< /Title ".encode() + s(rec.name) + b" /Subject " + s(src) + b" /Keywords "
           + s(", ".join(rec.labels)) + b" /M3Figure " + s(rec.json()) + b" >>\nendobj\n")
    if not data.endswith(b"\n"):
        data += b"\n"
    off = len(data)
    xref = len(data) + len(obj)
    tail = (f"xref\n0 1\n0000000000 65535 f \n{size} 1\n{off:010d} 00000 n \ntrailer\n<< /Size {size + 1} /Root "
            ).encode() + root[-1] + f" /Info {size} 0 R /Prev {prev} >>\nstartxref\n{xref}\n%%EOF\n".encode()
    open(path, "wb").write(data + obj + tail)


def beside(root: str, p: Program, rec: Record, suffix: str = "") -> bool:
    """Write the picture beside the program from the cache, with its record; give back True when the file changed.
    With a suffix such as ".vi", the picture of a language: <name>.vi.svg from the cache <name>.vi.svg."""
    base = os.path.join(cache_dir(root, p.code), p.name + suffix)
    out = os.path.join(p.folder, p.name + suffix)
    ext = next((e for e in (".svg", ".png") if os.path.exists(base + e)), "")
    with contextlib.suppress(OSError, ValueError):   # newer than the drawing, with the same record: nothing to do
        if ext and os.path.getmtime(out + ext) >= os.path.getmtime(base + ext) \
                and read_record(out + ext) == json.loads(rec.json()):
            return False
    if os.path.exists(base + ".svg"):
        svg = small_svg(open(base + ".svg", encoding="utf-8").read())
        new = stamp_svg(compact_svg(svg) if len(svg) > COMPACT else svg, rec).encode()
        target = out + ".svg"
    elif os.path.exists(base + ".png"):
        import io

        from PIL import Image, PngImagePlugin
        info = PngImagePlugin.PngInfo()
        info.add_text(META, rec.json())
        buf = io.BytesIO()
        Image.open(base + ".png").save(buf, "PNG", pnginfo=info, dpi=(300, 300), optimize=True)
        new = buf.getvalue()
        target = out + ".png"
    else:
        return False
    if os.path.exists(target) and open(target, "rb").read() == new:
        return False
    open(target, "wb").write(new)
    return True


def stale(root: str, p: Program, suffix: str = "") -> str:
    """Why the picture beside the program is not current, or "" when it is. With a suffix such as ".vi", the picture
    of a language."""
    out = os.path.join(p.folder, p.name + suffix)
    path = next((out + e for e in (".svg", ".png") if os.path.exists(out + e)), "")
    rel = os.path.relpath(out, root).replace(os.sep, "/")
    if not path:
        return f"the picture {rel}.svg beside the program is missing"
    rec = read_record(path)
    if rec is None:
        return f"the picture {os.path.relpath(path, root)} has no record of its program"
    if rec.get("sha256") not in (source_hash(p), legacy_hash(p)):
        return (f"the picture {os.path.relpath(path, root)} was drawn from another version of its program: the "
                "sha256 in its record is not the hash of the program and its helpers")
    return ""


def legacy_pictures(p: Program) -> list[tuple[str, dict, str, str]]:
    """The pictures of a program (in each language) whose record still has the legacy_hash of mhb 0.2.16, where that
    hash is not the source_hash: (path, record, old hash, new hash) for each."""
    old, new = legacy_hash(p), source_hash(p)
    if old == new:
        return []
    out = []
    for path in sorted(glob.glob(os.path.join(glob.escape(p.folder), glob.escape(p.name) + ".*"))):
        if not re.fullmatch(re.escape(p.name) + r"(\.[A-Za-z-]+)?\.(svg|png)", os.path.basename(path)):
            continue
        rec = read_record(path)
        if rec and rec.get("sha256") == old:
            out.append((path, rec, old, new))
    return out


def rehash(root: str, code: str = "all") -> list[str]:
    """Write the source_hash into the record of each picture beside a program (in each language) that still has the
    legacy_hash of mhb 0.2.16, and change nothing else in the file. Give back the paths changed. After this, a new
    helper changes only the pictures of the figures that import it."""
    changed = []
    for p in programs(root, code):
        for path, rec, old, new in legacy_pictures(p):
            data = open(path, "rb").read()
            data = data.replace(old.encode(), new.encode()) if path.endswith(".svg") else _png_replace(data, old, new)
            if data is None:
                continue
            tmp = path[:-4] + ".rehash" + path[-4:]
            open(tmp, "wb").write(data)
            if read_record(tmp) == {**rec, "sha256": new}:       # only the hash changed
                os.replace(tmp, path)
                changed.append(os.path.relpath(path, root).replace(os.sep, "/"))
            else:
                os.remove(tmp)
    return changed


def _png_replace(data: bytes, old: str, new: str) -> bytes | None:
    """The PNG with `old` replaced by `new` in its text chunks, each with its new CRC; None when it is not a PNG."""
    import struct
    import zlib
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    out, i = [data[:8]], 8
    while i + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + n]
        if kind in (b"tEXt", b"iTXt"):
            body = body.replace(old.encode(), new.encode())
        out.append(struct.pack(">I4s", len(body), kind) + body + struct.pack(">I", zlib.crc32(kind + body)))
        i += 12 + n
    return b"".join(out)


# ---------------------------------------------------------------------------------------------- the run
def _produce(p: Program, loaded: dict, base: str, alts: dict[str, str], words: dict[str, str] | None = None,
             found: list[str] | None = None, lang: str = "en") -> str | None:
    """Draw the figure of a program into base.pdf and base.svg (or base.png), or give back its TikZ picture for
    compile_tikz. With `words` (a translation map), each label of the map is in its translation, and `found` gets the
    labels that need one. The program draws with figlib.lang() == lang."""
    from . import figlib

    with figlib.drawing_in(lang):
        return _produce_in(p, loaded, base, alts, words, found)


def _produce_in(p: Program, loaded: dict, base: str, alts: dict[str, str], words: dict[str, str] | None,
                found: list[str] | None) -> str | None:
    from .figlib import i18n

    capture = words is not None or found is not None
    found = [] if found is None else found
    if p.path not in loaded:
        loaded[p.path] = _load(p.path, p.code)
    mod, figs = loaded[p.path]
    words = words or {}

    def tikz(t: str) -> str:
        if capture:
            found.extend(x for x in i18n.labels(t, words) if x not in found)
        return i18n.translate(t, words) if words else t

    def labels():
        return i18n.matplotlib_labels(words, found) if capture else contextlib.nullcontext()

    if p.function:
        f = figs.get(p.name)
        if f is None:
            raise ValueError(f"the module registers no figure {p.name}")
        alts[p.name] = f.alt
        if f.backend != "mpl":
            from .figlib import make
            return tikz(make(f))
        with labels():
            _draw_mpl(f, p.code, base)
        return None
    if hasattr(mod, "tikz"):
        return tikz(str(mod.tikz()))
    if hasattr(mod, "draw"):
        for e in (".pdf", ".svg", ".png"):
            if os.path.exists(base + e):
                os.remove(base + e)
        with labels():
            mod.draw(base)
        return None
    raise ValueError("the program has no function tikz() or draw(base), and no @figure")


def run(root: str, code: str = "all", only: str = "", jobs: int = JOBS, force: bool = False,
        lang: str = "") -> tuple[int, list[str]]:
    """Draw the figures that are not current in the cache, and write the pictures beside the programs. Give back the
    number drawn and the names that failed. With `lang`, draw the translated pictures instead (run_lang). The
    volumes of `code` ("all", or codes with commas) are drawn `jobs` at a time, each in its own process (run_volumes);
    one volume, or jobs=1, draws in this process."""
    codes = volume_codes(root, code)
    if not codes:
        return run_volume(root, code, only, jobs, force, lang)
    tree = "" if only or force else _clean_head(root)
    todo = [c for c in codes if not tree or (tree, c, lang) not in _PASSED]
    if len(todo) < len(codes):
        print(f"figures{f' ({lang})' if lang else ''}: {len(codes) - len(todo)} volumes passed before in this run, "
              f"at {tree[1][:12]}", file=sys.stderr)
    tick, ok = _Ticks(len(todo), lang), []
    if jobs > 1 and len(todo) > 1:
        drawn, failed = run_volumes(root, todo, only, jobs, force, lang, ok, tick)
    else:
        drawn, failed = 0, []
        for c in todo:
            d, bad = run_volume(root, c, only, jobs, force, lang)
            drawn, failed = drawn + d, failed + bad
            ok += [] if bad else [c]
            tick.done(drawn)
    if tree and ok and _clean_head(root) == tree:       # the pass changed no file of the tree
        _PASSED.update((tree, c, lang) for c in ok)
    return drawn, failed


# the volumes that a pass of this process finished with no failure, by (root, HEAD) of a clean tree, code and
# language: `mhb publish` draws the figures of the books, and then website.sync draws all of them again
_PASSED: set[tuple] = set()


def _clean_head(root: str) -> tuple[str, str] | str:
    """(root, HEAD) when `root` is a git tree with no change, else "": a pass of a tree with changes counts for no
    later pass."""
    r = subprocess.run(["git", "-C", root, "status", "--porcelain"], capture_output=True, text=True)
    h = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True)
    if r.returncode or h.returncode or r.stdout.strip():
        return ""
    return os.path.abspath(root), h.stdout.strip()


class _Ticks:
    """A line on stderr each minute of a pass over many volumes, so that a long pass is told from one that hangs."""

    def __init__(self, n: int, lang: str):
        import time
        self.n, self.lang, self.i, self.t0 = n, lang, 0, time.monotonic()
        self.last = self.t0

    def done(self, drawn: int) -> None:
        import time
        self.i += 1
        now = time.monotonic()
        if self.n > 1 and (now - self.last >= 60 or self.i == self.n) and now - self.t0 >= 60:
            self.last = now
            print(f"figures{f' ({self.lang})' if self.lang else ''}: {self.i} of {self.n} volumes, {drawn} drawn, "
                  f"{COUNTS['reused']} reused, {COUNTS.get('loaded', 0)} programs run for an alt, "
                  f"{now - self.t0:.0f} s", file=sys.stderr, flush=True)


def volume_codes(root: str, code: str = "all") -> list[str]:
    """The volumes of `code` ("all", or codes with commas) that have a folder of figure programs."""
    have = sorted(os.path.basename(d) for d in glob.glob(os.path.join(root, "figs", "*")) if os.path.isdir(d))
    return have if code == "all" else [c for c in dict.fromkeys(x.strip() for x in code.split(",")) if c in have]


def run_volumes(root: str, codes: list[str], only: str = "", jobs: int = JOBS, force: bool = False,
                lang: str = "", ok: list[str] | None = None, tick: _Ticks | None = None) -> tuple[int, list[str]]:
    """Draw the figures of the volumes in a pool of `jobs` processes, one volume to a process at a time, the volumes
    with the most programs first, so that a large volume does not start last. The counts of the workers add to
    COUNTS. A volume whose worker could not run (no process, or a worker that died) is drawn afterwards in this
    process, where its error shows as it would without the pool."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor, as_completed

    def size(c: str) -> int:
        return len(glob.glob(os.path.join(root, "figs", c, "*.py")))

    order = sorted(codes, key=lambda c: (-size(c), c))
    workers = max(1, min(jobs, len(order)))
    inner = max(1, jobs // workers)         # the pdftocairo of a volume, when fewer volumes than cores
    drawn, failed, done = 0, [], set()
    tick, ok = tick or _Ticks(len(order), lang), [] if ok is None else ok
    try:
        ctx = multiprocessing.get_context("spawn")      # no fork of a parent that may hold threads or locks
        with ProcessPoolExecutor(workers, mp_context=ctx, max_tasks_per_child=1) as ex:    # a new process a volume
            futures = {ex.submit(_volume_job, root, c, only, inner, force, lang): c for c in order}
            for f in as_completed(futures):
                try:
                    d, bad, counts = f.result()
                except Exception:       # noqa: BLE001 - the volume is drawn again in this process, below
                    continue
                done.add(futures[f])
                drawn, failed = drawn + d, failed + bad
                for k in COUNTS:
                    COUNTS[k] += counts.get(k, 0)
                ok += [] if bad else [futures[f]]
                tick.done(drawn)
    except (OSError, RuntimeError):     # no processes on this computer: the volumes left are drawn here
        pass
    for c in (c for c in order if c not in done):
        d, bad = run_volume(root, c, only, jobs, force, lang)
        drawn, failed = drawn + d, failed + bad
        ok += [] if bad else [c]
        tick.done(drawn)
    return drawn, failed


def _volume_job(root: str, code: str, only: str, jobs: int, force: bool, lang: str):
    """The work of one process of run_volumes: the figures of one volume, and its counts (a process of the pool draws
    several volumes, one after the other)."""
    for k in COUNTS:
        COUNTS[k] = 0
    d, bad = run_volume(root, code, only, jobs, force, lang)
    return d, bad, dict(COUNTS)


def run_volume(root: str, code: str, only: str = "", jobs: int = JOBS, force: bool = False,
               lang: str = "") -> tuple[int, list[str]]:
    """Draw the figures of one volume (or of `code` as programs() reads it) in this process."""
    if lang:
        return run_lang(root, lang, code, only, jobs, force)
    tikz: dict[str, list[tuple[Program, str]]] = {}
    drawn, failed = 0, []
    used = uses(root, code)
    loaded: dict[str, tuple] = {}
    alts: dict[str, str] = {}
    progs = [p for p in programs(root, code) if not only or only in p.name]
    for p in progs:
        base = os.path.join(cache_dir(root, p.code), p.name)
        if not force and current(root, p):
            COUNTS["reused"] += 1
            to_store(base, stamp(p))          # a cache of an older mhb fills the store
            continue
        if not force and from_store(base, stamp(p), functools.partial(_old_stamps, p)):
            _done(root, p, used, alts, loaded)
            COUNTS["reused"] += 1
            continue
        out = cache_dir(root, p.code)
        os.makedirs(out, exist_ok=True)
        try:
            t = _produce(p, loaded, base, alts)
        except Exception as e:   # a broken program: report it and go on
            print(f"figure {p.code}/{p.name}: {type(e).__name__}: {e}", file=sys.stderr)
            failed.append(f"{p.code}/{p.name}")
            continue
        if t is not None:
            tikz.setdefault(p.code, []).append((p, t))
            continue
        to_store(base, stamp(p))
        _done(root, p, used, alts)
        drawn += 1
    for c, items in tikz.items():
        out = cache_dir(root, c)
        bad = set(compile_tikz(c, [(p.name, t) for p, t in items], out, jobs))
        for p, _ in items:
            if p.name in bad:
                failed.append(f"{c}/{p.name}")
            else:
                to_store(os.path.join(out, p.name), stamp(p))
                _done(root, p, used, alts)
                drawn += 1
    COUNTS["drawn"] += drawn
    COUNTS["failed"] += len(failed)
    # the records of the pictures beside the programs follow the text: a new label updates them
    bad = set(failed)
    for p in progs:
        if f"{p.code}/{p.name}" not in bad and current(root, p):
            beside(root, p, record(root, p, used, program_alt(p, loaded, alts)))
    return drawn, failed


# ---------------------------------------------------------------------------------------------- other languages
def lang_folder(root: str, lang: str) -> str:
    from . import languages

    tr = languages.language(lang, root)
    if tr is None:
        raise ValueError(f"no language {lang} in i18n/languages.yaml")
    return tr.folder


def picture_langs(root: str) -> list[str]:
    """The tags of the languages whose pictures `mhb figs` with no --lang draws too: each active or released language
    with a folder of sidecars, i18n/<folder>/figs/. Its pictures follow a change of a program or of a helper as the
    English ones do; a picture that is current is not drawn again."""
    from . import languages

    return [x.tag for x in languages.load(root)[1:] if x.state in ("active", "released")
            and os.path.isdir(os.path.join(root, "i18n", x.folder, "figs"))]


def lang_stamp(p: Program, side: str, library: str = "") -> str:
    """What a translated picture is from: what the English one is from, and its sidecar. The map `alt:` of the
    sidecar is not in it: a new alt changes the record of the picture, not its drawing. `library` as for stamp()."""
    from .figlib import i18n

    data = open(side, "rb").read()
    with contextlib.suppress(Exception):    # a sidecar that does not read: the draw reports it
        whole = i18n.data(side)
        if isinstance(whole.get("alt"), dict):
            rest = {k: v for k, v in whole.items() if k != "alt"}
            data = json.dumps(rest, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256((stamp(p, library) + "\0").encode() + data).hexdigest()


def lang_draws(side: str) -> bool:
    """Whether a sidecar makes a picture of the language (i18n.draws); one that does not read does, and its draw
    reports the fault."""
    from .figlib import i18n

    try:
        return i18n.draws(side)
    except Exception:       # noqa: BLE001 - a sidecar that does not read: the draw reports it
        return True


def run_lang(root: str, lang: str, code: str = "all", only: str = "", jobs: int = JOBS,
             force: bool = False) -> tuple[int, list[str]]:
    """Draw <name>.<folder>.pdf and .svg (or .png) in the cache for each figure whose program has a sidecar in
    i18n/<folder>/figs/ (see mhb/figlib/i18n.py), and write the picture figs/<code>/<name>.<folder>.svg (or .png)
    beside the English one, for readers of the repository. A picture whose sidecar went away is removed. Give back the
    number drawn and the names that failed."""
    from .figlib import i18n

    folder = lang_folder(root, lang)
    tikz: dict[str, list[tuple[Program, str]]] = {}
    drawn, failed = 0, []
    loaded: dict[str, tuple] = {}
    alts: dict[str, str] = {}
    sides: list[Program] = []
    for p in programs(root, code):
        if only and only not in p.name:
            continue
        side = i18n.sidecar(root, folder, p.path)
        base = os.path.join(cache_dir(root, p.code), f"{p.name}.{folder}")
        if not os.path.exists(side) or not lang_draws(side):     # no sidecar, or only the alt of the figures
            for b, exts in ((base, (".pdf", ".svg", ".png", ".hash")),
                            (os.path.join(p.folder, f"{p.name}.{folder}"), (".svg", ".png"))):
                for e in exts:
                    if os.path.exists(b + e):
                        os.remove(b + e)
            continue
        sides.append(p)
        h = lang_stamp(p, side)
        if not force and os.path.exists(base + ".hash") and open(base + ".hash").read() == h and any(
                os.path.exists(base + e) for e in (".pdf", ".png")):
            COUNTS["reused"] += 1
            to_store(base, h)
            continue
        if not force and from_store(base, h, functools.partial(_old_stamps, p, side)):
            open(base + ".hash", "w").write(h)
            COUNTS["reused"] += 1
            continue
        os.makedirs(os.path.dirname(base), exist_ok=True)
        try:
            t = _produce(p, loaded, base, alts, i18n.load(side), lang=lang)
        except Exception as e:
            print(f"figure {p.code}/{p.name} ({folder}): {type(e).__name__}: {e}", file=sys.stderr)
            failed.append(f"{p.code}/{p.name}")
            continue
        if t is not None:
            tikz.setdefault(p.code, []).append((p, t))
            continue
        to_store(base, h)
        open(base + ".hash", "w").write(h)
        drawn += 1
    for c, items in tikz.items():
        out = cache_dir(root, c)
        bad = set(compile_tikz(c, [(f"{p.name}.{folder}", t) for p, t in items], out, jobs))
        for p, _ in items:
            if f"{p.name}.{folder}" in bad:
                failed.append(f"{c}/{p.name}")
                continue
            side = i18n.sidecar(root, folder, p.path)
            h = lang_stamp(p, side)
            to_store(os.path.join(out, f"{p.name}.{folder}"), h)
            open(os.path.join(out, f"{p.name}.{folder}.hash"), "w").write(h)
            drawn += 1
    COUNTS["drawn"] += drawn
    COUNTS["failed"] += len(failed)
    bad = set(failed)
    used = uses(root, code) if sides else {}
    for p in sides:
        if f"{p.code}/{p.name}" not in bad:
            alt = ""
            with contextlib.suppress(Exception):
                alt = i18n.alts(i18n.sidecar(root, folder, p.path)).get(p.name, "")
            beside(root, p, record(root, p, used, alt or program_alt(p, loaded, alts)), f".{folder}")
    return drawn, failed


_HEADS: dict[tuple, dict | None] = {}


def _head_record(path: str) -> dict | None:
    """read_record, once for each version of the file, and from the first 64 KB of an SVG, where the record stands
    after the <svg> tag: each build reads the record of each figure of the book."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _HEADS:
        rec = None
        if path.endswith(".svg"):
            with contextlib.suppress(OSError, ValueError):
                m = re.search(r'<metadata id="' + META + r'">([^<]*)</metadata>',
                              open(path, encoding="utf-8").read(65536))
                if m:
                    rec = json.loads(m.group(1).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
        _HEADS[key] = rec if rec is not None else read_record(path)
    return _HEADS[key]


def figure_alt(root: str, code: str, name: str, folder: str = "") -> str:
    """The alt text of a figure for its readers (the pages and the EPUB): the alt of the record of the picture beside
    the program, figs/<code>/<name>.svg (or .png). With the folder of a language, the alt of the map `alt:` of its
    sidecar first (mhb/figlib/i18n.py), then the English one. "" when there is none; the caption stands in."""
    from .figlib import i18n

    base = os.path.join(root, "figs", code, name)
    rec = next((r for r in (_head_record(base + e) for e in (".svg", ".png") if os.path.exists(base + e)) if r), {})
    alt = i18n.norm(rec.get("alt", "") or "")
    src = rec.get("source", "")
    if folder and isinstance(src, str) and src.endswith(".py"):
        with contextlib.suppress(Exception):    # a sidecar that does not read: mhb check reports it
            alt = i18n.alts(os.path.join(root, "i18n", folder, src[:-3] + ".yaml")).get(name) or alt
    return alt


def label_report(root: str, lang: str, code: str = "all", failed: list | None = None,
                 ) -> list[tuple[Program, str, list[str], list[str]]]:
    """For each figure of the volumes: its program, its sidecar (from the root), the labels that the sidecar does not
    translate, and the entries of the sidecar that match no label. The programs run, but nothing is drawn (a draw()
    program draws into a temporary folder). A figure whose program fails (or whose sidecar does not read) is left out
    of the result. When `failed` is a list, each such figure goes into it as (program, sidecar from the root, why), as
    "its program does not run here (ValueError: ...)", so that the check can tell that it did not look at its labels."""
    from .figlib import i18n

    folder = lang_folder(root, lang)
    out = []
    loaded: dict[str, tuple] = {}
    by_file: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for p in programs(root, code):
            side = i18n.sidecar(root, folder, p.path)
            found: list[str] = []
            rel = os.path.relpath(side, root).replace(os.sep, "/")
            what = "its sidecar does not read"
            try:
                # an entry of the sidecar that is the exact text of a label counts, even a single letter
                words = i18n.load(side)
                what = "its program does not run here"
                _produce(p, loaded, os.path.join(tmp, p.name), {}, words, found, lang=lang)    # labels to found
            except Exception as e:  # noqa: BLE001 - a figure that fails has no labels to report
                if failed is not None:
                    failed.append((p, rel, f"{what} ({_last_line(e)})"))
                continue
            by_file.setdefault(side, []).extend(found)
            out.append((p, rel, [x for x in found if not words.get(x)], []))
    # an entry is stale when no figure of its program has the label
    for i, (p, rel, missing, _) in enumerate(out):
        side = os.path.join(root, rel)
        words = i18n.load(side) if os.path.exists(side) else {}
        last = max(j for j, x in enumerate(out) if x[1] == rel)
        if i == last:
            have = set(by_file.get(side, []))
            out[i] = (p, rel, missing, [w for w in words if w not in have])
    return out


def _last_line(e: BaseException) -> str:
    """The last line of the error of a program, as Python prints it ("ValueError: ..."), at most 200 characters."""
    import traceback

    text = "".join(traceback.format_exception_only(type(e), e)).strip().splitlines()
    line = text[-1].strip() if text else type(e).__name__
    return line if len(line) <= 200 else line[:197] + "..."


def _old_alt(p: Program) -> str:
    rec = read_record(os.path.join(p.folder, p.name + ".svg")) or {}
    return rec.get("alt", "")


def pictures_with_no_alt(p: Program) -> list[str]:
    """The pictures of a figure, in English and in each language, whose record has no alt (F008 of mhb check). A
    picture with no record is F003."""
    out = []
    for path in sorted(glob.glob(os.path.join(glob.escape(p.folder), glob.escape(p.name) + ".*"))):
        if not re.fullmatch(re.escape(p.name) + r"(\.[A-Za-z-]+)?\.(svg|png)", os.path.basename(path)):
            continue
        rec = read_record(path)
        if rec is not None and not str(rec.get("alt", "")).strip():
            out.append(path)
    return out


def decorator_alt(p: Program) -> str | None:
    """The alt of the @figure decorator of a figure, read from the text of its program with no Python run: "" for a
    decorator with no alt, and None for a program with no decorator or with an alt that is no plain string."""
    if not p.function:
        return None
    try:
        tree = ast.parse(open(p.path, encoding="utf-8").read())
    except (OSError, SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != p.function:
            continue
        for d in node.decorator_list:
            if isinstance(d, ast.Call) and d.args and isinstance(d.args[0], ast.Constant) and d.args[0].value == p.name:
                kw = next((k for k in d.keywords if k.arg == "alt"), None)
                if kw is None:
                    return ""
                try:
                    v = ast.literal_eval(kw.value)
                except ValueError:
                    return None
                return v if isinstance(v, str) else None
    return None


def program_alt(p: Program, loaded: dict, alts: dict[str, str]) -> str:
    """The alt of the record of a figure. A figure with a decorator takes the alt of the program: the one its run
    gave (`alts`), else the one in the text of the decorator, else the one of the module, which then runs. The
    picture beside it is no source, so a picture that lost its alt does not keep the gap. A program with no
    decorator (tikz() or draw()) has no alt of its own: its record keeps the alt of the picture beside it."""
    if p.name in alts:
        return alts[p.name]
    if not p.function:
        return _old_alt(p)
    alt = decorator_alt(p)
    if alt is None:
        alt = stored_alt(p)
    if alt is None:
        try:
            if p.path not in loaded:
                COUNTS["loaded"] = COUNTS.get("loaded", 0) + 1
                loaded[p.path] = _load(p.path, p.code)
            f = loaded[p.path][1].get(p.name)
            alt = f.alt if f is not None else ""
            keep_alt(p, alt)
        except Exception:       # noqa: BLE001 - a program that does not run: the draw reports it
            alt = _old_alt(p)
    alts[p.name] = alt
    return alt


_ALT_SALT: list[str] = []


def _alt_salt() -> str:
    """What the alt of a program can come from besides what its stamp has: the source of mhb.figlib (the decorator,
    and any words that a program takes from figlib; the stamp has only FIGLIB_DRAWING) and the version of numpy (an
    alt can give a number that the program computes)."""
    if not _ALT_SALT:
        from importlib.metadata import PackageNotFoundError, version
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figlib")
        h = hashlib.sha256()
        for f in sorted(glob.glob(os.path.join(here, "**", "*.py"), recursive=True)):
            h.update(os.path.relpath(f, here).replace(os.sep, "/").encode() + b"\0" + open(f, "rb").read())
        try:
            h.update(f"numpy {version('numpy')}".encode())
        except PackageNotFoundError:
            h.update(b"no numpy")
        _ALT_SALT.append(h.hexdigest())
    return _ALT_SALT[0]


def _alt_path(p: Program) -> str:
    s = stamp(p)
    return os.path.join(store_dir(), s[:2], s, "alt.json")


def stored_alt(p: Program) -> str | None:
    """The alt of the program that a run of it gave before, from the entry of its stamp in the store (alt.json), or
    None. The stamp has the program, its helpers and its data, and alt.json has _alt_salt(), so a stored alt is the
    one that a run gives now. With it, a figure that is current loads no program: _load ran all the 11,000 programs
    of the handbook in each pass of `mhb figs` before mhb 0.2.48, to read the alts that are no plain string."""
    try:
        d = json.load(open(_alt_path(p), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ok = isinstance(d, dict) and d.get("salt") == _alt_salt() and isinstance(d.get("alt"), str)
    return d["alt"] if ok else None


def keep_alt(p: Program, alt: str) -> None:
    """Write the alt of a program that ran into the entry of its stamp, when the store has the entry (a failure to
    write is no fault)."""
    path = _alt_path(p)
    if not os.path.isdir(os.path.dirname(path)) or stored_alt(p) == alt:
        return
    with contextlib.suppress(OSError):
        fd, tmp = tempfile.mkstemp(prefix=".new-", dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"salt": _alt_salt(), "alt": alt}, f, ensure_ascii=False)
        os.replace(tmp, path)


def _done(root: str, p: Program, used, alts, loaded: dict | None = None):
    base = os.path.join(cache_dir(root, p.code), p.name)
    if p.function and p.name in alts:       # the alt of the run that drew it
        keep_alt(p, alts[p.name])
    if os.path.exists(base + ".pdf"):
        pdf_info(base + ".pdf", record(root, p, used, program_alt(p, {} if loaded is None else loaded, alts)))
    open(base + ".hash", "w").write(stamp(p))


def _draw_mpl(f, code: str, base: str):
    from .figlib import mpl

    mpl.setup(code)
    fig = mpl.new(*f.size)
    f.fn(fig)
    mpl.save(fig, base)


# ---------------------------------------------------------------------------------------------- the index
def where(root: str, key: str) -> list[str]:
    """The lines of `mhb figs --where`: the program of a figure (by name or label) and the places that use it."""
    used = uses(root)
    names = {key} if not key.startswith("fig:") else {n for n, us in used.items() for u in us if u.label == key}
    out = []
    for p in programs(root):
        if p.name in names:
            out.append(f"{p.name}: {p.source(root)}")
            out += [f"  used at {u.path}:{u.line} {u.label}".rstrip() for u in used.get(p.name, [])]
            if not used.get(p.name):
                out.append("  not used in the text")
    return out


def _doc(p: Program) -> str:
    """The first line of the docstring of the function (decorator form) or of the module."""
    text = open(p.path, encoding="utf-8").read()
    if p.function:
        m = re.search(rf"def {p.function}\([^)]*\)[^:]*:\s*\n\s*(?:r?\"\"\"|r?''')(.*)", text)
    else:
        m = re.match(r"\s*(?:r?\"\"\"|r?''')(.*)", text)
    return m.group(1).strip().rstrip('"').rstrip("'") if m else ""


def index(root: str, code: str) -> str:
    """The text of figs/<code>/README.md: each figure with its picture, program, label and the places that use it."""
    used = uses(root, code)
    progs = programs(root, code)
    lines = [f"# The figures of {code}", "",
             f"Written by `mhb figs --index --volume {code}`; do not edit. Each picture is drawn from its program by "
             "`mhb figs`; `mhb figs --where NAME` prints the same facts for one figure.", "",
             "| Figure | Program | Label | Used at |", "| --- | --- | --- | --- |"]
    unused = []
    for p in progs:
        pic = next((p.name + e for e in (".svg", ".png") if os.path.exists(os.path.join(p.folder, p.name + e))), "")
        img = f'<img src="{pic}" width="220" alt="{p.name}">' if pic else "(no picture)"
        prog = os.path.basename(p.path) + (f" `{p.function}`" if p.function else "")
        doc = _doc(p)
        cell = f"{img}<br>{p.name}" + (f"<br>{_cell(doc)}" if doc else "")
        us = used.get(p.name, [])
        if not us:
            unused.append(p.name)
        labels = "<br>".join(sorted({u.label for u in us if u.label})) or ""
        at = "<br>".join(f"[{u.path.split('/', 1)[1]}:{u.line}](../../{u.path}#L{u.line})" for u in us)
        lines.append(f"| {cell} | [{prog}]({os.path.basename(p.path)}#L{p.line}) | {labels} | {at} |")
    lines += ["", "## Figures no text uses", ""]
    lines += [f"- {n}" for n in unused] or ["None."]
    return "\n".join(lines) + "\n"


def _cell(s: str) -> str:
    return s.replace("|", "\\|")


def write_index(root: str, code: str = "all") -> list[str]:
    out = []
    for d in sorted(glob.glob(os.path.join(root, "figs", "*"))):
        c = os.path.basename(d)
        if os.path.isdir(d) and (code == "all" or c in code.split(",")):
            path = os.path.join(d, "README.md")
            text = index(root, c)
            if not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
                open(path, "w", encoding="utf-8").write(text)
            out.append(path)
    return out
