"""The fixed words of the outputs, from mhb/i18n/<lang>/strings.yaml.

Each message is a string in a small subset of the ICU MessageFormat: placeholders `{n}`, and `plural` and `select`
forms such as `{n, plural, one {# exercise} other {# exercises}}`, where `#` stands for the number. A language file
needs only the messages that it changes; the others come from English. A handbook can add or change messages in its
own `i18n/<lang>/strings.yaml`.
"""

from __future__ import annotations

import os
import re

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


class MessageError(ValueError):
    pass


def _parse(msg: str, i: int = 0, end: str = "") -> tuple[list, int]:
    """Parse a message into parts: text, ("arg", name), ("plural"|"select", name, {key: parts}), ("hash",)."""
    parts: list = []
    buf = []
    while i < len(msg):
        c = msg[i]
        if c == "}" and end == "}":
            break
        if c == "#" and end == "}":
            if buf:
                parts.append("".join(buf))
                buf = []
            parts.append(("hash",))
            i += 1
            continue
        if c == "{":
            if buf:
                parts.append("".join(buf))
                buf = []
            j = msg.find("}", i)
            k = msg.find("{", i + 1)
            if j < 0:
                raise MessageError(f"no closing brace in {msg!r}")
            if k < 0 or j < k:   # a plain placeholder
                name = msg[i + 1:j].strip()
                if "," in name:
                    raise MessageError(f"a form without cases in {msg!r}")
                parts.append(("arg", name))
                i = j + 1
                continue
            head = msg[i + 1:k].split(",")
            if len(head) != 3 or head[1].strip() not in ("plural", "select"):
                raise MessageError(f"only plural and select forms are known: {msg!r}")
            name, form = head[0].strip(), head[1].strip()
            cases: dict[str, list] = {}
            key = head[2].strip()
            i = k
            while True:
                if msg[i] != "{":
                    raise MessageError(f"a case without braces in {msg!r}")
                body, i = _parse(msg, i + 1, "}")
                cases[key] = body
                i += 1
                rest = msg[i:]
                stripped = rest.lstrip()
                if stripped.startswith("}"):
                    i += len(rest) - len(stripped) + 1
                    break
                sp = stripped.find("{")
                if sp < 0:
                    raise MessageError(f"no closing brace in {msg!r}")
                key = stripped[:sp].strip()
                i += len(rest) - len(stripped) + sp
            if "other" not in cases:
                raise MessageError(f"a {form} form needs the case other: {msg!r}")
            parts.append((form, name, cases))
            continue
        buf.append(c)
        i += 1
    if buf:
        parts.append("".join(buf))
    return parts, i


def _plural_one_other(n) -> str:
    return "one" if n == 1 else "other"


def _plural_other(n) -> str:
    return "other"


# the plural rules of the languages, by the name that i18n/languages.yaml gives them (from Unicode CLDR): English
# has "one" and "other"; Vietnamese, Chinese and Japanese have only "other"
PLURAL = {"one-other": _plural_one_other, "other": _plural_other}


def _render(parts: list, args: dict, plural, num=None) -> str:
    out = []
    for p in parts:
        if isinstance(p, str):
            out.append(p)
        elif p[0] == "hash":
            out.append(str(num))
        elif p[0] == "arg":
            if p[1] not in args:
                raise MessageError(f"no value for {{{p[1]}}}")
            out.append(str(args[p[1]]))
        else:
            v = args.get(p[1])
            if p[0] == "plural":
                case = p[2].get(f"={v}") or p[2].get(plural(v)) or p[2]["other"]
                out.append(_render(case, args, plural, v))
            else:
                out.append(_render(p[2].get(str(v), p[2]["other"]), args, plural, num))
    return "".join(out)


def check_message(msg: str) -> str:
    """An empty string when the message parses, else the reason."""
    try:
        _parse(msg)
    except MessageError as e:
        return str(e)
    return ""


def names(msg: str) -> set[str]:
    """The names of the values that a message uses, as {"volume", "section"} for "{volume} §{section}"."""
    def walk(parts):
        for p in parts:
            if isinstance(p, tuple) and p[0] == "arg":
                yield p[1]
            elif isinstance(p, tuple) and p[0] in ("plural", "select"):
                yield p[1]
                for case in p[2].values():
                    yield from walk(case)
    return set(walk(_parse(msg)[0]))


_ACCENTS = str.maketrans("aeiouyAEIOUYcnsz", "àéîöûýÀÉÎÖÛÝçñšž")


def pseudo(msg: str) -> str:
    """The message in a fake language for the tests: each vowel of the text doubled and each letter with an accent,
    so that the text is longer and no English word is left. The values and the forms stay as they are. A word of the
    output that is still English after a build in this language comes from the code or the templates, not from
    strings.yaml."""
    def text(t: str) -> str:
        return re.sub(r"[aeiouAEIOU]", lambda m: m.group(0) * 2, t).translate(_ACCENTS)

    def out(parts) -> str:
        res = []
        for p in parts:
            if isinstance(p, str):
                res.append(text(p))
            elif p[0] == "hash":
                res.append("#")
            elif p[0] == "arg":
                res.append("{" + p[1] + "}")
            else:
                cases = " ".join(f"{k} {{{out(v)}}}" for k, v in p[2].items())
                res.append(f"{{{p[1]}, {p[0]}, {cases}}}")
        return "".join(res)
    return out(_parse(msg)[0])


def load_file(path: str) -> dict[str, str]:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {str(k): str(v) for k, v in data.items()}


class Strings:
    """The messages of one language: English, then the language file of mhb, then the file of the handbook."""

    def __init__(self, lang: str = "en", root: str = "", base: str = ""):
        from .languages import language
        self.lang = lang
        base = base or os.path.join(HERE, "i18n")
        known = language(lang, root)
        folder = known.folder if known else lang.lower()
        self.plural = PLURAL.get(known.plural if known else "one-other", _plural_one_other)
        self.msgs = load_file(os.path.join(base, "en", "strings.yaml"))
        self.english = dict(self.msgs)
        if folder != "en":
            self.msgs.update(load_file(os.path.join(base, folder, "strings.yaml")))
        if root:
            self.msgs.update(load_file(os.path.join(root, "i18n", folder, "strings.yaml")))
        self._cache: dict[str, list] = {}

    def __call__(self, key: str, **args) -> str:
        if key not in self.msgs:
            raise KeyError(f"no message {key!r} in strings.yaml")
        parts = self._cache.get(key)
        if parts is None:
            parts = self._cache[key] = _parse(self.msgs[key])[0]
        return _render(parts, args, self.plural)

    def missing(self) -> list[str]:
        """The English messages that the language does not translate."""
        return [k for k in self.english if self.msgs.get(k) == self.english[k] and self.lang != "en"]
