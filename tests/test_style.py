from mhb.style import check_text


def codes(text, markdown=True):
    return [(f.line, f.code) for f in check_text(text, markdown)]


def test_clean_text():
    assert codes("---\ntitle: A\n---\n\nOne line.\n\nAnother line.\n") == []


def test_dashes_and_ellipsis():
    assert codes("A \u2014 b.\nC \u2013 d\u2026\n", markdown=False) == [(1, "W001"), (2, "W001"), (2, "W001")]


def test_paragraph_on_two_lines():
    assert codes("One sentence\ncontinues here.\n") == [(1, "S005")]


def test_blocks_are_not_paragraphs():
    text = "Text.\n- item\n- item\n\n| a | b |\n| --- | --- |\n\n```text\nline\nline\n```\n"
    assert codes(text) == []


def test_tab_trailing_space_and_final_newline():
    assert codes("a\tb\nc \nd", markdown=False) == [(3, "S005"), (1, "S005"), (2, "S005")]


def test_page_break():
    assert codes("Text \\newpage more.\n") == [(1, "S004")]


def test_yaml_lines_may_follow_each_other():
    assert codes("a: 1\nb: 2\n", markdown=False) == []


def test_a_bare_subscript_in_a_box_title_is_a_warning():
    """W008: S_4 in a box title prints its underscore in the PDF; $S_4$, `le_of_lt` and a subscript in the text of
    the box pass."""
    from mhb import prose
    text = ("# Groups\n\n::: example exm:s4 (The group S_4 and GL_{2})\nThe group S_4 is here.\n:::\n\n"
            "::: lemma lem:x (The group $S_4$ and `le_of_lt`)\n:::\n\n```\n::: lemma lem:y (F_p)\n```\n")
    found = prose.box_subscripts(text)
    assert [(f.line, f.code) for f in found] == [(3, "W008"), (3, "W008")]
    assert "S_4" in found[0].message and "GL_{2}" in found[1].message
    assert "W008" in __import__("mhb.check", fromlist=["WARNINGS"]).WARNINGS


def dashes(text, markdown=True, em=False):
    from mhb.style import dash_faults
    return [(f.line, f.code) for f in dash_faults(text, markdown, em)]


def test_hyphens_that_print_as_a_dash():
    """W009: pandoc prints -- as an en dash and --- as an em dash, in the prose and in the front matter."""
    text = "---\ntitle: Codes--I\n---\n\nA range 1--2 and a break --- here.\n\nAll fine - here.\n"
    assert dashes(text) == [(2, "W009"), (5, "W009")]


def test_hyphens_in_code_math_comments_and_tables_are_no_dash():
    text = "\n".join(["Run `mhb check --no-web` and $a--b$ and $$x--y$$.", "<!-- mhb:allow W003 a -- b -->",
                      "<!-- a comment", "with -- inside -->", "| a | b |", "|---|:--:|", "---",
                      "```text", "a -- b", "```", "$$", "a--b", "$$", "[a link](https://x.org/a--b) {#sec-a--b}",
                      "An escaped \\-\\- pair.", ""])
    assert dashes(text) == []


def test_hyphens_after_a_comment_or_a_display_on_the_same_line():
    text = "<!-- a --> then a -- dash.\n$$\nx\n$$ and -- after.\n"
    assert dashes(text) == [(1, "W009"), (4, "W009")]


def test_hyphens_in_yaml_text_and_not_in_addresses():
    """The title of a work, "codes--I", prints with an en dash; an address or a home is not text."""
    text = ("key: kasami1968\ntitle: New generalizations of the Reed-Muller codes--I\nurl: https://x.org/a--b\n"
            "home: A1/01--x\nnote: >\n  pages 1--5\nurls:\n  - https://y.org/--\n")
    assert dashes(text, markdown=False) == [(2, "W009"), (6, "W009")]
    assert dashes("title: A \u2013 B\nnote: C \u2014 D\n", markdown=False) == []
    assert dashes("title: A \u2013 B\nnote: C \u2014 D\n", markdown=False, em=True) == [(1, "W009"), (2, "W009")]
