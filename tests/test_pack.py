"""The packs of the chapters of the reader (site/pack.py), the Worker that gives their pages (site/worker.js), and
the checks of mhb publish around them."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys

import pytest

from mhb import publish, reader, website

PACK = website.pack_module()
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")


def page(title: str, body: str = "") -> str:
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n'
            f'<script src="/read/build.js" defer></script>\n</head>\n<body class="reading ">\n'
            f'<div class="wrap page"><main id="main">{title}{body}</main></div>\n</body>\n</html>\n')


def site(tmp_path, worker: bool = True):
    """A site with a chapter of two sections, a chapter of one page, and the chapter in Vietnamese."""
    pub = tmp_path / "public"
    files = {
        "index.html": page("Home"),
        "read/index.html": page("Read"),
        "read/a1/index.html": page("A1"),
        "read/a1/ch/index.html": page("Chapter"),
        "read/a1/ch/one/index.html": page("One"),
        "read/a1/ch/two/index.html": page("Two", "<script src=/x.js></script>"),
        "read/a1/ch/two/fig.svg": "<svg/>",
        "read/a1/short/index.html": page("Short"),
        "vi/read/a1/ch/index.html": page("Chương"),
        "vi/read/a1/ch/one/index.html": page("Một"),
    }
    for rel, text in files.items():
        p = pub / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (pub / "_headers").write_text("# the headers\n/*\n  X-Frame-Options: DENY\n"
                                  "  Content-Security-Policy: default-src 'self'\n\n"
                                  "/fonts/*\n  Cache-Control: immutable\n")
    conf = {"name": "math3", "assets": {"directory": "./public", "binding": "ASSETS", "not_found_handling": "none"}}
    if worker:
        conf["main"] = "public/_worker.js"
    (tmp_path / "wrangler.jsonc").write_text(json.dumps(conf))
    return pub, files


def test_a_chapter_with_sections_goes_into_one_pack(tmp_path):
    pub, files = site(tmp_path)
    assert PACK.main([str(pub)]) == 0
    pack = (pub / "read/a1/ch/pack.txt").read_bytes()
    pages = PACK.read(pack)
    assert sorted(pages) == ["", "one", "two"]
    for key, rel in (("", "read/a1/ch/index.html"), ("one", "read/a1/ch/one/index.html")):
        want = files[rel].replace("</head>", '<meta name="mhb-pack" content="/read/a1/ch/pack.txt">\n</head>')
        assert pages[key] == want.encode()
        assert not (pub / rel).exists()
    index = PACK.index(pack)
    assert index["one"][2] == hashlib.sha256(pages["one"]).hexdigest()[:16]
    assert index["two"][3] == 1 and index["one"][3] == 0           # a script in the body: a whole page for nav.js
    assert (pub / "read/a1/ch/two/fig.svg").exists() and not (pub / "read/a1/ch/one").exists()
    assert (pub / "read/a1/short/index.html").exists()             # a chapter of one page stays a file
    assert (pub / "read/a1/index.html").exists() and (pub / "index.html").exists()
    assert set(PACK.read((pub / "vi/read/a1/ch/pack.txt").read_bytes())) == {"", "one"}
    assert b'content="/vi/read/a1/ch/pack.txt"' in PACK.read((pub / "vi/read/a1/ch/pack.txt").read_bytes())["one"]
    assert json.loads(pack[pack.index(b"\n") + 1:pack.index(b"\n") + 1 + int(pack[10:pack.index(b"\n")])])[
        "headers"] == {"x-frame-options": "DENY", "content-security-policy": "default-src 'self'"}
    assert PACK.main([str(pub)]) == 0                              # a second run changes nothing
    assert (pub / "read/a1/ch/pack.txt").read_bytes() == pack


def test_the_same_pages_give_the_same_pack(tmp_path):
    a, _ = site(tmp_path / "a")
    b, _ = site(tmp_path / "b")
    PACK.main([str(a)])
    PACK.main([str(b)])
    assert (a / "read/a1/ch/pack.txt").read_bytes() == (b / "read/a1/ch/pack.txt").read_bytes()


def test_no_pack_without_a_worker_or_with_mhb_pack_0(tmp_path, monkeypatch):
    pub, _ = site(tmp_path / "a", worker=False)
    PACK.main([str(pub)])
    assert (pub / "read/a1/ch/one/index.html").exists() and not (pub / "read/a1/ch/pack.txt").exists()
    PACK.main(["--force", str(pub)])
    assert (pub / "read/a1/ch/pack.txt").exists()
    pub, _ = site(tmp_path / "c")           # Cloudflare would give each packed page the 404 page
    conf = tmp_path / "c" / "wrangler.jsonc"
    conf.write_text(conf.read_text().replace('"none"', '"404-page"'))
    assert "needs \"none\"" in PACK.wanted(pub)
    PACK.main([str(pub)])
    assert not (pub / "read/a1/ch/pack.txt").exists()
    monkeypatch.setenv("MHB_PACK", "0")
    pub, _ = site(tmp_path / "b")
    PACK.main([str(pub)])
    assert not (pub / "read/a1/ch/pack.txt").exists()


def test_a_site_with_no_pack_deploys_with_no_worker_code(tmp_path, monkeypatch):
    """With no pack the Worker only gives the 404 page. Over the daily limit of the Workers of the account, a URL that
    runs Worker code gets the 429 page of Cloudflare, so with no pack the deploy leaves out the Worker code, and the
    static files give the 404 page. The name and the routes stay."""
    pub, _ = site(tmp_path)
    conf = tmp_path / "wrangler.jsonc"
    text = json.loads(conf.read_text())
    text["routes"] = [{"pattern": "math3.tamnd.com", "custom_domain": True}]
    conf.write_text("// the settings\n" + json.dumps(text, indent=2).replace('"name"', '// a note\n  "name"', 1))
    got = PACK.static_config(conf)
    assert got == {"name": "math3", "assets": {"directory": str(pub.resolve()), "not_found_handling": "404-page"},
                   "routes": [{"pattern": "math3.tamnd.com", "custom_domain": True}]}
    script = [sys.executable, os.path.join(SITE, "pack.py"), "--static-config", str(pub)]
    r = subprocess.run(script, capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout) == got
    assert PACK.main([str(pub)]) == 0 and PACK.packed(pub)
    r = subprocess.run(script, capture_output=True, text=True)
    assert r.returncode == 3 and r.stdout == ""


@pytest.mark.parametrize("pack", ["1", "0"])
def test_deploy_takes_the_settings_with_no_worker_only_with_no_pack(tmp_path, monkeypatch, pack):
    """deploy.sh gives wrangler the settings of pack.py --static-config when no chapter is in a pack, else none."""
    pub, _ = site(tmp_path / "site")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "npx.log"
    (bin_dir / "npx").write_text(f'#!/bin/bash\necho "$@" >>"{log}"\nfor a; do [[ "$prev" == --config ]] && '
                                 f'cat "$a" >>"{log}"; prev="$a"; done\n')
    (bin_dir / "npx").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("PYTHON", sys.executable)
    monkeypatch.setenv("MHB_PACK", pack)
    r = subprocess.run(["bash", os.path.join(SITE, "deploy.sh"), "--no-build", "--dry-run", str(tmp_path / "site")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = log.read_text()
    first = out.splitlines()[0]
    if pack == "1":
        assert first == "-y wrangler@4 deploy --dry-run" and (pub / "read/a1/ch/pack.txt").exists()
    else:
        assert first.startswith("-y wrangler@4 deploy --dry-run --config ") and first.endswith("/wrangler.jsonc")
        assert '"not_found_handling": "404-page"' in out and '"main"' not in out
        assert "no packed chapter" in r.stderr
        assert not os.path.exists(first.split("--config ")[1])        # the temporary folder is gone


NODE_TEST = r"""
import {handle, locate} from %s;
import {readFileSync} from "node:fs";
import {join} from "node:path";
const root = process.argv[2];
const env = {ASSETS: {async fetch(req) {
  const p = new URL(req.url).pathname;
  try {
    const body = readFileSync(join(root, p));
    return new Response(body, {status: 200, headers: {"content-security-policy": "default-src 'none'",
      "x-robots-tag": "noindex", "content-type": "text/plain"}});
  } catch (e) {
    return new Response("not found page", {status: 404, headers: {"content-type": "text/html"}});
  }
}}};
const out = {};
for (const [name, url, opts] of JSON.parse(process.argv[3])) {
  const r = await handle(new Request("https://x.test" + url, opts || {}), env);
  out[name] = {status: r.status, headers: Object.fromEntries(r.headers), body: await r.text()};
}
out.locate = [locate("/read/a1/ch/"), locate("/vi/read/a1/ch/one/"), locate("/read/a1/"), locate("/x/read/a/b/c/d/")];
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_worker_gives_each_page_from_its_pack(tmp_path):
    pub, _ = site(tmp_path)
    PACK.main([str(pub)])
    pages = PACK.read((pub / "read/a1/ch/pack.txt").read_bytes())
    sha = PACK.index((pub / "read/a1/ch/pack.txt").read_bytes())["two"][2]
    script = tmp_path / "t.mjs"
    script.write_text(NODE_TEST % json.dumps("file://" + os.path.abspath(os.path.join(SITE, "worker.js"))))
    asks = [["chapter", "/read/a1/ch/"], ["two", "/read/a1/ch/two/"], ["vi", "/vi/read/a1/ch/one/"],
            ["slash", "/read/a1/ch/one?q=1"], ["index", "/read/a1/ch/one/index.html"], ["none", "/read/a1/ch/three/"],
            ["nopack", "/read/a1/short/x/"], ["etag", "/read/a1/ch/two/", {"headers": {"if-none-match": f'"{sha}"'}}],
            ["head", "/read/a1/ch/two/", {"method": "HEAD"}], ["post", "/read/a1/ch/two/", {"method": "POST"}],
            ["other", "/nothing/"]]
    r = subprocess.run(["node", str(script), str(pub), json.dumps(asks)], capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["chapter"]["status"] == 200 and out["chapter"]["body"] == pages[""].decode()
    two = out["two"]
    assert two["status"] == 200 and two["body"] == pages["two"].decode()
    assert two["headers"]["content-type"] == "text/html; charset=utf-8" and two["headers"]["etag"] == f'"{sha}"'
    assert two["headers"]["content-security-policy"] == "default-src 'none'" and "x-robots-tag" not in two["headers"]
    assert two["headers"]["x-frame-options"] == "DENY" and "cache-control" in two["headers"]   # from _headers
    assert out["vi"]["body"].startswith("<!doctype html>") and "Một" in out["vi"]["body"]
    assert out["slash"]["status"] == 307 and out["slash"]["headers"]["location"] == "/read/a1/ch/one/?q=1"
    assert out["index"]["status"] == 307 and out["index"]["headers"]["location"] == "/read/a1/ch/one/"
    for name in ("none", "nopack", "other"):
        assert out[name]["status"] == 404 and out[name]["body"] == "not found page"
    assert out["etag"]["status"] == 304 and out["etag"]["body"] == ""
    assert out["head"]["status"] == 200 and out["head"]["body"] == ""
    assert out["post"]["status"] == 405
    assert out["locate"] == [{"pack": "/read/a1/ch/pack.txt", "key": ""},
                             {"pack": "/vi/read/a1/ch/pack.txt", "key": "one"}, None, None]


MOVED_TEST = r"""
import {handle, relocate} from %s;
const env = {ASSETS: {async fetch(req) {
  return new Response("not found page", {status: 404, headers: {"content-type": "text/html"}});
}}};
const map = {"a1/ch/": {"two": "one/#sec-two", "exercises": "one/#exercises-1"}};
const out = {relocate: [relocate("/read/a1/ch/two/", map), relocate("/vi/read/a1/ch/exercises/", map),
  relocate("/read/a1/ch/one/", map), relocate("/read/a1/ch/", map), relocate("/x/read/a1/ch/two/", map),
  relocate("/read/a1/other/two/", map), relocate("/read/a1/ch/toString/", map), relocate("/read/a1/ch/two/")]};
for (const [name, url] of JSON.parse(process.argv[2])) {
  const r = await handle(new Request("https://x.test" + url), env);
  out[name] = {status: r.status, location: r.headers.get("location")};
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_worker_sends_an_old_section_to_its_anchor(tmp_path):
    """The map of build.sh in the Worker: the old URL of a section on the page of another one gives a 301 to the page
    and the anchor of the section, in each language; worker.js itself has the empty map."""
    code = open(os.path.join(SITE, "worker.js"), encoding="utf-8").read()
    assert code.count("const MOVED = {};") == 1
    work = tmp_path / "worker.js"
    work.write_text(code.replace("const MOVED = {};", 'const MOVED = {"a1/ch/": {"two": "one/#sec-two"}};'))
    script = tmp_path / "t.mjs"
    script.write_text(MOVED_TEST % json.dumps("file://" + str(work)))
    asks = [["en", "/read/a1/ch/two/"], ["vi", "/vi/read/a1/ch/two?q=1"], ["first", "/read/a1/ch/one/"]]
    r = subprocess.run(["node", str(script), json.dumps(asks)], capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    assert out["relocate"] == ["/read/a1/ch/one/#sec-two", "/vi/read/a1/ch/one/#exercises-1", None, None, None, None,
                               None, "/read/a1/ch/one/#sec-two"]
    assert out["en"] == {"status": 301, "location": "/read/a1/ch/one/#sec-two"}
    assert out["vi"] == {"status": 301, "location": "/vi/read/a1/ch/one/?q=1#sec-two"}
    assert out["first"]["status"] == 404


def test_a_site_with_moved_sections_keeps_the_worker(tmp_path):
    """With no pack but with old URLs of sections in _moved.json, the deploy keeps the Worker code: it runs only for
    a URL with no file. The map is no static file."""
    pub, _ = site(tmp_path)
    script = [sys.executable, os.path.join(SITE, "pack.py"), "--static-config", str(pub)]
    (pub / "_moved.json").write_text("{}\n")
    assert subprocess.run(script, capture_output=True, text=True).returncode == 0
    (pub / "_moved.json").write_text('{"a1/ch/": {"two": "one/#sec-two"}}\n')
    r = subprocess.run(script, capture_output=True, text=True)
    assert r.returncode == 3 and r.stdout == "" and not PACK.packed(pub)
    n = publish.asset_count(str(pub))
    (pub / "_moved.json").unlink()
    assert publish.asset_count(str(pub)) == n


def test_a_large_chapter_goes_into_parts(tmp_path, monkeypatch):
    """Over MHB_PACK_PART bytes of pages, a chapter is in parts; pack.txt names the part of each other page. A chapter
    under the limit has no "parts", so its pack keeps the bytes it had."""
    pub, files = site(tmp_path)
    monkeypatch.setenv("MHB_PACK_PART", "1")          # one page in each part
    PACK.main([str(pub)])
    ch = pub / "read/a1/ch"
    assert sorted(p.name for p in ch.glob("pack*.txt")) == ["pack-2.txt", "pack-3.txt", "pack.txt"]
    first = (ch / "pack.txt").read_bytes()
    assert set(PACK.index(first)) == {""} and PACK.parts(first) == {"one": "pack-2.txt", "two": "pack-3.txt"}
    third = (ch / "pack-3.txt").read_bytes()
    assert set(PACK.read(third)) == {"two"} and not PACK.parts(third)
    mark = '<meta name="mhb-pack" content="/read/a1/ch/pack.txt">\n</head>'
    assert PACK.read((ch / "pack-2.txt").read_bytes())["one"].decode() == files["read/a1/ch/one/index.html"].replace(
        "</head>", mark)
    assert PACK.split({"a": b"x" * 5, "b": b"x" * 5, "c": b"x" * 20, "d": b"x"}, 10) == [["a", "b"], ["c"], ["d"]]
    monkeypatch.setenv("MHB_PACK_PART", str(1 << 20))
    pub2, _ = site(tmp_path / "b")
    PACK.main([str(pub2)])
    assert not PACK.parts((pub2 / "read/a1/ch/pack.txt").read_bytes())
    assert not (pub2 / "read/a1/ch/pack-2.txt").exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_worker_reads_the_part_of_a_page(tmp_path, monkeypatch):
    pub, files = site(tmp_path)
    monkeypatch.setenv("MHB_PACK_PART", "1")
    PACK.main([str(pub)])
    ch = pub / "read/a1/ch"
    sha = PACK.index((ch / "pack-3.txt").read_bytes())["two"][2]
    script = tmp_path / "t.mjs"
    script.write_text(NODE_TEST % json.dumps("file://" + os.path.abspath(os.path.join(SITE, "worker.js"))))
    asks = [["chapter", "/read/a1/ch/"], ["one", "/read/a1/ch/one/"], ["two", "/read/a1/ch/two/"],
            ["etag", "/read/a1/ch/two/", {"headers": {"if-none-match": f'"{sha}"'}}],
            ["slash", "/read/a1/ch/two"], ["none", "/read/a1/ch/three/"], ["part", "/read/a1/ch/pack-2.txt/"]]
    r = subprocess.run(["node", str(script), str(pub), json.dumps(asks)], capture_output=True, text=True, check=True)
    out = json.loads(r.stdout)
    for k, rel in (("chapter", "read/a1/ch/index.html"), ("one", "read/a1/ch/one/index.html"),
                   ("two", "read/a1/ch/two/index.html")):
        assert out[k]["status"] == 200, k
        assert out[k]["body"] == files[rel].replace(
            "</head>", '<meta name="mhb-pack" content="/read/a1/ch/pack.txt">\n</head>'), k
    assert out["two"]["headers"]["etag"] == f'"{sha}"' and out["two"]["headers"]["x-frame-options"] == "DENY"
    assert out["etag"]["status"] == 304
    assert out["slash"]["status"] == 307 and out["slash"]["headers"]["location"] == "/read/a1/ch/two/"
    assert out["none"]["status"] == 404 and out["part"]["status"] == 404
    path, sha2 = publish.packed_page(str(pub), ["/read/a1/ch/"])
    assert (path, sha2) == ("/read/a1/ch/two/", sha)


PREFIX_TEST = r"""
const {Prefix} = await import(%s);
const data = new Uint8Array(300000).map((_, i) => i %% 251);
const plain = () => { let at = 0; return new ReadableStream({pull(c) {
  if (at >= data.length) return c.close();
  c.enqueue(data.slice(at, at + 1000)); at += 1000; }}); };
const out = {};
for (const [name, mk] of [["byob", () => new Response(data).body], ["plain", plain]]) {
  const p = new Prefix(mk());
  const ok = await p.fill(250000);
  out[name] = {byob: p.byob, ok, same: p.buf.subarray(0, 250000).every((v, i) => v === i %% 251),
               short: await new Prefix(mk()).fill(400000)};
}
const p = new Prefix(new Response(data).body);     // readAtLeast as Workers have it: one call fills the buffer
let calls = 0;
const r = p.r;
r.readAtLeast = async (min, view) => { calls++; let got = 0, buf = view.buffer;
  while (got < min) {
    const res = await r.read(new Uint8Array(buf, view.byteOffset + got, view.byteLength - got));
    buf = res.value.buffer;
    if (res.done) break;
    got += res.value.byteLength; }
  return {done: got === 0, value: new Uint8Array(buf, view.byteOffset, got)}; };
out.atLeast = {ok: await p.fill(200000), same: p.buf.subarray(0, 200000).every((v, i) => v === i %% 251), calls};
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_worker_reads_the_start_of_a_pack_into_one_buffer(tmp_path):
    """Prefix: a BYOB reader (with readAtLeast on Workers, one call) or a plain reader fills one buffer; a stream
    that ends first gives false."""
    script = tmp_path / "p.mjs"
    script.write_text(PREFIX_TEST % json.dumps("file://" + os.path.abspath(os.path.join(SITE, "worker.js"))))
    out = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, check=True).stdout)
    assert out["byob"] == {"byob": True, "ok": True, "same": True, "short": False}
    assert out["plain"] == {"byob": False, "ok": True, "same": True, "short": False}
    assert out["atLeast"] == {"ok": True, "same": True, "calls": 1}


def test_the_reader_loads_nav_js():
    assert 'meta[name="mhb-pack"]' in reader.NAV_SCRIPT and "pushState" in reader.NAV_SCRIPT
    assert 'out.join("\\n")' in reader.NAV_SCRIPT                  # a raw string: the script keeps its escapes


def test_the_static_files_leave_out_the_worker(tmp_path):
    for rel in ("_headers", "_worker.js", ".assetsignore", "index.html"):
        (tmp_path / rel).write_text("x")
    assert publish.asset_count(str(tmp_path)) == 1


def test_the_worker_requests_of_today_decide_the_packs(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("CLOUDFLARE_API_TOKEN=t0k3n-for-the-test\nCLOUDFLARE_ACCOUNT_ID=acct-of-the-test\n")
    monkeypatch.setenv("MATH3_ENV", str(env))
    sent = []

    def post(body):
        sent.append(json.loads(body))
        return {"data": {"viewer": {"accounts": [{"workersInvocationsAdaptive": [
            {"sum": {"requests": 70}, "dimensions": {"scriptName": "math3"}},
            {"sum": {"requests": 5}, "dimensions": {"scriptName": "math3"}},
            {"sum": {"requests": 900}, "dimensions": {"scriptName": "another"}}]}]}}}
    # Workers Free takes 100,000 requests a day for all the Workers of the account together
    assert publish.worker_requests(day="2026-12-17", post=post) == 975
    assert sent[0]["variables"] == {"acct": "acct-of-the-test", "day": "2026-12-17"}
    assert "scriptName" not in sent[0]["query"].split("filter")[1].split("}")[0]
    assert publish.worker_requests("math3", day="2026-12-17", post=post) == 75
    assert publish.worker_requests(post=lambda b: {"errors": ["no"]}) is None
    monkeypatch.setenv("MATH3_ENV", str(tmp_path / "none"))
    assert publish.worker_requests(post=post) is None

    class Run:
        def __init__(self):
            self.data, self.warnings = {}, []
    monkeypatch.setenv("MHB_WORKER_WARN", "50")
    monkeypatch.setenv("MHB_WORKER_MAX", "80")
    r = Run()
    assert publish.pack_choice(r, 10) and not r.warnings and r.data["pack"] == "on"
    assert r.data["pack_day"] == datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    r = Run()
    assert publish.pack_choice(r, 60) and "over 50" in r.warnings[0]
    r = Run()
    assert not publish.pack_choice(r, 81) and "MHB_PACK=0" in r.warnings[0] and r.data["pack"].startswith("off")
    r = Run()
    assert publish.pack_choice(r, None) and "cannot read" in r.warnings[0]
    monkeypatch.setenv("MHB_PACK", "0")
    r = Run()
    assert not publish.pack_choice(r, 1) and r.data["pack"] == "off: MHB_PACK=0"


def test_verify_reads_a_page_from_its_pack(tmp_path):
    pub, _ = site(tmp_path)
    PACK.main([str(pub)])
    path, sha = publish.packed_page(str(pub), ["/read/", "/read/a1/ch/"])
    assert path == "/read/a1/ch/two/"
    body = PACK.read((pub / "read/a1/ch/pack.txt").read_bytes())["two"].decode()

    def get(url, method="GET"):
        if "/version.json" in url:
            return publish.Response(200, {}, json.dumps({"build": "B"}))
        if url.endswith(path):
            return publish.Response(200, {"content-security-policy": "default-src 'none'; script-src 'self'"}, body)
        return publish.Response(200, {"content-security-policy": "default-src 'none'"},
                                '<meta name="math3-build" content="B">')
    assert publish.verify("https://x.test", "B", [], get=get, sleep=lambda s: None, packed=(path, sha)) == []
    bad = publish.verify("https://x.test", "B", [], get=get, sleep=lambda s: None, tries=2, packed=(path, "0" * 16))
    assert bad == ["https://x.test/read/a1/ch/two/: 200, but not the bytes of the page in its pack"]


def test_verify_takes_out_the_beacon_that_the_edge_puts_in_a_page(tmp_path):
    pub, _ = site(tmp_path)
    PACK.main([str(pub)])
    path, sha = publish.packed_page(str(pub), ["/read/a1/ch/"])
    body = PACK.read((pub / "read/a1/ch/pack.txt").read_bytes())["two"].decode()
    assert "</body>" in body
    beacon = ('<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/v1" integrity="sha512-x"'
              ' data-cf-beacon=\'{"version":"2024.11.0","token":"t"}\' crossorigin="anonymous"></script>\n')
    edge = body.replace("</body>", beacon + "</body>")

    def get(url, method="GET"):
        if "/version.json" in url:
            return publish.Response(200, {}, json.dumps({"build": "B"}))
        if url.endswith(path):
            csp = ("default-src 'none'; script-src 'self' https://static.cloudflareinsights.com; "
                   "connect-src 'self' https://cloudflareinsights.com")
            return publish.Response(200, {"content-security-policy": csp}, edge)
        return publish.Response(200, {"content-security-policy": "default-src 'none'"},
                                '<meta name="math3-build" content="B">')
    assert publish.verify("https://x.test", "B", [], get=get, sleep=lambda s: None, packed=(path, sha)) == []
    assert publish.unbeacon(edge) == body


def test_pack_runs_as_a_script(tmp_path):
    pub, _ = site(tmp_path)
    r = subprocess.run([sys.executable, os.path.join(SITE, "pack.py"), str(pub)], capture_output=True, text=True)
    assert r.returncode == 0 and "pack: 5 pages in 2 packs" in r.stderr and "3 fewer static files" in r.stderr


def tree(pub):
    return {p.relative_to(pub).as_posix(): p.read_bytes() for p in sorted(pub.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("part", ["1", str(1 << 20)])
def test_unpack_gives_back_the_files_of_a_site_with_no_packs(tmp_path, monkeypatch, part):
    """After the 1027 of Cloudflare, the run puts the pages back in their files: the same bytes as MHB_PACK=0."""
    monkeypatch.setenv("MHB_PACK_PART", part)
    pub, _ = site(tmp_path)
    before = tree(pub)
    assert PACK.main([str(pub)]) == 0 and tree(pub) != before
    assert PACK.main(["--unpack", str(pub)]) == 0
    assert tree(pub) == before


def test_a_429_or_the_1027_page_is_the_daily_limit_of_the_workers():
    assert publish.limited(["https://x.test/read/a/: status 429 HTTP Error 429: Too Many Requests"])
    assert publish.limited(["https://x.test/read/a/: status 503 HTTP Error 503 (Cloudflare 1027: the Worker "
                            "requests of the day are used up)"])
    assert not publish.limited(["https://x.test/read/a/: status 404 HTTP Error 404: Not Found"])
    assert publish.CF_1027.search("<title>This website has been temporarily rate limited</title> <h1>Error 1027</h1>")
    assert publish.CF_1027.search("<span>Error code: 1027</span>")
    assert not publish.CF_1027.search("Error 10270")


def test_verify_at_the_daily_limit_deploys_again_with_no_packs(tmp_path, monkeypatch):
    pub, _ = site(tmp_path)
    before = tree(pub)
    PACK.main([str(pub)])
    monkeypatch.setenv("MHB_PACK", "1")
    calls = []
    monkeypatch.setattr(website, "deploy", lambda site_dir, no_build=False, dry_run=False: calls.append(
        ("deploy", os.environ["MHB_PACK"], tree(pub) == before)) or 0)
    monkeypatch.setattr(publish, "verify", lambda *a, **k: calls.append(("verify",)) or [])

    class Args:
        url, repo = "https://x.test", "o/r"
    run = publish.Run("r", str(tmp_path), str(tmp_path / "log"), False)
    run.data["pack"] = "on"
    problems = publish.unpack_and_deploy(Args, run, str(tmp_path), {"build": "B", "tag": ""}, [], [],
                                         ["https://x.test/read/a1/ch/one/: status 429 HTTP Error 429"])
    assert problems == [] and calls == [("deploy", "0", True), ("verify",)]
    assert run.data["pack"] == "off: 1027" and run.data["assets"] == len(before) - 1     # no _headers
    assert "daily limit" in run.warnings[0]


def test_http_reads_the_1027_page_of_cloudflare():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"<title>This website has been temporarily rate limited</title><h1>Error 1027</h1>"
            self.send_response(429)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = publish.http(f"http://127.0.0.1:{srv.server_address[1]}/read/a1/ch/one/")
    finally:
        srv.shutdown()
    assert r.status == 429 and "Cloudflare 1027" in r.error and "Error 1027" in r.body
