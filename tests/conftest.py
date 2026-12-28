"""A small handbook in a temporary folder, for the tests of the builder.

`handbook(tmp_path)` writes the files of BASE, and the test may add or replace files with `extra`. A value of None
removes a file of BASE.
"""

from __future__ import annotations

import os
import sys
import textwrap

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

BASE = {
    "content/series.yaml": """
        title: Math 3.0
        author: Duc-Tam Nguyen
        license: CC BY-NC-SA 4.0
        volumes: [Y1, Y2]
    """,
    "content/Y1-counting/volume.yaml": """
        code: Y1
        slug: counting
        title: Counting
        level: elementary
        budget: 20
        prerequisites: []
        chapters:
          - 01-small-numbers
    """,
    "content/Y1-counting/01-small-numbers/chapter.yaml": """
        title: Small numbers
        budget: 10
        concepts: [set]
        figures: [y1-dots]
        sources: []
    """,
    "content/Y1-counting/01-small-numbers/index.md": """
        ---
        title: Small numbers
        ---

        ::: figure fig:dots {fig=y1-dots width=0.5}
        Three dots in a row.
        :::

        In this chapter you count the dots of @fig:dots. At the end of it you can:

        - count the things of a small set;
        - make pairs.
    """,
    "content/Y1-counting/01-small-numbers/01-sets.md": """
        ---
        title: Sets
        ---

        A **set** is a collection of things, and @thm:three counts one [@euclid300, Book VII].

        ::: definition def:set (Set)
        A set is a collection of distinct objects.
        :::

        ::: theorem thm:three (Three dots)
        The row has three dots, as @eq:sum shows.
        :::

        $$
        1 + 1 + 1 = 3
        $$ {#eq:sum}

        ::: proof
        Count them one by one.
        :::

        ::: check chk:count
        How many dots are there?
        :::

        ::: note {for=parents}
        Count with your child, and point at each dot.
        :::

        ::: informal
        Three is one more than two.
        :::

        ::: pitfall pit:zero
        Do not start at zero.
        :::
    """,
    "content/Y1-counting/01-small-numbers/02-pairs.md": """
        ---
        title: Pairs
        ---

        A pair has two things, by @thm:three[(a)] and @sec:sets.

        ### Counting pairs

        ::: algorithm alg:count (Count)
        1. set $n = 0$
        2. for each dot
        3. | add one to $n$ ▷ one more
        :::

        ::: example ex:shoes
        Two shoes make a pair.
        :::
    """,
    "content/Y1-counting/01-small-numbers/notes.md": """
        ---
        title: Notes
        ---

        People counted with marks on bones long before they wrote numbers.
    """,
    "content/Y1-counting/01-small-numbers/summary.md": """
        ---
        title: Summary
        ---

        You can count to three.
    """,
    "content/Y1-counting/01-small-numbers/exercises.md": """
        ---
        title: Exercises
        ---

        ::: exercise exr:to-three {level=1}
        Count to three.
        :::

        ::: exercise exr:million {level=4 compute=yes}
        Count to a million.
        :::
    """,
    "content/Y1-counting/01-small-numbers/solutions.md": """
        ---
        title: Solutions
        ---

        ::: solution exr:to-three
        One, two, three.
        :::

        ::: hint exr:to-three
        Use your fingers.
        :::

        ::: answer chk:count
        Three.
        :::
    """,
    "content/Y2-adding/volume.yaml": """
        code: Y2
        slug: adding
        title: Adding
        level: elementary
        budget: 20
        prerequisites: [Y1]
        chapters:
          - 01-sums
    """,
    "content/Y2-adding/01-sums/chapter.yaml": """
        title: Sums
        budget: 10
    """,
    "content/Y2-adding/01-sums/index.md": """
        ---
        title: Sums
        ---

        ::: figure fig:two-rows {fig=y2-rows width=0.5}
        Two rows of dots.
        :::

        A sum counts two sets at once. At the end of the chapter you can:

        - add two small numbers.
    """,
    "content/Y2-adding/01-sums/notes.md": """
        ---
        title: Notes
        ---

        The sign for plus came into print in the fifteenth century.
    """,
    "content/Y2-adding/01-sums/summary.md": """
        ---
        title: Summary
        ---

        You can add two small numbers.
    """,
    "content/Y2-adding/01-sums/exercises.md": """
        ---
        title: Exercises
        ---

        ::: exercise exr:two-and-one {level=4}
        Add two and one.
        :::
    """,
    "content/Y2-adding/01-sums/01-two-sets.md": """
        ---
        title: Two sets
        ---

        ::: theorem thm:sum (Sum)
        By @thm:three, two and one make three.
        :::
    """,
    "refs/euclid300.yaml": """
        key: euclid300
        type: book
        authors: [Euclid]
        title: Elements
        publisher: Green Lion Press
        year: -300
    """,
    "figs/Y1/y1-dots.py": '''
        def tikz():
            return r"\\foreach \\x in {0,1,2} \\fill[accent] (\\x,0) circle (0.2);"
    ''',
    "figs/Y2/y2-rows.py": '''
        def tikz():
            return r"\\foreach \\x in {0,1} \\fill[accent] (\\x,0) circle (0.2); \\fill[accent] (0,-1) circle (0.2);"
    ''',
    "concepts/Y.yaml": """
        - id: set
          term: {en: set}
          forms: {en: [sets]}
          home: Y1/01-small-numbers/01-sets
    """,
}


def write(root, files: dict[str, str | None]):
    for rel, text in files.items():
        path = os.path.join(root, rel)
        if text is None:
            if os.path.exists(path):
                os.remove(path)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(text).lstrip("\n"))


def pictures(root):
    """The pictures beside the figure programs, stamped as `mhb figs` stamps them, so that F003 is quiet."""
    from mhb import figs

    root = str(root)
    for p in figs.programs(root):
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1pt" height="1pt"></svg>'
        with open(os.path.join(p.folder, p.name + ".svg"), "w", encoding="utf-8") as f:
            f.write(figs.stamp_svg(svg, figs.record(root, p, {})))


def translate(root: str, under: str = "", code: str = "Z0") -> list[str]:
    """Give each English file of the volume `code` under the folder `under` (all of it by default) with no Vietnamese
    file a draft translation: the English text with the front matter of a translation. Gives the new files."""
    from mhb import languages
    from mhb.book import Book
    from mhb.content import source_hash

    vi = languages.language("vi", root)
    made = []
    for rel in languages.sources(Book(root).volume(code)):
        p = os.path.join(root, languages.translated(vi, rel))
        if os.path.exists(p) or under not in rel:
            continue
        en = open(os.path.join(root, rel), encoding="utf-8").read()
        meta = f"source: {rel}\nsource_hash: {source_hash(en)}\ntranslator: t\nreviewed_by: \"\"\n"
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if rel.endswith(".yaml"):
            text = meta + en
        else:
            head, body = en.split("---\n", 2)[1:]
            text = "---\n" + head + meta + "---\n" + body
        open(p, "w", encoding="utf-8").write(text)
        made.append(p)
    return made


def make(root, extra: dict[str, str | None] | None = None) -> str:
    write(root, BASE)
    write(root, extra or {})
    pictures(root)
    return str(root)


@pytest.fixture
def handbook(tmp_path):
    return lambda extra=None: make(tmp_path, extra)


@pytest.fixture(autouse=True)
def _pages_store(tmp_path_factory, monkeypatch):
    """A store of page counts for each test, never the store of the user (mhb/budget.py)."""
    monkeypatch.setenv("MHB_PAGES_DIR", str(tmp_path_factory.mktemp("pages")))
    monkeypatch.setenv("MHB_PANDOC_DIR", str(tmp_path_factory.mktemp("pandoc")))      # never the store of the user
    monkeypatch.setenv("MHB_FIG_DIR", str(tmp_path_factory.mktemp("figstore")))
    monkeypatch.setenv("MHB_BOOK_DIR", str(tmp_path_factory.mktemp("bookstore")))
    monkeypatch.setenv("MHB_CHECK_DIR", str(tmp_path_factory.mktemp("check")))
    monkeypatch.setenv("MHB_TEX_DIR", str(tmp_path_factory.mktemp("tex")))
    monkeypatch.setenv("MHB_SITE_CHECK_DIR", str(tmp_path_factory.mktemp("sitecheck")))
    monkeypatch.setenv("MHB_NO_WEB", "1")      # the dry run of the reader (P001) only in the tests that ask for it
    monkeypatch.setenv("MATH3_ENV", str(tmp_path_factory.mktemp("env") / "none.env"))   # no call to Cloudflare
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("MHB_PACK", raising=False)
    monkeypatch.delenv("MHB_KATEX", raising=False)
    monkeypatch.delenv("MHB_PANDOC", raising=False)
    monkeypatch.delenv("MHB_NICE", raising=False)     # mhb publish sets it: no test keeps it for the next
    monkeypatch.delenv("MHB_REPLACE_SINCE", raising=False)     # no test replaces the entries of a store unasked
    from mhb import figs
    monkeypatch.setattr(figs, "_PASSED", set())      # the figure passes of a test count for no other test
    # P003 with no npm ci: a KaTeX that renders each formula. The tests of P003 set their own, or none.
    from mhb import texcheck
    node = tmp_path_factory.mktemp("node")
    (node / "node_modules" / "katex").mkdir(parents=True)
    (node / "node_modules" / "katex" / "package.json").write_text('{"version": "0.19.1"}')
    monkeypatch.setattr(texcheck, "katex_dir", lambda: str(node))
    monkeypatch.setattr(texcheck, "render", lambda items, d: [""] * len(items))
