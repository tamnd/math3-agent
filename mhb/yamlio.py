"""yaml.safe_load with libyaml, the C reader of PyYAML, when PyYAML has it.

The first pass of a check reads about 17,000 YAML texts (the concepts, the references, the front matter of each
file, the registry), and the Python reader of PyYAML was about a third of the time of a check of one volume. The C
reader gives the same data: it makes the same events, and the constructor and the resolver of the types are the
Python ones of yaml.SafeLoader. A text that the C reader does not read goes to the Python reader, so an error is the
error of yaml.safe_load, with its words and its line.
"""

from __future__ import annotations

import yaml

_FAST = getattr(yaml, "CSafeLoader", None) if getattr(yaml, "__with_libyaml__", False) else None


def load(stream):
    """yaml.safe_load(stream): a str, bytes or an open file."""
    if _FAST is None:
        return yaml.safe_load(stream)
    text = stream if isinstance(stream, (str, bytes)) else stream.read()
    try:
        return yaml.load(text, Loader=_FAST)        # CSafeLoader: the safe loader in C
    except yaml.YAMLError:
        return yaml.safe_load(text)


class _Keys(_FAST or yaml.SafeLoader):
    """The loader of load_keys: it notes each key that a map has two times."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for k, _ in node.value:
            if isinstance(k, yaml.ScalarNode):
                if k.value in seen:
                    self.doubles.append((k.start_mark.line + 1, k.value))
                seen.add(k.value)
        return super().construct_mapping(node, deep)


def load_keys(text: str) -> tuple[object, list[tuple[int, str]]]:
    """load(text), and the line and the name of each key that a map of the text has two times. YAML keeps the last
    value of such a key and drops the first without a word (S003 of concepts/ and notation/registry.yaml)."""
    loader = _Keys(text)
    loader.doubles = []
    try:
        return loader.get_single_data(), loader.doubles
    except yaml.YAMLError:
        return yaml.safe_load(text), []
    finally:
        loader.dispose()
