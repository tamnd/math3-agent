"""The appendix "Solutions" of a volume and the answers at the end of a chapter.

The solutions and hints of a chapter live in its solutions.md, each in a block that names its exercise:

    ::: solution exr:rank-of-product
    The column space of $AB$ lies in the column space of $A$, so ...
    :::

    ::: hint exr:rank-of-product
    Compare the column spaces.
    :::

The answers to the check-yourself questions of a section live there too, as `::: answer chk:...`. The converter
(md.py) takes the blocks out of the text. A solution or a hint goes to this appendix, by chapter and by exercise, with
a link back to its exercise; the exercise gets a link to each block. The answers print at the end of their chapter,
and each check box gets a link to its answer. In the PDF the links give the page.
"""

from __future__ import annotations

from .md import Block, glue

ORDER = ("hint", "solution")


def _key(b: Block) -> list:
    return [int(x) if x.isdigit() else x for x in b.number.split(".")]


def appendix(blocks: list[Block], chapters: dict[str, str], s) -> str:
    """The Markdown of the appendix "Solutions". `chapters` gives the heading of each chapter by its number, as
    "2 Systems of linear equations"; `s` gives the fixed words."""
    if not blocks:
        return ""
    order = list(chapters)
    blocks = sorted(blocks, key=lambda b: (order.index(b.chapter) if b.chapter in order else len(order), _key(b),
                                           ORDER.index(b.kind)))
    out = [f"# {s('solutions.title')} {{#solutions}}\n", s("solutions.intro") + "\n"]
    last = None
    for b in blocks:
        if b.chapter != last:
            last = b.chapter
            out.append(f"## {chapters.get(b.chapter, b.chapter)} {{#solutions-{b.chapter.lower()} .unnumbered}}\n")
        what = s(f"kind.{b.kind}")
        mark = f" {b.stars}" if b.stars else ""
        head = (f"[]{{#{b.anchor}}}[[{s('solution.of', what=what, number=b.number)}](#{b.target}){{.pageref}}"
                f"{mark}.]{{latex-cmd=\"mhbsthead\"}}")
        out.append("```{=latex}\n\\mhbstskip\\mhbnoindentnext\n```\n")
        out.append(glue(head, b.text) + "\n")
    return "\n".join(out)


def answers(blocks: list[Block], chapter: str, s) -> str:
    """The answers of one chapter, by section, for the end of the chapter."""
    mine = [b for b in blocks if b.chapter == chapter]
    if not mine:
        return ""
    out = [f"## {s('answers.title')} {{#answers-{chapter.lower()} .unnumbered}}\n"]
    for b in sorted(mine, key=_key):
        head = (f"[]{{#{b.anchor}}}[[{s('answers.of', number=b.number)}](#{b.target}){{.pageref}}.]"
                "{latex-cmd=\"mhbsthead\"}")
        out.append("```{=latex}\n\\mhbstskip\\mhbnoindentnext\n```\n")
        out.append(glue(head, b.text) + "\n")
    return "\n".join(out)
