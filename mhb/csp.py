"""The Content-Security-Policy of the site against what its pages load.

The site sends its CSP from shell/_headers (the `_headers` file of Cloudflare static assets). A page that loads a
script, a style sheet, an image or a font from a host that the policy does not name, or a script that connects to
such a host, breaks in the browser and shows nothing in a build. This module finds those cases before a deploy, in
public/, and after a deploy, in the page and the header that the server sends.

    faults = check_tree("public")                      # before a deploy
    faults = check_page(html, csp_header_value)        # after a deploy, on the page as served

What a page needs comes from its HTML (script, link, img, iframe, media and the event handler attributes), its style
sheets (url() of fonts and images, @import) and its scripts (fetch, sendBeacon, EventSource, WebSocket and
XMLHttpRequest.open with a literal https URL). Some scripts that the edge injects connect to a second host; INJECTED
names them, so that the check knows that the beacon of Cloudflare Web Analytics posts to cloudflareinsights.com.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

ORIGIN = "https://math3.tamnd.com"

# A script of this host also connects to these URLs, which no file of the site names.
INJECTED = {
    "static.cloudflareinsights.com": [("connect-src", "https://cloudflareinsights.com/cdn-cgi/rum")],
}

FALLBACK = {
    "script-src-elem": ["script-src-elem", "script-src", "default-src"],
    "script-src-attr": ["script-src-attr", "script-src", "default-src"],
    "style-src-elem": ["style-src-elem", "style-src", "default-src"],
    "style-src-attr": ["style-src-attr", "style-src", "default-src"],
}

FONT_EXT = (".woff2", ".woff", ".ttf", ".otf", ".eot")


def parse_headers(text: str) -> list[tuple[str, dict[str, str]]]:
    """The rules of a _headers file: (path pattern, {lower-case header name: value}) in the order of the file."""
    rules: list[tuple[str, dict[str, str]]] = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw[0].isspace():
            rules.append((raw.strip(), {}))
        elif rules and ":" in raw:
            name, value = raw.strip().split(":", 1)
            hdrs = rules[-1][1]
            name = name.strip().lower()
            hdrs[name] = f"{hdrs[name]}, {value.strip()}" if name in hdrs else value.strip()
    return rules


def matches(pattern: str, path: str) -> bool:
    """Whether a path pattern of _headers (with * and :placeholder) matches a path of the site."""
    u = urlparse(pattern)
    pat = u.path if u.scheme else pattern
    rx = "".join(".*" if part == "*" else "[^/]+" if part.startswith(":") else re.escape(part)
                 for part in re.split(r"(\*|:[A-Za-z]\w*)", pat))
    return re.fullmatch(rx, path) is not None


def policy_for(rules: list[tuple[str, dict[str, str]]], path: str) -> str:
    """The CSP header value that the rules give a path ("" when none). Two matching rules with a CSP give two
    policies; the browser enforces both, so both are joined with a comma, as the header would be."""
    vals = [h["content-security-policy"] for pat, h in rules if "content-security-policy" in h and matches(pat, path)]
    return ", ".join(vals)


def parse_csp(value: str) -> list[dict[str, list[str]]]:
    """Each policy of a CSP header value as {directive: [sources]}. A comma separates policies."""
    out = []
    for pol in value.split(","):
        d: dict[str, list[str]] = {}
        for part in pol.split(";"):
            words = part.split()
            if words and words[0].lower() not in d:
                d[words[0].lower()] = words[1:]
        if d:
            out.append(d)
    return out


def sources(pol: dict[str, list[str]], directive: str) -> list[str] | None:
    for name in FALLBACK.get(directive, [directive, "default-src"]):
        if name in pol:
            return pol[name]
    return None


def source_allows(src: str, url: str, origin: str) -> bool:
    u, o = urlparse(url), urlparse(origin)
    low = src.lower()
    if low == "'self'":
        return (u.scheme, u.netloc) == (o.scheme, o.netloc)
    if low.startswith("'"):
        return False                     # 'none', nonces, hashes, 'unsafe-inline': no URL matches them
    if low == "*":
        return u.scheme in ("http", "https", "ws", "wss")
    if re.fullmatch(r"[a-z][a-z0-9+.-]*:", low):
        want = low[:-1]
        return u.scheme == want or (want == "http" and u.scheme == "https") or (want == "ws" and u.scheme == "wss")
    m = re.fullmatch(r"(?:([a-z][a-z0-9+.-]*)://)?(\*\.)?([^/:]+)(?::(\d+|\*))?(/.*)?", low)
    if not m:
        return False
    scheme, star, host, port, path = m.groups()
    if scheme and not (u.scheme == scheme or (scheme == "http" and u.scheme == "https")
                       or (scheme == "ws" and u.scheme == "wss")):
        return False
    if not scheme and u.scheme not in ("https", "wss", o.scheme):
        return False
    h = (u.hostname or "").lower()
    if star:
        if not h.endswith("." + host):
            return False
    elif h != host:
        return False
    if port and port != "*" and str(u.port or "") != port:
        return False
    if path and path != "/":
        return u.path.startswith(path) if path.endswith("/") else u.path == path
    return True


def allows(pol: dict[str, list[str]], directive: str, url: str, origin: str = ORIGIN) -> bool:
    """Whether one policy lets a page of `origin` load `url` for `directive` (as script-src-elem)."""
    srcs = sources(pol, directive)
    if srcs is None:
        return True
    if url == "inline":
        return "'unsafe-inline'" in [s.lower() for s in srcs]
    if url.startswith("data:"):
        return "data:" in [s.lower() for s in srcs]
    return any(source_allows(s, url, origin) for s in srcs)


class Needs(HTMLParser):
    """The URLs that a page loads, with the directive of each."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.needs: list[tuple[str, str]] = []

    def add(self, directive: str, ref: str | None):
        if ref and not ref.startswith(("#", "javascript:", "mailto:", "tel:")):
            self.needs.append((directive, ref if ref.startswith("data:") else urljoin(self.base, ref)))

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if any(k.startswith("on") for k in a):
            self.needs.append(("script-src-attr", "inline"))
        if tag == "script" and a.get("src"):
            self.add("script-src-elem", a["src"])
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "stylesheet" in rel:
                self.add("style-src-elem", a.get("href"))
            elif "preload" in rel or "modulepreload" in rel:
                kind = {"script": "script-src-elem", "style": "style-src-elem", "font": "font-src",
                        "image": "img-src", "fetch": "connect-src"}.get(a.get("as", ""))
                if "modulepreload" in rel:
                    kind = "script-src-elem"
                if kind:
                    self.add(kind, a.get("href"))
            elif "icon" in rel or "apple-touch-icon" in rel:
                self.add("img-src", a.get("href"))
            elif "manifest" in rel:
                self.add("manifest-src", a.get("href"))
        elif tag == "img":
            self.add("img-src", a.get("src"))
        elif tag in ("iframe", "frame"):
            self.add("frame-src", a.get("src"))
        elif tag in ("audio", "video", "track") or (tag == "source" and a.get("src")):
            self.add("media-src", a.get("src"))


def needs_html(text: str, base: str) -> list[tuple[str, str]]:
    p = Needs(base)
    p.feed(text)
    return p.needs


CONNECT = re.compile(r"""(?:fetch|sendBeacon|EventSource|WebSocket)\s*\(\s*["'`]((?:https?|wss?)://[^"'`\s]+)"""
                     r"""|\.open\(\s*["'][A-Za-z]+["']\s*,\s*["'`]((?:https?|wss?)://[^"'`\s]+)""")


def needs_js(text: str) -> list[tuple[str, str]]:
    return [("connect-src", a or b) for a, b in CONNECT.findall(text)]


def needs_css(text: str, base: str) -> list[tuple[str, str]]:
    out = []
    for ref in re.findall(r"@import\s+(?:url\()?\s*[\"']?([^\"')\s;]+)", text):
        out.append(("style-src-elem", urljoin(base, ref)))
    for ref in re.findall(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)", text):
        ref = ref.strip()
        if ref.startswith("#"):
            continue
        kind = "font-src" if urlparse(ref).path.lower().endswith(FONT_EXT) else "img-src"
        out.append((kind, ref if ref.startswith("data:") else urljoin(base, ref)))
    return out


def injected(needs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The connections that the injected scripts among these needs make."""
    out = []
    for directive, url in needs:
        if directive.startswith("script-src"):
            out += INJECTED.get(urlparse(url).hostname or "", [])
    return out


def judge(pols: list[dict[str, list[str]]], needs: list[tuple[str, str]], origin: str) -> list[str]:
    """The needs that a policy blocks, as "script-src-elem https://host/path" (each one once)."""
    bad, seen = [], set()
    for directive, url in needs + injected(needs):
        key = (directive, url)
        if key in seen:
            continue
        seen.add(key)
        if not all(allows(p, directive, url, origin) for p in pols):
            bad.append(f"{directive} {url}")
    return bad


def check_page(text: str, csp_value: str, url: str = ORIGIN + "/", origin: str = ORIGIN) -> list[str]:
    """The faults of one page as served: what it loads that its CSP header blocks."""
    if not csp_value.strip():
        return [f"{url}: no Content-Security-Policy header"]
    return [f"{url}: the CSP blocks {b}" for b in judge(parse_csp(csp_value), needs_html(text, url), origin)]


BUILD_META = re.compile(rb'<meta name="math3-build" content="[^"]*">')


def check_cache() -> str:
    """The file of what each page loads, kept from the last check: $MHB_SITE_CHECK_DIR/csp.json, by default under
    ~/.cache/mhb/sitecheck. Only pages whose bytes (without the build mark of stamp.py) changed are parsed again."""
    d = os.environ.get("MHB_SITE_CHECK_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "sitecheck")
    return os.path.join(d, "csp.json")


def _load(path: str, key: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data.get("pages", {}) if data.get("key") == key else {}


def _save(path: str, key: str, pages: dict) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"key": key, "pages": pages}, f)
        os.replace(tmp, path)
    except OSError:
        pass


def check_tree(public: str, origin: str = ORIGIN, cache: str | None = None) -> list[str]:
    """The faults of the built site in `public`: for each page, what it loads (with its style sheets and scripts
    from the site) that the CSP of public/_headers blocks for its path. A fault names the first page that has it
    and the count of pages. With `cache` (a file), what each page loads is kept there, and a page with the same
    bytes as at the last check is not parsed again."""
    hp = os.path.join(public, "_headers")
    if not os.path.exists(hp):
        return [f"{hp}: no _headers file, so the site sends no Content-Security-Policy"]
    rules = parse_headers(open(hp, encoding="utf-8").read())
    assets: dict[str, list[tuple[str, str]]] = {}   # the needs of each local style sheet and script

    def asset_needs(url: str) -> list[tuple[str, str]]:
        u = urlparse(url)
        if (u.scheme, u.netloc) != tuple(urlparse(origin)[:2]):
            return []
        if url not in assets:
            f = os.path.join(public, u.path.lstrip("/"))
            text = open(f, encoding="utf-8", errors="replace").read() if os.path.isfile(f) else ""
            assets[url] = needs_css(text, url) if u.path.endswith(".css") else needs_js(text)
        return assets[url]

    key = hashlib.sha256(open(__file__, "rb").read() + origin.encode()).hexdigest()
    old = _load(cache, key) if cache else {}
    new: dict[str, dict] = {}
    found: dict[str, list[str]] = {}
    for dirpath, _, names in os.walk(public):
        for name in sorted(names):
            if not name.endswith(".html"):
                continue
            f = os.path.join(dirpath, name)
            rel = os.path.relpath(f, public).replace(os.sep, "/")
            path = "/" + (rel[: -len("index.html")] if rel.endswith("index.html") else rel)
            value = policy_for(rules, path)
            if not value:
                found.setdefault("no Content-Security-Policy in _headers", []).append(rel)
                continue
            with open(f, "rb") as fh:
                data = fh.read()
            h = hashlib.sha256(BUILD_META.sub(b"", data)).hexdigest()
            entry = old.get(rel)
            if not entry or entry["h"] != h:
                entry = {"h": h, "needs": needs_html(data.decode("utf-8", errors="replace"), origin + path)}
            new[rel] = entry
            needs = [tuple(n) for n in entry["needs"]]
            for directive, url in list(needs):
                if directive in ("style-src-elem", "script-src-elem"):
                    needs += asset_needs(url.split("#")[0].split("?")[0])
            for b in judge(parse_csp(value), needs, origin):
                found.setdefault(f"the CSP blocks {b}", []).append(rel)
    if cache:
        _save(cache, key, new)
    out = []
    for what, pages in sorted(found.items()):
        more = f" (and {len(pages) - 1} more pages)" if len(pages) > 1 else ""
        out.append(f"{pages[0]}: {what}{more}")
    return out


def main(argv: list[str] | None = None) -> int:
    import sys
    args = sys.argv[1:] if argv is None else argv
    faults = check_tree(args[0] if args else "public")
    for f in faults:
        print(f)
    print(f"CSP: {len(faults)} faults")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
