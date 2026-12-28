"""A long bold term in Vietnamese goes in the index: a term of the concept registry, or bold inside a concept reference,
at any length, and other bold up to ten words. English keeps its six."""

from conftest import translate

from mhb import index
from mhb.book import Book

PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"
HOME = "Y1/01-small-numbers/02-pairs"

LONG_VI = "quy tắc đếm các cặp có thứ tự của hai tập hữu hạn"      # 11 words
LONG_EN = "rule that counts the ordered pairs of two finite sets"     # 9 words
NINE = "số cách chọn một phần tử của mỗi tập"                          # 9 words, not in the registry
ELEVEN = "số cách chọn một phần tử của mỗi tập hữu hạn đã cho"        # 11 words, not in the registry

CONCEPTS = f"""
    - id: set
      term: {{en: set}}
      forms: {{en: [sets]}}
      home: Y1/01-small-numbers/01-sets
    - id: pair-rule
      term: {{en: {LONG_EN}, vi: {LONG_VI}}}
      home: {HOME}
"""


def page(body: str) -> str:
    return f"---\ntitle: Pairs\n---\n\n{body}\n"


def terms(root: str, lang: str | None = None) -> list[str]:
    book = Book(root, lang) if lang else Book(root)
    _, _, conv = book.markdown(book.volume("Y1"))
    return [p.text for p in conv.index if p.kind == "term" and p.section == "1.2"]


def vietnamese(handbook, body: str) -> str:
    root = handbook({PAIRS: page("Pairs."), "concepts/Y.yaml": CONCEPTS})
    (p,) = translate(root, "02-pairs.md", "Y1")
    text = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(text.replace("\nPairs.\n", f"\n{body}\n"))
    return root


def test_is_term_takes_a_limit_and_the_known_terms():
    six = "alpha beta gamma delta eta theta"
    assert index.is_term(six) and not index.is_term(six + " iota")
    assert index.is_term(six + " iota", 10) and not index.is_term(ELEVEN, 10)
    assert index.is_term(ELEVEN, 10, lambda t: t == ELEVEN) and not index.is_term(ELEVEN, 10, lambda t: False)
    assert not index.is_term(ELEVEN + ".", 10, lambda t: True)       # a sentence stays out at any length


def test_hits_take_bold_in_a_concept_reference_at_any_length():
    ln = f"Đây là [[set|**{ELEVEN}**]] và **{ELEVEN}**."
    spans = [(ln.index("[["), ln.index("]]") + 2)]
    assert [h.text for h in index.hits(ln, 10, None, spans)] == [ELEVEN]
    assert index.hits(ln, 10) == [] and index.hits(ln) == []


def test_a_long_term_of_the_registry_goes_in_the_vietnamese_index(handbook):
    root = vietnamese(handbook, f"Ta gọi đây là **{LONG_VI}**.")
    assert terms(root, "vi") == [LONG_VI]


def test_other_vietnamese_bold_goes_in_up_to_ten_words(handbook):
    root = vietnamese(handbook, f"Có **{NINE}**, nhưng **{ELEVEN}** thì không.")
    assert terms(root, "vi") == [NINE]


def test_vietnamese_bold_in_a_concept_reference_goes_in_at_any_length(handbook):
    root = vietnamese(handbook, f"Mỗi phần tử của [[set|**{ELEVEN}**]] được đếm.")
    assert terms(root, "vi") == [ELEVEN]


def test_english_keeps_six_words(handbook):
    six = "rule that counts the ordered pairs"
    root = handbook({PAIRS: page(f"We call it the **{LONG_EN}**, and **{six}** too, and [[set|**{LONG_EN}**]]."),
                     "concepts/Y.yaml": CONCEPTS})
    assert terms(root) == [six]
