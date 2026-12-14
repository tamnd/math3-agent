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
        concepts: []
        figures: [y1-dots]
        sources: []
    """,
    "content/Y1-counting/01-small-numbers/index.md": """
        ---
        title: Small numbers
        ---

        In this chapter you count the dots of @fig:dots.

        ::: figure fig:dots {fig=y1-dots width=0.5}
        Three dots in a row.
        :::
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

        A sum counts two sets at once.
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
        year: -300
    """,
    "figs/Y1/y1-dots.py": '''
        def tikz():
            return r"\\foreach \\x in {0,1,2} \\fill[accent] (\\x,0) circle (0.2);"
    ''',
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


def make(root, extra: dict[str, str | None] | None = None) -> str:
    write(root, BASE)
    write(root, extra or {})
    return str(root)


@pytest.fixture
def handbook(tmp_path):
    return lambda extra=None: make(tmp_path, extra)
