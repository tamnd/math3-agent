"""The start of a run of `mhb publish`, from which a new entry of a store replaces the old ones of the same volume or
page: the books (bookstore.replace_old), the HTML of pandoc (reader.replace_html) and the pages of site/tex.mjs. A
module of its own, so that the dry run of the reader (P001) imports no module of the books."""

from __future__ import annotations

import os


def replace_since() -> float | None:
    """The time from which the run uses the entries of the stores ($MHB_REPLACE_SINCE, which `mhb publish` sets to
    its start, in seconds), or None: then no new entry replaces an old one."""
    try:
        t = float(os.environ.get("MHB_REPLACE_SINCE") or "nan")
    except ValueError:
        return None
    return t if t == t else None
