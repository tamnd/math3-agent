"""The EPUB of a volume: the Markdown of the volume, then pandoc, then EPUB 3 with MathML. Each chapter is a file
of its own. The filter puts the number of a heading in front of its text."""

from __future__ import annotations

import html
import os
import re
import subprocess
import time
import zipfile

from . import codestyle
from .book import Book
from .content import Volume
from .cover import cover_png, level_name
from .latex import copyright_text
from .paths import ASSETS, asset
from .util import shelf_hue


def volume_css(vol: Volume, outdir: str) -> str:
    """web/book.css with the blue of the template replaced by the hue of the shelf."""
    hue = shelf_hue(vol.code)
    rgb = [int(hue[i:i + 2], 16) for i in (0, 2, 4)]
    dark = "".join(f"{int(c * 0.75):02X}" for c in rgb)
    tint = "".join(f"{int(c + (255 - c) * 0.94):02X}" for c in rgb)
    soft = "".join(f"{int(c + (255 - c) * 0.6):02X}" for c in rgb)
    css = open(asset("web", "book.css"), encoding="utf-8").read()
    css = (css.replace("#2B59C3", f"#{hue}").replace("#20448f", f"#{dark}")
              .replace("#F1F4FB", f"#{tint}").replace("#A9B9E3", f"#{soft}"))
    css += "\n/* the colours of the code, from mhb/codestyle.py */\n" + codestyle.token_css()
    path = os.path.join(outdir, "epub.css")
    open(path, "w", encoding="utf-8").write(css)
    return path


def _q(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def metadata(book: Book, vol: Volume, version: str, date: str) -> str:
    se, s = book.series, book.s
    return f"""---
title:
- type: main
  text: "{_q(vol.title)}"
- type: subtitle
  text: "{_q(se.title)}, {_q(s("book.volume", code=vol.code))}"
creator:
- role: author
  text: "{_q(se.author)}"
publisher: "{_q(se.title)}"
date: "{date}"
lang: {s.lang}
toc-title: "{_q(s("book.contents"))}"
identifier:
- scheme: URI
  text: "urn:math3:{vol.code}-{vol.slug}:{version}"
rights: "{_q(se.license)}"
subject: "{_q(se.title)}; {vol.code}; {_q(vol.level)}"
...
"""


def copyright_md(book: Book, vol: Volume, version: str, date: str) -> str:
    paras = copyright_text(book, vol, version, date)
    return f"# {book.s('book.about')} {{.unnumbered .unlisted}}\n\n" + "\n\n".join(paras) + "\n"


# TeX that pandoc's MathML writer (texmath) cannot read and prints as source. XeTeX reads all of it; the EPUB
# gets equivalent forms: `{n \atop k}`, `\xRightarrow{a}`, `\textsc{update}` (a procedure name; MathML has no small
# capitals, so capitals), `{\rm best}`, `\cfrac`, `\tbinom` and `\bmod`.
_MATH = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$[^$\n]+\$", re.S)
_MATHML = [
    (re.compile(r"(?<!\\)\{\s*([^{}$]*?)\s*\\atop\s*([^{}$]*?)\s*(?<!\\)\}"),
     lambda m: "{\\begin{matrix}" + m[1] + "\\\\" + m[2] + "\\end{matrix}}"),
    (re.compile(r"(\\left(?:\\[A-Za-z]+|\\.|.))\s*([^{}$]*?)\s*\\atop\s*([^{}$]*?)\s*(\\right(?:\\[A-Za-z]+|\\.|.))"),
     lambda m: m[1] + " \\begin{matrix}" + m[2] + "\\\\" + m[3] + "\\end{matrix} " + m[4]),
    (re.compile(r"\\texttt\{([^{}$]*)\}"), lambda m: "\\texttt{" + m[1].replace("\\dots", "...") + "}"),
    (re.compile(r"\\dbinom(?![A-Za-z])"), lambda m: "\\binom"),
    (re.compile(r"\\xRightarrow\{([^{}$]*)\}"), lambda m: "\\overset{" + m[1] + "}{\\Rightarrow}"),
    (re.compile(r"\\textsc\{([^{}$]*)\}"), lambda m: "\\text{" + m[1].upper() + "}"),
    (re.compile(r"\{\\rm\s+([^{}$]*)\}"), lambda m: "\\mathrm{" + m[1] + "}"),
    (re.compile(r"\\cfrac(?![A-Za-z])"), lambda m: "\\dfrac"),
    # texmath has no \varprojlim and \varinjlim: the limit with an arrow under it
    (re.compile(r"\\varprojlim(?![A-Za-z])"), lambda m: "\\underset{\\longleftarrow}{\\lim}"),
    (re.compile(r"\\varinjlim(?![A-Za-z])"), lambda m: "\\underset{\\longrightarrow}{\\lim}"),
    (re.compile(r"\\tbinom(?![A-Za-z])"), lambda m: "\\binom"),
    (re.compile(r"\\bmod(?![A-Za-z])"), lambda m: "\\mathbin{\\mathrm{mod}}"),
    # texmath cannot read \not before a group, as in a negated "|~"
    (re.compile(r"\\not\s*\\mathrel\{\|\\!\\sim\}"), lambda m: "\\mathrel{|\\!\\nsim}"),
    # texmath has \big but not the relation sizes \bigm, \Bigm, \biggm, \Biggm (as in P(A \bigm| B))
    (re.compile(r"\\(big|Big|bigg|Bigg)m(?![A-Za-z])\s*(\\\||\\[A-Za-z]+|.)"),
     lambda m: "\\mathrel{\\" + m[1] + m[2] + "}"),
]


def mathml_safe(md: str) -> str:
    def span(m: re.Match) -> str:
        t = m.group(0)
        for rx, f in _MATHML:
            t = rx.sub(f, t)
        return t
    return _MATH.sub(span, md)


_HEADING = re.compile(r"^(#{1,6} .*?)(?:\s*(?<!\])\{([^{}]*)\})?\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def heading_ids(md: str) -> str:
    """Give every heading without an identifier one of its own (`h-1`, `h-2` and so on). Pandoc's EPUB writer would
    otherwise make one from the text, and a heading "Rank" could take the identifier `rank` of another block, and
    its links."""
    out, fence, n = [], None, 0
    for ln in md.split("\n"):
        f = _FENCE.match(ln)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif f.group(1)[0] == fence:
                fence = None
        elif fence is None and ln.startswith("#") and (m := _HEADING.match(ln)):
            attrs = m.group(2) or ""
            if not re.search(r"(^|\s)#", attrs):
                n += 1
                ln = f"{m.group(1)} {{#h-{n}{' ' + attrs if attrs else ''}}}"
        out.append(ln)
    return "\n".join(out)


def build(book: Book, vol: Volume, md: str, outdir: str, version: str, date: str) -> dict:
    os.makedirs(outdir, exist_ok=True)
    t = time.time()
    src = os.path.join(outdir, "epub.md")
    open(src, "w", encoding="utf-8").write(metadata(book, vol, version, date) + "\n"
                                           + copyright_md(book, vol, version, date) + "\n\n"
                                           + heading_ids(mathml_safe(md)))
    cover = os.path.join(outdir, "cover.png")
    cover_png(vol, book.series.title, book.series.author, book.s("book.volume", code=vol.code),
              book.s("book.edition", version=version), cover, level=level_name(book.s, vol))
    out = os.path.join(outdir, "main.epub")
    cmd = ["pandoc", src, "-f", "markdown-auto_identifiers-raw_tex", "-t", "epub3", "-o", out,
           "--lua-filter", asset("filters", "mhb.lua"),
           "--math-method=mathml", "--toc", "--toc-depth=3", "--split-level=1",
           "--css", volume_css(vol, outdir),
           "--epub-cover-image", cover, "--resource-path", outdir + ":" + ASSETS,
           "--syntax-highlighting=" + codestyle.theme()]
    r = subprocess.run(cmd, capture_output=True, text=True)
    info = {"epub_s": round(time.time() - t, 1), "epub_ok": r.returncode == 0}
    if r.returncode:
        info["error"] = r.stderr[-4000:]
    elif r.stderr.strip():
        info["epub_warnings"] = r.stderr.count("[WARNING]")
        open(os.path.join(outdir, "epub.log"), "w").write(r.stderr)
    if os.path.exists(out):
        fix_epub(out, {"toc": book.s("book.contents"), "cover": book.s("book.cover")})
        info["epub"] = out
        info["epub_mb"] = round(os.path.getsize(out) / 1e6, 1)
    return info


# `log n` in MathML is <mi>log</mi><mo>&#8289;</mo>; WebKit and Blink, which most reading systems use, put no
# space around it, so `n log n` prints as `nlogn`. A thin space on both sides, as TeX gives.
_FN = re.compile(r'(<mrow>)?(<mi mathvariant="normal">[A-Za-z]{2,}\*?</mi><mo>&#8289;</mo>)(</mrow>)?')
_SP = '<mspace width="0.1667em"></mspace>'


# The landmarks of nav.xhtml, the list of the cover and the contents for the reading system, take their names from
# pandoc in its own words; the fixed words of the book are in strings.yaml.
_LANDMARK = re.compile(r'(<a href="[^"]*" epub:type="(toc|cover)">)[^<]*(</a>)')


def fix_epub(path: str, landmarks: dict[str, str]) -> None:
    """Put a thin space around the functions of the MathML, and the words of the book on the landmarks."""
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.endswith(".xhtml"):
                text = _FN.sub(lambda m: (m.group(1) or "") + _SP + m.group(2) + _SP + (m.group(3) or ""),
                               data.decode())
                if item.filename.endswith("nav.xhtml"):
                    text = _LANDMARK.sub(lambda m: m.group(1) + html.escape(landmarks[m.group(2)]) + m.group(3), text)
                data = text.encode()
            # mimetype first and stored, as EPUB requires
            zout.writestr(item, data, compress_type=zipfile.ZIP_STORED if item.filename == "mimetype"
                          else zipfile.ZIP_DEFLATED)
    os.replace(tmp, path)
