"""The rules of `mhb check`: the code, the level and the meaning of each rule, in one place.

`mhb rules` prints this list as the tables of docs/quality.md of the handbook, section 1. `mhb rules --check
docs/quality.md` tells whether the tables of the file are the tables of this list, and `mhb check` gives the warning
S010 when they differ. A test of math3-agent keeps this list and the codes of the checks the same: each code that a
check gives is in the list, and each rule of the list that is not `planned` is a code that a check gives.

The level is the level of the diagnostic: fault, warning, or listed (a fault does not let the check pass; a warning
and a listed item do). "planned" is a rule of the handbook that mhb does not check yet.
"""

from __future__ import annotations

import dataclasses
import os
import sys

FAULT, WARNING, LISTED, PLANNED = "fault", "warning", "listed", "planned"


@dataclasses.dataclass(frozen=True)
class Rule:
    code: str
    level: str      # fault, warning, listed or planned; "fault, warning" when the rule gives both
    meaning: str    # one line of plain English


FAMILIES = (
    ("S", "Structure"),
    ("R", "Labels and references"),
    ("C", "Concepts and notation"),
    ("L", "Lean"),
    ("E", "Exercises"),
    ("F", "Figures"),
    ("W", "Style"),
    ("B", "Budgets"),
    ("I", "Translations"),
    ("P", "The web reader"),
    ("X", "Code listings"),
)

RULES = (
    Rule("S001", FAULT, "Each volume, chapter and section file exists as `series.yaml`, `volume.yaml` and "
         "`chapter.yaml` list it, and nothing else is in content/"),
    Rule("S002", FAULT, "Each chapter has the parts of its anatomy ([writing.md](writing.md), section 3); the opening "
         "has a figure, then the list of goals"),
    Rule("S003", FAULT, "The front matter and the YAML files (volumes, chapters, concepts, notation, languages, "
         "`lean/book.json`) parse and match their schemas"),
    Rule("S004", FAULT, "Only the Markdown forms of [content-format.md](content-format.md): no raw HTML or LaTeX, no "
         "footnote, no image, no page break, and each block is known and closed"),
    Rule("S005", FAULT, "One paragraph is one line; no tab, no trailing space, and a final newline"),
    Rule("S006", FAULT, "Each `$` opens or closes inline math as pandoc reads it, so that the page prints no "
         "dollar sign"),
    Rule("S007", FAULT, "No curly quote in the braces of pandoc attributes, as `{.idx sub=“...”}`, which pandoc "
         "prints as text"),
    Rule("S008", FAULT, "solutions.md has nothing outside its solution, hint and answer blocks but headings and "
         "comments, because the build drops it"),
    Rule("S009", PLANNED, "Math uses only the commands of the MathML table"),
    Rule("S010", WARNING, "The tables of the rules in docs/quality.md are the list of mhb (`mhb rules`)"),
    Rule("S011", FAULT, "No bare bar in the inline math of a row of a pipe table, which GitHub reads as the end of "
         "the cell: write `\\lvert` and `\\rvert`, or `\\mid`"),
    Rule("S012", FAULT, "Each fenced code block prints as code: a fence that ends a block has nothing after it, and "
         "no code block is inside display math or a figure"),
    Rule("S013", WARNING, "No TeX in a row of a pipe table outside `$...$` and code (a command, `x^2`, `x^{n}`, "
         "`F_p`), which the page prints as it is"),
    Rule("S014", WARNING, "A row of a pipe table in summary.md has no formula in words outside `$...$` and code: "
         "the name of a Greek letter or a sign `=`, `<`, `>`, `->` (names of the subject such as \"gamma function\" "
         "or \"beta numbers\" are right)"),
    Rule("S015", FAULT, "Each letter of the text has a font in the books, or LaTeX in mhb/fonts.py that draws it"),
    Rule("S016", FAULT, "A blank line stands before each list, heading, table and quote that follows a line of a "
         "paragraph or a display: with none, pandoc prints it as text of the paragraph"),
    Rule("S017", FAULT, "The numbers of an ordered list run on, as 1, 2, 3 or 4, 5, 6: pandoc counts from the first "
         "number and prints 1, 2, 3, 5 as 1, 2, 3, 4"),
    Rule("S018", FAULT, "No line, list item, quote or definition starts with a citation and a colon, as "
         "`- [@key, Section 3.1]: text`: pandoc reads it as a link reference definition, so the item prints empty"),
    Rule("S019", WARNING, "A `::: proof` block does not end in a hand-written end mark (`∎`, `$\\square$`, "
         "`\\qquad \\square $$`): mhb puts one at the end of each proof block, so the page prints two"),

    Rule("R001", FAULT, "Each label is unique in the book and has the prefix of its kind"),
    Rule("R002", FAULT, "Each `@label` exists, and a solution, a hint or an answer names an exercise or a check"),
    Rule("R003", FAULT, "A released label is not removed (the list of released labels is in "
         "`.mhb/labels-released.txt`)"),
    Rule("R004", WARNING, "Each figure is referenced in the text before it appears"),
    Rule("R005", "fault, warning", "Each citation key exists in `refs/` (fault); each record is cited (warning)"),
    Rule("R006", "fault, warning", "Each record of `refs/` parses and has the name of its file (fault), and has a "
         "title, a year, the authors, a way to find the work and only the fields of the schema (warning)"),
    Rule("R010", WARNING, "In a draft volume, an `@label` that names no label yet: an open reference"),
    Rule("R011", WARNING, "No kind word right before a reference that prints it again, as \"Theorem @thm:x\""),
    Rule("R012", WARNING, "No other noun of a numbered thing right before a reference, as \"Weyl's theorem @cor:x\", "
         "which prints \"Weyl's theorem Corollary 8.2\": put the reference in parentheses"),
    Rule("R013", FAULT, "No reference with a capital in its kind, as `@Thm:x`: it is no reference, and the page and "
         "the book print it as it is (code and formulas are left out)"),

    Rule("C001", FAULT, "Each bold term is the term of a concept whose home is that section"),
    Rule("C002", "fault, warning", "Each concept homed in a volume has its bold term at its home and is in the "
         "`concepts` of its chapter; a home that is not written yet is a warning"),
    Rule("C003", FAULT, "Each `[[...]]` names a concept of the registry by its id, so that it does not print as "
         "written; no concept is used with `[[...]]` before its home in the same volume, unless marked forward; a "
         "prerequisite volume counts as read first wherever it stands in series.yaml"),
    Rule("C004", PLANNED, "The prerequisites of a chapter in the text match the concept graph"),
    Rule("C005", FAULT, "The concept graph has no cycle, and each prerequisite concept exists"),
    Rule("C006", FAULT, "A volume uses only concepts from itself and its prerequisite volumes (forward references "
         "excepted), and no reference names a Link section"),
    Rule("C007", "fault, warning", "Each symbol in the symbol table of a chapter is in the notation registry, and each "
         "new symbol of the chapter is in its table (fault); a symbol of the registry has a macro (warning)"),
    Rule("C008", FAULT, "A symbol is not used with two meanings in one scope (from the registry)"),
    Rule("C009", LISTED, "Open promises: forward references to concepts with no home"),

    Rule("L001", "fault, warning", "Each formal statement has a tie in `book.json` or a reason `lean=\"none: ...\"`: "
         "a warning when there is neither, a fault for an empty reason or for a tie and a reason"),
    Rule("L002", "fault, warning", "Each tie names a label of a matching kind in its volume: a warning when the label "
         "does not exist, a fault for the wrong kind or volume"),
    Rule("L003", FAULT, "At the school and undergraduate levels, each tied declaration has a complete proof and "
         "only the three standard axioms"),
    Rule("L004", WARNING, "At the graduate and research levels, a statement-only tie (`def ... : Prop`)"),
    Rule("L005", "fault, warning", "`lean/book.json` is clean and comes from the commit pinned in `EDITION`, with the "
         "same Lean and Mathlib; a pin that is still pending is a warning"),
    Rule("L006", "fault, warning", "Each Lean box names a tied label (fault); a section with tied formal statements "
         "has a box, at each level but elementary (warning)"),

    Rule("E001", PLANNED, "Each chapter has at least 15 exercises, at least 3 at each of the levels 1 to 3"),
    Rule("E002", FAULT, "An exercise has at most one solution and at most one hint"),
    Rule("E003", PLANNED, "No answer inside the text of an exercise"),
    Rule("E004", PLANNED, "Each Lean exercise has its statement in the library `Exercises` and its solution in "
         "`Solutions` of math3-lean"),
    Rule("E005", PLANNED, "Each level 1 and 2 exercise has a solution; each level 3 has a solution or a hint; each "
         "level 4 has a source"),

    Rule("F001", FAULT, "Each `fig=` names a figure program that exists"),
    Rule("F002", PLANNED, "Each figure program is used in the text"),
    Rule("F003", "fault, warning", "The picture beside each figure program comes from the program as it is now; a "
         "picture with no record of its program is a warning"),
    Rule("F004", PLANNED, "Figures for each 1000 words of the chapter, against the target of the volume plan"),
    Rule("F005", PLANNED, "Text in a figure uses only symbols of the notation registry"),
    Rule("F006", WARNING, "Each SVG picture of a figure, in English or in a language, is at most 300 KB"),
    Rule("F007", WARNING, "A figure program takes its colours from the palette (no hex colour, no colour of "
         "xcolor), and a figure uses the accent or the series colours, not both"),
    Rule("F008", WARNING, "The record of each picture of a figure with a decorator, in English or in a language, has "
         "an alt text for readers who cannot see it"),

    Rule("W001", FAULT, "No em dash, no en dash, no ellipsis character"),
    Rule("W002", FAULT, "No word of the banned list"),
    Rule("W003", WARNING, "No sentence longer than 35 words"),
    Rule("W004", WARNING, "The passive voice in at most 25 percent of the sentences of a file"),
    Rule("W005", WARNING, "No word of the list of informal words (\"a lot\", \"kind of\", \"stuff\")"),
    Rule("W006", WARNING, "No word that the banned list bans in one sense only, used in that sense"),
    Rule("W007", PLANNED, "Spelling against a word list of US English plus the words of the registries"),
    Rule("W008", WARNING, "No subscript such as `S_4` in a box title outside `$...$` and backticks, because the PDF "
         "prints the underscore"),
    Rule("W009", FAULT, "No `--` or `---`, which pandoc prints as a dash, in the prose of a page outside code and "
         "math, or in a text field of `volume.yaml`, `chapter.yaml`, `refs/` or `concepts/`; no em or en dash in "
         "`refs/` or `concepts/`"),

    Rule("B001", "fault, warning", "Pages of a chapter against its budget: a warning at 10 percent over; a fault at 25 "
         "percent over, from the pages of a build"),
    Rule("B002", "fault, warning", "Pages of a volume against its budget, by the same rule"),

    Rule("I001", "fault, warning", "A translated file has the structure, the references and the front matter of its "
         "English file; a difference is a warning when the file is behind English"),
    Rule("I002", WARNING, "The bold term at the home of a concept is the term or a form of the language in the "
         "registry, and a concept reference has a term in the language"),
    Rule("I003", FAULT, "The strings of a language agree with the English strings"),
    Rule("I004", FAULT, "No word of the banned list of the language"),
    Rule("I005", FAULT, "The text of a translation is in Unicode NFC"),
    Rule("I006", WARNING, "Each label of a figure of a translated volume is in the sidecar of its program, and each "
         "entry of a sidecar is a label of its figures"),
    Rule("I007", FAULT, "Each name in the map `alt:` of a sidecar is a figure of its program, with its alt as text"),

    Rule("P001", FAULT, "The web reader makes the pages of each volume, in English and in each language of the site"),
    Rule("P002", FAULT, "The blurb of a volume in the plan (\"Why read it.\") is one the site can show: paired `$`, "
         "closed braces, TeX only inside `$...$`, and no dash"),
    Rule("P003", "fault, warning", "Each formula of the web reader renders with KaTeX as the site renders it; with no "
         "node, a letter that KaTeX does not know inside \\text is a warning"),

    Rule("X001", FAULT, "A Go listing names `file=` and `region=` of a file in `examples/`, and is a copy of that "
         "region"),
)

DOC = "docs/quality.md"
BEGIN = "<!-- mhb rules: begin. `mhb rules` writes this part; do not change it by hand. -->"
END = "<!-- mhb rules: end -->"


def by_code() -> dict[str, Rule]:
    return {r.code: r for r in RULES}


def markdown() -> str:
    """The tables of the rules, one for each family, between the two marks."""
    out = [BEGIN]
    for letter, name in FAMILIES:
        rows = [r for r in RULES if r.code.startswith(letter)]
        out += ["", f"### {name} ({letter})", "", "| Code | Check | Level |", "| --- | --- | --- |"]
        out += [f"| {r.code} | {r.meaning} | {r.level} |" for r in rows]
    return "\n".join(out + ["", END])


def part(text: str) -> str | None:
    """The part of a file between the two marks, with the marks, or None."""
    i, j = text.find(BEGIN), text.find(END)
    return text[i:j + len(END)] if 0 <= i < j else None


def add_parser(sub, common) -> None:
    p = sub.add_parser("rules", parents=[common], help="print the table of the rules of mhb check")
    p.add_argument("--check", default="", metavar="FILE", help="tell whether the tables of FILE (as docs/quality.md "
                   "of the handbook) are the tables of mhb; exit 1 when they differ")
    p.add_argument("--write", default="", metavar="FILE", help="write the tables into FILE, between the two marks")


def cmd_rules(args) -> int:
    want = markdown()
    path = args.check or args.write
    if not path:
        print(want)
        return 0
    if not os.path.isabs(path) and args.root:
        path = os.path.join(args.root, path)
    text = open(path, encoding="utf-8").read()
    have = part(text)
    if have is None:
        print(f"mhb: {path} has no part between the marks {BEGIN} and {END}", file=sys.stderr)
        return 1
    if args.write:
        if have != want:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text.replace(have, want))
            print(f"mhb: wrote the rules into {path}")
        return 0
    if have != want:
        print(f"mhb: the tables of {path} differ from the rules of mhb; run mhb rules --write {args.check}",
              file=sys.stderr)
        return 1
    print(f"mhb: the tables of {path} are the rules of mhb")
    return 0
