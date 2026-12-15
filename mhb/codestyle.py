"""The look of the code listings, in one place for the PDF, the EPUB and the web reader.

Pandoc (its highlighter, skylighting) cuts a code block into tokens: a keyword, a string, a comment and so on. Each
kind of token is a macro \\KeywordTok{...} in LaTeX and a <span class="kw"> in HTML. TOKENS below gives each kind a
role (ink, keyword, string or comment) and a weight and a slant, and ROLES gives each role its colour in the light
and the dark theme. The colours are those of the book: the ink, two greys and the one blue. Nothing else in mhb sets
the colour of a token:

- latex() gives the colours and the Tok macros of tex/math3.sty (latex.py writes them to mhbcode.tex);
- theme() writes the same style as a pandoc theme, given to pandoc with --syntax-highlighting for the three outputs
  (the EPUB takes its colours from it);
- web_css() gives /read/code-<hash>.css of the web reader, with the dark theme and the layout of a listing on screen.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile

# role: (light, dark), as hex RGB
ROLES = {
    "ink": ("1a1a1a", "e8e8e6"),
    "keyword": ("1f4e8a", "8db4e6"),    # the one blue of the book
    "string": ("4a4a4a", "c2c2bf"),     # a dark grey
    "comment": ("6b6b6b", "959591"),    # the grey of secondary text
}

# pandoc token: (short class of the HTML, role, bold, italic)
TOKENS = {
    "Keyword": ("kw", "keyword", False, False),
    "ControlFlow": ("cf", "keyword", False, False),
    "Import": ("im", "keyword", False, False),
    "Preprocessor": ("pp", "keyword", False, False),
    "DataType": ("dt", "ink", False, False),
    "BuiltIn": ("bu", "ink", False, False),
    "Function": ("fu", "ink", False, False),
    "Variable": ("va", "ink", False, False),
    "Operator": ("op", "ink", False, False),
    "Other": ("ot", "ink", False, False),
    "Extension": ("ex", "ink", False, False),
    "Attribute": ("at", "ink", False, False),
    "Constant": ("cn", "ink", False, False),
    "DecVal": ("dv", "ink", False, False),
    "BaseN": ("bn", "ink", False, False),
    "Float": ("fl", "ink", False, False),
    "String": ("st", "string", False, False),
    "VerbatimString": ("vs", "string", False, False),
    "SpecialString": ("ss", "string", False, False),
    "Char": ("ch", "string", False, False),
    "SpecialChar": ("sc", "string", False, False),
    "Comment": ("co", "comment", False, True),
    "Documentation": ("do", "comment", False, True),
    "Annotation": ("an", "comment", False, True),
    "CommentVar": ("cv", "comment", False, True),
    "Information": ("in", "comment", False, True),
    "Warning": ("wa", "comment", True, True),
    "RegionMarker": ("re", "comment", False, False),
    "Alert": ("al", "ink", True, False),     # no red in the book: an alert is bold ink
    "Error": ("er", "ink", True, False),
}

LINES_KEPT = 16     # a listing of at most this many lines is not broken across pages in the PDF


def latex() -> str:
    """The colours of the roles and one \\<Token>Tok macro for each token, for tex/math3.sty."""
    out = ["% made by mhb/codestyle.py: the colours of the tokens of a code listing"]
    out += [rf"\definecolor{{mhbcode{r}}}{{HTML}}{{{light.upper()}}}" for r, (light, _) in ROLES.items()]
    out.append(r"\newcommand{\NormalTok}[1]{#1}")
    for name, (_, role, bold, italic) in TOKENS.items():
        body = "#1"
        if italic:
            body = rf"\textit{{{body}}}"
        if bold:
            body = rf"\textbf{{{body}}}"
        if role != "ink":
            body = rf"\textcolor{{mhbcode{role}}}{{{body}}}"
        out.append(rf"\newcommand{{\{name}Tok}}[1]{{{body}}}")
    return "\n".join(out) + "\n"


def theme_dict() -> dict:
    """The style as a pandoc theme (the JSON of KDE syntax highlighting), in the light colours."""
    styles = {}
    for name, (_, role, bold, italic) in TOKENS.items():
        styles[name] = {"text-color": None if role == "ink" else "#" + ROLES[role][0], "background-color": None,
                        "bold": bold, "italic": italic, "underline": False}
    return {"text-color": None, "background-color": None, "line-number-color": "#" + ROLES["comment"][0],
            "line-number-background-color": None, "text-styles": styles}


def theme(folder: str | None = None) -> str:
    """Write the pandoc theme into folder (default: mhb/ in the temporary folder) and give its path, for pandoc
    --syntax-highlighting=PATH."""
    folder = folder or os.path.join(tempfile.gettempdir(), "mhb")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "mhb-code.theme")
    text = json.dumps(theme_dict(), indent=1) + "\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
        fd, tmp = tempfile.mkstemp(prefix=".mhb-code.", dir=folder)     # whole: builds in parallel read it
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    return path


def _rules(dark: bool) -> list[str]:
    out = []
    pre = ':root[data-theme="dark"] ' if dark else ""
    for _, (cls, role, bold, italic) in TOKENS.items():
        decl = []
        if role != "ink":
            decl.append(f"color: #{ROLES[role][1 if dark else 0]};")
        if not dark:
            if bold:
                decl.append("font-weight: 700;")
            if italic:
                decl.append("font-style: italic;")
        if decl:
            out.append(f"{pre}code span.{cls} {{ {' '.join(decl)} }}")
    return out


# The layout of a listing on the web: the file name in grey over it, a light tint and no border, the lines as in the
# file with a scroll bar inside the block when a line is wider than the column (the page itself never scrolls
# sideways), and the code at no less than 15 px. On a wide screen a listing may take up to 9rem of the empty column at
# the right of the text, so that a line of 80 characters needs no scroll bar.
WEB_LAYOUT = """\
.prose div.codesrc { margin: 1.5rem 0 .25rem; font-size: 1rem; line-height: 1.4; color: var(--ink-3); }
.prose div.codesrc p { margin: 0; text-indent: 0; }
.prose div.codesrc code { background: none; padding: 0; font-size: 1em; color: inherit; }
.prose div.codesrc a { color: inherit; text-decoration-color: var(--rule); }
.prose div.codesrc a:hover { color: var(--accent); text-decoration-color: currentColor; }
.prose div.codesrc + div.sourceCode, .prose div.codesrc + pre { margin-top: 0; }
.prose div.sourceCode { margin: 1.2rem 0 1.5rem; max-width: 100%; }
.prose pre.sourceCode { margin: 0; overflow-x: auto; -webkit-overflow-scrolling: touch; background: var(--code-bg);
  padding: .8rem 1rem; font-size: max(15px, .8em); line-height: 1.5; tab-size: 4; white-space: pre; }
.prose pre.sourceCode code { background: none; padding: 0; font-size: 1em; color: var(--ink); }
.prose pre.sourceCode code > span { display: inline; }
@media (min-width: 84rem) {
  .prose div.sourceCode { width: max-content; min-width: 100%; max-width: calc(100% + 9rem); }
}
"""


def token_css() -> str:
    """The tokens in the light colours, for the EPUB (pandoc puts the same rules from theme() in each page; a reader
    that drops them still finds these in epub.css)."""
    return "\n".join(_rules(False)) + "\n"


def web_css() -> str:
    """/read/code-<hash>.css of the reader: the layout of a listing, and the tokens in the light and the dark theme."""
    return ("/* made by mhb/codestyle.py: the code listings of the reader */\n" + WEB_LAYOUT
            + "\n".join(_rules(False)) + "\n" + "\n".join(_rules(True)) + "\n")


def web_css_name() -> str:
    """The name of the file of web_css(), with a short hash of its text, so that a new style is never cached."""
    return "code-" + hashlib.sha256(web_css().encode()).hexdigest()[:8] + ".css"


_ANCHOR = re.compile(r'<a href="#cb\d+-\d+" aria-hidden="true" tabindex="-1"></a>')
_SRC = re.compile(r'(<div class="codesrc">\s*<p>)<code>(examples/[^<"]+)</code>(</p>)')


def web_html(text: str, source_url: str) -> str:
    """The highlighted code of pandoc's HTML for the reader: without the empty anchor of each line (no line numbers,
    nothing extra when a reader copies the code), and the file name over a listing as a link to the file."""
    text = _ANCHOR.sub("", text)
    return _SRC.sub(lambda m: f'{m.group(1)}<a href="{source_url}{m.group(2)}"><code>{m.group(2)}</code></a>'
                    f'{m.group(3)}', text)
