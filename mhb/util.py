"""Small helpers shared by the writers."""

from __future__ import annotations

import colorsys
import re

_TEX_SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&",
                "#": r"\#", "^": r"\textasciicircum{}", "_": r"\_", "%": r"\%", "~": r"\textasciitilde{}"}


def tex(s: str) -> str:
    """Escape plain text for LaTeX; $…$ stays mathematics."""
    out = []
    for i, part in enumerate(re.split(r"(\$[^$]+\$)", s)):
        if i % 2:
            out.append(r"\(" + part[1:-1] + r"\)")
        else:
            out.append("".join(_TEX_SPECIAL.get(c, c) for c in part))
    return "".join(out)


def shelf_hue(code: str) -> str:
    """One hue for each shelf (the letter of a volume code), spread round the wheel with the golden angle, at an even
    darkness."""
    n = ord(code[:1].upper() or "A") - ord("A") + 1
    h = ((n * 137.508 + 200) % 360) / 360
    r, g, b = colorsys.hls_to_rgb(h, 0.38, 0.55)
    return f"{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"
