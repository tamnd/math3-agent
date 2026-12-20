"""F007: the colours of a figure program come from the palette of docs/figures.md. The check reads the program with
the ast module and runs nothing, so it is fast and it sees the program as the writer wrote it.

Two faults of the colour rule pass the build. A hex colour such as "#1D4ED8" goes into the TikZ as an RGB value, so
the picture shows a colour that is not in the palette of the volume, or a series colour that make() does not see as
one: a figure with the accent and "#1D4ED8" mixes the accent with series1, and make() stops only for the names. And a
colour of xcolor such as "black!8" is not a palette colour. The check gives one warning for each of these, at the
line of the program, and one warning for a figure that uses the accent and a series colour (a name or the hex of
one)."""

from __future__ import annotations

import ast
import re

from .figlib import style

PALETTE = ("ink", "muted", "light", "white", "grey", "accent") + tuple(f"series{i}" for i in range(1, 6))
NAMES = "|".join(PALETTE)
MIX = re.compile(rf"(?:{NAMES})(?:!\d+(?:!(?:{NAMES}))?)*")         # accent, accent!20, ink!50!white
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
ACCENT = re.compile(r"\baccent\b")
SERIES = re.compile(r"\bseries[1-5]\b")
KEYWORDS = {"color", "fill", "lcolor", "last_color", "halo"}          # the colour arguments of mhb.figlib
TIKZ = re.compile(r"\\(?:draw|fill|filldraw|node|path|shade)\b")     # a string of TikZ code, in a raw program
BASE = {"ink": style.INK, "muted": style.MUTED, "light": style.LIGHT} | {f"series{i + 1}": c
                                                                         for i, c in enumerate(style.SERIES)}


def _rgb(h: str) -> tuple[int, ...]:
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _name(hexc: str) -> str:
    """The palette colour that a hex colour is, as Python for the program ('"series1"', 'tint("series1", 0.7)'), or
    ''. A tint matches when no channel is more than 2 away, so a colour that a writer took from a picture counts."""
    got = _rgb(hexc[1:].upper())
    if got == (255, 255, 255):
        return '"white"'
    d, name, k = min((max(abs(a - b) for a, b in zip(got, _rgb(style.tint(base, k / 100)), strict=True)), name, k)
                     for name, base in BASE.items() for k in range(100))
    if d > 2:
        return ""
    return f'"{name}"' if k == 0 else f'tint("{name}", {k / 100:g})'


def _defs(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """The nodes of the module that define each top-level name: assignments, functions and classes."""
    out: dict[str, list[ast.AST]] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.setdefault(node.name, []).append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        out.setdefault(n.id, []).append(node)
    return out


def _reach(start: ast.AST, defs: dict[str, list[ast.AST]]) -> list[ast.AST]:
    """The node and the top-level definitions that it uses, and the ones that those use, and so on."""
    seen, todo, out = set(), [start], []
    while todo:
        node = todo.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        out.append(node)
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                todo += defs.get(n.id, [])
    return out


def _strings(nodes: list[ast.AST]) -> list[ast.Constant]:
    return [n for node in nodes for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _uses(s: str) -> tuple[bool, bool]:
    """Whether one string constant names the accent, and whether it names a series colour: a colour value (accent,
    accent!20, "#1D4ED8") or a string of TikZ code with the name in it."""
    v = s.strip()
    if HEX.fullmatch(v):
        return False, "series" in _name(v)
    if MIX.fullmatch(v) or TIKZ.search(v):
        return bool(ACCENT.search(v)), bool(SERIES.search(v))
    return False, False


def _colour_args(tree: ast.AST) -> list[ast.Constant]:
    """The string constants given as a colour: color=, fill= and the like, and the first argument of tint()."""
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        vals = [k.value for k in n.keywords if k.arg in KEYWORDS]
        f = n.func
        if (isinstance(f, ast.Name) and f.id == "tint" or isinstance(f, ast.Attribute) and f.attr == "tint") and n.args:
            vals.append(n.args[0])
        for v in vals:
            out += _values(v)
    return out


def _values(v: ast.AST) -> list[ast.Constant]:
    """The string constants that an argument can be: the constant, or the branches of `a if c else b` and `a or b`.
    Not the parts of an f-string, nor the constants of a test."""
    if isinstance(v, ast.Constant) and isinstance(v.value, str):
        return [v]
    if isinstance(v, ast.IfExp):
        return _values(v.body) + _values(v.orelse)
    if isinstance(v, ast.BoolOp):
        return [c for x in v.values for c in _values(x)]
    return []


def check(text: str, figures: list[tuple[str, str]]) -> list[tuple[int, int, str, str]]:
    """The F007 warnings of one program file: (line, column, message, hint). `figures` holds the name of each figure
    of the file and its decorated function (figs.scan); a figure with no function is the whole file."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    out = []
    for c in _strings([tree]):
        v = c.value.strip()
        if HEX.fullmatch(v):
            name = _name(v)
            hint = f"write {name}, the same colour from the palette" if name else \
                "use a palette colour (ink, muted, light, the accent or series1 to series5) or a tint of one"
            out.append((c.lineno, c.col_offset + 1, f"the program writes the colour {v} as hex", hint))
    for c in _colour_args(tree):
        v = c.value.strip()
        if v and not HEX.fullmatch(v) and not MIX.fullmatch(v):
            out.append((c.lineno, c.col_offset + 1, f'the colour "{v}" is not a palette colour',
                        "use ink, muted, light, white, the accent or series1 to series5, or a tint of one"))
    defs = _defs(tree)
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name, function in figures:
        reached = _reach(funcs[function], defs) if function in funcs else [tree]
        accent, series = [], []
        for c in _strings(reached):
            a, s = _uses(c.value)
            if a:
                accent.append(c)
            if s:
                series.append(c)
        if accent and series:
            a, s = min(accent, key=lambda c: c.lineno), min(series, key=lambda c: c.lineno)
            out.append((s.lineno, s.col_offset + 1, f'the figure {name} uses the accent (line {a.lineno}) and the '
                        f'series colour "{s.value}"', "a figure uses the accent or the series colours, not both"))
    return sorted(set(out))
