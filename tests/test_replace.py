"""Tests of the replacement of old cache entries during a run of `mhb publish` ($MHB_REPLACE_SINCE): a new book
(bookstore.replace_old), a new HTML of a volume (reader.replace_html) and a new page of site/tex.mjs remove the old
ones of the same volume or page that the run has not used.

    uv run pytest tests/test_replace.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import zipfile

import pytest

from mhb import bookstore, publish, reader
from mhb.__main__ import main
from mhb.paths import asset
from mhb.replace import replace_since

OPF = ('<package><metadata><dc:identifier id="epub-id-1">urn:math3:{slug}:{version}</dc:identifier>'
       "<dc:language>{lang}</dc:language></metadata></package>")


def book(key: str, slug: str, lang: str, age_h: float, version: str = "0.1.9", size: int = 1000) -> str:
    d = bookstore.entry(key)
    os.makedirs(d)
    open(os.path.join(d, "main.pdf"), "wb").write(b"x" * size)
    with zipfile.ZipFile(os.path.join(d, "main.epub"), "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("EPUB/content.opf", OPF.format(slug=slug, version=version, lang=lang))
    t = time.time() - age_h * 3600
    os.utime(d, (t, t))
    return d


def test_a_book_is_named_by_the_volume_and_the_language_of_its_epub():
    book("a" * 32, "N23-special-functions", "en", 1, version="0.1.62")
    book("b" * 32, "N23-special-functions", "vi", 1)
    os.makedirs(bookstore.entry("c" * 32))
    assert bookstore.book_name("a" * 32) == "N23-special-functions:en"
    assert bookstore.book_name("b" * 32) == "N23-special-functions:vi"
    assert bookstore.book_name("c" * 32) == "" and bookstore.book_name("d" * 32) == ""


def test_a_new_book_replaces_only_the_old_books_of_its_volume_that_the_run_did_not_use(monkeypatch):
    old = book("a" * 32, "S1-numbers", "en", 5, size=300)
    older = book("b" * 32, "S1-numbers", "en", 50, version="0.1.2", size=200)
    used = book("c" * 32, "S1-numbers", "en", 0)          # another run used it after the start of this one
    vi = book("d" * 32, "S1-numbers", "vi", 5)
    other = book("e" * 32, "S2-shapes", "en", 5)
    new = book("f" * 32, "S1-numbers", "en", 0)
    assert bookstore.replace_old("f" * 32) == 0           # out of mhb publish: nothing goes
    assert all(os.path.isdir(d) for d in (old, older, used, vi, other, new))
    monkeypatch.setenv("MHB_REPLACE_SINCE", str(time.time() - 60))
    freed = bookstore.replace_old("f" * 32)
    assert freed > 500 and not os.path.exists(old) and not os.path.exists(older)
    assert all(os.path.isdir(d) for d in (used, vi, other, new))
    assert bookstore.replace_old("f" * 32) == 0
    monkeypatch.setenv("MHB_REPLACE_SINCE", "soon")
    assert replace_since() is None


def page_html(first: str, title: str, body: str = "x") -> str:
    return f'<!-- mhb-page {first} -->\n<h1 id="{first}">{title}</h1>\n<p>{body}</p>\n'


def stored(name: str, text: str, age_h: float) -> str:
    p = os.path.join(reader.pandoc_store(), name[:2], name[2:] + ".html")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(text)
    t = time.time() - age_h * 3600
    os.utime(p, (t, t))
    return p


def test_a_new_html_replaces_the_old_html_of_its_volume_and_language(monkeypatch):
    assert reader.html_name(page_html("sec-s1-how-to-use", "How to use this book")) \
        == "sec-s1-how-to-use\0How to use this book"
    assert reader.html_name("<p>no page</p>") == ""
    old = stored("1" * 40, page_html("sec-s1-how-to-use", "How to use this book", "old"), 5)
    vi = stored("2" * 40, page_html("sec-s1-how-to-use", "Cách dùng cuốn sách này", "cũ"), 5)
    other = stored("3" * 40, page_html("sec-s2-how-to-use", "How to use this book"), 5)
    used = stored("4" * 40, page_html("sec-s1-how-to-use", "How to use this book", "other clone"), 0)
    text = page_html("sec-s1-how-to-use", "How to use this book", "new")
    new = stored("5" * 40, text, 0)
    assert reader.replace_html(new, text) == 0            # out of mhb publish: nothing goes
    monkeypatch.setenv("MHB_REPLACE_SINCE", str(time.time() - 60))
    assert reader.replace_html(new, text) > 0
    assert not os.path.exists(old) and all(os.path.exists(p) for p in (vi, other, used, new))


def test_pandoc_replaces_the_old_html_when_it_writes_a_new_one(monkeypatch):
    if shutil.which("pandoc") is None:
        pytest.skip("needs pandoc")
    md = "<!-- mhb-page sec-s1-intro -->\n\n# Intro {#sec-s1-intro}\n\n"
    old = stored("6" * 40, page_html("sec-s1-intro", "Intro", "old"), 5)
    monkeypatch.setenv("MHB_REPLACE_SINCE", str(time.time() - 60))
    html = reader.pandoc(md + "The new text.\n")
    if reader.html_name(html) != "sec-s1-intro\0Intro":
        pytest.skip(f"the filter gives another start: {html[:80]!r}")
    assert not os.path.exists(old)


def fake_katex(tmp_path) -> str:
    k = tmp_path / "node" / "node_modules" / "katex"
    (k / "dist" / "fonts").mkdir(parents=True)
    (k / "package.json").write_text('{"name": "katex", "version": "0.0.1", "main": "index.js"}')
    (k / "index.js").write_text('module.exports = {version: "0.0.1", renderToString: (s) => "<k>" + s + "</k>"};\n')
    (k / "dist" / "katex.min.css").write_text(".katex{font:1em serif}")
    (k / "LICENSE").write_text("MIT")
    return str(tmp_path / "node")


def test_tex_mjs_replaces_the_old_file_of_a_page_that_it_renders_again(tmp_path, monkeypatch):
    if shutil.which("node") is None:
        pytest.skip("needs node")
    node, public, store = fake_katex(tmp_path), tmp_path / "public", tmp_path / "tex"
    public.mkdir()
    monkeypatch.setenv("MHB_TEX_DIR", str(store))

    def run(pages: dict[str, str], since: float | None):
        for name, body in pages.items():
            (public / name).write_text(f'<html lang="en"><p><span class="tex">{body}</span></p></html>\n')
        env = {**os.environ, "MHB_NODE_DIR": node}
        env.pop("MHB_REPLACE_SINCE", None)
        if since is not None:
            env["MHB_REPLACE_SINCE"] = str(since)
        r = subprocess.run(["node", asset("site", "tex.mjs"), str(public)], env=env, capture_output=True,
                           text=True, timeout=60)
        assert r.returncode == 0, r.stderr

    def files() -> set[str]:
        return {os.path.relpath(os.path.join(d, f), store) for d, _, fs in os.walk(store) for f in fs
                if f.endswith(".html.gz")}

    def age(hours: float):
        t = time.time() - hours * 3600
        for f in files():
            os.utime(store / f, (t, t))

    run({"a.html": "x^2", "b.html": "y^2"}, time.time() - 60)
    first = json.loads((store / "pages.json").read_text())
    assert set(first) == {"a.html", "b.html"} and set(first.values()) == files()
    age(5)
    run({"a.html": "x^3", "b.html": "y^2"}, None)        # out of mhb publish: the old file stays
    assert len(files()) == 3 and json.loads((store / "pages.json").read_text()) == first
    age(5)
    run({"a.html": "x^4", "b.html": "y^2"}, time.time() - 60)
    now = json.loads((store / "pages.json").read_text())
    assert now["b.html"] == first["b.html"] and first["a.html"] not in files() and now["a.html"] in files()
    assert len(files()) == 3                              # x^3 had no entry in pages.json: the prune takes it


def test_the_key_of_tex_mjs_leaves_out_its_store_code(tmp_path):
    """tex.mjs with no line between "mhb-store {" and "mhb-store }" (as before mhb 0.2.52) gives the same keys: a
    change of the code of the store renders no page again."""
    if shutil.which("node") is None:
        pytest.skip("needs node")
    import re
    node, public, store = fake_katex(tmp_path), tmp_path / "public", tmp_path / "tex"
    public.mkdir()
    src = open(asset("site", "tex.mjs"), encoding="utf-8").read()
    read = 'fs.readFileSync(fileURLToPath(import.meta.url), "utf8")'
    plain = re.sub(r"^[ \t]*// mhb-store \{\n.*?^[ \t]*// mhb-store \}\n", "", src, flags=re.M | re.S)
    plain = plain.replace(f"hashed({read})", read)
    assert "mhb-store" not in plain and "MHB_REPLACE_SINCE" not in plain and "pages.json" not in plain
    old = tmp_path / "old"
    old.mkdir()
    (old / "tex.mjs").write_text(plain, encoding="utf-8")
    shutil.copy(asset("site", "texrender.mjs"), old / "texrender.mjs")
    page = '<html lang="en"><p><span class="tex">x^2</span></p></html>\n'
    env = {**os.environ, "MHB_NODE_DIR": node, "MHB_TEX_DIR": str(store), "MHB_REPLACE_SINCE": "1"}
    out = []
    for script in (str(old / "tex.mjs"), asset("site", "tex.mjs")):
        (public / "a.html").write_text(page)
        r = subprocess.run(["node", script, str(public)], env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        out.append(r.stdout)
    assert "(0 pages unchanged" in out[0] and "(1 pages unchanged" in out[1]


def test_publish_sets_the_start_of_the_run_for_its_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_PUBLISH_DIR", str(tmp_path))
    seen = []
    monkeypatch.setattr(publish, "steps", lambda args, run: seen.append(os.environ.get("MHB_REPLACE_SINCE")))
    t = time.time()
    assert main(["publish", "--dry-run"]) == publish.OK
    assert seen[0] and t - 5 < float(seen[0]) <= time.time() and "MHB_REPLACE_SINCE" not in os.environ
    monkeypatch.setenv("MHB_REPLACE", "0")
    assert main(["publish", "--dry-run"]) == publish.OK
    assert seen[1] is None
