"""The fixed words of the outputs, from mhb/i18n/<lang>/strings.yaml.

Each message is a string in a small subset of the ICU MessageFormat: placeholders `{n}`, and `plural` and `select`
forms such as `{n, plural, one {# exercise} other {# exercises}}`, where `#` stands for the number. A language file
needs only the messages that it changes; the others come from English. A handbook can add or change messages in its
own `i18n/<lang>/strings.yaml`.
"""

from __future__ import annotations

import os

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


def _plural_en(n) -> str:
    return "one" if n == 1 else "other"


PLURAL = {"en": _plural_en}


def _render(parts: list, args: dict, lang: str, num=None) -> str:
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
                cat = PLURAL.get(lang, _plural_en)(v)
                case = p[2].get(f"={v}") or p[2].get(cat) or p[2]["other"]
                out.append(_render(case, args, lang, v))
            else:
                out.append(_render(p[2].get(str(v), p[2]["other"]), args, lang, num))
    return "".join(out)


def check_message(msg: str) -> str:
    """An empty string when the message parses, else the reason."""
    try:
        _parse(msg)
    except MessageError as e:
        return str(e)
    return ""


def load_file(path: str) -> dict[str, str]:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {str(k): str(v) for k, v in data.items()}


class Strings:
    """The messages of one language: English, then the language file of mhb, then the file of the handbook."""

    def __init__(self, lang: str = "en", root: str = "", base: str = ""):
        self.lang = lang
        base = base or os.path.join(HERE, "i18n")
        folder = lang.lower()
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
        return _render(parts, args, self.lang)

    def missing(self) -> list[str]:
        """The English messages that the language does not translate."""
        return [k for k in self.english if self.msgs.get(k) == self.english[k] and self.lang != "en"]
