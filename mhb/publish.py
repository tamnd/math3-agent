"""mhb publish: one command that checks, builds, releases (when asked), deploys and verifies Math 3.0.

    mhb publish [--dry-run] [--release vX.Y.Z|patch|minor] [--lang active|en,vi] [--no-books]
                [--ref main] [--site-ref main] [--url https://math3.tamnd.com] [--state DIR]
                [--remote HOST [--remote-dir DIR] [--remote-env FILE]]

The steps, each one in the log of the run:

1. lock      one publish at a time: <state>/lock. A lock older than 2 hours, or of a process of this host that
             has ended, is stale; the run breaks it and says so.
2. fetch     handbook main into <state>/handbook and the site shell (tamnd/math3 main) into <state>/site, two
             clones that belong to mhb: forced checkout and clean, never a working copy that someone edits.
3. check     `mhb check` on that commit; a fault stops the run with the list.
4. books     the PDF and the EPUB of each volume with written chapters, in each language to publish (English and
             each language of i18n/languages.yaml that is not `planned`), with the cache of `mhb build`, so an
             unchanged volume is not built again. Without a release the version in the files is the next patch.
5. release   with --release: `gh release create` on that exact commit with the files (mhb/release.py).
6. site      the reader, site/version.json, the build of public/ with each page marked with the build id, and the
             checks of the site: links, anchors, text rules and the Content-Security-Policy (mhb/website.py).
7. deploy    `npx wrangler@4 deploy`, with the secrets from the environment or $HOME/data/.env. With MHB_SHELVES=1,
             first the split into one site for each shelf (mhb/shelves.py), then each shelf, and the main site last.
8. verify    over HTTPS: /version.json gives the new build id, the home page and some reader pages give 200 and
             carry the build id, the CSP that the server sends allows what the home page loads, and with a release
             each file downloads from releases/download/<tag>/ and releases/latest/download/.

--dry-run runs every step but the release and the deploy: wrangler checks its settings (`deploy --dry-run`), and
the verify step only reports what the live site serves.

Exit codes: 0 done, 1 a check or a build fails, 2 a wrong command line, 3 another publish holds the lock, 4 the
fetch or a tool or a secret is missing, 5 the release fails, 6 the deploy fails, 7 the verify fails.

With --remote HOST (or $MHB_PUBLISH_REMOTE), steps 2 to 4 and 6 run on HOST over ssh with nice -n 10: rsync copies
this mhb to <remote-dir>/agent, and `mhb publish --stage build` builds in <remote-dir>/state and writes stage.json.
This computer keeps the lock, takes back only public/ with rsync, makes the release with the files that it copies just
before the upload and deletes right after, and deploys and verifies. No secret goes to HOST.

The state folder is $MHB_PUBLISH_DIR, else $XDG_CACHE_HOME/mhb/publish, else ~/.cache/mhb/publish. It keeps the
lock, the two clones (the handbook keeps its build cache in .cache/), logs/<run>.log, last.json (the summary of the
last run) and history.jsonl (one line for each run). The log and the terminal get the same text, with each secret
and each token-like string replaced by [redacted].
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

OK, FAULT, USAGE, LOCKED, SETUP, RELEASE, DEPLOY, VERIFY = 0, 1, 2, 3, 4, 5, 6, 7
STALE_AFTER = 2 * 3600
HANDBOOK_GIT = "https://github.com/tamnd/math3-handbook"
SITE_GIT = "https://github.com/tamnd/math3"
SITE_URL = "https://math3.tamnd.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 "
      "Safari/537.36")
KEEP_LOGS = 300
REMOTE_DIR = "~/math3/publish/mhb"
REMOTE_ENV = "~/math3/publish/env.sh"


class Stop(Exception):
    """Stop the run with an exit code and a message."""

    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def state_dir(arg: str = "") -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.abspath(arg or os.environ.get("MHB_PUBLISH_DIR") or os.path.join(base, "mhb", "publish"))


# ---------------------------------------------------------------- lock

def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Lock:
    """A lock file made with O_EXCL. It records the process, the host, the time and the command. A lock older than
    `stale` seconds, or of a process of this host that has ended, is broken with a message."""

    def __init__(self, path: str, stale: int = STALE_AFTER):
        self.path = path
        self.stale = stale
        self.token = f"{os.getpid()}-{time.time_ns()}"
        self.held = False

    def read(self) -> dict:
        try:
            data = json.load(open(self.path, encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def why_stale(self, info: dict, now: float) -> str:
        """Why the lock is stale, or "" when it holds."""
        try:
            started = float(info.get("started") or os.path.getmtime(self.path))
        except OSError:
            return ""
        age = now - started
        if age > self.stale:
            return f"it is {age / 3600:.1f} hours old (more than {self.stale / 3600:g})"
        if info.get("host") == socket.gethostname() and isinstance(info.get("pid"), int) and not alive(info["pid"]):
            return f"its process {info['pid']} has ended"
        return ""

    def acquire(self, cmd: str = "", now: float | None = None) -> None:
        """Take the lock, or raise Stop(LOCKED) with the holder."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                info = self.read()
                why = self.why_stale(info, time.time() if now is None else now)
                held = (f"pid {info.get('pid', '?')} on {info.get('host', '?')} since "
                        f"{info.get('started_text', '?')}: {info.get('cmd', '')}")
                if not why:
                    raise Stop(LOCKED, f"another publish holds {self.path} ({held}); try again later") from None
                print(f"mhb publish: broke a stale lock, because {why} ({held})", file=sys.stderr)
                try:
                    os.remove(self.path)
                except FileNotFoundError:
                    pass
                continue
            t = time.time() if now is None else now
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "host": socket.gethostname(), "started": t, "token": self.token,
                           "started_text": datetime.datetime.fromtimestamp(t).isoformat(timespec="seconds"),
                           "cmd": cmd}, f)
            self.held = True
            return
        raise Stop(LOCKED, f"could not take {self.path}")

    def release(self) -> None:
        if self.held and self.read().get("token") == self.token:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass
        self.held = False


# ---------------------------------------------------------------- secrets and redaction

SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSW|API_?KEY|ACCESS_?KEY|PRIVATE|AUTH|ACCOUNT_ID|CREDENTIAL", re.I)
PATTERNS = [
    (re.compile(r"(?i)(authorization:\s*(?:bearer|token|basic)\s+)\S+"), r"\1[redacted]"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{12,}"), r"\1[redacted]"),
    (re.compile(r"(?i)\b([A-Z0-9_.-]*(?:token|secret|passw(?:or)?d|api[_-]?key|access[_-]?key)[A-Z0-9_.-]*)"
                r"(\s*[=:]\s*)([\"']?)[^\s\"',;&]+"), r"\1\2\3[redacted]"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "[redacted]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "[redacted]"),
    (re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@"), r"\1[redacted]@"),
    (re.compile(r"(?i)([?&](?:sig|signature|token|jwt|access_token|x-amz-signature|x-amz-credential|skoid|sktid)=)"
                r"[^&\s\"']+"), r"\1[redacted]"),
    # a run of 32 or more letters, digits, - and _ with at least 4 upper-case letters, 4 lower-case letters and 2
    # digits: an API token, not a commit hash (lower-case hex), a UUID or a file name as A1-linear-algebra-0.1.4
    (re.compile(r"(?<![A-Za-z0-9_-])(?=(?:[a-z0-9_-]*[A-Z]){4})(?=(?:[A-Z0-9_-]*[a-z]){4})"
                r"(?=(?:[A-Za-z_-]*\d){2})[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])"), "[redacted]"),
]


def read_env_file(path: str) -> dict[str, str]:
    """The KEY=VALUE lines of a .env file (with `export`, quotes and comments). Nothing is printed."""
    out: dict[str, str] = {}
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.removeprefix("export ").split("=", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].strip()
        out[key.strip()] = val
    return out


def env_file() -> str:
    return os.environ.get("MATH3_ENV") or os.path.expanduser("~/data/.env")


def secret_values(env: dict[str, str] | None = None, files: list[str] | None = None) -> list[str]:
    """The values to hide: each variable of the environment whose name looks secret, and each value of the env
    files, when it has 8 or more characters."""
    env = os.environ if env is None else env
    vals = [v for k, v in env.items() if SECRET_NAME.search(k)]
    for f in [env_file()] if files is None else files:
        vals += read_env_file(f).values()
    return sorted({v for v in vals if len(v) >= 8}, key=len, reverse=True)


class Redactor:
    def __init__(self, secrets: list[str] | None = None):
        self.secrets = sorted({s for s in (secrets or []) if len(s) >= 8}, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "[redacted]")
        for rx, rep in PATTERNS:
            text = rx.sub(rep, text)
        return text


def cloudflare_ready() -> bool:
    need = ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")
    if all(os.environ.get(k) for k in need):
        return True
    have = read_env_file(env_file())
    return all(os.environ.get(k) or have.get(k) for k in need)


# ---------------------------------------------------------------- the log

class Tee:
    """Send everything that this process and its children write to stdout and stderr through the redactor, to the
    terminal (stderr) and to the log file with the time of each line."""

    def __init__(self, log_path: str, redact: Redactor):
        self.log_path = log_path
        self.redact = redact
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        self.saved = (os.dup(1), os.dup(2))
        r, w = os.pipe()
        os.dup2(w, 1)
        os.dup2(w, 2)
        os.close(w)
        self.r = r
        self.log = open(self.log_path, "ab")
        self.thread = threading.Thread(target=self.pump, daemon=True)
        self.thread.start()
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(line_buffering=True)
            except (AttributeError, ValueError):
                pass

    def write_term(self, data: bytes) -> None:
        while data:
            try:
                n = os.write(self.saved[1], data)
            except OSError:
                return
            data = data[n:]

    def emit(self, raw: bytes) -> None:
        text = self.redact(raw.decode("utf-8", "replace"))
        self.write_term((text + "\n").encode())
        last = text.split("\r")[-1] if text.strip("\r") else text
        self.log.write(f"{time.strftime('%H:%M:%S')} {last}\n".encode())
        self.log.flush()

    def pump(self) -> None:
        buf = b""
        while True:
            try:
                chunk = os.read(self.r, 65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                self.emit(ln)
            if len(buf) > 1 << 16:
                self.emit(buf)
                buf = b""
        if buf:
            self.emit(buf)

    def stop(self) -> None:
        if not self.thread:
            return
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except (OSError, ValueError):
            pass
        os.dup2(self.saved[0], 1)
        os.dup2(self.saved[1], 2)
        self.thread.join(timeout=15)
        for fd in (self.r, *self.saved):
            try:
                os.close(fd)
            except OSError:
                pass
        self.log.close()
        self.thread = None


def prune_logs(folder: str, keep: int = KEEP_LOGS) -> None:
    logs = sorted(f for f in os.listdir(folder) if f.endswith(".log"))
    for f in logs[:-keep]:
        try:
            os.remove(os.path.join(folder, f))
        except OSError:
            pass


# ---------------------------------------------------------------- languages

def pick_langs(root: str, arg: str) -> list:
    """The languages to publish. `active` (the default) is English and each language of the handbook's
    i18n/languages.yaml in a state that a release includes (active or released); otherwise a list of tags or
    folders. An unknown tag raises Stop(USAGE)."""
    from . import languages, release
    langs = languages.load(root)
    if arg in ("", "active"):
        return [x for x in langs if x.state == "source" or x.state in release.RELEASED]
    want = [t.strip().lower() for t in arg.split(",") if t.strip()]
    out = []
    for t in want:
        hit = next((x for x in langs if t in (x.tag.lower(), x.folder.lower())), None)
        if hit is None:
            raise Stop(USAGE, f"no language {t} in i18n/languages.yaml")
        out.append(hit)
    return out


# ---------------------------------------------------------------- HTTP and verify

@dataclass
class Response:
    status: int
    headers: dict = field(default_factory=dict)
    body: str = ""
    error: str = ""


# Cloudflare Web Analytics puts its beacon in some HTML responses at the edge (for some clients, not for all), as
# one <script> right before </body>. It is not in the pack, so the check of the bytes takes it out first.
BEACON = re.compile(r'<script[^>]*\bsrc="https://static\.cloudflareinsights\.com/[^"]*"[^>]*>\s*</script>\s*(?=</body>)')


# The page of Cloudflare when the Workers of the account used up their requests of the day: "Error 1027", 429.
CF_1027 = re.compile(r"\bError\s*(?:code:?\s*)?1027\b", re.I)


def limited(problems: list[str]) -> bool:
    """Whether verify met the daily limit of the Workers: a 429, or the 1027 page of Cloudflare."""
    return any(": status 429" in p or "Cloudflare 1027" in p for p in problems)


def unbeacon(body: str) -> str:
    """The page without the beacon that the edge put in it."""
    return BEACON.sub("", body)


class _Stay(urllib.request.HTTPRedirectHandler):
    """Give a redirect back as it is (an HTTPError with its status and Location), and do not follow it."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http(url: str, method: str = "GET", timeout: int = 30, follow: bool = True) -> Response:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_Stay)
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace") if method == "GET" else ""
            return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, body)
    except urllib.error.HTTPError as e:
        try:
            body = e.read(200000).decode("utf-8", "replace") if method == "GET" else ""
        except (OSError, ValueError):
            body = ""
        error = str(e) + (" (Cloudflare 1027: the Worker requests of the day are used up)"
                          if CF_1027.search(body) else "")
        return Response(e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body, error)
    except (OSError, ValueError) as e:
        return Response(0, {}, "", str(e))


def reader_paths(site: str, most: int = 3) -> list[str]:
    """Some pages of the reader to fetch after a deploy: /read/, the first volume, its first chapter, and a chapter
    of the last volume. The list of the volumes is in site/ (the generated pages), or in public/ after the build
    moved it there."""
    vols = None
    for p in (os.path.join(site, "site", "read", "volumes.json"), os.path.join(site, "public", "read", "volumes.json")):
        try:
            vols = json.load(open(p, encoding="utf-8"))
            break
        except (OSError, ValueError):
            continue
    if vols is None:
        return []
    if isinstance(vols, dict):
        vols = vols.get("volumes", [])
    out = ["/read/"]
    if vols:
        out.append(vols[0].get("url", ""))
        if vols[0].get("written"):
            out.append(vols[0]["written"][0].get("url", ""))
        if len(vols) > 1 and vols[-1].get("written"):
            out.append(vols[-1]["written"][-1].get("url", ""))
    return [u for u in dict.fromkeys(out) if u][: most + 1]


def moved_page(pages: list[str]) -> tuple[str, str]:
    """(old URL path, new URL path) of the summary of the first chapter in pages: the summary had a page of its own
    (/read/<code>/<chapter>/summary/), and _redirects sends it to its place on the chapter page (#summary)."""
    for p in pages:
        if len(p.strip("/").split("/")) == 3:      # read/<code>/<chapter>
            return f"{p}summary/", f"{p}#summary"
    return "", ""


def relocated_page(public: str) -> tuple[str, str]:
    """(old URL path, new URL path with the anchor) of a section on the page of another section that _redirects has
    no rule for, from the map of the 404 page (public/read/moved.json, website.py), or ("", "") with no map. When
    each old URL has a rule, the first one without the slash at the end: no rule takes that form."""
    try:
        with open(os.path.join(public, "read", "moved.json"), encoding="utf-8") as f:
            mapped = json.load(f)
        with open(os.path.join(public, "_redirects"), encoding="utf-8") as f:
            ruled = {ln.split()[0] for ln in f if ln.strip() and not ln.startswith("#")}
    except (OSError, ValueError):
        return "", ""
    olds = [(f"/read/{at}{old}/", f"/read/{at}{new}") for at, secs in sorted(mapped.items())
            for old, new in sorted(secs.items())]
    free = [x for x in olds if x[0] not in ruled]
    return free[0] if free else (olds[0][0].rstrip("/"), olds[0][1]) if olds else ("", "")


def verify(base: str, build: str, pages: list[str], assets: list[str] = (), repo: str = "", tag: str = "",
           live_only: bool = False, tries: int = 18, wait: float = 5.0, get=None, sleep=time.sleep,
           packed: tuple[str, str] = ("", ""), moved: tuple[str, str] = ("", ""),
           relocated: tuple[str, str] = ("", ""), home: bool = True) -> list[str]:
    """Check the deployed site and the release over HTTPS; print each result and return the problems. Each
    check is tried again for a while, because the edge can give the old version.json or the old copy of a page
    for some seconds after a deploy. With live_only (a dry run) the build id is not compared and nothing waits.
    packed is (URL path, sha) of a page in a pack (packed_page): the Worker must give its bytes, with the CSP.
    moved is (old URL path, new URL path) of a page that moved (moved_page): the old one must give a 301 to the new.
    relocated is the same for an old URL of a section with no rule in _redirects (relocated_page): it must give the
    404 page with its script (site/moved.js), and /read/moved.json must send it to the new URL.
    home=False is for the site of a shelf (shelves.py), which has no home page: the CSP check takes its first page."""
    from . import csp, stamp
    get = get or http
    problems: list[str] = []

    def say(line: str):
        print(f"verify: {line}", file=sys.stderr)

    vurl = f"{base}/version.json"
    live = {}
    for i in range(tries):
        r = get(f"{vurl}?t={int(time.time())}")
        try:
            live = json.loads(r.body) if r.status == 200 else {}
        except ValueError:
            live = {}
        if live_only or live.get("build") == build:
            break
        if i < tries - 1:
            sleep(wait)
    if live_only:
        say(f"{vurl}: {r.status}, the live build is {live.get('build', 'unknown')}, handbook "
            f"{str(live.get('handbook', ''))[:12] or 'unknown'}")
    elif live.get("build") == build:
        say(f"{vurl}: {r.status}, build {build}, handbook {str(live.get('handbook', ''))[:12]}")
    else:
        problems.append(f"{vurl}: {r.status}, the build is {live.get('build', 'missing')}, not {build}")

    paths = [*(["/"] if home else []), *pages]
    for path in paths:
        url = base + path
        for i in range(1 if live_only else tries):     # the edge can serve the old page for a while
            r = get(url)
            got = stamp.meta_build(r.body)
            if r.status == 200 and got == build:
                break
            if i < tries - 1 and not live_only:
                sleep(wait)
        if r.status != 200:
            problems.append(f"{url}: status {r.status} {r.error}".rstrip())
            continue
        if not live_only and got != build:
            problems.append(f"{url}: 200, but the page has the build {got or 'none'}")
            continue
        say(f"{url}: 200" + ("" if live_only else ", same build"))
        if path == paths[0]:
            faults = csp.check_page(r.body, r.headers.get("content-security-policy", ""), url, base)
            problems += faults
            if not faults:
                say(f"{url}: the CSP that the server sends allows what the page loads")

    if packed[0]:
        url = base + packed[0]
        for i in range(1 if live_only else tries):
            r = get(url)
            got = hashlib.sha256(unbeacon(r.body).encode("utf-8")).hexdigest()[:16] if r.status == 200 else ""
            if got == packed[1]:
                break
            if i < tries - 1 and not live_only:
                sleep(wait)
        if r.status != 200:
            problems.append(f"{url}: status {r.status} {r.error}".rstrip())
        elif got != packed[1] and not live_only:
            problems.append(f"{url}: 200, but not the bytes of the page in its pack")
        else:
            say(f"{url}: 200, the page from its pack")
            faults = csp.check_page(r.body, r.headers.get("content-security-policy", ""), url, base)
            problems += faults
            if not faults:
                say(f"{url}: the CSP that the Worker sends allows what the page loads")

    if moved[0]:
        url = base + moved[0]
        for i in range(1 if live_only else tries):
            r = get(url, follow=False)
            where = r.headers.get("location", "")
            if r.status in (301, 308) and where in (moved[1], base + moved[1]):
                break
            if i < tries - 1 and not live_only:
                sleep(wait)
        if r.status in (301, 308) and where in (moved[1], base + moved[1]):
            say(f"{url}: {r.status} to {moved[1]}")
        elif live_only:
            say(f"{url}: {r.status} {where}, not a redirect to {moved[1]} (yet)".rstrip())
        else:
            problems.append(f"{url}: status {r.status} {where or r.error}, not a redirect to {moved[1]}".rstrip())

    if relocated[0]:
        problems += verify_relocated(base, relocated, 1 if live_only else tries, wait, get, sleep, say, live_only)

    def head(url: str) -> Response:
        for i in range(max(1, tries // 3)):
            r = get(url, method="HEAD")
            if r.status == 200:
                break
            if i < tries // 3 - 1:
                sleep(wait)
        return r

    # one HEAD request for each file, 8 at a time: one after the other, the 128 files of a release took 4 minutes
    urls = [u for name in assets for u in (f"https://github.com/{repo}/releases/download/{tag}/{name}",
                                           f"https://github.com/{repo}/releases/latest/download/{name}")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for url, r in zip(urls, pool.map(head, urls), strict=True):
            if r.status == 200:
                say(f"{url}: 200")
            else:
                problems.append(f"{url}: status {r.status}")
    for p in problems:
        say("problem: " + p)
    return problems


def verify_relocated(base: str, relocated: tuple[str, str], tries: int, wait: float, get, sleep, say,
                     live_only: bool) -> list[str]:
    """The check of an old URL of a section that only the 404 page sends on (verify())."""
    old, new = relocated
    url, mapped = base + old, f"{base}/read/moved.json"
    at, section = old[len("/read/"):].rstrip("/").rsplit("/", 1)        # <code>/<chapter>, <section>
    for i in range(tries):
        r = get(url, follow=False)
        m = get(f"{mapped}?t={int(time.time())}")
        try:
            to = json.loads(m.body)[f"{at}/"][section] if m.status == 200 else ""
        except (ValueError, KeyError, TypeError):
            to = ""
        got = f"/read/{at}/{to}" if to else ""
        ok = r.status == 404 and "/js/moved.js" in r.body and got == new
        if ok or i == tries - 1:
            break
        sleep(wait)
    if ok:
        say(f"{url}: 404 with the script of the old URLs, and {mapped} sends it to {new}")
        return []
    why = (f"status {r.status}, not the 404 page" if r.status != 404 else
           "the 404 page has no script /js/moved.js" if "/js/moved.js" not in r.body else
           f"{mapped} gives status {m.status}" if m.status != 200 else f"{mapped} sends it to {got or 'nothing'}")
    line = f"{url}: {why}, not to {new}"
    if live_only:
        say(line + " (yet)")
        return []
    return [line]


# ---------------------------------------------------------------- the run

@dataclass
class Run:
    id: str
    state: str
    log: str
    dry: bool
    started: float = field(default_factory=time.time)
    lines: list = field(default_factory=list)          # the summary, as (step, text)
    warnings: list = field(default_factory=list)
    data: dict = field(default_factory=dict)

    def note(self, step: str, text: str) -> None:
        self.lines.append((step, text))
        print(f"mhb publish: {step}: {text}", file=sys.stderr)

    def summary(self, code: int, error: str = "") -> str:
        took = int(time.time() - self.started)
        word = "done" if code == OK else f"stopped (exit {code})"
        head = f"mhb publish {self.id}{' (dry run)' if self.dry else ''}: {word} in {took // 60}m{took % 60:02d}s"
        out = [head, *(f"  {s:<9} {t}" for s, t in self.lines)]
        out += [f"  warning   {w}" for w in self.warnings]
        if error:
            out.append(f"  error     {error}")
        out.append(f"  log       {self.log}")
        return "\n".join(out)


class DiskWatch:
    """The free space of the disk of the state folder during a run: at the start, the least (with its time and the
    last step of the summary before it), and at the end, read every EVERY seconds. The summary gets it as "disk", so
    the log of a run tells which step needs the space."""
    EVERY = 10.0

    def __init__(self, folder: str, run: Run):
        self.folder, self.run = folder, run
        self.first = self.least = self.last = None
        self.when = self.after = ""
        self._stop = threading.Event()
        self._thread = None

    def sample(self) -> None:
        try:
            free = shutil.disk_usage(self.folder).free
        except OSError:
            return
        if self.first is None:
            self.first = free
        if self.least is None or free < self.least:
            self.least, self.when = free, time.strftime("%H:%M:%S")
            self.after = self.run.lines[-1][0] if self.run.lines else ""
        self.last = free

    def _loop(self) -> None:
        while not self._stop.wait(self.EVERY):
            self.sample()

    def start(self) -> None:
        self.sample()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> str:
        """End the watch; give back the line of the summary, or "" when the disk could not be read."""
        self._stop.set()
        if self._thread:
            self._thread.join()
        self.sample()
        if self.least is None:
            return ""
        where = f"after the step {self.after}" if self.after else "at the start"
        return (f"{self.first / 1e9:.1f} GB free at the start, {self.least / 1e9:.1f} GB at the least ({self.when}, "
                f"{where}), {self.last / 1e9:.1f} GB at the end")


def preflight(args) -> None:
    stage = getattr(args, "stage", "") == "build"
    need = ["git", "pandoc", "tectonic", "node", "npm", "npx"] + ([] if stage else ["rsync"])
    need += ["gh"] if args.release and not stage else []
    missing = [t for t in need if not shutil.which(t)]
    if missing:
        raise Stop(SETUP, f"these tools are not on PATH: {', '.join(missing)}")
    if args.no_books and args.release and not gitsync_parse(args.release):
        raise Stop(USAGE, "--release with --no-books takes the tag of a release that exists (vX.Y.Z), not "
                          f"{args.release}: the run deploys the site of that release again")
    if stage:
        return                  # the build on a server needs no secret: the computer that ships has them
    ship_preflight(args)


def gitsync_parse(spec: str):
    from . import gitsync
    spec = spec.strip()
    return gitsync.parse(spec) or gitsync.parse("v" + spec)


def ship_preflight(args) -> None:
    """The secrets and the logins of the computer that releases and deploys."""
    if not args.dry_run and not cloudflare_ready():
        raise Stop(SETUP, f"CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are neither in the environment nor in "
                          f"{env_file()}")
    if args.release and not args.dry_run:
        r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True)
        if r.returncode != 0:
            raise Stop(SETUP, "gh is not logged in (gh auth status fails)")


def steps(args, run: Run) -> None:
    if getattr(args, "remote", "") and getattr(args, "stage", "") != "build":
        remote_steps(args, run)
        return
    preflight(args)
    ctx = books_step(args, run)
    stage = getattr(args, "stage", "") == "build"
    if stage:
        if args.release:
            run.data["release"] = ctx["tag"]
            run.note("release", f"{ctx['tag']}: the files and the notes are ready in {ctx['out']}; the computer "
                                "that ships makes the release")
    else:
        release_step(args, run, ctx, ctx["files"], ctx["notes"])
    site_step(args, run, ctx)
    run.data["cache"] = cache_line(ctx["rows"], ctx["lang_rows"])
    run.note("cache", run.data["cache"])
    if stage:
        write_stage(run, ctx)
        return
    ship_step(args, run, ctx["site_dir"], ctx, reader_paths(ctx["site_dir"]))


def books_step(args, run: Run) -> dict:
    """Fetch the two clones, check the handbook, and build the books (and the notes of a release)."""
    from . import __version__, gitsync, release
    from .__main__ import edition_warning
    from .book import Book

    hb_dir, site_dir = os.path.join(run.state, "handbook"), os.path.join(run.state, "site")
    try:
        hb = gitsync.fetch_clean(args.handbook_git, hb_dir, args.ref)
        site = gitsync.fetch_clean(args.site_git, site_dir, args.site_ref, keep_ignored=False)
    except gitsync.GitError as e:
        raise Stop(SETUP, str(e)) from e
    run.data.update(handbook=hb, site=site)
    run.note("handbook", f"{args.ref} at {gitsync.describe(hb_dir)}")
    run.note("site", f"{args.site_ref} at {gitsync.describe(site_dir)}")
    if w := edition_warning(hb_dir):
        run.warnings.append(w.removeprefix("mhb: warning: "))
    run.note("mhb", __version__)

    book = Book(hb_dir)
    bad, nwarn, soft = release.faults(book)
    if bad:
        raise Stop(FAULT, f"mhb check gives {len(bad)} faults on {hb[:12]} (the list is above and in the log)")
    run.note("check", f"0 faults, {nwarn} warnings"
             + (f", {len(soft)} page budgets over (they do not stop a release)" if soft else ""))
    for d in soft:              # a release ships them; the notes and the summary list them
        run.warnings.append(f"{d.code} {d.path}: {d.msg}")

    all_tags = gitsync.tags(hb_dir)
    try:
        tag = gitsync.pick_version(all_tags, args.release or "patch")
    except ValueError as e:
        raise Stop(USAGE, str(e)) from e
    version = tag[1:]
    langs = pick_langs(hb_dir, args.lang)
    vols = [v for v in book.volumes if v.chapters]
    if args.volume != "all":
        want = {c.strip() for c in args.volume.split(",")}
        vols = [v for v in vols if v.code in want]
    rows, files, lang_rows = [], [], []
    out = os.path.join(hb_dir, ".cache", "release", version)
    if args.no_books:
        run.note("books", "not built (--no-books)")
    else:
        shutil.rmtree(out, ignore_errors=True)
        prune_releases(os.path.dirname(out), keep=version)
        try:
            if any(x.state == "source" for x in langs):
                rows, files = release.build_files(book, vols, version, out, jobs=args.jobs)
                done = ", ".join(f"{x['code']} {'cached' if x['cached'] else 'built'}" for x in rows)
                run.note("books", f"en {version}: {done or 'none'}")
            others = {x.tag.lower() for x in langs if x.state != "source"}
            if others:
                lang_rows = release.translations(hb_dir, vols, out, version, files, only=others,
                                                 jobs=args.jobs)
        except SystemExit as e:
            raise Stop(FAULT, str(e)) from e
        for g in lang_rows:
            done = [r["code"] for r in g["rows"] if r.get("pdf")]
            run.note("books", f"{g['tag']} {version}: " + (", ".join(done) if done else
                     f"no volume has a whole chapter in {g['name']}" if g["state"] in release.RELEASED else
                     f"{g['state']}, not built"))
        if not args.release:
            run.note("books", f"in {out} (not released; the version is the next patch)")
    make = args.release and not args.no_books
    notes = release.write_notes(tag, hb, rows, args.repo, out, lang_rows, soft) if make else ""
    return {"hb": hb, "site": site, "hb_dir": hb_dir, "site_dir": site_dir, "tag": tag, "version": version,
            "files": files, "notes": notes, "out": out, "langs": [x.tag for x in langs], "rows": rows,
            "lang_rows": lang_rows}


def cache_line(rows: list[dict], lang_rows: list[dict]) -> str:
    """What the run built and what it took from the caches, as "books: 3 rebuilt, 18 reused; figures: 12 drawn,
    1460 reused; pages: 40 converted, 900 reused". A book counts once for each language."""
    from . import figs, reader
    books = [r for r in rows if r.get("pdf") or r.get("epub")]
    books += [r for g in lang_rows for r in g["rows"] if r.get("pdf") or r.get("epub")]
    reused = sum(bool(r.get("cached")) for r in books)
    c = figs.COUNTS
    text = (f"books: {len(books) - reused} rebuilt, {reused} reused; figures: {c['drawn']} drawn, "
            f"{c['reused']} reused")
    if c["failed"]:
        text += f", {c['failed']} failed"
    return text + f"; pages: {reader.PANDOC_RUNS['run']} converted, {reader.PANDOC_RUNS['reused']} reused"


def prune_releases(folder: str, keep: str) -> None:
    """Remove the books of the other versions in .cache/release/: a run builds its own version again, and the
    files of a release are on GitHub once it is made."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for n in names:
        if n != keep:
            shutil.rmtree(os.path.join(folder, n), ignore_errors=True)


def release_step(args, run: Run, ctx: dict, files: list[str], notes: str) -> None:
    from . import release
    if not args.release:
        return
    tag = ctx["tag"]
    if args.no_books:           # the site of a release that exists: link its files, make nothing
        have = release.tag_commit(tag, args.repo)
        if have != ctx["hb"]:
            raise Stop(USAGE, f"--no-books needs the release {tag} on {ctx['hb'][:12]}, but the tag is "
                              + (f"on {have[:12]}" if have else "not there") + "; give --ref the commit of the tag")
        names = release.gh("release", "view", tag, "-R", args.repo, "--json", "assets", "--jq", ".assets[].name",
                           check=False).stdout.split()
        ctx["files"] = names
        run.note("release", f"{tag} exists on {ctx['hb'][:12]} with {len(names)} files; only the site again")
    elif args.dry_run:
        run.note("release", f"{tag} not made (dry run); the notes are in {notes}")
    else:
        try:
            url = release.publish(tag, ctx["hb"], files, notes, args.repo)
        except SystemExit as e:
            raise Stop(RELEASE, str(e)) from e
        run.note("release", f"{tag} {url}")
    run.data["release"] = tag


def site_step(args, run: Run, ctx: dict) -> None:
    from . import stamp, website
    data = stamp.info(ctx["hb"], ctx["site"], args.ref, run=run.id, release=run.data.get("release", ""),
                      languages=ctx["langs"])
    run.data["build"] = ctx["build"] = data["build"]
    site_dir = ctx["site_dir"]
    if website.sync(site_dir, ctx["hb_dir"], data=data, move=True) != 0:     # one copy of the site on the disk
        raise Stop(FAULT, "the site build or its checks fail (the lines above and the log give the faults)")
    pages = sum(1 for _, _, names in os.walk(os.path.join(site_dir, "public")) for n in names if n.endswith(".html"))
    run.note("site", f"{pages} pages, build {data['build']}, the checks pass")


# Cloudflare Workers Free takes at most 20,000 static files in a version of the Worker. The run warns over
# ASSET_WARN, and over ASSET_MAX it does not deploy (wrangler would fail in the middle of the upload session).
# With Workers Paid (100,000 files), set MHB_ASSET_MAX and MHB_ASSET_WARN higher.
ASSET_LIMIT = 20000
ASSET_WARN = 18000
ASSET_MAX = 19500


def asset_count(public: str) -> int:
    """The static files that wrangler uploads from public/: all but _headers and _redirects, which are settings, and
    the Worker (_worker.js, which .assetsignore names)."""
    return sum(1 for d, _, names in os.walk(public) for n in names
               if not (d == public and n in ("_headers", "_redirects", ".assetsignore", "_worker.js")))


# The pages of a chapter go into one pack (site/pack.py), which the Worker of the site (math3) reads (site/worker.js).
# A static file runs no Worker code, but each request for a page in a pack does. Workers Free takes 100,000 such
# requests a day for the whole account, all its Workers together (the day starts at 00:00 UTC). Over that, Cloudflare
# answers each request that would run Worker code with 429 (Error 1027), so the pages in packs fail until the next
# day, and the static files still work. So the run counts the requests of all the Workers of the account: over
# WORKER_WARN it warns, and over WORKER_MAX it deploys each page as a file of its own (MHB_PACK=0), which runs no
# Worker code. MHB_WORKER_WARN and MHB_WORKER_MAX change them. The run reads the requests just before the pack, so a
# release that takes an hour decides with the count of that time. The analytics of Cloudflare can lag, so verify
# also takes a 429 or a 1027 as the limit: the run then deploys again at once with no packs.
WORKER_NAME = "math3"
WORKER_LIMIT = 100000
WORKER_WARN = 60000
WORKER_MAX = 75000
GRAPHQL = "https://api.cloudflare.com/client/v4/graphql"
WORKER_QUERY = """query ($acct: String!, $day: Date!) { viewer { accounts(filter: {accountTag: $acct})
{ workersInvocationsAdaptive(limit: 1000, filter: {date: $day}) { sum { requests } dimensions { scriptName } } } } }"""


def worker_requests(script: str = "", day: str = "", post=None) -> int | None:
    """The requests of the Worker code of all the Workers of the account on `day` (UTC, default today), or of the
    Worker `script` only, from the GraphQL API of Cloudflare with CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID
    (the environment, else the env file). None when they cannot be read. The token goes only to
    api.cloudflare.com."""
    have = read_env_file(env_file())
    token = os.environ.get("CLOUDFLARE_API_TOKEN") or have.get("CLOUDFLARE_API_TOKEN", "")
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or have.get("CLOUDFLARE_ACCOUNT_ID", "")
    if not token or not acct:
        return None
    day = day or datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    body = json.dumps({"query": WORKER_QUERY, "variables": {"acct": acct, "day": day}}).encode()

    def default_post(data: bytes) -> dict:
        req = urllib.request.Request(GRAPHQL, data=data, method="POST", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "mhb"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    try:
        data = (post or default_post)(body)
        accounts = data["data"]["viewer"]["accounts"]
        rows = accounts[0]["workersInvocationsAdaptive"] if accounts else []
        return sum(int(r["sum"]["requests"]) for r in rows or []
                   if not script or (r.get("dimensions") or {}).get("scriptName") == script)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def pack_choice(run: Run, requests: int | None) -> bool:
    """Whether this deploy packs the pages, from the Worker requests of today; warns as it goes. The UTC day of the
    choice goes into `pack_day` (hourly.sh packs again on the next day)."""
    run.data["pack_day"] = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    if os.environ.get("MHB_PACK", "1").strip().lower() in ("0", "no", "off", "false"):
        run.data["pack"] = "off: MHB_PACK=0"
        return False
    warn = int(os.environ.get("MHB_WORKER_WARN") or WORKER_WARN)
    most = int(os.environ.get("MHB_WORKER_MAX") or WORKER_MAX)
    if requests is None:
        run.warnings.append("cannot read the Worker requests of today from Cloudflare; the pages are packed")
        run.data["pack"] = "on"
        return True
    run.data["worker_requests"] = requests
    if requests > most:
        run.warnings.append(f"the Workers of the account ran {requests} requests today (UTC), over {most} (Workers "
                            f"Free takes {WORKER_LIMIT} a day): this deploy has each page as a file of its own "
                            f"(MHB_PACK=0)")
        run.data["pack"] = f"off: {requests} Worker requests today, over {most}"
        return False
    if requests > warn:
        run.warnings.append(f"the Workers of the account ran {requests} requests today (UTC), over {warn}; Workers "
                            f"Free takes {WORKER_LIMIT} a day, and over {most} the run deploys with no packs")
    run.data["pack"] = "on"
    return True


def packed_page(public: str, pages: list[str]) -> tuple[str, str]:
    """A page in a pack to check after the deploy: the last page of the pack of the first of `pages` that is in a
    pack, else of the first pack, which is in the last part of a pack in parts. (URL path, first 16 hex digits of the
    SHA-256 of its bytes), or ("", "")."""
    from . import website
    pk = website.pack_module()
    packs = [stamp_pack(public, p) for p in pages]
    packs = [p for p in packs if p and os.path.isfile(p)]
    if not packs:
        packs = sorted(glob.glob(os.path.join(public, "read", "*", "*", pk.NAME)))[:1]
    if not packs:
        return "", ""
    with open(packs[0], "rb") as f:
        first = f.read()
    index, parts = pk.index(first), pk.parts(first)
    key = sorted([*index, *parts])[-1]
    if key in parts:
        with open(os.path.join(os.path.dirname(packs[0]), os.path.basename(parts[key])), "rb") as f:
            index = pk.index(f.read())
    folder = "/" + os.path.relpath(os.path.dirname(packs[0]), public).replace(os.sep, "/") + "/"
    return folder + (f"{key}/" if key else ""), index[key][2]


def stamp_pack(public: str, path: str) -> str:
    """The pack file that would hold the page at a URL path of the reader, or ""."""
    parts = [p for p in path.split("/") if p]
    at = parts.index("read") if "read" in parts else -1
    if at < 0 or len(parts) - at not in (3, 4):
        return ""
    return os.path.join(public, *parts[:at + 3], "pack.txt")


def ship_step(args, run: Run, site_dir: str, ctx: dict, pages: list[str]) -> None:
    """Pack the pages of the reader, deploy public/ of `site_dir` and verify the live site (and the files of the
    release)."""
    from . import shelves, website
    if shelves.on():
        ship_shelves(args, run, site_dir, ctx, pages)
        return
    public = os.path.join(site_dir, "public")
    pack = pack_choice(run, worker_requests())
    os.environ["MHB_PACK"] = "1" if pack else "0"            # deploy.sh runs pack.py again, with no change
    if website.pack(site_dir) != 0:
        raise Stop(DEPLOY, "the pack of the pages failed")
    n = run.data["assets"] = asset_count(public)
    warn = int(os.environ.get("MHB_ASSET_WARN") or ASSET_WARN)
    if n > warn:
        run.warnings.append(f"the site has {n} static files, over {warn}: Cloudflare Workers Free deploys at most "
                            f"{ASSET_LIMIT} (fewer files, or Workers Paid)")
    most = int(os.environ.get("MHB_ASSET_MAX") or ASSET_MAX)
    if n > most:
        raise Stop(DEPLOY, f"the site has {n} static files, over the most that a deploy takes ({most}; Cloudflare "
                           f"Workers Free takes {ASSET_LIMIT}): not deployed. Make the site smaller, or set "
                           f"MHB_ASSET_MAX after a move to Workers Paid")
    if website.deploy(site_dir, no_build=True, dry_run=args.dry_run) != 0:
        raise Stop(DEPLOY, "wrangler failed" + (" its dry run" if args.dry_run else ""))
    run.note("deploy", "wrangler checked the settings, nothing uploaded (dry run)" if args.dry_run
             else f"deployed to {args.url}, {n} static files")

    if args.no_verify:
        run.note("verify", "skipped (--no-verify)")
        return
    assets = [os.path.basename(f) for f in ctx["files"]] if args.release and not args.dry_run else []
    packed = packed_page(public, pages) if pack else ("", "")
    problems = verify(args.url, ctx["build"], pages, assets, args.repo, ctx["tag"], live_only=args.dry_run,
                      packed=packed, moved=moved_page(pages), relocated=relocated_page(public))
    if problems and pack and not args.dry_run and limited(problems):
        problems = unpack_and_deploy(args, run, site_dir, ctx, pages, assets, problems)
    if args.dry_run:
        run.warnings += [f"live site: {p}" for p in problems]
        run.note("verify", "read the live site only (dry run)")
    elif problems:
        raise Stop(VERIFY, f"{len(problems)} problems: " + "; ".join(problems[:3]))
    else:
        extra = f", {len(assets)} release files download" if assets else ""
        run.note("verify", f"{args.url} serves build {ctx['build']}{extra}")


def ship_shelves(args, run: Run, site_dir: str, ctx: dict, pages: list[str]) -> None:
    """ship_step() with MHB_SHELVES=1: split public/ into the main site and one site for each shelf, stop before any
    upload when shelves.check() finds a fault, deploy and verify each shelf, and then the main site. When a shelf
    fails, the main site keeps its version, so the next hourly run sees the old build there and does the rest."""
    from . import shelves, website
    run.data["pack_day"] = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    run.data["pack"] = "off: MHB_SHELVES=1"
    os.environ["MHB_PACK"] = "0"                          # a page in a pack needs Worker code
    if website.split(site_dir) != 0:
        raise Stop(FAULT, "the split of the site into shelves fails (the lines above and the log give the faults)")
    data, sites = shelves.load(site_dir)
    public = os.path.join(site_dir, "public")
    counts = {data["name"]: asset_count(public), **{s.name: asset_count(s.public) for s in sites}}
    run.data["sites"] = counts
    run.data["assets"] = max(counts.values())             # hourly.sh reads it: the site nearest to the limit
    run.note("shelves", f"{len(counts)} sites, {data['pages_before']} pages; files: "
                        + ", ".join(f"{k} {n}" for k, n in counts.items()))
    warn = int(os.environ.get("MHB_ASSET_WARN") or ASSET_WARN)
    run.warnings += [f"the site {k} has {n} static files, over {warn}: Cloudflare Workers Free deploys at most "
                     f"{ASSET_LIMIT} for each site" for k, n in counts.items() if n > warn]
    if faults := shelves.check(site_dir, int(os.environ.get("MHB_ASSET_MAX") or ASSET_MAX)):
        raise Stop(DEPLOY, "nothing deployed: " + "; ".join(faults[:3]))

    def live(shelf_sites) -> list[str]:
        return [p for s in shelf_sites for p in shelves.verify(s, data)]

    if faults := shelves.deploy(site_dir, args.dry_run, before_main=None if args.no_verify else live):
        raise Stop(DEPLOY, "; ".join(faults[:3]))
    run.note("deploy", "wrangler checked the settings of each site, nothing uploaded (dry run)" if args.dry_run
             else f"deployed to {args.url} and {len(sites)} shelves, {sum(counts.values())} static files")
    if args.no_verify:
        run.note("verify", "skipped (--no-verify)")
        return
    assets = [os.path.basename(f) for f in ctx["files"]] if args.release and not args.dry_run else []
    problems = verify(args.url, ctx["build"], [p for p in pages if not shelves.shelf(p)], assets, args.repo, ctx["tag"],
                      live_only=args.dry_run)
    if args.dry_run:
        run.warnings += [f"live site: {p}" for p in problems]
        run.note("verify", "read the live main site only (dry run)")
        return
    problems += shelves.verify_redirects(args.url, sites, data["status"])
    if problems:
        raise Stop(VERIFY, f"{len(problems)} problems: " + "; ".join(problems[:3]))
    run.note("verify", f"{args.url} and {len(sites)} shelves serve build {ctx['build']}"
                       + (f", {len(assets)} release files download" if assets else ""))


def unpack_and_deploy(args, run: Run, site_dir: str, ctx: dict, pages: list[str], assets: list[str],
                      problems: list[str]) -> list[str]:
    """Verify met the daily limit of the Workers (429 or 1027) on a site with packs: put the pages back into their
    files, deploy again at once with no packs (MHB_PACK=0) and verify again. The problems of the second verify."""
    from . import website
    public = os.path.join(site_dir, "public")
    run.warnings.append("verify met the daily limit of the Workers of the account (429 or Cloudflare 1027): "
                        + "; ".join(problems[:2]) + ". The run deploys again with each page as a file of its own")
    os.environ["MHB_PACK"] = "0"
    run.data["pack"] = "off: 1027"
    run.data["pack_day"] = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    if website.unpack(site_dir) != 0:
        raise Stop(DEPLOY, "the unpack of the pages failed, after verify met the daily limit of the Workers")
    n = run.data["assets"] = asset_count(public)
    most = int(os.environ.get("MHB_ASSET_MAX") or ASSET_MAX)
    if n > most:
        raise Stop(DEPLOY, f"verify met the daily limit of the Workers, and the site with no packs has {n} static "
                           f"files, over {most}: not deployed again")
    if website.deploy(site_dir, no_build=True) != 0:
        raise Stop(DEPLOY, "wrangler failed, in the deploy with no packs after the daily limit of the Workers")
    run.note("deploy", f"deployed again to {args.url} with no packs (the daily limit of the Workers), {n} static "
                       f"files")
    return verify(args.url, ctx["build"], pages, assets, args.repo, ctx["tag"], moved=moved_page(pages),
                  relocated=relocated_page(public))


# ---------------------------------------------------------------- the build on a server

STAGE = "stage.json"


def write_stage(run: Run, ctx: dict) -> None:
    """What the computer that ships needs from a build on a server (--stage build): <state>/stage.json."""
    data = {k: ctx[k] for k in ("hb", "site", "tag", "version", "files", "notes", "out", "build")}
    data.update(run=run.id, release=run.data.get("release", ""), cache=run.data.get("cache", ""),
                public=os.path.join(ctx["site_dir"], "public"), pages=reader_paths(ctx["site_dir"]))
    with open(os.path.join(run.state, STAGE), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    run.note("stage", f"ready in {run.state}: the site in {data['public']}"
             + (f", {len(data['files'])} files of {data['tag']}" if data["release"] else ""))


def remote_args(args) -> list[str]:
    """The options of this run that the build on the server takes."""
    out = ["--lang", args.lang, "--volume", args.volume, "--ref", args.ref, "--site-ref", args.site_ref,
           "--handbook-git", args.handbook_git, "--site-git", args.site_git, "--repo", args.repo]
    if args.release:
        out += ["--release", args.release]
    if args.no_books:
        out.append("--no-books")
    if getattr(args, "jobs", 0):
        out += ["--jobs", str(args.jobs)]
    return out


def agent_root() -> str:
    """The folder of math3-agent that this mhb runs from (the copy of publish.sh, or a checkout)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def home_relative(path: str) -> str:
    """A path on the server for ssh and rsync, which start in the home folder: ~/a/b gives a/b."""
    path = path.rstrip("/") or "."
    return path[2:] if path.startswith("~/") else "." if path == "~" else path


def ssh(host: str, command: str, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=60", host, command],
                          capture_output=capture, text=True)


def rsync(*argv: str) -> None:
    r = subprocess.run(["rsync", "-a", *argv])
    if r.returncode != 0:
        raise Stop(SETUP, f"rsync {' '.join(argv[-2:])} fails with exit {r.returncode}")


def remote_steps(args, run: Run) -> None:
    """--remote HOST: the heavy part (check, books, site build and its checks) runs on HOST with nice -n 10, in
    --remote-dir; this computer takes back only public/ (and the files of a release, for gh), deploys with its
    own secrets and verifies. No secret goes to HOST."""
    import shlex

    from . import gitsync
    missing = [t for t in ["ssh", "rsync", "git", "node", "npm", "npx"] + (["gh"] if args.release else [])
               if not shutil.which(t)]
    if missing:
        raise Stop(SETUP, f"these tools are not on PATH: {', '.join(missing)}")
    if args.no_books and args.release:
        raise Stop(USAGE, "--release with --no-books runs on this computer; leave out --remote")
    ship_preflight(args)
    src = agent_root()
    if not os.path.isfile(os.path.join(src, "pyproject.toml")):
        raise Stop(SETUP, f"{src} is not a copy of math3-agent, so it cannot go to {args.remote}")
    host, rdir = args.remote, home_relative(args.remote_dir)
    q = shlex.quote
    if ssh(host, f"mkdir -p {q(rdir)}/agent {q(rdir)}/state && rm -f {q(rdir)}/state/{STAGE}").returncode != 0:
        raise Stop(SETUP, f"ssh {host} fails")
    rsync("--delete", "--exclude=.venv", "--exclude=.git", "--exclude=__pycache__", "--exclude=build",
          "--exclude=.cache", "--exclude=tests", "--exclude=testdata", f"{src}/", f"{host}:{rdir}/agent/")
    run.note("remote", f"math3-agent from {src} copied to {host}:{rdir}/agent")
    renv = home_relative(args.remote_env) if args.remote_env else ""
    env = f"if [ -f {q(renv)} ]; then . {q(renv)}; fi; " if renv else ""
    home = "" if rdir.startswith("/") else '"$HOME"/'      # the build runs in agent/: give it a full path
    # the caches of mhb (the web dry run, the pages) stay in the folder of the build too
    cmd = (f"{env}export XDG_CACHE_HOME={home}{q(rdir)}/cache; cd {home}{q(rdir)}/agent && "
           f"nice -n 10 uv run --quiet --locked mhb publish --stage build "
           f"--state {home}{q(rdir)}/state " + " ".join(q(a) for a in remote_args(args)))
    rc = ssh(host, cmd).returncode
    if rc == 255:
        raise Stop(SETUP, f"ssh {host} fails")
    if rc != 0:
        raise Stop(rc if rc in (FAULT, USAGE, LOCKED, SETUP) else FAULT,
                   f"the build on {host} stopped with exit {rc} (its lines are above)")
    r = ssh(host, f"cat {q(rdir)}/state/{STAGE}", capture=True)
    try:
        st = json.loads(r.stdout)
    except ValueError:
        raise Stop(SETUP, f"no {STAGE} on {host} after the build") from None
    run.data.update(handbook=st["hb"], site=st["site"], build=st["build"], remote=host)
    run.note("remote", f"{host} built {st['build']} of handbook {st['hb'][:12]}")
    if st.get("cache"):
        run.note("cache", st["cache"])

    site_dir, assets = os.path.join(run.state, "site"), os.path.join(run.state, "assets")
    try:
        try:
            gitsync.fetch_clean(args.site_git, site_dir, st["site"], keep_ignored=False)
        except gitsync.GitError as e:
            raise Stop(SETUP, str(e)) from e
        shutil.rmtree(os.path.join(site_dir, "shelves"), ignore_errors=True)      # of a run that was killed
        rsync("--delete", f"{host}:{st['public']}/", os.path.join(site_dir, "public") + "/")
        run.note("site", f"public/ of {host} in {site_dir}")
        ctx = {"hb": st["hb"], "tag": st["tag"], "files": st["files"], "build": st["build"]}
        if st["release"] and not args.dry_run:
            # gh is logged in here only: the files come here just before the upload and go right after it
            try:
                os.makedirs(assets, exist_ok=True)
                rsync(*[f"{host}:{f}" for f in [*st["files"], st["notes"]]], assets + "/")
                release_step(args, run, ctx, [os.path.join(assets, os.path.basename(f)) for f in st["files"]],
                             os.path.join(assets, os.path.basename(st["notes"])))
            finally:
                shutil.rmtree(assets, ignore_errors=True)
        else:
            release_step(args, run, ctx, [], st["notes"])
        ship_step(args, run, site_dir, ctx, st["pages"])
    finally:
        # this computer keeps nothing heavy: the server keeps the build cache
        for d in ("public", "shelves"):
            shutil.rmtree(os.path.join(site_dir, d), ignore_errors=True)


def cmd_publish(args) -> int:
    if getattr(args, "worker_requests", False):     # for hourly.sh: the requests of the Worker today, or "unknown"
        n = worker_requests()
        print("unknown" if n is None else n)
        return OK if n is not None else SETUP
    state = state_dir(args.state)
    logs = os.path.join(state, "logs")
    os.makedirs(logs, exist_ok=True)
    os.environ.setdefault("MHB_NICE", "0")      # the builds of the release at the priority of the release (latex.nice)
    rid = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run = Run(rid, state, os.path.join(logs, f"{rid}.log"), args.dry_run)
    lock = Lock(os.path.join(state, "lock"))
    cmd = "mhb publish " + " ".join(sys.argv[2:] if len(sys.argv) > 2 else [])
    try:
        lock.acquire(cmd.strip())
    except Stop as e:
        print(f"mhb publish: {e}", file=sys.stderr)
        return e.code
    tee = Tee(run.log, Redactor(secret_values()))
    code, error = OK, ""
    disk = DiskWatch(state, run)
    was = os.environ.get("MHB_REPLACE_SINCE")
    if os.environ.get("MHB_REPLACE", "1") != "0":       # a new book, HTML or page replaces the old ones at once
        os.environ["MHB_REPLACE_SINCE"] = f"{run.started:.3f}"
    try:
        tee.start()
        disk.start()
        print(f"mhb publish {rid}{' (dry run)' if args.dry_run else ''}: log in {run.log}", file=sys.stderr)
        steps(args, run)
    except Stop as e:
        code, error = e.code, str(e)
    except SystemExit as e:     # a step of mhb that stops with a message
        code, error = (e.code, "") if isinstance(e.code, int) else (FAULT, str(e))
    except KeyboardInterrupt:
        code, error = FAULT, "interrupted"
    except Exception as e:      # an error of mhb itself: keep the trace in the log
        import traceback
        traceback.print_exc()
        code, error = FAULT, f"{type(e).__name__}: {e}"
    finally:
        if was is None:
            os.environ.pop("MHB_REPLACE_SINCE", None)
        else:
            os.environ["MHB_REPLACE_SINCE"] = was
        if line := disk.stop():
            run.note("disk", line)
        text = Redactor(secret_values())(run.summary(code, error))
        if tee.thread:
            sys.stdout.flush()
            sys.stderr.flush()
            time.sleep(0.2)     # let the pump write the last lines before the summary
            tee.log.write(("\n" + text + "\n").encode())
        tee.stop()
        lock.release()
    print(text)
    record = {"run": rid, "exit": code, "dry_run": args.dry_run, "error": error, "log": run.log,
              "seconds": int(time.time() - run.started), **run.data,
              "steps": [{"step": s, "text": t} for s, t in run.lines], "warnings": run.warnings}
    with open(os.path.join(state, "last.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    with open(os.path.join(state, "history.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    prune_logs(logs)
    if code == OK and run.data.get("release") and not args.dry_run:
        prune_caches(state, rid)
    if not args.dry_run and getattr(args, "stage", "") != "build":
        prune_outputs(state, code == OK)
    return code


def prune_outputs(state: str, deployed: bool) -> int:
    """After a run on the computer that ships: remove the outputs that no later run reads. The books in
    handbook/.cache/release/ are copies of the books store (a run builds them again from it, and a run that resumes
    a release takes them from GitHub). After a deploy, the site in site/public/, site/shelves/ and site/site/ is live,
    and the next fetch of the site clone removes it anyway. A failed run keeps the site, to look at. Give back the
    bytes freed."""
    folders = [os.path.join(state, "handbook", ".cache", "release")]
    if deployed:
        folders += [os.path.join(state, "site", d) for d in ("public", "site", "shelves")]
    freed = 0
    for d in folders:
        if not os.path.isdir(d):
            continue
        for top, _, names in os.walk(d):
            for n in names:
                with contextlib.suppress(OSError):
                    freed += os.lstat(os.path.join(top, n)).st_size
        shutil.rmtree(d, ignore_errors=True)
    return freed


def prune_caches(state: str, rid: str) -> int:
    """After a release: remove the entries of the caches that neither this release nor the one before it used (a
    run touches each entry it reuses), so the next patch release still finds all that it can reuse. The caches are
    the books of books_store() (and of handbook/.cache/build/ before 0.2.21), the drawn figures of
    figs.store_dir(), the pages of site/tex.mjs, the HTML of reader.pandoc_store() and the dry runs of
    check.web_store(). Give back the bytes freed. During the run, a new book, a new HTML of a volume and a new page
    of tex.mjs already replaced the old ones of the same volume or page ($MHB_REPLACE_SINCE, which cmd_publish sets
    to the start of the run; MHB_REPLACE=0 turns it off): so a run that builds all again does not need the space of
    the caches twice."""
    from . import check, reader
    runs = []
    try:
        for line in open(os.path.join(state, "history.jsonl"), encoding="utf-8"):
            with contextlib.suppress(ValueError):
                r = json.loads(line)
                if r.get("exit") == OK and r.get("release") and not r.get("dry_run"):
                    runs.append(r["run"])
    except OSError:
        return 0
    runs = sorted(set(runs) | {rid})
    if len(runs) < 2:
        return 0
    try:
        cutoff = datetime.datetime.strptime(runs[-2], "%Y%m%d-%H%M%S").timestamp()
    except ValueError:
        return 0
    freed = 0
    from . import bookstore, figs
    with contextlib.suppress(ValueError):      # the books: least recently used first, under a size cap
        freed += bookstore.prune(before=cutoff, keep_after=datetime.datetime.strptime(
            rid, "%Y%m%d-%H%M%S").timestamp())
    for d in glob.glob(os.path.join(state, "handbook", ".cache", "build", "*")):   # mhb 0.2.20 and before
        if os.path.isdir(d) and os.path.getmtime(d) < cutoff:
            freed += sum(os.path.getsize(f) for f in glob.glob(os.path.join(d, "**"), recursive=True)
                         if os.path.isfile(f))
            shutil.rmtree(d, ignore_errors=True)
    tex = os.environ.get("MHB_TEX_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "tex")     # site/tex.mjs
    for store in (reader.pandoc_store(), check.web_store(), check.check_store(), tex):
        for f in glob.glob(os.path.join(store, "**", "*"), recursive=True):
            with contextlib.suppress(OSError):
                if os.path.isfile(f) and os.path.getmtime(f) < cutoff:
                    n = os.path.getsize(f)
                    os.remove(f)
                    freed += n
    if n := figs.prune_store(before=cutoff):
        print(f"mhb publish: {n} figures of the store that the last two releases did not use removed", file=sys.stderr)
    if freed:
        print(f"mhb publish: the caches: {freed / 1e6:.1f} MB of entries that the last two releases did not use "
              "removed", file=sys.stderr)
    return freed


def add_parser(sub, common) -> None:
    from .release import DEFAULT_REPO
    p = sub.add_parser("publish", help="check, build, release, deploy and verify, from clean clones, in one run")
    p.add_argument("--dry-run", action="store_true", help="all steps but the release and the deploy")
    p.add_argument("--release", default="", metavar="VERSION",
                   help="also make the GitHub release: vX.Y.Z, or patch or minor for the next one after the latest")
    p.add_argument("--lang", default="active",
                   help="active (English and each language that is not planned), or a list as en,vi")
    p.add_argument("--volume", default="all", help="the volumes of the books (default all with written chapters)")
    p.add_argument("--no-books", action="store_true", help="skip the PDF and the EPUB (not with --release)")
    p.add_argument("--jobs", type=int, default=0, help="the books built at once (default $MHB_JOBS, else the cores "
                   "less two)")
    p.add_argument("--no-verify", action="store_true", help="skip the checks over HTTPS after the deploy")
    p.add_argument("--ref", default="main", help="the branch, tag or commit of the handbook (default main)")
    p.add_argument("--site-ref", default="main", help="the branch, tag or commit of tamnd/math3 (default main)")
    p.add_argument("--handbook-git", default=HANDBOOK_GIT, help=argparse_hide())
    p.add_argument("--site-git", default=SITE_GIT, help=argparse_hide())
    p.add_argument("--repo", default=DEFAULT_REPO, help=f"the repository of the release (default {DEFAULT_REPO})")
    p.add_argument("--url", default=SITE_URL, help=f"the address of the site to verify (default {SITE_URL})")
    p.add_argument("--state", default="", help="the state folder (default ~/.cache/mhb/publish)")
    p.add_argument("--remote", default=os.environ.get("MHB_PUBLISH_REMOTE", ""), metavar="HOST",
                   help="build on HOST over ssh, then release, deploy and verify here (default $MHB_PUBLISH_REMOTE)")
    p.add_argument("--remote-dir", default=REMOTE_DIR, metavar="DIR",
                   help=f"the folder of the build on HOST (default {REMOTE_DIR})")
    p.add_argument("--remote-env", default=REMOTE_ENV, metavar="FILE",
                   help=f"a shell file on HOST that sets PATH for the tools, if it is there (default {REMOTE_ENV})")
    p.add_argument("--stage", default="", choices=["", "build"], help=argparse_hide())
    p.add_argument("--worker-requests", action="store_true",
                   help="print the requests of the Worker of the site today (UTC) from Cloudflare, and stop")


def argparse_hide():
    import argparse
    return argparse.SUPPRESS
