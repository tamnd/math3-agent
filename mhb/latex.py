"""The LaTeX and the PDF of a volume.

The Markdown of the volume goes through pandoc with filters/mhb.lua to body.tex. Then the fixes for XeTeX: fallback
fonts for the characters that the main fonts lack, braces round bare scripts, break points in long names, and an empty
group at the start of each script. main.tex sets the words, the colour and the metadata of the volume and inputs
body.tex, and Tectonic makes the PDF.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata

from . import budget, codestyle
from .book import Book
from .content import Volume
from .cover import cover_png, level_name
from .fonts import Fallback
from .paths import asset
from .util import shelf_hue, tex


def pandoc_latex(md: str, log: list[str] | None = None) -> str:
    """The LaTeX of the Markdown of a volume. The warnings of pandoc go to `log`, else to the standard output."""
    cmd = [*nice(), "pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", "latex", "--columns=50",
           "--lua-filter", asset("filters", "mhb.lua"),
           "--top-level-division=chapter", "--wrap=preserve",
           "--syntax-highlighting=" + codestyle.theme()]
    r = subprocess.run(cmd, input=md, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("pandoc failed:\n" + r.stderr[-4000:])
    if r.stderr.strip():
        if log is None:
            print(r.stderr.strip()[:2000])
        else:
            log.append(r.stderr.strip()[:2000])
    return r.stdout


def nice() -> list[str]:
    """The prefix that runs a tool of the build (pandoc, tectonic) at a low priority, so that the books build in
    parallel beside other work: nice -n $MHB_NICE, 10 when it is not set or is no number, no prefix for 0. `mhb
    publish` sets MHB_NICE=0: the release is the work that must get the cores, and on a loaded Mac its processes at
    nice 10 got almost no CPU (the release of 2026-12-23)."""
    try:
        n = int(os.environ.get("MHB_NICE") or 10)
    except ValueError:
        n = 10
    return ["nice", "-n", str(n)] if n > 0 and shutil.which("nice") else []


def copyright_text(book: Book, vol: Volume, version: str, date: str) -> list[str]:
    """The paragraphs of the back of the title page, as plain text. The EPUB uses the same ones."""
    s, se = book.s, book.series
    pre = ", ".join(f"{c} {t}" for c, t in ((c, (book.volume(c).title if book.volume(c) else "")) for c in
                                            vol.prerequisites))
    return [s("book.line", series=se.title, volume=s("book.volume", code=vol.code), title=vol.title,
              edition=s("book.edition", version=version)),
            s("book.copyright", year=date[:4], author=se.author, license=se.license),
            s("book.prerequisites", list=pre) if pre else s("book.no_prerequisites"),
            s("book.built", date=date, version=version)] + translation_notes(book, vol)


def translation_notes(book: Book, vol: Volume) -> list[str]:
    """In a translated volume: a note when a reviewer has not read the translation yet, and in a draft build a note
    on the files that stay English or follow an older English text."""
    t, s = vol.translation, book.s
    if book.lang is None or not t:
        return []
    out = []
    if t.get("draft") or t.get("stale"):
        out.append(s("i18n.unreviewed"))
    if t.get("missing"):
        out.append(s("i18n.incomplete", missing=t["missing"], total=t["total"]))
    if t.get("behind") or t.get("stale"):
        out.append(s("i18n.behind", count=t.get("behind", 0) + t.get("stale", 0)))
    return out


# The settings of main.tex for each language other than English. Vietnamese writes words of one syllable, and a
# syllable is never split at the end of a line: no hyphenation, and more stretch between words instead. Libertinus
# Serif Bold Italic lacks Ơ, ơ, Ư and ư, so the bold italic (bold terms in the italic body of a theorem) is the
# Semibold Italic of Libertinus 7.051, which mhb ships in tex/ under the SIL Open Font License.
LANG_TEX = {
    "vi": r"""\setmainfont{LibertinusSerif}[Extension=.otf,UprightFont=*-Regular,ItalicFont=*-Italic,
  BoldFont=*-Bold,BoldItalicFont=*-SemiboldItalic,Scale=1.0,Numbers=Proportional]
\lefthyphenmin=62 \righthyphenmin=62 \emergencystretch=3em
\AtBeginDocument{\lefthyphenmin=62 \righthyphenmin=62 }
""",
}
LANG_FILES = {"vi": ["LibertinusSerif-SemiboldItalic.otf"]}
# the letters of each language that the text fonts have, though the mono font lacks some: not sent to a fallback font,
# so that they keep the bold and the italic of the text around them
VIETNAMESE = "".join(chr(o) for o in [*range(0xC0, 0x1B1), *range(0x1EA0, 0x1EFA)]
                     if unicodedata.category(chr(o)).startswith("L"))
LANG_LETTERS = {"vi": VIETNAMESE}


def main_tex(book: Book, vol: Volume, version: str, date: str) -> str:
    s, se = book.s, book.series
    title, series, author = tex(vol.title), tex(se.title), tex(se.author)
    volume = tex(s("book.volume", code=vol.code))
    edition = tex(s("book.edition", version=version))
    copy = r"\par ".join(tex(p) for p in copyright_text(book, vol, version, date))
    meta = (f"pdftitle={{{series}, {volume}: {title}}},pdfauthor={{{author}}},pdfsubject={{{title}}},"
            f"pdfkeywords={{{series}, {vol.code}, {tex(vol.level)}}},pdflang={{{s.lang}}}")
    return rf"""\documentclass[10pt,twoside,openany]{{book}}
\RequirePackage{{xcolor}}
\definecolor{{mhbaccent}}{{HTML}}{{{shelf_hue(vol.code)}}}
\usepackage{{math3}}
{LANG_TEX.get(vol.lang, "")}\renewcommand\mhbcontentsname{{{tex(s("book.contents"))}}}
\renewcommand\mhbfigurename{{{tex(s("kind.figure"))}}}
\renewcommand\mhbfigmissing{{{tex(s("figure.missing"))}}}
\renewcommand\mhbvolumeline{{{volume}\enspace·\enspace {title}}}
\hypersetup{{{meta}}}
\begin{{document}}
\frontmatter
\mhbcover{{cover.png}}
\mhbtitlepage{{{series}}}{{{volume}}}{{{title}}}{{{author}}}{{{edition}\enspace·\enspace {tex(date)}}}
\mhbcopyright{{{copy}}}
\tableofcontents
\mainmatter
\input{{body.tex}}
\end{{document}}
"""


_TT = re.compile(r"\\texttt\{((?:[^{}]|\{\})*)\}")


def _breaks(t: str) -> str:
    t = re.sub(r"(\\_|\.|/)(?=.)", r"\1\\allowbreak{}", t)
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", r"\\allowbreak{}", t)   # CamelCase file names


_HREF = re.compile(r"(\\href\{(?:[^{}]|\\[{}])*\})\{((?:[^{}\\]|\\[#_&%])*)\}")


def break_names(tex: str) -> str:
    """Let a long name or path break across lines: after each `_`, `.` and `/`, and inside CamelCase, in inline code
    and in the text of a link. Without this, a Lean name such as Matrix.rank_mul_le_left_of_isUnit runs into the
    margin."""
    tex = _TT.sub(lambda m: r"\texttt{" + _breaks(m[1]) + "}", tex)
    tex = _HREF.sub(lambda m: m[1] + "{" + _breaks(m[2]) + "}", tex)
    # \url and the target of \href print their argument as it is, so a break there would print as text
    return _URL_OR_PATH.sub(lambda m: m[0] if m[1] else _breaks(m[0]), tex)


_PATH = r"(?<![\\{\w/])[A-Z][A-Za-z0-9]*(?:/[A-Z][A-Za-z0-9]*)+(?![\w}])"
_URL_OR_PATH = re.compile(r"(\\(?:url|href)\{(?:[^{}\\]|\\.)*\})|" + _PATH)


_BARE_SCRIPT = re.compile(r"(?<!\\)([_^])(\\(?:math[a-z]+|operatorname\*?|text[a-z]*|boldsymbol)\{[^{}]*\})")


def brace_scripts(tex: str) -> str:
    """Repair math that KaTeX accepts and XeTeX with unicode-math does not: `x_\\mathcal{R}` becomes
    `x_{\\mathcal{R}}`, and `\\not\\leadsto` becomes `\\centernot\\leadsto`."""
    tex = _BARE_SCRIPT.sub(r"\1{\2}", tex)
    # amssymb's \triangle is a macro, not a math character: `Q_\triangle` gives "Missing { inserted"
    tex = re.sub(r"(?<!\\)([_^])(\\triangle)(?![a-zA-Z])", r"\1{\2}", tex)
    # a prime, then a subscript, then a superscript: KaTeX allows it, TeX sees a double superscript
    tex = _PRIME_SUB_SUP.sub(_prime_sub_sup, tex)
    # unicode-math sets \mathrm in the text font, which has no math Greek: `\mathrm{k\Omega}` (a unit) loses its Ω.
    # The Greek letter goes outside, upright from the math font (\symup; \mathup is the text font too).
    tex = _MATHRM_GREEK.sub(lambda m: (r"\mathrm{" + m[1] + "}" if m[1] else "") + r"\symup{" + "\\" + m[2] + "}", tex)
    # unicode-math's \not looks for a negated character; ↝ has none and XeTeX dies ("bad native font flag"),
    # and before a group, as in the negated "|~" \not\mathrel{|\!\sim}, it gives "Missing { inserted"
    tex = re.sub(r"\\not\s*\\mathrel\{([^{}]*)\}", lambda m: r"\centernot{\mathrel{" + m[1] + "}}", tex)
    # the same crash with amssymb's \rhd, \lhd, \unrhd and \unlhd, which are not unicode-math characters
    return re.sub(r"\\not\s*\\(leadsto|rhd|lhd|unrhd|unlhd)(?![a-zA-Z])", r"\\centernot\\\1", tex)


_GREEK = ("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma "
          "tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega").split()
_MATHRM_GREEK = re.compile(r"\\mathrm\{([^{}\\]*)\\(" + "|".join(_GREEK) + r")\s*\}")


_PRIME_SUB_SUP = re.compile(r"(\\[a-zA-Z]+|[A-Za-z0-9)\]}])('+)(_(?:\{[^{}]*\}|\\?[A-Za-z0-9]+))(?=\^)")
_BIG_OPS = {r"\sum", r"\prod", r"\coprod", r"\bigcup", r"\bigcap", r"\bigoplus", r"\int", r"\oint"}


def _prime_sub_sup(m: re.Match) -> str:
    base, primes, sub = m.groups()
    if base in _BIG_OPS:   # Σ'' with limits: amsmath's \sideset
        return r"\sideset{}{" + primes + "}" + base + sub
    return base + primes + sub + "{}"


# Control sequences that stand alone after _ or ^, with no argument: the Greek letters and other symbols.
_SCRIPT_SYMBOLS = set(_GREEK) | set(("varpi varsigma varrho varkappa digamma ell hbar imath jmath infty emptyset "
                                     "varnothing times circ cdot bullet star ast natural sharp flat vee wedge perp "
                                     "exists forall pm mp le ge leq geq partial nabla prime dagger ddagger top bot")
                                    .split())
_SCRIPT = re.compile(r"(?<!\\)([_^])\s*(?:\{(?!\{\})|\\([A-Za-z]+)|([^\s{}\\&$%#^_']))")
_MATH_OR_CODE = re.compile(r"(\\begin\{Verbatim\}.*?\\end\{Verbatim\})|(?<!\\)\\\((.*?)\\\)|(?<!\\)\\\[(.*?)\\\]", re.S)


def _guard_script(m: re.Match) -> str:
    op, cmd, ch = m.groups()
    if cmd is not None:
        return op + "{{}\\" + cmd + "}" if cmd in _SCRIPT_SYMBOLS else m[0]
    return op + "{{}" + (ch + "}" if ch is not None else "")


def guard_scripts(tex: str) -> str:
    """Start each subscript and superscript in mathematics with an empty group: `x_i` becomes `x_{{}i}`.

    When a script starts with a character, XeTeX with an OpenType math font makes a glyph node to find the math
    kerning of the script, and does not release it (make_scripts in xetex-math.c). Each script then keeps about seven
    words of main memory to the end of the run. A long volume can have 400000 scripts, and Tectonic, with a fixed main
    memory of 5000000 words, then stops. After an empty group XeTeX makes no glyph node.
    The empty group adds no space in a script, and only the small OpenType kerning of the script is lost."""
    return _MATH_OR_CODE.sub(lambda m: m[0] if m[1] else _SCRIPT.sub(_guard_script, m[0]), tex)


_VERBATIM = re.compile(r"\\begin\{verbatim\}\n(.*?)\\end\{verbatim\}", re.S)
_VERBATIM_ESC = {"\\": "\\textbackslash{}", "{": "\\{", "}": "\\}"}


def _verbatim(m: re.Match) -> str:
    """A code block with no highlighting. A long Lean term in it: let fvextra break it at any character. A block
    with a letter beyond ASCII takes commands (commandchars), with its backslashes and braces escaped: the font
    fallback (fonts.Fallback) then puts \\mhbfb{B}{→}, or the drawing of ᗮ, in place of the letter, and the
    block prints the glyph, not the command. A block in ASCII stays as it was."""
    opts = "breaklines=true,breakanywhere=true,fontsize=\\small"
    text = m.group(1)
    if not text.isascii():
        opts += ",commandchars=\\\\\\{\\}"
        text = re.sub(r"[\\{}]", lambda c: _VERBATIM_ESC[c[0]], text)
    return "\\begin{Verbatim}[" + opts + "]\n" + text + "\\end{Verbatim}"


def _math_hats(m: re.Match) -> str:
    s = m.group(0)
    return re.sub(r"([A-Za-z])\u0302", r"\\hat{\1}", s) if "\u0302" in s else s


_AUX = ("main.aux", "main.toc", "main.out")


def _aux_state(outdir: str) -> tuple:
    state = []
    for f in _AUX:
        p = os.path.join(outdir, f)
        state.append(open(p, "rb").read() if os.path.exists(p) else None)
    return tuple(state)


def run_tex(outdir: str, max_passes: int = 5, seed: str = ""):
    """Run XeTeX one pass per tectonic process until the aux, toc and bookmark files are stable.

    Within one process tectonic keeps XeTeX's cache of glyph boxes from pass to pass, keyed by font number.
    Once the contents fill in, later passes load the fonts in another order, and a small font can get the
    boxes of a large one: a line with a 7 pt cross-reference got the height of a 54 pt chapter number.
    A fresh process for every pass has no such cache.

    With `seed` (a folder), the run starts from the aux, toc and bookmark files that the last good build of the
    volume left there, and leaves its own there. A volume with a small change then needs one pass, or two, in place
    of three: the passes still go on until the files are stable, so the result is the same."""
    for f in _AUX:
        p = os.path.join(outdir, f)
        if seed and os.path.exists(os.path.join(seed, f)):
            shutil.copyfile(os.path.join(seed, f), p)
        elif os.path.exists(p):
            os.remove(p)
    passes = 0
    while True:
        before = _aux_state(outdir)
        r = subprocess.run([*nice(), "tectonic", "-X", "compile", "--keep-logs", "--keep-intermediates", "-r", "0",
                            "main.tex"], cwd=outdir, capture_output=True, text=True)
        passes += 1
        if r.returncode or _aux_state(outdir) == before or passes >= max_passes:
            break
    if seed and r.returncode == 0:
        try:            # each file whole: another run may read the seed at the same time
            os.makedirs(seed, exist_ok=True)
            for f in _AUX:
                if os.path.exists(os.path.join(outdir, f)):
                    tmp = os.path.join(seed, f".{f}.{os.getpid()}.{threading.get_ident()}")
                    shutil.copyfile(os.path.join(outdir, f), tmp)
                    os.replace(tmp, os.path.join(seed, f))
        except OSError:
            pass        # the seed is a help: the next build makes all its passes
    toc = os.path.join(outdir, "main.toc")
    toc = open(toc, encoding="utf-8", errors="replace").read() if os.path.exists(toc) else ""
    for f in os.listdir(outdir):   # the intermediates are not part of the build
        if f.startswith("main.") and f not in ("main.tex", "main.pdf", "main.log", "main.epub"):
            os.remove(os.path.join(outdir, f))
    return r, passes, toc


def cover(book: Book, vol: Volume, outdir: str, version: str) -> bytes:
    """Draw cover.png into outdir, and give back the bytes of the same cover with @VERSION@ in place of the version,
    for the key of the book (bookstore.output_key): the edition is the only text of the cover that a release
    changes."""
    import tempfile
    s = book.s
    args = (vol, book.series.title, book.series.author, s("book.volume", code=vol.code))
    cover_png(*args, s("book.edition", version=version), os.path.join(outdir, "cover.png"), level=level_name(s, vol))
    with tempfile.TemporaryDirectory() as tmp:
        p = cover_png(*args, s("book.edition", version="@VERSION@"), os.path.join(tmp, "c.png"),
                      level=level_name(s, vol))
        return open(p, "rb").read()


def prepare(book: Book, vol: Volume, md: str, outdir: str, version: str, date: str,
            log: list[str] | None = None) -> tuple[dict, dict]:
    """Write the LaTeX source of a volume into outdir: body.tex (pandoc and the fixes for XeTeX), main.tex, the
    style files and the cover. Give back the info for the report, and the sources for the key of the book
    (bookstore.output_key), with the version and the date left out of main.tex and of the cover."""
    os.makedirs(outdir, exist_ok=True)
    t0 = time.time()
    open(os.path.join(outdir, "body.md"), "w").write(md)
    body = pandoc_latex(md, log)
    body = _VERBATIM.sub(_verbatim, body)
    t1 = time.time()
    fb = Fallback(keep=LANG_LETTERS.get(vol.lang, ""))
    body = fb.apply(body)
    body = brace_scripts(body)
    body = break_names(body)
    # ⧺ (concatenation) is absent from Libertinus Math; in mathematics it is drawn as two overlapping plus signs
    body = re.sub(r"(?<!\}\{)⧺", lambda m: r"\mathbin{+\mkern-10mu+}", body)
    # the outer joins ⟕ ⟖ ⟗ are absent from Libertinus Math; in mathematics they come from STIX Two Math
    body = re.sub(r"(?<!\}\{)([⟕⟖⟗])", lambda m: r"\mathbin{\text{\mhbfbC " + m.group(1) + "}}", body)
    # so is the diamond operator ⋄ (\diamond, U+22C4); as a bare subscript (the diamond norm, `\|X\|_\diamond`)
    # the replacement needs braces, or TeX stops with "Missing { inserted"
    body = re.sub(r"(?<!\\)([_^])\s*\\diamond(?![a-zA-Z])", lambda m: m.group(1) + r"{\text{\mhbfbC ⋄}}", body)
    body = re.sub(r"\\diamond(?![a-zA-Z])", lambda m: r"\mathbin{\text{\mhbfbC ⋄}}", body)
    # a combining circumflex (U+0302) after a letter in mathematics, as in N̂, has no glyph there: it is \hat
    body = re.sub(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", _math_hats, body, flags=re.S)
    body = guard_scripts(body)
    code = codestyle.latex()
    open(os.path.join(outdir, "body.tex"), "w").write(body)
    open(os.path.join(outdir, "main.tex"), "w").write(main_tex(book, vol, version, date))
    shutil.copy(asset("tex", "math3.sty"), outdir)
    open(os.path.join(outdir, "mhbcode.tex"), "w").write(code)
    for f in LANG_FILES.get(vol.lang, []):
        shutil.copy(asset("tex", f), outdir)
    parts = {"tex/body.tex": body, "tex/main.tex": main_tex(book, vol, "@VERSION@", "@DATE@"),
             "tex/mhbcode.tex": code, "tex/files": ",".join(LANG_FILES.get(vol.lang, [])),
             "cover": cover(book, vol, outdir, version)}
    info = {"pandoc_s": round(t1 - t0, 1), "missing_glyphs": dict(sorted(fb.missing.items(), key=lambda x: -x[1]))}
    return info, parts


def compile_pdf(book: Book, vol: Volume, outdir: str, seed: str = "") -> dict:
    """Run tectonic on the source that prepare() wrote: main.pdf, its pages, and the page counts for the budget
    check."""
    info: dict = {}
    t2 = time.time()
    r, passes, toc = run_tex(outdir, seed=seed)
    info["tectonic_s"] = round(time.time() - t2, 1)
    info["passes"] = passes
    info["ok"] = r.returncode == 0
    if r.returncode:
        info["error"] = (r.stdout + r.stderr)[-6000:]
    pdfp = os.path.join(outdir, "main.pdf")
    if os.path.exists(pdfp):
        info["pdf"] = pdfp
        if n := pdf_pages(pdfp):
            info["pages"] = n
        if r.returncode == 0 and info.get("pages") and vol.lang == "en":
            budget.record(book.root, vol, toc, info["pages"])   # for the budget check (B001, B002)
    return info


def build(book: Book, vol: Volume, md: str, outdir: str, version: str, date: str, pdf: bool = True,
          seed: str = "") -> dict:
    """prepare() and, with `pdf`, compile(): the LaTeX source and the PDF of a volume in outdir."""
    info, _ = prepare(book, vol, md, outdir, version, date)
    if pdf:
        info.update(compile_pdf(book, vol, outdir, seed))
    return info


def pdf_pages(path: str) -> int:
    """The number of pages of a PDF: from `pdfinfo` of poppler, else from the page objects in the file, else 0."""
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
        for line in out.splitlines():
            if line.startswith("Pages:"):
                return int(line.split()[-1])
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        data = open(path, "rb").read()
    except OSError:
        return 0
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
