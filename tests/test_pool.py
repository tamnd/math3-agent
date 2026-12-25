"""Tests of mhb/pool.py: the work of each volume of a check in a pool of processes gives what one process gives.

    uv run pytest tests/test_pool.py
"""

from __future__ import annotations

import os
import shutil
import signal
import sys
import types

import pytest

from mhb import check, figs, pool, texcheck
from mhb.book import Book

FORK = sys.platform != "win32"


def _shout(n: int) -> int:
    print(f"out {n}")
    print(f"err {n}", file=sys.stderr)
    return n * n


def _fail(n: int) -> int:
    if n == 3:
        raise ValueError("three")
    return n


def test_jobs(monkeypatch):
    monkeypatch.delenv("MHB_CHECK_JOBS", raising=False)
    monkeypatch.delenv("MHB_JOBS", raising=False)
    assert pool.jobs() == max(1, (os.cpu_count() or 1) - 2)
    monkeypatch.setenv("MHB_CHECK_JOBS", "1")
    assert pool.jobs() == 1
    monkeypatch.setenv("MHB_CHECK_JOBS", "x")
    assert pool.jobs() == max(1, (os.cpu_count() or 1) - 2)
    monkeypatch.setenv("MHB_CHECK_JOBS", "1000")
    assert pool.jobs() == (os.cpu_count() or 1)


def test_the_jobs_of_the_builds_count_for_the_check(monkeypatch):
    """MHB_JOBS, the count of mhb build, is the count of a check with no MHB_CHECK_JOBS; MHB_CHECK_JOBS wins."""
    monkeypatch.delenv("MHB_CHECK_JOBS", raising=False)
    monkeypatch.setenv("MHB_JOBS", "1")
    assert pool.jobs() == 1
    monkeypatch.setenv("MHB_CHECK_JOBS", "x")
    assert pool.jobs() == 1
    monkeypatch.setenv("MHB_CHECK_JOBS", "0")
    assert pool.jobs() == 1
    if (os.cpu_count() or 1) >= 2:
        monkeypatch.setenv("MHB_CHECK_JOBS", "2")
        assert pool.jobs() == 2


@pytest.mark.skipif(not FORK, reason="no fork")
def test_the_results_and_the_output_come_in_order(capsys):
    assert pool.run(_shout, range(7), 1) == [n * n for n in range(7)]
    one = capsys.readouterr()
    assert pool.run(_shout, range(7), 3) == [n * n for n in range(7)]
    three = capsys.readouterr()
    assert one.out == three.out == "".join(f"out {n}\n" for n in range(7))
    assert one.err == three.err == "".join(f"err {n}\n" for n in range(7))


@pytest.mark.skipif(not FORK, reason="no fork")
def test_an_error_of_a_volume_stops_the_check():
    with pytest.raises(ValueError, match="three"):
        pool.run(_fail, range(6), 3)


@pytest.mark.skipif(not FORK, reason="no fork")
def test_each_volume_has_a_process_that_ends():
    """A process does one item and ends, so the memory of the figure programs of a volume does not stay."""
    pids = pool.run(lambda _: os.getpid(), range(6), 3)
    assert len(set(pids)) == 6 and os.getpid() not in pids


@pytest.mark.skipif(not FORK, reason="no fork")
@pytest.mark.parametrize("how", ["kill", "exit"])
def test_a_process_that_dies_gives_its_volume_to_the_check(how, capsys):
    """A process that a signal or a crash ends (as a library on macOS can do after a fork) does not stop the check:
    its item and the items after it run in the check, and the results and the output are those of one process."""
    me = os.getpid()

    def die(n: int) -> int:
        if n == 3 and os.getpid() != me:
            if how == "kill":
                os.kill(os.getpid(), signal.SIGKILL)
            os._exit(0)
        return _shout(n)

    assert pool.run(_shout, range(7), 1) == [n * n for n in range(7)]
    one = capsys.readouterr()
    assert pool.run(die, range(7), 3) == [n * n for n in range(7)]
    got = capsys.readouterr()
    assert got.out == one.out
    note = [ln for ln in got.err.splitlines() if ln.startswith("mhb: the process of 3 ended with no result")]
    assert len(note) == 1
    assert got.err.replace(note[0] + "\n", "") == one.err


@pytest.mark.skipif(not FORK, reason="no fork")
def test_the_note_of_no_katex_prints_once(monkeypatch, capsys):
    def note(n: int) -> int:
        if not texcheck._said:
            texcheck._said = True
            print(texcheck.SKIPPED, file=sys.stderr)
        return n

    monkeypatch.setattr(texcheck, "_said", False)
    pool.run(note, range(5), 3)
    assert capsys.readouterr().err == texcheck.SKIPPED + "\n"
    assert texcheck._said


@pytest.mark.skipif(not FORK, reason="no fork")
def test_a_check_with_a_pool_is_a_check_with_one_process(handbook, monkeypatch):
    root = handbook({"content/Y1-counting/01-small-numbers/02-pairs.md": """
        ---
        title: Pairs
        ---

        A pair has two things, by @thm:thre. It is **bold words**.
    """})
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    got = {}
    for n in ("1", "4"):
        monkeypatch.setenv("MHB_CHECK_JOBS", n)
        out = check.check(Book(root))
        got[n] = ([d.json() for d in out], [(a.path, a.line, a.codes, a.used) for a in out.allowed])
    assert got["1"] == got["4"]
    assert {"R002", "C001"} <= {d["code"] for d in got["1"][0]}


@pytest.mark.parametrize("lang", [None, "vi"])
def test_the_web_key_takes_the_markdown_of_the_check(lang, monkeypatch):
    """The check keeps the hash of the Markdown of each volume, and _web_key takes it in place of a second converter
    run: it is the hash of a new run."""
    root = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
    monkeypatch.setenv("MHB_NO_CHECK_CACHE", "1")
    monkeypatch.setenv("MHB_NO_WEB", "1")
    book = Book(root, lang) if lang else Book(root)
    check.run_checks(book, web_pages=False)
    kept = check._md_hashes(book)
    assert kept and set(kept) <= {v.code for v in book.volumes}
    fresh = Book(root, lang) if lang else Book(root)
    for code, md in kept.items():
        v = fresh.volume(code)
        assert check._md_hash(fresh.markdown(v)[0]) == md
        assert check._web_key(fresh, v, "/read/") == check._web_key(book, book.volume(code), "/read/")


# a dry run of the reader as check._web_volume runs it, in a new Python with only the modules that it imports
DRY_RUN = """
import os, sys
from mhb import book, reader, texcheck
root, out = sys.argv[1:3]
texcheck.katex_dir = lambda: None     # no npm ci here: the rule of thumb
for lang in (None, "vi"):
    b = book.Book(root, lang) if lang else book.Book(root)
    b.collect()
    for v in b.volumes:
        d = os.path.join(out, lang or "en", v.code, "read")
        _, faults = reader.run(b, d, volumes=v.code, prefix="/read/", downloads="yes")
        print("faults", faults, file=sys.stderr)
        texcheck.check(d, root, os.path.join(out, "store"))
print(" ".join(sorted(m for m in sys.modules if m == "mhb" or m.startswith("mhb."))))
"""


def _file_of(here: str, name: str) -> str:
    base = os.path.join(here, *name.split(".")[1:])
    return os.path.relpath(base + ".py" if os.path.isfile(base + ".py") else os.path.join(base, "__init__.py"),
                           here).replace(os.sep, "/")


def test_the_web_modules_hold_each_module_of_the_dry_run(tmp_path):
    """web_modules (the files of web_builder_hash) holds each module of mhb that a dry run of the reader loads, in
    English and in Vietnamese, also the ones that a function imports when it runs. mhb/__init__.py is the version."""
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    import subprocess

    from mhb.__main__ import web_modules
    here = os.path.dirname(os.path.abspath(check.__file__))
    root = tmp_path / "handbook"
    shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook"), root)
    env = {**os.environ, "PYTHONPATH": os.path.dirname(here)}
    r = subprocess.run([sys.executable, "-c", DRY_RUN, str(root), str(tmp_path / "out")], capture_output=True,
                       text=True, env=env, timeout=600)
    assert r.returncode == 0, r.stderr
    loaded = {_file_of(here, m) for m in r.stdout.split()}
    assert {"reader.py", "texcheck.py", "md.py", "book.py"} <= loaded
    assert loaded - {"__init__.py"} <= set(web_modules())
    assert list((tmp_path / "out").rglob("*.html"))      # the reader made the pages


def test_the_web_modules_import_no_module_by_a_name_in_a_string():
    """web_modules reads the import statements, so no file of the dry run imports a module by a name in a string, and
    the code of check.py in the hash (WEB_CODE) imports only modules of web_modules."""
    import ast

    from mhb.__main__ import WEB_CODE, web_modules
    here = os.path.dirname(os.path.abspath(check.__file__))
    mods = web_modules()
    dynamic = ("import_module", "__import__", "run_module", "run_path", "spec_from_file_location", "find_spec",
               "SourceFileLoader", "reload")
    found = []
    for rel in mods:
        for n in ast.walk(ast.parse(open(os.path.join(here, rel), encoding="utf-8").read())):
            if isinstance(n, ast.Call):
                name = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")
                if name in dynamic:
                    found.append((rel, n.lineno, name))
    # figs._load runs a figure program of the handbook, which is in the key (check._web_key), and the programs import
    # figlib, which web_modules holds
    assert [(rel, name) for rel, _, name in found] == [("figs.py", "spec_from_file_location")]
    assert "figlib/__init__.py" in mods
    tree = ast.parse(open(os.path.join(here, "check.py"), encoding="utf-8").read())
    for f in tree.body:
        if isinstance(f, ast.FunctionDef) and f.name in WEB_CODE:
            for n in ast.walk(f):
                if isinstance(n, ast.ImportFrom) and n.level == 1:
                    names = [n.module] if n.module else [a.name for a in n.names]
                    assert all(x == "__main__" or f"{x}.py" in mods for x in names), (f.name, names)
    assert {f.name for f in tree.body if isinstance(f, ast.FunctionDef)} >= set(WEB_CODE)


def test_the_web_assets_hold_each_asset_of_the_dry_run():
    """Each asset("folder", "name") that a file of the dry run or WEB_CODE reads is in WEB_ASSETS."""
    import ast
    import glob

    from mhb.__main__ import WEB_ASSETS, WEB_CODE, web_modules
    from mhb.paths import ASSETS
    here = os.path.dirname(os.path.abspath(check.__file__))
    hashed = {os.path.normpath(f) for p in WEB_ASSETS for f in glob.glob(os.path.join(ASSETS, p), recursive=True)}
    paths = []
    for rel in web_modules() + ["check.py"]:
        tree = ast.parse(open(os.path.join(here, rel), encoding="utf-8").read())
        up = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "asset"):
                continue
            node, loops, scopes = up.get(n), [], []
            while node is not None:
                loops += [node] if isinstance(node, ast.For) else []
                scopes += [node] if isinstance(node, ast.FunctionDef) else []
                node = up.get(node)
            if any(isinstance(s, ast.FunctionDef) and s.name == "asset" for f in scopes for s in ast.walk(f)
                   if s is not f):
                continue        # a function of its own with the name asset, as in reader.py
            scope = scopes[0] if scopes else tree
            if rel == "check.py" and getattr(scope, "name", "") not in WEB_CODE:
                continue
            ways = [[]]
            for a in n.args:
                vals = [a.value] if isinstance(a, ast.Constant) else [None]
                for loop in loops:
                    if isinstance(a, ast.Name) and isinstance(loop.target, ast.Name) and loop.target.id == a.id:
                        vals = [e.value if isinstance(e, ast.Constant) else None
                                for e in getattr(loop.iter, "elts", [None])]
                ways = [w + [v] for w in ways for v in vals]
            paths += [(rel, n.lineno, None if None in w else "/".join(w)) for w in ways]
    assert paths and all(p is not None and os.path.normpath(os.path.join(ASSETS, p)) in hashed
                         for _, _, p in paths), paths


def test_the_web_hash_follows_the_dry_run_and_nothing_else(tmp_path):
    """A change of a module outside the dry run (the releases, the rules, the books, the version) or of a function of
    check.py outside WEB_CODE keeps web_builder_hash, so the stored dry runs stay; a change of a module of the dry
    run, of a module of figlib, of WEB_CODE or of a data file of mhb gives a new hash."""
    from mhb.__main__ import _web_hash
    mhb = tmp_path / "mhb"
    shutil.copytree(os.path.dirname(check.__file__), mhb, ignore=shutil.ignore_patterns("__pycache__"))
    base = _web_hash(str(mhb))

    def change(rel: str, old: str = "", new: str = "\n# changed\n") -> str:      # `new` before `old`, or at the end
        f = mhb / rel
        text = f.read_text(encoding="utf-8")
        assert old in text
        f.write_text(text.replace(old, new + old, 1) if old else text + new, encoding="utf-8")
        return _web_hash(str(mhb))

    for rel in ("release.py", "rules.py", "latex.py", "epub.py", "website.py", "publish.py", "__init__.py"):
        assert change(rel) == base, rel
    assert change("check.py") == base
    assert change("check.py", "def maths(", "def maths_(book, codes, diags):\n    pass\n\n\n") == base
    keys = [base]
    for rel in ("reader.py", "texcheck.py", "md.py", "notation.py", "figlib/school.py", "i18n/en/strings.yaml",
                "letters.txt"):
        keys.append(change(rel))
    keys.append(change("check.py", "    key = _web_key(b, v, prefix)\n", "    # changed\n"))
    keys.append(change("check.py", '    return os.environ.get("MHB_KATEX", "") == "need"', "    # changed\n"))
    assert len(set(keys)) == len(keys)


def test_the_labels_of_the_figures_keep_their_key_with_a_new_mhb(monkeypatch):
    """A new mhb that does not change the code of the figures keeps the stored labels (figure_labels_stored)."""
    root = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
    book = Book(root, "vi")
    v = book.volumes[0]
    key = check._fig_label_key(book, v)
    monkeypatch.setattr(check, "check_builder_hash", lambda: "another mhb")
    assert check._fig_label_key(book, v) == key
    monkeypatch.setattr(check, "fig_label_hash", lambda: "other figure code")
    assert check._fig_label_key(book, v) != key


def test_a_change_of_what_makes_a_label_gives_a_new_key(tmp_path, monkeypatch):
    """The key of the stored labels changes with the program of a figure, its sidecar of the language, the figure
    library and runner of mhb (fig_label_hash), and the code of check.py that reads the labels."""
    src = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
    root = tmp_path / "hb"
    shutil.copytree(src, root)
    book = Book(str(root), "vi")
    v = types.SimpleNamespace(code="Z0")
    keys = [check._fig_label_key(book, v)]
    for rel in ("figs/Z0/z0-pairs.py", "i18n/vi/figs/Z0/z0-pairs.yaml"):
        f = root / rel
        f.write_text(f.read_text() + "\n# changed\n")
        keys.append(check._fig_label_key(book, v))
    monkeypatch.setattr(check, "fig_label_hash", lambda: "another figure library")
    keys.append(check._fig_label_key(book, v))
    assert len(set(keys)) == len(keys)

    mhb = tmp_path / "mhb"
    shutil.copytree(os.path.dirname(check.__file__), mhb, ignore=shutil.ignore_patterns("__pycache__"))
    codes = [check._fig_code_hash(str(mhb))]
    for rel in ("figlib/school.py", "figlib/i18n.py", "figs.py"):
        f = mhb / rel
        f.write_text(f.read_text() + "\n# changed\n")
        codes.append(check._fig_code_hash(str(mhb)))

    def figure_labels(book, v, diags):     # another reader of the labels
        return None

    monkeypatch.setattr(check, "figure_labels", figure_labels)
    codes.append(check._fig_code_hash(str(mhb)))
    assert len(set(codes)) == len(codes)


def test_the_pool_of_the_figures_keeps_the_key_of_the_labels(tmp_path):
    """A new process for each volume (max_tasks_per_child) does not make a label: with the line of mhb 0.2.48 in
    figs.py, fig_label_hash is the same."""
    now = open(figs.__file__, "rb").read()
    assert all(new in now for new, _ in check.FIG_POOL_AS_HASHED)
    mhb = tmp_path / "mhb"
    shutil.copytree(os.path.dirname(check.__file__), mhb, ignore=shutil.ignore_patterns("__pycache__"))
    old = now
    for new, was in check.FIG_POOL_AS_HASHED:
        old = old.replace(new, was)
    assert old != now
    (mhb / "figs.py").write_bytes(old)
    assert check._fig_code_hash(str(mhb)) == check._fig_code_hash(os.path.dirname(check.__file__))


def test_the_processes_that_draw_the_figures(monkeypatch):
    """MHB_FIG_JOBS sets the processes of figs.run_volumes; with none, or a word, the cores (figs.JOBS)."""
    monkeypatch.delenv("MHB_FIG_JOBS", raising=False)
    assert pool.fig_jobs() == figs.JOBS
    for v, n in (("3", 3), ("0", figs.JOBS), ("many", figs.JOBS), ("-2", 1)):
        monkeypatch.setenv("MHB_FIG_JOBS", v)
        assert pool.fig_jobs() == n


def test_a_new_draw_of_the_pictures_keeps_the_key(tmp_path):
    """A draw writes other metadata into the pictures (an SVG, or a PNG), and the labels do not come from them: the
    key stays. Only the hash of the program in the record of a picture counts (the stale picture of I006), and a
    change of a program gives another key."""
    src = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
    root = tmp_path / "hb"
    shutil.copytree(src, root)
    book = Book(str(root), "vi")
    v = types.SimpleNamespace(code="Z0")
    key = check._fig_label_key(book, v)
    for rel in ("figs/Z0/z0-pairs.svg", "figs/Z0/z0-pairs.vi.svg"):
        f = root / rel
        text = f.read_text()
        f.write_text(text.replace("<svg", "<!-- drawn again, other ids -->\n<svg", 1) + "\n<!-- more -->\n")
        assert f.read_text() != text
    (root / "figs/Z0/z0-pairs.pdf").write_bytes(b"%PDF-1.5 a new draw\n")
    assert check._fig_label_key(book, v) == key

    pic = root / "figs/Z0/z0-pairs.vi.svg"
    old = figs.read_record(str(pic))["sha256"]
    pic.write_text(pic.read_text().replace(old, "0" * len(old)))
    stale = check._fig_label_key(book, v)
    assert stale != key
    pic.unlink()
    assert check._fig_label_key(book, v) not in (key, stale)

    f = root / "figs/Z0/z0-gnomons.py"
    f.write_text(f.read_text() + "\n# changed\n")
    assert check._fig_label_key(book, v) not in (key, stale)


def test_the_rendered_formulas_of_two_processes_are_kept(tmp_path, monkeypatch):
    """Two processes of a check render formulas into one store: each keeps the formulas of the other."""
    node = tmp_path / "node"
    (node / "node_modules" / "katex").mkdir(parents=True)
    (node / "node_modules" / "katex" / "package.json").write_text('{"version": "0.19.1"}')
    monkeypatch.setattr(texcheck, "katex_dir", lambda: str(node))
    store = tmp_path / "store"
    okfile = store / f"katex-{texcheck._salt(str(node))}.txt"
    a = texcheck.Formula("x^2", False, False, "p.html", "")
    b = texcheck.Formula("y^2", False, False, "p.html", "")

    def render(items, d):       # another process writes its formula while this one renders
        store.mkdir(exist_ok=True)
        okfile.write_text(b.key(texcheck._salt(d)) + "\n")
        return [""] * len(items)

    monkeypatch.setattr(texcheck, "render", render)
    assert texcheck.check_items([a], str(tmp_path), str(store)) == []
    salt = texcheck._salt(str(node))
    assert set(okfile.read_text().split()) == {a.key(salt), b.key(salt)}


@pytest.mark.skipif(not FORK, reason="no fork")
def test_the_processes_that_write_the_store_at_once_lose_no_formula(tmp_path, monkeypatch):
    """Eight processes render formulas and write the store at the same time. Each one reads the store again and writes
    it while it holds the lock (texcheck._locked), so no process writes over the formulas of another. The write is
    slow here, so with no lock most of the formulas get lost."""
    import time

    node = tmp_path / "node"
    (node / "node_modules" / "katex").mkdir(parents=True)
    (node / "node_modules" / "katex" / "package.json").write_text('{"version": "0.19.1"}')
    monkeypatch.setattr(texcheck, "katex_dir", lambda: str(node))
    monkeypatch.setattr(texcheck, "render", lambda items, d: [""] * len(items))
    replace = os.replace

    def slow(a, b):
        time.sleep(0.005)
        replace(a, b)

    monkeypatch.setattr(os, "replace", slow)
    store = tmp_path / "store"

    def formula(i: int, j: int) -> texcheck.Formula:
        return texcheck.Formula(f"x_{{{i}}}^{{{j}}}", False, False, "p.html", "")

    def work(i: int) -> int:
        for j in range(20):
            assert texcheck.check_items([formula(i, j)], str(tmp_path), str(store)) == []
        return i

    assert pool.run(work, range(8), n=8) == list(range(8))
    salt = texcheck._salt(str(node))
    got = set((store / f"katex-{salt}.txt").read_text().split())
    assert got == {formula(i, j).key(salt) for i in range(8) for j in range(20)}
