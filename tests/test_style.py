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
