"""The build stamp of the site: which commit of the handbook and of the site shell a deployed site comes from.

`mhb site sync` and `mhb publish` write it in two places, so that a check after a deploy can see that the server
gives the new build and not an old one from a cache:

- site/version.json, which the build copies to /version.json: the build id, both commits, the version of mhb and
  the time of the build;
- a tag <meta name="math3-build" content="BUILD"> in the head of the few pages that the check after a deploy
  fetches (the home page and some pages of the reader), and in no other page. A page whose text did not change
  keeps the same bytes from run to run, so the deploy uploads only the pages that changed: with the stamp in each
  page, each run uploaded each of the 8187 pages.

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


def page_file(public: str, path: str) -> str:
    """The file of public/ that the server gives for a URL path: / is index.html, /read/a1/ is read/a1/index.html."""
    path = path.split("?", 1)[0].split("#", 1)[0]
    rel = path.strip("/")
    if not rel or path.endswith("/"):
        rel = f"{rel}/index.html" if rel else "index.html"
    return os.path.join(public, *rel.split("/"))


def mark_pages(public: str, build: str, paths: list[str]) -> int:
    """Put the meta tag of the build into the head of the pages of public/ at the URL `paths`; return the count of
    pages marked. A path with no page, or a page that has the tag, is left as it is."""
    tag = f'<meta name="{META}" content="{build}">'
    n = 0
    for path in dict.fromkeys(paths):
        p = page_file(public, path)
        if not os.path.isfile(p):
            continue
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
