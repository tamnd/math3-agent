"""Draw the gallery of the figure library: every example in docs/figures/examples/ as a small PNG in docs/figures/,
and the page docs/figures/gallery.md with each picture and its program.

    uv run python scripts/gallery.py          # needs tectonic, pdftocairo and pdfseparate

The PNGs are 8-bit palette images at 150 dpi, each less than 60 KB.
"""

from __future__ import annotations

import glob
import inspect
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mhb import figs  # noqa: E402
from mhb.figlib import make  # noqa: E402

OUT = os.path.join(ROOT, "docs", "figures")
DPI = 150
LIMIT = 60_000


def png(pdf: str, dest: str):
    """Rasterise one page, trim the white margin and keep a palette image (small, and the same each run)."""
    from PIL import Image

    stem = dest[:-4]
    subprocess.run(["pdftocairo", "-png", "-r", str(DPI), "-singlefile", pdf, stem], check=True)
    figs.trim(dest, pad=10)
    im = Image.open(dest).convert("RGB").quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=0)
    im.save(dest, optimize=True)


def main() -> int:
    pages = []
    failed = 0
    for path in sorted(glob.glob(os.path.join(OUT, "examples", "*.py"))):
        code = re.search(r'^CODE = "(\w+)"', open(path).read(), re.M).group(1)
        mod, registered = figs._load(path, code)
        items = [(name, make(f)) for name, f in registered.items()]
        with tempfile.TemporaryDirectory() as tmp:
            bad = figs.compile_tikz(code, items, tmp)
            failed += len(bad)
            for name, _ in items:
                if name not in bad:
                    png(os.path.join(tmp, name + ".pdf"), os.path.join(OUT, name + ".png"))
        pages.append((path, mod, registered))
    write_page(pages)
    big = [p for p in glob.glob(os.path.join(OUT, "*.png")) if os.path.getsize(p) > LIMIT]
    for p in big:
        print(f"{os.path.relpath(p, ROOT)}: {os.path.getsize(p)} bytes, more than {LIMIT}", file=sys.stderr)
    n = sum(len(r) for *_, r in pages)
    print(f"{n} examples drawn, {failed} failed")
    return 1 if failed or big else 0


def write_page(pages):
    out = ["# Gallery of the figure library", "",
           "Each picture is drawn by the program under it. The programs are in docs/figures/examples/, and"
           " `uv run python scripts/gallery.py` draws them again. The rules and the API are in"
           " [figures.md](../figures.md).", ""]
    for path, mod, registered in pages:
        out += [f"## {os.path.basename(path)}", "", (mod.__doc__ or "").strip().split("\n")[0], ""]
        for name, f in registered.items():
            doc = inspect.getdoc(f.fn) or ""
            src = inspect.getsource(f.fn)
            src = re.sub(r'\n    """.*?"""\n', "\n", src, count=1, flags=re.S)
            out += [f"### {name}", "", doc, "", f"![{name}]({name}.png)", "", "```python", src.rstrip(), "```", ""]
    open(os.path.join(OUT, "gallery.md"), "w").write("\n".join(out))


if __name__ == "__main__":
    sys.exit(main())
