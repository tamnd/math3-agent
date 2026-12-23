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
    assert pool.jobs() == max(1, (os.cpu_count() or 1) - 2)
    monkeypatch.setenv("MHB_CHECK_JOBS", "1")
    assert pool.jobs() == 1
    monkeypatch.setenv("MHB_CHECK_JOBS", "x")
    assert pool.jobs() == max(1, (os.cpu_count() or 1) - 2)
    monkeypatch.setenv("MHB_CHECK_JOBS", "1000")
    assert pool.jobs() == (os.cpu_count() or 1)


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
