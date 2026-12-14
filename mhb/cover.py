"""The cover of a volume: the hue of its shelf, the series, the volume code and title, one square for each chapter,
and the author. The PDF has it as its first page and the EPUB as its cover image."""

from __future__ import annotations

import textwrap

from .fonts import _find, ensure_fonts
from .util import shelf_hue


def _rgb(hexs: str):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def cover_png(vol, series: str, author: str, volume_line: str, version_line: str, path: str, w: int = 1400,
              h: int = 2000) -> str:
    """Draw the cover at 7 by 10 (the page of the PDF) into path."""
    from PIL import Image, ImageDraw, ImageFont
    ensure_fonts()
    hue = _rgb(shelf_hue(vol.code))
    img = Image.new("RGB", (w, h), hue)
    d = ImageDraw.Draw(img)

    def font(name: str, size: int):
        return ImageFont.truetype(_find(name), size)

    white = (255, 255, 255)
    soft = tuple(int(c + (255 - c) * 0.55) for c in hue)
    m = 115
    d.rectangle([m, m, w - m, m + 12], fill=white)
    d.text((m, m + 52), series.upper(), font=font("LibertinusSans-Bold.otf", 44), fill=white)
    d.text((m, 455), volume_line, font=font("LibertinusSans-Bold.otf", 74), fill=soft)
    y = 555
    for line in textwrap.wrap(vol.title, 15):
        d.text((m, y), line, font=font("LibertinusSans-Bold.otf", 140), fill=white)
        y += 160
    cols, size, gap = 8, 84, 20   # one square for each chapter
    x0, y0 = m, h - m - 470
    for i in range(len(vol.chapters)):
        r, c = divmod(i, cols)
        x, yy = x0 + c * (size + gap), y0 + r * (size + gap)
        if yy + size > h - m - 140:
            break
        d.rectangle([x, yy, x + size, yy + size], fill=soft)
    d.text((m, h - m - 110), author, font=font("LibertinusSans-Bold.otf", 56), fill=white)
    d.text((m, h - m - 36), version_line, font=font("LibertinusSans-Regular.otf", 38), fill=soft)
    img.save(path, dpi=(200, 200))
    return path
