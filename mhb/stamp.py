"""The build stamp of the site: which commit of the handbook and of the site shell a deployed site comes from.

`mhb site sync` and `mhb publish` write it in two places, so that a check after a deploy can see that the server
gives the new build and not an old one from a cache:

- site/version.json, which the build copies to /version.json: the build id, both commits, the version of mhb and
  the time of the build;
- a tag <meta name="math3-build" content="BUILD"> in the head of each page of public/.

The build id is <UTC time>-<first 12 digits of the handbook commit>, as 20261215T090102Z-b4729ac1d2e3.
"""

from __future__ import annotations

import datetime
import json
import os

META = "math3-build"


def build_id(handbook_commit: str, when: datetime.datetime | None = None) -> str:
    when = when or datetime.datetime.now(datetime.UTC)
    return f"{when.strftime('%Y%m%dT%H%M%SZ')}-{(handbook_commit or 'local')[:12]}"


def info(handbook_commit: str, site_commit: str = "", ref: str = "main", **extra) -> dict:
    from . import __version__
    now = datetime.datetime.now(datetime.UTC)
    return {"build": build_id(handbook_commit, now), "handbook": handbook_commit, "handbook_ref": ref,
            "site": site_commit, "mhb": __version__, "built": now.strftime("%Y-%m-%dT%H:%M:%SZ"), **extra}


def write_version(site: str, data: dict) -> str:
    """Write site/version.json in the site checkout; build.sh copies it to public/version.json."""
    d = os.path.join(site, "site")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "version.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    return p


def mark_pages(public: str, build: str) -> int:
    """Put the meta tag of the build into the head of each page of public/; return the count of pages."""
    tag = f'<meta name="{META}" content="{build}">'
    n = 0
    for dirpath, _, names in os.walk(public):
        for name in names:
            if not name.endswith(".html"):
                continue
            p = os.path.join(dirpath, name)
            text = open(p, encoding="utf-8").read()
            if f'name="{META}"' in text or "</head>" not in text:
                continue
            open(p, "w", encoding="utf-8").write(text.replace("</head>", tag + "\n</head>", 1))
            n += 1
    return n


def meta_build(text: str) -> str:
    """The build id in the meta tag of a page, or ""."""
    import re
    m = re.search(rf'<meta name="{META}" content="([^"]*)"', text)
    return m[1] if m else ""
