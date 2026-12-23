#!/usr/bin/env python3
"""Put the pages of each chapter of the reader into one file, so that the site has far fewer static files.

    python3 pack.py [--force] <site>/public
    python3 pack.py --unpack <site>/public      the pages back in their index.html files, the packs removed
    python3 pack.py --static-config <site>/public    the settings for a deploy with no Worker code, or exit 3
                                                    (a chapter in a pack, or old URLs of sections in _moved.json)

For each chapter folder of the reader (read/<volume>/<chapter>/ and <lang>/read/<volume>/<chapter>/) that has the
page of at least one section, the page of the chapter and the pages of its sections go into
<chapter>/pack.txt, and their index.html files are removed. When the pages are more than PART bytes (MHB_PACK_PART,
1 MiB), they go into parts: pack.txt, pack-2.txt, pack-3.txt and so on, each of PART bytes of pages or less (a page
larger than PART is a part of its own). The CPU time of the Worker goes up with the bytes it reads before the page,
so it reads at most one part. The Worker of the site (worker.js, which build.sh copies
to public/_worker.js) gives each page from the pack at its own URL, with the same bytes; nav.js in the browser
loads the pack of the chapter once and shows the next section with no new request.

The pack: a first line "MHBPACK 1 <n>", then n bytes of JSON {"headers": {...}, "pages": {key: [offset, length, sha,
full]}, "parts": {key: file}} with sorted keys, then the pages in the order of the keys. The pages go into the parts
in the order of their keys. Only pack.txt has "parts": the file name of the part (as "pack-2.txt") of each page that
is not in pack.txt. headers are those that _headers sets on each URL
(/*), as the security headers, which the Worker sends when the response of the pack lacks them. The key of the
chapter page is "", the key of a section page is its folder name. The offset counts from the first byte after the
JSON. sha is the first 16 hex digits of the SHA-256 of the page (the ETag), and full is 1 when the page has a script
in its body (nav.js then loads it as a whole page). Each packed page gets <meta name="mhb-pack" content="<the URL
path of the pack>"> in its head, which tells nav.js that the page is in a pack. The same pages give the same bytes,
so a deploy uploads only the packs of the chapters that changed.

The pages are not packed when MHB_PACK=0, or when wrangler.jsonc next to public/ names no Worker ("main"): with no
Worker, the URL of a packed page would give 404. --force packs with no check of wrangler.jsonc. A chapter whose pack
would be over MOST bytes stays as it is. A chapter that is already packed (no index.html) stays as it is.

Only the Python standard library.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

MAGIC = b"MHBPACK 1 "
MOST = 20 * 1024 * 1024      # Cloudflare takes static files of at most 25 MiB
NAME = "pack.txt"
PART = 1 << 20
LANG = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]+)?$")
BODY_SCRIPT = re.compile(rb"<body\b.*<script\b", re.S | re.I)
HEAD_END = b"</head>"


def readers(public: Path) -> list[Path]:
    """The folders of the reader: public/read and public/<lang>/read."""
    out = [public / "read"] if (public / "read").is_dir() else []
    for d in sorted(public.iterdir()):
        if d.is_dir() and LANG.match(d.name) and (d / "read").is_dir():
            out.append(d / "read")
    return out


def chapters(public: Path) -> list[Path]:
    """The chapter folders with a page of their own and the page of at least one section."""
    out = []
    for read in readers(public):
        for vol in sorted(p for p in read.iterdir() if p.is_dir()):
            for ch in sorted(p for p in vol.iterdir() if p.is_dir()):
                if not (ch / "index.html").is_file():
                    continue
                if any((s / "index.html").is_file() for s in ch.iterdir() if s.is_dir()):
                    out.append(ch)
    return out


def url_path(public: Path, folder: Path) -> str:
    return "/" + folder.relative_to(public).as_posix() + "/"


def mark(page: bytes, pack_url: str) -> bytes:
    tag = f'<meta name="mhb-pack" content="{pack_url}">\n'.encode()
    if b'name="mhb-pack"' in page or HEAD_END not in page:
        return page
    return page.replace(HEAD_END, tag + HEAD_END, 1)


def unmark(page: bytes) -> bytes:
    """The page as it was before mark()."""
    return re.sub(rb'<meta name="mhb-pack" content="[^"]*">\n(?=</head>)', b"", page, count=1)


def unpack_chapter(ch: Path) -> int:
    """Put the pages of the pack of a chapter (and of its parts) back into their index.html files, as a build with
    MHB_PACK=0 has them, and remove the pack files. The number of pages."""
    first = (ch / NAME).read_bytes()
    pages = read(first)
    for name in sorted(set(parts(first).values())):
        pages.update(read((ch / os.path.basename(name)).read_bytes()))
    for key, page in pages.items():
        folder = ch / key if key else ch
        folder.mkdir(exist_ok=True)
        tmp = folder / "index.html.tmp"
        tmp.write_bytes(unmark(page))
        os.replace(tmp, folder / "index.html")
    for f in ch.glob("pack*.txt"):
        if f.name == NAME or re.fullmatch(r"pack-\d+\.txt", f.name):
            f.unlink()
    return len(pages)


def unpack(public: Path) -> tuple[int, int]:
    """Unpack each chapter of the reader in public/: (packs, pages)."""
    packs = pages = 0
    for read_dir in readers(public):
        for first in sorted(read_dir.glob(f"*/*/{NAME}")):
            pages += unpack_chapter(first.parent)
            packs += 1
    return packs, pages


def packed(public: Path) -> bool:
    """Whether a chapter of the reader in public/ is in a pack."""
    return any(True for read_dir in readers(public) for _ in read_dir.glob(f"*/*/{NAME}"))


def moved(public: Path) -> bool:
    """Whether the Worker has old URLs of sections to send on (public/_moved.json of mhb site pages, which build.sh
    puts into the code of the Worker): the site then needs the Worker also with no pack. It runs only for a URL with
    no file, so the pages themselves cost no request of Worker code."""
    try:
        return bool(json.loads((public / "_moved.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def static_config(conf: Path) -> dict:
    """The settings of wrangler.jsonc (`conf`) for a deploy of a site with no pack. With no pack, the Worker only gives
    the 404 page, so the deploy leaves out the Worker code ("main" and the binding of the static files) and sets
    "not_found_handling": "404-page": Cloudflare then gives a URL with no file /404.html with status 404 from the
    static files, and no request runs Worker code. The daily limit of Workers Free (100,000 requests for all the
    Workers of the account together) then does not touch the site; over it, a URL that runs Worker code gets the 429
    page of Cloudflare. The folder of the static files becomes an absolute path, because the settings go to a file in
    another folder. The name, the routes and the rest stay as they are."""
    lines = [line for line in conf.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("//")]
    cfg = json.loads("\n".join(lines))
    cfg.pop("main", None)
    assets = dict(cfg.get("assets") or {})
    assets.pop("binding", None)
    assets["not_found_handling"] = "404-page"
    assets["directory"] = str((conf.parent / assets.get("directory", "public")).resolve())
    cfg["assets"] = assets
    return cfg


def site_headers(public: Path) -> dict[str, str]:
    """The headers that public/_headers sets on each URL (the rule /*), with names in lower case. The Worker sends
    them with a page when the response of the pack lacks them."""
    try:
        lines = (public / "_headers").read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    out, rule = {}, ""
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            rule = line.strip()
        elif rule == "/*" and ":" in line:
            name, value = line.split(":", 1)
            out[name.strip().lower()] = value.strip()
    return out


def part_size() -> int:
    try:
        return max(1, int(os.environ.get("MHB_PACK_PART", "") or PART))
    except ValueError:
        return PART


def part_name(i: int) -> str:
    """The file of part i (from 0): pack.txt, pack-2.txt, ..."""
    return NAME if i == 0 else f"pack-{i + 1}.txt"


def split(pages: dict[str, bytes], most: int) -> list[list[str]]:
    """The keys of each part, in the order of the keys: a part takes pages while it has `most` bytes or less."""
    out: list[list[str]] = []
    size = 0
    for key in sorted(pages):
        n = len(pages[key])
        if not out or (out[-1] and size + n > most):
            out.append([])
            size = 0
        out[-1].append(key)
        size += n
    return out


def build(pages: dict[str, bytes], headers: dict[str, str] | None = None,
          parts: dict[str, str] | None = None) -> bytes:
    """The bytes of a pack of these pages (key: bytes), with the headers of the site for each page, and for pack.txt
    the part (a file name) of each page of the chapter in another part."""
    index, data, at = {}, [], 0
    for key in sorted(pages):
        b = pages[key]
        index[key] = [at, len(b), hashlib.sha256(b).hexdigest()[:16], 1 if BODY_SCRIPT.search(b) else 0]
        data.append(b)
        at += len(b)
    head = {"headers": headers or {}, "pages": index}
    if parts:
        head["parts"] = parts
    head = json.dumps(head, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode()
    return MAGIC + str(len(head)).encode() + b"\n" + head + b"".join(data)


def read(pack: bytes) -> dict[str, bytes]:
    """The pages of a pack (key: bytes); the check of the tests and of verify."""
    nl = pack.index(b"\n")
    if not pack.startswith(MAGIC):
        raise ValueError("not a pack")
    n = int(pack[len(MAGIC):nl])
    head = json.loads(pack[nl + 1:nl + 1 + n])
    data = pack[nl + 1 + n:]
    return {k: data[v[0]:v[0] + v[1]] for k, v in head["pages"].items()}


def head(pack: bytes) -> dict:
    nl = pack.index(b"\n")
    n = int(pack[len(MAGIC):nl])
    return json.loads(pack[nl + 1:nl + 1 + n])


def index(pack: bytes) -> dict[str, list]:
    return head(pack)["pages"]


def parts(pack: bytes) -> dict[str, str]:
    """The part of each page in another part, from the head of pack.txt."""
    return head(pack).get("parts", {})


def pack_chapter(public: Path, ch: Path, headers: dict[str, str] | None = None,
                 most: int | None = None) -> tuple[int, int, int]:
    """Pack one chapter into parts of at most `most` bytes of pages. (pages packed, bytes of the parts, parts);
    (0, 0, 0) when it stays as it is."""
    pack_url = url_path(public, ch) + NAME
    files = {"": ch / "index.html"}
    for s in sorted(p for p in ch.iterdir() if p.is_dir()):
        if (s / "index.html").is_file():
            files[s.name] = s / "index.html"
    pages = {k: mark(f.read_bytes(), pack_url) for k, f in files.items()}
    groups = split(pages, most or part_size())
    where = {k: part_name(i) for i, keys in enumerate(groups) for k in keys if i}
    datas = [build({k: pages[k] for k in keys}, headers, where if i == 0 else None) for i, keys in enumerate(groups)]
    if any(len(d) > MOST for d in datas):
        return 0, 0, 0
    for i, data in enumerate(datas):
        tmp = ch / (part_name(i) + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, ch / part_name(i))
    for k, f in files.items():
        f.unlink()
        if k and not any(f.parent.iterdir()):
            f.parent.rmdir()
    return len(files), sum(len(d) for d in datas), len(datas)


def wanted(public: Path, force: bool = False) -> str:
    """Why the pages are not packed, or "" when they are."""
    if os.environ.get("MHB_PACK", "1").strip().lower() in ("0", "no", "off", "false"):
        return "MHB_PACK=0"
    if force:
        return ""
    conf = public.parent / "wrangler.jsonc"
    try:
        text = conf.read_text(encoding="utf-8")
    except OSError:
        return f"no {conf}"
    if not re.search(r'"main"\s*:', text):
        return f"{conf} names no Worker (main)"
    m = re.search(r'"not_found_handling"\s*:\s*"([^"]*)"', text)
    if m and m.group(1) != "none":     # Cloudflare gives a navigation with no file the 404 page, not the Worker
        return f'{conf} has "not_found_handling": "{m.group(1)}", and a packed page needs "none"'
    return ""


def main(argv: list[str]) -> int:
    force = "--force" in argv
    undo = "--unpack" in argv
    static = "--static-config" in argv
    args = [a for a in argv if a not in ("--force", "--unpack", "--static-config")]
    if len(args) != 1:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    public = Path(args[0]).resolve()
    if not public.is_dir():
        print(f"pack: {public} is not a folder", file=sys.stderr)
        return 1
    if static:          # for deploy.sh: the settings with no Worker code, or exit 3 when the site needs the Worker
        if packed(public) or moved(public):
            return 3
        print(json.dumps(static_config(public.parent / "wrangler.jsonc"), indent=2))
        return 0
    if undo:
        packs, pages = unpack(public)
        print(f"pack: {pages} pages of {packs} packs back in their index.html files", file=sys.stderr)
        return 0
    why = wanted(public, force)
    if why:
        print(f"pack: the pages are not packed ({why})", file=sys.stderr)
        return 0
    packs = files = pages = size = 0
    headers = site_headers(public)
    most = part_size()
    for ch in chapters(public):
        n, b, k = pack_chapter(public, ch, headers, most)
        if n:
            packs, files, pages, size = packs + 1, files + k, pages + n, size + b
    print(f"pack: {pages} pages in {packs} packs ({files} files of at most {most // 1024} KB of pages) of "
          f"{size // 1024} KB; {max(0, pages - files)} fewer static files", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
