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
