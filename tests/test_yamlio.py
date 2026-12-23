"""Tests of mhb/yamlio.py: the C reader of PyYAML gives the data and the errors of yaml.safe_load.

    uv run pytest tests/test_yamlio.py
"""

from __future__ import annotations

import io

import pytest
import yaml

from mhb import yamlio

TEXTS = [
    "",
    "title: Pairs\nlean: none\nweight: 3\nscale: 0.5\nready: yes\ndate: 2026-12-23\n",
    "- id: set\n  name: set\n  see: [element, 'subset']\n- id: map\n  name: \"map\"\n",
    "a: &x {b: 1, c: [1, 2]}\nd: *x\ne: null\nf: ~\ng: 'it''s'\n",
    "title: Đại số tuyến tính\nalt: “dàn” ở vô cực\n",
    "text: |\n  line one\n  line two\nfolded: >\n  a\n  b\n",
    "k: 0o17\nh: 0x1f\nexp: 1e3\ninf: .inf\nn: .nan\ntime: 12:30\n",
]


@pytest.mark.parametrize("text", TEXTS)
def test_the_data_is_the_data_of_safe_load(text):
    want = yaml.safe_load(text)
    got = yamlio.load(text)
    assert repr(got) == repr(want)      # repr: nan is no nan
    assert repr(yamlio.load(text.encode())) == repr(want)
    assert repr(yamlio.load(io.StringIO(text))) == repr(want)


@pytest.mark.parametrize("text", ["a: [1, 2\n", "a: b: c\n", "- a\nb: c\n", "a: 'x\n", "a:\n\t- b\n"])
def test_an_error_is_the_error_of_safe_load(text):
    with pytest.raises(yaml.YAMLError) as want:
        yaml.safe_load(text)
    with pytest.raises(yaml.YAMLError) as got:
        yamlio.load(text)
    assert type(got.value) is type(want.value)
    assert str(got.value) == str(want.value)


def test_no_tag_of_python_is_read():
    with pytest.raises(yaml.YAMLError):
        yamlio.load("a: !!python/object/apply:os.system ['true']\n")


def test_the_keys_of_a_map_two_times():
    data, doubles = yamlio.load_keys("- id: a\n  term: {en: x, vi: y, vi: z}\n  term: w\n- id: b\n  id: c\n")
    assert data == yaml.safe_load("- id: a\n  term: w\n- id: c\n")
    assert sorted(doubles) == [(2, "vi"), (3, "term"), (5, "id")]
    assert yamlio.load_keys("a: 1\nb: 2\n") == ({"a": 1, "b": 2}, [])
