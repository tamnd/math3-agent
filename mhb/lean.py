"""The Lean checks of `mhb check` (L001 to L006), from lean/book.json, EDITION and the text.

A volume has Lean when its volume.yaml gives `lean_lib`. A tie is an entry of lean/book.json with the label of a
block; an entry with `deprecated: true` is no tie. The checks:

- L001: in a volume with Lean, each definition, theorem, proposition, lemma and corollary has a tie, or the
  attribute lean="none: <reason>" with a reason, but not both. A statement with neither is a warning, because the
  text does not wait for Lean: a Lean follower adds the tie later. An empty reason, or a tie and a reason, is a fault.
- L002 (fault): each entry of book.json whose volume is in the series names a label of the book, of a matching kind,
  in that volume. A definition takes a definition, an inductive type, a structure, an instance or a `def ... : Prop`;
  a theorem, proposition, lemma or corollary takes a theorem or a `def ... : Prop`; an algorithm takes a definition or
  a theorem; an exercise takes an exercise or a solution. An entry whose label is not in the book is only a warning
  (Lean is ahead of the text, or the label was renamed); a label of another volume or of the wrong kind is a fault.
- L003 (fault): at the elementary, middle, high and undergraduate levels, each tie is complete, has no `sorry`, and
  uses no axioms beyond propext, Classical.choice and Quot.sound; and a theorem, proposition, lemma or corollary has a
  proof, not only a `def ... : Prop`. The stubs of the library Exercises, which hold `sorry` on purpose, are exempt.
- L004 (warning): at the graduate and research levels, a theorem, proposition, lemma or corollary whose tie is only a
  `def ... : Prop`, with no theorem that proves it.
- L005: book.json comes from the commit that EDITION pins, with the same Lean and Mathlib. A pin that is still
  `pending` gives one warning; a pin that differs is a fault; `dirty: true` is a fault.
- L006: each ::: lean box names a tied label (fault). At each level but elementary, where the reader sees no Lean,
  a section (one file) that has tied formal statements has at least one box (warning, one for the section), as
  docs/writing.md, section 6, asks for "at most one box for each section". A box under every tie is fine too. The
  appendix "How to read Lean" is not checked yet.
"""

from __future__ import annotations

import os
import re

from .diag import Diags
from .md import TIED

STANDARD_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
PROOF_LEVELS = ("elementary", "middle", "high", "undergraduate")   # every tie has a complete proof (L003)
STATED_LEVELS = ("graduate", "research")                           # a tie may be a statement only (L004)
STATEMENTS = ("theorem", "proposition", "lemma", "corollary")       # the formal kinds that a proof can settle
BOOK_JSON = "lean/book.json"

_DEFINITIONS = {"definition", "inductive", "structure", "instance", "opaque", "statement"}
MATCH = {   # the kind of a block: the kinds of Lean declaration that may carry its label
    "definition": _DEFINITIONS,
    **{k: {"theorem", "statement"} for k in STATEMENTS},
    "algorithm": {"definition", "inductive", "structure", "opaque", "theorem", "statement"},
    "exercise": {"exercise", "solution"},
}
_PIN = re.compile(r"^([a-z_]+):\s*(\S*)")


def entries(book) -> list[dict]:
    data = book.lean_file or {}
    decls = data.get("decls") or []
    return [d for d in decls if isinstance(d, dict) and d.get("label")]


def ties(book) -> dict[str, list[dict]]:
    """The entries of book.json that are not deprecated, by label."""
    out: dict[str, list[dict]] = {}
    for d in entries(book):
        if not d.get("deprecated"):
            out.setdefault(str(d["label"]), []).append(d)
    return out


def _stated_only(label_ties: list[dict], proven: set[str]) -> bool:
    """Each tie of the label is a `def ... : Prop`, and no theorem proves one of them."""
    return all(d.get("kind") == "statement" and d.get("name") not in proven for d in label_ties)


def _entry_lines(root: str, n: int) -> list[int]:
    """The line in book.json of each entry, in order, from its "label" key; all 1 when the count differs."""
    try:
        text = open(os.path.join(root, BOOK_JSON), encoding="utf-8").read()
    except OSError:
        return [1] * n
    lines = [i for i, ln in enumerate(text.split("\n"), 1) if re.search(r'"label"\s*:', ln)]
    return lines if len(lines) == n else [1] * n


def _key_line(root: str, rel: str, key: str) -> int:
    try:
        for i, ln in enumerate(open(os.path.join(root, rel), encoding="utf-8"), 1):
            if re.match(rf'\s*"?{key}"?\s*:', ln):
                return i
    except OSError:
        pass
    return 1


def check_volume(book, v, conv, diags: Diags):
    """L001, L003, L004 and L006 for the volume v, from what the converter read."""
    tied = ties(book)
    labels = book.state.labels
    for label, path, line in conv.boxes:
        if label in labels and label.split(":")[0] in TIED and label not in tied:   # else R001 or R002
            diags.fault(path, line, 1, "L006", f"the lean box names {label}, which has no tie in {BOOK_JSON}",
                        f'tie it with @[book "{label}"] in math3-lean, or remove the box')
    if not v.lean_lib:
        return
    proven = {str(d.get("proves")) for ds in tied.values() for d in ds if d.get("proves")}
    every = {str(d["label"]) for d in entries(book)}
    boxed_in = {path for _, path, _ in conv.boxes}   # the files (sections) that have a box
    tied_in: dict[str, list] = {}                     # file: its tied formal statements
    for f in conv.formal:
        t = tied.get(f.label, []) if f.label else []
        reason = f.lean
        what = f"the {f.kind} {f.label}" if f.label else f"a {f.kind} with no label"
        # L001: a tie or a reason, not both
        if reason is not None:
            if not reason.startswith("none:") or not reason[5:].strip():
                diags.fault(f.path, f.line, 1, "L001", f'{what} has lean="{reason}"; a statement takes only '
                            'lean="none: <reason>", with a reason', "write the reason after none:")
            elif t:
                diags.fault(f.path, f.line, 1, "L001", f'{what} has a tie in {BOOK_JSON} and lean="none: ..."',
                            "drop the attribute, or the tie in math3-lean")
        elif not t:
            gone = " (its only tie is deprecated)" if f.label in every else ""
            diags.warn(f.path, f.line, 1, "L001", f'{what} has no tie in {BOOK_JSON}{gone} and no '
                       'lean="none: <reason>"', "the Lean follower adds the tie later" + (
                           f' (@[book "{f.label}"] in math3-lean), or give the reason' if f.label
                           else "; give it a label, or the reason"))
        if not t:
            continue
        # L003 and L004: a proof, or only a statement
        if f.kind in STATEMENTS and _stated_only(t, proven):
            if v.level in PROOF_LEVELS:
                diags.fault(f.path, f.line, 1, "L003", f"{f.label} has only a statement in Lean (def ... : Prop) "
                            f"and no proof; the {v.level} level needs a complete proof")
            elif v.level in STATED_LEVELS:
                diags.warn(f.path, f.line, 1, "L004", f"{f.label} has only a statement in Lean (def ... : Prop), "
                           "with no proof yet")
        tied_in.setdefault(f.path, []).append(f)
    # L006: a section (one file) with tied statements has at least one box, above the elementary level
    if v.level != "elementary":
        for path, fs in tied_in.items():
            if path not in boxed_in:
                names = ", ".join(f.label for f in fs)
                diags.warn(path, fs[0].line, 1, "L006", f"the section has {len(fs)} tied formal "
                           f"statement{'s' if len(fs) > 1 else ''} ({names}) but no ::: lean box",
                           f"write ::: lean {fs[0].label} after a main result of the section")
    if v.level not in PROOF_LEVELS:
        return
    # L003: each tie of a label of the volume is complete and uses only the standard axioms
    for label, t in tied.items():
        lab = labels.get(label)
        if lab is None or lab.volume != v.code:
            continue
        for d in t:
            if d.get("kind") == "exercise":   # a stub of the library Exercises holds sorry on purpose
                continue
            name = d.get("name", "")
            axioms = [str(a) for a in d.get("axioms") or []]
            if d.get("sorry") or d.get("complete") is False or "sorryAx" in axioms or d.get("status") == "sorry":
                diags.fault(lab.path, lab.line, 1, "L003", f"the tie {name} of {label} is not complete: it has "
                            f"sorry, and the {v.level} level needs a complete proof")
            extra = sorted(set(axioms) - STANDARD_AXIOMS - {"sorryAx"})
            if extra:
                diags.fault(lab.path, lab.line, 1, "L003", f"the tie {name} of {label} uses the axioms "
                            f"{', '.join(extra)}; only {', '.join(sorted(STANDARD_AXIOMS))} are allowed")


def check_ties(book, codes: list[str] | None, diags: Diags):
    """L002: each entry of book.json of a volume of the series (of `codes`, when given) names a label of a matching
    kind in that volume."""
    series = {v.code for v in book.volumes}
    all_entries = entries(book)
    if not all_entries:
        return
    lines = _entry_lines(book.root, len((book.lean_file or {}).get("decls") or []))
    decls = (book.lean_file or {}).get("decls") or []
    for d, line in zip(decls, lines, strict=False):
        if not isinstance(d, dict) or not d.get("label"):
            continue
        vol = d.get("volume")
        if vol not in series or d.get("deprecated") or (codes is not None and vol not in codes):
            continue
        label, kind, name = str(d["label"]), str(d.get("kind", "")), d.get("name", "")
        lab = book.state.labels.get(label)
        if lab is None:
            diags.warn(BOOK_JSON, line, 1, "L002", f"{name} is tied to {label}, which is no label of the book",
                       "write the text with the label, or fix the label in math3-lean, or deprecate the declaration")
            continue
        if lab.volume != vol:
            diags.fault(BOOK_JSON, line, 1, "L002", f"{name} of the volume {vol} is tied to {label}, which is in "
                        f"{lab.volume}")
        allowed = MATCH.get(lab.kind)
        if allowed is None:
            diags.fault(BOOK_JSON, line, 1, "L002", f"{name} is tied to {label}, a {lab.kind}, which takes no tie")
        elif kind not in allowed:
            diags.fault(BOOK_JSON, line, 1, "L002", f"{name} is a Lean {kind or 'declaration of no kind'}, but "
                        f"{label} is a {lab.kind} ({lab.path}:{lab.line})",
                        f"a {lab.kind} takes a Lean {' or '.join(sorted(allowed))}")


def norm_toolchain(s: str) -> str:
    return s.strip().removeprefix("leanprover/lean4:").removeprefix("v")


def edition_pins(root: str) -> dict[str, tuple[str, int]] | None:
    """The keys of EDITION with their values and lines, or None when there is no EDITION. The file is read line by
    line, so that a commit hash stays a string."""
    p = os.path.join(root, "EDITION")
    if not os.path.exists(p):
        return None
    out = {}
    for i, ln in enumerate(open(p, encoding="utf-8").read().split("\n"), 1):
        m = _PIN.match(ln.split(" #")[0].strip())
        if m:
            out[m.group(1)] = (m.group(2).strip("\"'"), i)
    return out


def check_pin(book, diags: Diags):
    """L005: lean/book.json is clean and comes from the commit, the Lean and the Mathlib that EDITION pins."""
    data = book.lean_file
    if data is None:
        lean = [v for v in book.volumes if v.lean_lib]
        if lean and not os.path.exists(os.path.join(book.root, BOOK_JSON)):
            diags.fault(lean[0].yaml_rel, 1, 1, "L005", f"{lean[0].code} has lean_lib, but there is no {BOOK_JSON}",
                        "copy book.json of the pinned commit of math3-lean")
        return
    if data.get("dirty") is True:
        diags.fault(BOOK_JSON, _key_line(book.root, BOOK_JSON, "dirty"), 1, "L005",
                    f"{BOOK_JSON} was exported from a math3-lean with changes that are not committed (dirty: true)",
                    "export it again from a clean checkout of the pinned commit")
    pins = edition_pins(book.root)
    if pins is None:
        return
    mathlib = data.get("mathlib")
    rev = str(mathlib.get("rev") or "") if isinstance(mathlib, dict) else str(mathlib or "")
    have = {
        "lean_commit": (str(data.get("commit") or ""), lambda e, b: bool(b) and (
            e.lower() == b.lower() or (len(e) >= 7 and b.lower().startswith(e.lower())))),
        "lean_toolchain": (str(data.get("toolchain") or ""), lambda e, b: norm_toolchain(e) == norm_toolchain(b)),
        "mathlib_tag": (rev, lambda e, b: e.removeprefix("v") == b.removeprefix("v")),
    }
    pending = []
    for key, (got, same) in have.items():
        want, line = pins.get(key, ("pending", 1))
        if not want or want == "pending":
            pending.append((key, line))
        elif not same(want, got):
            diags.fault("EDITION", line, 1, "L005", f"EDITION pins {key} {want}, but {BOOK_JSON} has "
                        f"{got or 'none'}", "copy book.json of the pinned commit, or move the pin")
    if pending:
        keys = [k for k, _ in pending]
        diags.warn("EDITION", pending[0][1], 1, "L005", f"EDITION does not pin math3-lean yet ({', '.join(keys)} "
                   f"{'is' if len(keys) == 1 else 'are'} pending), so {BOOK_JSON} is not compared with a pin",
                   "pin the commit, the Lean toolchain and the Mathlib tag of the copy")
