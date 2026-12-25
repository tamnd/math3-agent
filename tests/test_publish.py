"""Tests of `mhb publish` that need no network, no gh and no wrangler: the lock, the version pick, the CSP check,
the redaction, the build stamp, the verify step with a fake server and the guard of a release on its commit.

    uv run pytest tests/test_publish.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
from types import SimpleNamespace

import pytest

from mhb import csp, gitsync, publish, release, stamp
from mhb.__main__ import main
from mhb.book import Book

# ---------------------------------------------------------------- lock


def test_lock_is_exclusive(tmp_path):
    p = str(tmp_path / "lock")
    a = publish.Lock(p)
    a.acquire("first")
    with pytest.raises(publish.Stop) as e:
        publish.Lock(p).acquire("second")
    assert e.value.code == publish.LOCKED
    assert "first" in str(e.value)
    a.release()
    assert not os.path.exists(p)
    b = publish.Lock(p)
    b.acquire("second")
    assert json.load(open(p))["cmd"] == "second"
    b.release()


def test_a_lock_older_than_two_hours_is_broken(tmp_path, capsys):
    p = str(tmp_path / "lock")
    old = time.time() - 2 * 3600 - 60
    json.dump({"pid": os.getpid(), "host": socket.gethostname(), "started": old, "cmd": "old run"}, open(p, "w"))
    lock = publish.Lock(p)
    lock.acquire("new run")
    assert "broke a stale lock" in capsys.readouterr().err
    assert json.load(open(p))["cmd"] == "new run"
    lock.release()


def test_a_young_lock_of_a_live_process_holds(tmp_path):
    p = str(tmp_path / "lock")
    json.dump({"pid": os.getpid(), "host": socket.gethostname(), "started": time.time() - 3600}, open(p, "w"))
    with pytest.raises(publish.Stop):
        publish.Lock(p).acquire()


def test_the_lock_of_an_ended_process_is_broken(tmp_path):
    p = str(tmp_path / "lock")
    child = subprocess.Popen(["true"])
    child.wait()
    json.dump({"pid": child.pid, "host": socket.gethostname(), "started": time.time()}, open(p, "w"))
    lock = publish.Lock(p)
    lock.acquire()
    assert lock.held
    lock.release()


def test_release_leaves_the_lock_of_another_run(tmp_path):
    p = str(tmp_path / "lock")
    lock = publish.Lock(p)
    lock.acquire()
    json.dump({"token": "someone-else", "started": time.time()}, open(p, "w"))
    lock.release()
    assert os.path.exists(p)


# ---------------------------------------------------------------- versions


def test_pick_version():
    tags = ["v0.1.0", "v0.1.2", "v0.1.10", "v0.1.9", "not-a-version", "v0.2.0-rc1"]
    assert gitsync.latest(tags) == "v0.1.10"
    assert gitsync.pick_version(tags, "patch") == "v0.1.11"
    assert gitsync.pick_version(tags, "minor") == "v0.2.0"
    assert gitsync.pick_version(tags, "v1.0.0") == "v1.0.0"
    assert gitsync.pick_version(tags, "1.0.0") == "v1.0.0"
    assert gitsync.pick_version([], "patch") == "v0.1.0"
    with pytest.raises(ValueError):
        gitsync.pick_version(tags, "next")


def test_fetch_clean_drops_local_changes(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    run = lambda *a: subprocess.run(["git", "-C", str(src), *a], check=True, capture_output=True)  # noqa: E731
    run("init", "-q", "-b", "main")
    (src / "a.txt").write_text("one\n")
    (src / ".gitignore").write_text(".cache/\n")
    run("add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "one")
    dst = str(tmp_path / "clone")
    sha = gitsync.fetch_clean(str(src), dst, "main")
    assert len(sha) == 40
    open(os.path.join(dst, "a.txt"), "w").write("changed by a redraw\n")
    open(os.path.join(dst, "stray.txt"), "w").write("x")
    os.makedirs(os.path.join(dst, ".cache"))
    open(os.path.join(dst, ".cache", "kept"), "w").write("x")
    (src / "a.txt").write_text("two\n")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-am", "two")
    sha2 = gitsync.fetch_clean(str(src), dst, "main")
    assert sha2 != sha
    assert open(os.path.join(dst, "a.txt")).read() == "two\n"
    assert not os.path.exists(os.path.join(dst, "stray.txt"))
    assert os.path.exists(os.path.join(dst, ".cache", "kept"))
    gitsync.fetch_clean(str(src), dst, "main", keep_ignored=False)
    assert not os.path.exists(os.path.join(dst, ".cache"))


# ---------------------------------------------------------------- CSP

CSP_LINE = ("  Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
            "script-src 'self' https://static.cloudflareinsights.com; connect-src 'self' https://cloudflareinsights.com")
HEADERS = """/*
  X-Frame-Options: DENY
{CSP}

/fonts/*
  Cache-Control: public
""".replace("{CSP}", CSP_LINE)


def site(tmp_path, page: str, headers: str = HEADERS, js: str = "", css: str = "") -> str:
    pub = tmp_path / "public"
    (pub / "read").mkdir(parents=True)
    (pub / "js").mkdir()
    (pub / "css").mkdir()
    (pub / "_headers").write_text(headers)
    (pub / "index.html").write_text(page)
    (pub / "read" / "index.html").write_text("<html><head></head><body></body></html>")
    (pub / "js" / "a.js").write_text(js)
    (pub / "css" / "a.css").write_text(css)
    return str(pub)


def test_csp_allows_the_site_as_it_is(tmp_path):
    page = ('<html><head><link rel="stylesheet" href="/css/a.css"><script src="/js/a.js"></script>'
            '<script src="https://static.cloudflareinsights.com/beacon.min.js"></script></head>'
            '<body><img src="data:image/png;base64,AA" alt=""></body></html>')
    assert csp.check_tree(site(tmp_path, page, css="@font-face{src:url(/fonts/a.woff2)}")) == []


def test_csp_finds_a_script_host_that_is_not_allowed(tmp_path):
    page = '<html><head><script src="https://cdn.example.com/x.js"></script></head></html>'
    faults = csp.check_tree(site(tmp_path, page))
    assert faults == ["index.html: the CSP blocks script-src-elem https://cdn.example.com/x.js"]


def test_csp_finds_a_connection_of_a_script(tmp_path):
    page = '<html><head><script src="/js/a.js"></script></head></html>'
    faults = csp.check_tree(site(tmp_path, page, js='fetch("https://api.example.org/v1/x")'))
    assert faults == ["index.html: the CSP blocks connect-src https://api.example.org/v1/x"]


def test_csp_knows_where_the_injected_beacon_connects(tmp_path):
    headers = HEADERS.replace(" https://cloudflareinsights.com", "")
    page = '<html><head><script src="https://static.cloudflareinsights.com/beacon.min.js"></script></head></html>'
    faults = csp.check_tree(site(tmp_path, page, headers=headers))
    assert faults == ["index.html: the CSP blocks connect-src https://cloudflareinsights.com/cdn-cgi/rum"]


def test_csp_finds_fonts_and_event_handlers(tmp_path):
    page = '<html><head><link rel="stylesheet" href="/css/a.css"></head><body onload="go()"></body></html>'
    faults = csp.check_tree(site(tmp_path, page, css="@font-face{src:url(https://fonts.example.com/a.woff2)}"))
    assert "index.html: the CSP blocks font-src https://fonts.example.com/a.woff2" in faults
    assert "index.html: the CSP blocks script-src-attr inline" in faults


def test_csp_without_headers_is_a_fault(tmp_path):
    pub = site(tmp_path, "<html></html>")
    os.remove(os.path.join(pub, "_headers"))
    assert "no _headers file" in csp.check_tree(pub)[0]
    assert csp.check_tree(site(tmp_path / "b", "<html></html>", headers="/*\n  X-Frame-Options: DENY\n")) == [
        "index.html: no Content-Security-Policy in _headers (and 1 more pages)"]


def test_csp_sources():
    pol = csp.parse_csp("default-src 'none'; script-src 'self' *.example.com https://a.org/lib/; img-src https:")[0]
    assert csp.allows(pol, "script-src-elem", "https://math3.tamnd.com/js/x.js")
    assert csp.allows(pol, "script-src-elem", "https://cdn.example.com/x.js")
    assert not csp.allows(pol, "script-src-elem", "https://example.com/x.js")
    assert csp.allows(pol, "script-src-elem", "https://a.org/lib/x.js")
    assert not csp.allows(pol, "script-src-elem", "https://a.org/other.js")
    assert csp.allows(pol, "img-src", "https://any.host/p.png")
    assert not csp.allows(pol, "font-src", "https://math3.tamnd.com/f.woff2")   # default-src 'none'
    assert csp.matches("/fonts/*", "/fonts/a.woff2") and not csp.matches("/fonts/*", "/css/a.css")


def test_check_page_of_the_live_site():
    page = '<html><head><script src="https://static.cloudflareinsights.com/beacon.min.js"></script></head></html>'
    good = "script-src 'self' https://static.cloudflareinsights.com; connect-src 'self' https://cloudflareinsights.com"
    assert csp.check_page(page, good) == []
    assert csp.check_page(page, "script-src 'self'")[0].endswith(
        "blocks script-src-elem https://static.cloudflareinsights.com/beacon.min.js")
    assert "no Content-Security-Policy" in csp.check_page(page, "")[0]


# ---------------------------------------------------------------- redaction

CF = "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4zAb7dEf0h"


def test_redact_the_known_secrets(tmp_path):
    env = tmp_path / ".env"
    env.write_text(f'export CLOUDFLARE_API_TOKEN="{CF}"\nCLOUDFLARE_ACCOUNT_ID=0123456789abcdef0123456789abcdef\n'
                   "# a comment\nSHORT=abc\n")
    vals = publish.secret_values({"HOME": "/Users/x", "GH_TOKEN": "ghp_" + "a1B2" * 9}, [str(env)])
    assert CF in vals and "0123456789abcdef0123456789abcdef" in vals and "abc" not in vals
    assert "/Users/x" not in vals
    r = publish.Redactor(vals)
    out = r("account 0123456789abcdef0123456789abcdef, token " + CF)
    assert "0123456789abcdef" not in out and CF not in out


def test_redact_token_looking_text():
    r = publish.Redactor()
    commit = "3fa7d463bce1658b1a67f4cb5a5eca54ad525dc4"
    uuid = "1f2e3d4c-5b6a-4789-8abc-def012345678"
    text = (f"commit {commit} version {uuid} CLOUDFLARE_API_TOKEN={CF} Authorization: Bearer abc.def.ghi12345 "
            "gh token ghp_abcdefghijklmnopqrstuvwxyz0123456789 https://u:pw@example.com/x "
            "https://release-assets.example/x?sp=r&sig=AbC%2Fdef&jwt=eyJhbGciOi.eyJpc3MiOi.RL29Y6dT3k free " + CF)
    out = r(text)
    assert commit in out and uuid in out
    name = "/x/.cache/release/0.1.4/S23-vectors-and-complex-numbers-0.1.4.pdf"
    assert r(name) == name
    for secret in (CF, "abc.def.ghi12345", "ghp_abcdefghijklmnopqrstuvwxyz0123456789", "u:pw@", "AbC%2Fdef",
                   "eyJhbGciOi"):
        assert secret not in out, secret
    assert "CLOUDFLARE_API_TOKEN=[redacted]" in out
    assert r("CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are not set") == (
        "CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are not set")


def test_the_tee_redacts_the_output_of_children(tmp_path):
    log = str(tmp_path / "run.log")
    tee = publish.Tee(log, publish.Redactor([CF]))
    tee.start()
    try:
        os.write(1, f"from python {CF}\n".encode())   # pytest replaces sys.stdout, so write to the descriptor
        subprocess.run(["sh", "-c", f"echo from a child {CF} >&2"])
    finally:
        tee.stop()
    text = open(log).read()
    assert "from python [redacted]" in text and "from a child [redacted]" in text and CF not in text


# ---------------------------------------------------------------- stamp and verify


def test_stamp_marks_each_page(tmp_path):
    pub = tmp_path / "public"
    (pub / "read").mkdir(parents=True)
    (pub / "index.html").write_text("<html><head><title>x</title></head></html>")
    (pub / "read" / "index.html").write_text("<html><head></head></html>")
    (pub / "read" / "a1").mkdir()
    other = "<html><head></head><body>A1</body></html>"
    (pub / "read" / "a1" / "index.html").write_text(other)
    assert stamp.mark_pages(str(pub), "B1", ["/", "/read/", "/read/z9/"]) == 2      # no page /read/z9/
    assert stamp.mark_pages(str(pub), "B1", ["/", "/read/"]) == 0
    assert stamp.meta_build((pub / "index.html").read_text()) == "B1"
    assert stamp.meta_build((pub / "read" / "index.html").read_text()) == "B1"
    assert (pub / "read" / "a1" / "index.html").read_text() == other    # a page that verify does not fetch
    assert stamp.page_file(str(pub), "/read/a1/?t=1").endswith(os.path.join("read", "a1", "index.html"))
    data = stamp.info("3fa7d463bce1658b1a67f4cb5a5eca54ad525dc4", "1f7c146")
    assert data["build"].endswith("-3fa7d463bce1")
    p = stamp.write_version(str(tmp_path), data)
    assert json.load(open(p))["handbook"].startswith("3fa7d46")


CSP_OK = "default-src 'none'; script-src 'self'"


def fake_server(build: str, stale_for: int = 0, assets_ok: bool = True, page_stale_for: int = 0):
    calls = {"version": 0, "page": 0}

    def get(url, method="GET"):
        if "/version.json" in url:
            calls["version"] += 1
            b = build if calls["version"] > stale_for else "old"
            return publish.Response(200, {}, json.dumps({"build": b, "handbook": "3fa7d463bce1"}))
        if "github.com" in url:
            return publish.Response(200 if assets_ok else 404)
        calls["page"] += 1
        b = build if calls["page"] > page_stale_for else "old"
        page = f'<html><head><meta name="math3-build" content="{b}"></head></html>'
        return publish.Response(200, {"content-security-policy": CSP_OK}, page)
    return get, calls


def test_verify_waits_for_the_new_build():
    get, calls = fake_server("B2", stale_for=2)
    problems = publish.verify("https://x.test", "B2", ["/read/"], get=get, sleep=lambda s: None)
    assert problems == [] and calls["version"] == 3


def test_verify_waits_for_the_edge_to_give_the_new_page():
    """The real deploy of 0.1.12 met this: version.json was new, and /read/s1/how-many/ was old for a while."""
    get, calls = fake_server("B2", page_stale_for=2)
    problems = publish.verify("https://x.test", "B2", ["/read/"], get=get, sleep=lambda s: None)
    assert problems == [] and calls["page"] == 4


def test_verify_reports_an_old_build_and_missing_files():
    get, _ = fake_server("B1", assets_ok=False)
    problems = publish.verify("https://x.test", "B2", ["/read/"], ["A1-linear-algebra.pdf"], "o/r", "v0.1.4",
                              tries=3, get=get, sleep=lambda s: None)
    assert any("version.json" in p and "not B2" in p for p in problems)
    assert any(p.startswith("https://x.test/read/: 200, but the page has the build B1") for p in problems)
    assert any("releases/latest/download/A1-linear-algebra.pdf: status 404" in p for p in problems)


def test_verify_in_a_dry_run_does_not_compare_the_build():
    get, _ = fake_server("B1")
    assert publish.verify("https://x.test", "B2", ["/read/"], live_only=True, get=get, sleep=lambda s: None) == []


def test_the_old_summary_page_of_a_chapter_must_redirect():
    pages = ["/read/", "/read/z0/", "/read/z0/parity/"]
    assert publish.moved_page(pages) == ("/read/z0/parity/summary/", "/read/z0/parity/#summary")
    assert publish.moved_page(["/read/", "/read/z0/"]) == ("", "")
    get, _ = fake_server("B2")
    seen = []

    def moved(where):
        def g(url, method="GET", follow=True):
            if url.endswith("/summary/"):
                seen.append(follow)
                return publish.Response(301, {"location": where})
            return get(url, method)
        return g
    ok = publish.verify("https://x.test", "B2", pages, get=moved("/read/z0/parity/#summary"), sleep=lambda s: None,
                        moved=publish.moved_page(pages))
    assert ok == [] and seen == [False]
    bad = publish.verify("https://x.test", "B2", pages, get=moved("/read/z0/"), tries=2, sleep=lambda s: None,
                         moved=publish.moved_page(pages))
    assert bad == ["https://x.test/read/z0/parity/summary/: status 301 /read/z0/, not a redirect to "
                   "/read/z0/parity/#summary"]
    # a dry run reads the live site, which can be older: it says what it saw, and it is not a problem
    assert publish.verify("https://x.test", "B2", pages, get=moved("/read/z0/"), live_only=True, sleep=lambda s: None,
                          moved=publish.moved_page(pages)) == []


def test_an_old_section_url_with_no_rule_goes_through_the_404_page(tmp_path):
    """The deploy check takes an old URL of a section that _redirects has no rule for: the 404 page must have the
    script, and /read/moved.json must send the URL to its anchor on the new page."""
    pub = tmp_path / "public"
    (pub / "read").mkdir(parents=True)
    assert publish.relocated_page(str(pub)) == ("", "")
    (pub / "read" / "moved.json").write_text(json.dumps(
        {"z0/parity/": {"exercises": "even-and-odd/#exercises-1", "sums": "even-and-odd/#sec-sums"}}))
    (pub / "_redirects").write_text("# rules\n/read/z0/parity/exercises/ /read/z0/parity/even-and-odd/#exercises-1"
                                    " 301\n")
    assert publish.relocated_page(str(pub)) == ("/read/z0/parity/sums/", "/read/z0/parity/even-and-odd/#sec-sums")
    (pub / "_redirects").write_text("/read/z0/parity/exercises/ x 301\n/read/z0/parity/sums/ y 301\n")
    assert publish.relocated_page(str(pub)) == ("/read/z0/parity/exercises",          # no rule without the slash
                                                "/read/z0/parity/even-and-odd/#exercises-1")
    pages = ["/read/", "/read/z0/"]
    get, _ = fake_server("B2")
    relocated = ("/read/z0/parity/sums/", "/read/z0/parity/even-and-odd/#sec-sums")
    mapped = (pub / "read" / "moved.json").read_text()

    def site(page="<script src=\"/js/moved.js?v=1\" defer></script>", body=mapped):
        def g(url, method="GET", follow=True):
            if url.endswith("/sums/"):
                return publish.Response(404, {}, page)
            if "/read/moved.json" in url:
                return publish.Response(200, {}, body)
            return get(url, method)
        return g
    kw = {"sleep": lambda s: None, "relocated": relocated, "tries": 2}
    assert publish.verify("https://x.test", "B2", pages, get=site(), **kw) == []
    assert publish.verify("https://x.test", "B2", pages, get=site(page="<p>lost</p>"), **kw) == [
        "https://x.test/read/z0/parity/sums/: the 404 page has no script /js/moved.js, not to "
        "/read/z0/parity/even-and-odd/#sec-sums"]
    assert publish.verify("https://x.test", "B2", pages, get=site(body="{}"), **kw) == [
        "https://x.test/read/z0/parity/sums/: https://x.test/read/moved.json sends it to nothing, not to "
        "/read/z0/parity/even-and-odd/#sec-sums"]
    assert publish.verify("https://x.test", "B2", pages, get=site(body="{}"), live_only=True, **kw) == []


def test_http_can_keep_a_redirect():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.endswith("/summary/"):
                self.send_response(301)
                self.send_header("Location", "/read/z0/parity/#summary")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/read/z0/parity/summary/"
    try:
        kept, followed = publish.http(url, follow=False), publish.http(url)
    finally:
        srv.shutdown()
    assert kept.status == 301 and kept.headers["location"] == "/read/z0/parity/#summary"
    assert followed.status == 200 and followed.body == "ok"


# ---------------------------------------------------------------- release on its commit


def test_release_refuses_a_tag_on_another_commit(monkeypatch):
    calls = []

    def gh(*args, check=True):
        calls.append(args)
        if args[0] == "api":
            return SimpleNamespace(returncode=0, stdout="aaaaaaaaaaaa1111\n", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(release, "gh", gh)
    with pytest.raises(SystemExit, match="is on aaaaaaaaaaaa, not on bbbbbbbbbbbb"):
        release.publish("v0.1.4", "bbbbbbbbbbbb2222", ["a.pdf"], "NOTES.md", "o/r")
    assert all(c[0] == "api" for c in calls)


def test_release_creates_a_new_tag_on_the_commit(monkeypatch):
    calls = []

    def gh(*args, check=True):
        calls.append(args)
        return SimpleNamespace(returncode=1 if args[0] in ("api", "release") and args[1] != "create" else 0,
                               stdout="", stderr="")
    monkeypatch.setattr(release, "gh", gh)
    url = release.publish("v0.1.4", "bbbb2222", ["a.pdf"], "NOTES.md", "o/r")
    assert url == "https://github.com/o/r/releases/tag/v0.1.4"
    create = next(c for c in calls if c[:2] == ("release", "create"))
    assert create[create.index("--target") + 1] == "bbbb2222" and "a.pdf" in create


def test_stable_name_of_a_language():
    v = SimpleNamespace(code="A1", slug="linear-algebra")
    assert release.stable_name(v) == "A1-linear-algebra"
    assert release.stable_name(v, "vi") == "A1-linear-algebra-vi"


# ---------------------------------------------------------------- command line


def test_publish_command_line():
    assert main(["publish", "--nothing"]) == 2


def test_publish_stops_when_another_run_holds_the_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_PUBLISH_DIR", str(tmp_path))
    lock = publish.Lock(str(tmp_path / "lock"))
    lock.acquire("held by a test")
    try:
        assert main(["publish", "--dry-run"]) == publish.LOCKED
    finally:
        lock.release()


def test_pick_langs(handbook):
    root = handbook({"i18n/languages.yaml": """
        - {tag: en, folder: en, name: English, state: source}
        - {tag: vi, folder: vi, name: Tiếng Việt, state: active}
        - {tag: ja, folder: ja, name: 日本語, state: planned}
    """})
    assert [x.tag for x in publish.pick_langs(root, "active")] == ["en", "vi"]
    assert [x.tag for x in publish.pick_langs(root, "en,ja")] == ["en", "ja"]
    with pytest.raises(publish.Stop):
        publish.pick_langs(root, "fr")


# ---------------------------------------------------------------- the page count of a cached book

def tiny_pdf(path, pages: int):
    """A small valid PDF with this many empty pages."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{' '.join(f'{3 + i} 0 R' for i in range(pages))}] /Count {pages} >>"]
    objs += ["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>"] * pages
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    open(path, "wb").write(out)


def test_pdf_pages(tmp_path, monkeypatch):
    from mhb import latex
    p = str(tmp_path / "a.pdf")
    tiny_pdf(p, 3)
    assert latex.pdf_pages(p) == 3
    monkeypatch.setattr(latex.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no pdfinfo")))
    assert latex.pdf_pages(p) == 3          # from the page objects
    assert latex.pdf_pages(str(tmp_path / "missing.pdf")) == 0


def test_a_cached_book_keeps_its_page_count(tmp_path, monkeypatch):
    """A build from the cache gives no page count in its report; the row of the notes counts the PDF."""
    import mhb.__main__ as cli
    out = str(tmp_path / "out")
    v = SimpleNamespace(code="S1", slug="numbers-to-100", title="Numbers to 100", chapters=[1], planned=[])

    def fake_main(argv):
        pdf = os.path.join(out, "S1-numbers-to-100-0.1.5.pdf")
        tiny_pdf(pdf, 2)
        json.dump({"S1": {"pdf": pdf, "cached": True, "figures": 4}}, open(os.path.join(out, "report.json"), "w"))
        return 0
    monkeypatch.setattr(cli, "main", fake_main)
    rows, files = release.build_files(SimpleNamespace(root=str(tmp_path)), [v], "0.1.5", out)
    assert rows[0]["pages"] == 2 and rows[0]["cached"]
    assert files == [os.path.join(out, "S1-numbers-to-100.pdf")]
    assert "| S1 Numbers to 100 | complete | 2 | 4 |" in release.notes("v0.1.5", "abc", "0.1.11", rows, "o/r")


def test_translations_keep_only_the_languages_of_publish(tmp_path):
    """`mhb publish --lang en` leaves out Vietnamese; a planned language gives a row for the notes and no build."""
    import shutil as sh
    root = str(tmp_path / "h")
    sh.copytree(os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook"), root)
    vols = [v for v in Book(root).volumes if v.chapters]
    files = []
    assert release.translations(root, vols, str(tmp_path / "out"), "9.9.9", files, only=set()) == []
    got = release.translations(root, vols, str(tmp_path / "out"), "9.9.9", files, only={"vi"})
    assert [(g["tag"], g["state"]) for g in got] == [("vi", "planned")] and files == []


# ---------------------------------------------------------------- the build on a server

def remote_run(tmp_path, monkeypatch, release_tag="", ssh_exit=0):
    """mhb publish --remote with ssh, rsync, git, gh and wrangler replaced by fakes; gives the calls."""
    calls = {"ssh": [], "rsync": [], "deploy": [], "publish": [], "seen": []}
    server = tmp_path / "server"
    public = server / "state" / "site" / "public"
    public.mkdir(parents=True, exist_ok=True)
    (public / "index.html").write_text("home")
    out = server / "state" / "handbook" / ".cache" / "release" / "0.1.9"
    out.mkdir(parents=True, exist_ok=True)
    (out / "S1.pdf").write_text("pdf")
    (out / "NOTES.md").write_text("notes")
    stage = {"hb": "a" * 40, "site": "b" * 40, "tag": "v0.1.9", "version": "0.1.9", "files": [str(out / "S1.pdf")],
             "notes": str(out / "NOTES.md"), "out": str(out), "build": "20261215-1", "run": "r",
             "release": release_tag, "public": str(public), "pages": ["/read/s1/"]}

    def ssh(host, command, capture=False):
        calls["ssh"].append(command)
        if command.startswith("cat "):
            return SimpleNamespace(returncode=0, stdout=json.dumps(stage))
        return SimpleNamespace(returncode=ssh_exit if "--stage build" in command else 0, stdout="")

    def rsync(*argv):
        calls["rsync"].append(argv)
        *src, dst = argv
        for s in src:
            if s.startswith("server3:"):
                s = s.removeprefix("server3:")
                if s.endswith("/"):
                    subprocess.run(["cp", "-R", s, dst], check=True)
                else:
                    subprocess.run(["cp", s, dst], check=True)

    def deploy(site, no_build=False, dry_run=False):
        calls["deploy"].append((site, no_build, dry_run, sorted(os.listdir(os.path.join(site, "public")))))
        return 0

    def publish_release(tag, commit, files, notes, repo):
        calls["publish"].append((tag, commit, [os.path.basename(f) for f in files], os.path.basename(notes)))
        calls["seen"] += [os.path.isfile(f) for f in [*files, notes]]
        return "url"

    monkeypatch.setattr(publish, "ssh", ssh)
    monkeypatch.setattr(publish, "rsync", rsync)
    monkeypatch.setattr(publish, "ship_preflight", lambda args: None)
    monkeypatch.setattr(publish.shutil, "which", lambda t: "/bin/" + t)
    monkeypatch.setattr(gitsync, "fetch_clean",
                        lambda url, folder, ref, keep_ignored=True: os.makedirs(folder, exist_ok=True) or ref)
    monkeypatch.setattr(release, "publish", publish_release)
    monkeypatch.setattr(publish, "verify", lambda *a, **k: [])
    from mhb import website
    monkeypatch.setattr(website, "deploy", deploy)
    monkeypatch.setenv("MHB_PUBLISH_DIR", str(tmp_path / "mac"))
    argv = ["publish", "--remote", "server3"] + (["--release", "patch"] if release_tag else [])
    return main(argv), calls


def test_the_builds_of_a_release_run_at_its_priority(tmp_path, monkeypatch):
    """The tools of a build (pandoc, tectonic) run at nice 10 beside other work, at nice $MHB_NICE when it is set, and
    with no nice for 0. mhb publish sets MHB_NICE=0: on 2026-12-23 the release at nice 10 on a loaded Mac got almost
    no CPU."""
    from mhb import latex

    monkeypatch.setattr(latex.shutil, "which", lambda tool: "/usr/bin/" + tool)
    assert latex.nice() == ["nice", "-n", "10"]
    for value, want in (("0", []), ("5", ["nice", "-n", "5"]), ("x", ["nice", "-n", "10"]), ("", ["nice", "-n", "10"])):
        monkeypatch.setenv("MHB_NICE", value)
        assert latex.nice() == want
    monkeypatch.delenv("MHB_NICE")
    remote_run(tmp_path, monkeypatch)
    assert os.environ.get("MHB_NICE") == "0" and latex.nice() == []


def test_publish_builds_on_the_server_and_deploys_here(tmp_path, monkeypatch):
    code, calls = remote_run(tmp_path, monkeypatch)
    assert code == publish.OK
    build = [c for c in calls["ssh"] if "--stage build" in c][0]
    assert build.startswith("if [ -f math3/publish/env.sh ]; then . math3/publish/env.sh; fi; ")
    assert 'cd "$HOME"/math3/publish/mhb/agent && nice -n 10 uv run' in build and "--release" not in build
    assert '--state "$HOME"/math3/publish/mhb/state ' in build
    assert 'export XDG_CACHE_HOME="$HOME"/math3/publish/mhb/cache;' in build
    assert "CLOUDFLARE" not in " ".join(calls["ssh"])
    site, no_build, dry, pages = calls["deploy"][0]
    assert no_build and not dry and pages == ["index.html"]
    assert not calls["publish"]
    mac = tmp_path / "mac"
    assert not (mac / "site" / "public").exists()          # the Mac keeps nothing heavy after the run
    last = json.loads((mac / "last.json").read_text())
    assert last["exit"] == 0 and last["remote"] == "server3" and last["build"] == "20261215-1"
    assert last["assets"] == 1 and not any("static files" in w for w in last["warnings"])


def test_a_site_near_the_file_limit_of_cloudflare_warns(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_ASSET_WARN", "0")
    code, calls = remote_run(tmp_path, monkeypatch)
    assert code == publish.OK
    last = json.loads((tmp_path / "mac" / "last.json").read_text())
    assert any("the site has 1 static files, over 0" in w for w in last["warnings"])


def test_a_site_over_the_file_limit_is_not_deployed(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_ASSET_MAX", "0")
    code, calls = remote_run(tmp_path, monkeypatch)
    assert code == publish.DEPLOY and not calls["deploy"]
    last = json.loads((tmp_path / "mac" / "last.json").read_text())
    assert last["error"].startswith("the site has 1 static files, over the most that a deploy takes (0;")
    assert last["assets"] == 1


def test_the_static_files_leave_out_the_settings(tmp_path):
    (tmp_path / "read").mkdir()
    for rel in ("_headers", "_redirects", "index.html", "read/_headers", "read/x.svg"):
        (tmp_path / rel).write_text("x")
    assert publish.asset_count(str(tmp_path)) == 3


def test_publish_on_a_server_uploads_the_release_from_here(tmp_path, monkeypatch):
    code, calls = remote_run(tmp_path, monkeypatch, release_tag="v0.1.9")
    assert code == publish.OK
    build = [c for c in calls["ssh"] if "--stage build" in c][0]
    assert "--release patch" in build
    assert calls["publish"] == [("v0.1.9", "a" * 40, ["S1.pdf"], "NOTES.md")]
    assert all(calls["seen"])
    assert not (tmp_path / "mac" / "assets").exists()       # the files of the release are gone after the upload


def test_publish_on_a_server_keeps_the_exit_code_of_the_build(tmp_path, monkeypatch):
    code, calls = remote_run(tmp_path, monkeypatch, ssh_exit=publish.FAULT)
    assert code == publish.FAULT and not calls["deploy"]
    code, calls = remote_run(tmp_path, monkeypatch, ssh_exit=255)
    assert code == publish.SETUP and not calls["deploy"]


def test_remote_args_and_paths():
    args = SimpleNamespace(lang="active", volume="S1,A1", ref="main", site_ref="main", handbook_git="h", site_git="s",
                           repo="r", release="v0.1.9", no_books=False)
    assert publish.remote_args(args) == ["--lang", "active", "--volume", "S1,A1", "--ref", "main", "--site-ref",
                                         "main", "--handbook-git", "h", "--site-git", "s", "--repo", "r",
                                         "--release", "v0.1.9"]
    assert publish.home_relative("~/math3/publish/mhb/") == "math3/publish/mhb"
    assert publish.home_relative("/srv/m3") == "/srv/m3" and publish.home_relative("~") == "."


def test_the_site_of_a_release_that_exists_again_without_the_books(monkeypatch):
    """--release vX.Y.Z --no-books: the release is on the commit, so the run links its files, makes no release and
    builds no book. v0.1.9 built and released all its books, then stopped in the check of the site."""
    calls = []

    def gh(*a, check=True):
        calls.append(a)
        return SimpleNamespace(returncode=0, stdout="S1-numbers-to-100.pdf\nS1-numbers-to-100.epub\n", stderr="")
    monkeypatch.setattr(release, "gh", gh)
    monkeypatch.setattr(release, "tag_commit", lambda tag, repo: "abc123")
    monkeypatch.setattr(release, "publish", lambda *a: pytest.fail("no release is made"))
    run = SimpleNamespace(data={}, note=lambda *a: None)
    args = SimpleNamespace(release="v0.1.9", no_books=True, dry_run=False, repo="r")
    ctx = {"tag": "v0.1.9", "hb": "abc123", "files": []}
    publish.release_step(args, run, ctx, [], "")
    assert run.data["release"] == "v0.1.9" and ctx["files"] == ["S1-numbers-to-100.pdf", "S1-numbers-to-100.epub"]
    with pytest.raises(publish.Stop) as e:
        publish.release_step(args, run, {"tag": "v0.1.9", "hb": "def456", "files": []}, [], "")
    assert e.value.code == publish.USAGE and "not on" not in str(e.value) and "abc123"[:12] in str(e.value)
    assert publish.gitsync_parse("v0.1.9") and not publish.gitsync_parse("patch")


def test_a_run_removes_the_outputs_that_no_later_run_reads(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_PUBLISH_DIR", str(tmp_path))
    outs = {"release": tmp_path / "handbook" / ".cache" / "release" / "0.1.20",
            "public": tmp_path / "site" / "public" / "read", "site": tmp_path / "site" / "site" / "read",
            "figs": tmp_path / "handbook" / ".cache" / "figs" / "A1"}

    def fill():
        for d in outs.values():
            d.mkdir(parents=True, exist_ok=True)
            (d / "x").write_text("x" * 100)

    def left():
        return sorted(k for k, d in outs.items() if d.exists())

    fill()
    monkeypatch.setattr(publish, "steps", lambda args, run: None)
    assert main(["publish", "--dry-run"]) == publish.OK
    assert left() == ["figs", "public", "release", "site"]          # a dry run keeps all
    assert main(["publish"]) == publish.OK
    assert left() == ["figs"]

    def fail(args, run):
        raise publish.Stop(publish.DEPLOY, "wrangler deploy failed")
    fill()
    monkeypatch.setattr(publish, "steps", fail)
    assert main(["publish"]) == publish.DEPLOY
    assert left() == ["figs", "public", "site"]                     # a failed run keeps the site, to look at
    assert publish.prune_outputs(str(tmp_path), True) == 200


def test_the_summary_gives_the_least_free_disk_and_the_step_before_it(tmp_path, monkeypatch):
    frees = iter([9.0e9, 7.5e9, 3.25e9, 6.0e9, 8.0e9])
    monkeypatch.setattr(publish.shutil, "disk_usage", lambda path: SimpleNamespace(free=next(frees)))
    run = publish.Run("r1", str(tmp_path), str(tmp_path / "log"), False)
    watch = publish.DiskWatch(str(tmp_path), run)
    watch.sample()                                  # the start
    run.note("books", "en 0.1.57: S1 cached")
    watch.sample()
    run.note("release", "v0.1.57")
    watch.sample()                                  # the least: in the site step, after the note of the release
    run.note("site", "11818 pages")
    watch.sample()
    line = watch.stop()                             # the end
    assert line.startswith("9.0 GB free at the start, 3.2 GB at the least (")
    assert line.endswith(", after the step release), 8.0 GB at the end")


def test_a_run_notes_the_free_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_PUBLISH_DIR", str(tmp_path))
    monkeypatch.setattr(publish, "steps", lambda args, run: run.note("site", "1 page"))
    assert main(["publish", "--dry-run"]) == publish.OK
    last = json.loads((tmp_path / "last.json").read_text())
    disk = [x["text"] for x in last["steps"] if x["step"] == "disk"]
    assert len(disk) == 1 and "GB at the least" in disk[0] and "GB at the end" in disk[0]

    def broken(path):
        raise OSError("no disk")
    monkeypatch.setattr(publish.shutil, "disk_usage", broken)
    assert main(["publish", "--dry-run"]) == publish.OK         # no number: no line, and the run goes on
    last = json.loads((tmp_path / "last.json").read_text())
    assert not [x for x in last["steps"] if x["step"] == "disk"]


def test_the_pages_to_verify_come_from_public_after_a_move(tmp_path):
    """build.sh --move takes site/read/volumes.json into public/: the pages to fetch after the deploy are read there."""
    vols = [{"url": "/read/a1/", "written": [{"url": "/read/a1/c1/"}]}]
    (tmp_path / "public" / "read").mkdir(parents=True)
    (tmp_path / "public" / "read" / "volumes.json").write_text(json.dumps(vols))
    assert publish.reader_paths(str(tmp_path)) == ["/read/", "/read/a1/", "/read/a1/c1/"]
    assert publish.reader_paths(str(tmp_path / "nothing")) == []
