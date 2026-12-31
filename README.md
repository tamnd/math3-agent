# math3-agent

The tools of Math 3.0, a handbook of all of mathematics for self-learners. The text of the handbook is in tamnd/math3-handbook; this repository holds the program that checks that text and writes its volumes as PDF and EPUB files.

The program is `mhb`, a Python package. It reads the source format of the handbook (the folders, the YAML files and the Markdown forms), numbers the statements, resolves the cross references, checks the text, and writes a PDF through pandoc and Tectonic.

## Install

You need Python 3.14, [uv](https://docs.astral.sh/uv/), [pandoc](https://pandoc.org/) 3.x and [Tectonic](https://tectonic-typesetting.github.io/). The figures also use `pdfseparate` and `pdftocairo` from poppler.

```sh
git clone https://github.com/tamnd/math3-agent
cd math3-agent
uv sync
```

To use `mhb` in another folder, install it as a tool:

```sh
uv tool install --from git+https://github.com/tamnd/math3-agent mhb
```

## Usage

Each command works on one handbook. Give its folder with `--root`; without it, `mhb` takes `$MHB_ROOT`, else the nearest folder above the current one with an `EDITION` file, else the current folder. When `agent_version` in `EDITION` names another version than this `mhb`, the first line of the output is a warning, and the command still runs.

```sh
mhb check --root ../math3-handbook                 # all volumes
mhb check --volume A1 --format json                # one volume, as JSON
mhb build --volume A1                              # build/A1-linear-algebra-<version>.pdf and .epub
mhb build --volume A1 --formats tex                # only the LaTeX, in build/A1/
mhb build --volume all --jobs 6                     # the books that changed, six at a time (default: the cores less two)
mhb figs --volume A1                               # draw the figures into .cache/figs/A1/, and the pictures of each active language
mhb figs --volume A1 --lang en                     # only the English figures
mhb number --volume A1                             # list the labels with their numbers
mhb i18n status --lang vi --files                  # the state of the Vietnamese translation, file by file
mhb check --lang vi --volume S1                    # the checks of the Vietnamese files of S1
mhb build --volume S1 --lang vi                    # build/S1-numbers-<version>-vi.pdf and .epub
mhb figs --volume S23 --lang vi                    # draw the figures of S23 with the Vietnamese labels of i18n/vi/figs/
mhb pack --volume A1,F1                            # build/math-<date>.pack, the text as one file for learn3
mhb rules --check docs/quality.md                  # the table of the rules in docs/quality.md is the list of mhb
```

`mhb check` prints one line for each problem, in the form that editors read:

```text
content/A1-linear-algebra/02-systems/03-row-reduction.md:41:17: R002 fault: @thm:rank-nulity names no label
```

The exit code is 0 when there is no fault, 1 when a check or a build fails, and 2 for a wrong command line. `--format github` writes annotations for GitHub Actions.

The version in the file names comes from `git describe --tags` in the handbook, or 0.0.0 when it has no tag. The title page, the cover and the PDF metadata carry the series title "Math 3.0" and the author Duc-Tam Nguyen from `content/series.yaml`.

## What `mhb build` does

The build reads the whole series twice. The first pass collects every label of every volume, so that a reference from A2 to a theorem of A1 prints as "A1, Theorem 4.2". The author writes only the reference, `@thm:x`. When the text right before it names the same volume already, as `A1, @thm:x` or `(A1, @thm:x)`, the code prints once. In a translated page the locator of a citation, as `[@norris1997, Theorems 1.8.5 and 1.8.7]`, prints the words of the statement kinds in the language of the page, from `kind.*` of `strings.yaml`; other words, such as `pp.`, stay as written. The second pass writes the Markdown of the volume: the chapters with their numbered blocks, the answers to the checks at the end of each chapter, the works cited, and then the appendices Solutions, Notation and Index. Pandoc and `filters/mhb.lua` turn it into LaTeX for `tex/math3.sty`, and Tectonic runs until the cross references are stable. The EPUB uses the same Markdown with `web/book.css`.

A line that TeX cannot fit into the column runs past the right margin of the PDF, and TeX writes `Overfull \hbox (26.3pt too wide)` to its log. The build reads the log, and each box past the margin by 5 pt or more is a warning in the log of the build, with its kind (text, a display, a table or code) and its line in the Markdown source, as `52.1 pt display: content/Y1-counting/01-small-numbers/01-sets.md:12`. The build still passes. The list is in `report.json` as `overfull` of the volume, and it is kept with the book in the store, so a build that takes the book from there gives the same warning. The last line of the build counts these boxes in each volume. `scripts/overfull.py` lists them for a folder of built books, also the smaller ones.

A Go listing is a fence with the region of a file of `examples/`:

~~~md
```go file=examples/A1/mat/vec.go region=dot
// Dot returns the dot product u1*v1 + ... + un*vn.
...
```
~~~

Pandoc does not read such a fence as code, so mhb writes it as `{.go data-file="..." data-region="..."}`, and the PDF, the EPUB and the web reader all show a listing in colour with the name of its file over it in small grey type.

The look of a listing is in one place, `mhb/codestyle.py`. It gives each kind of token a colour of the book: keywords in the one blue (#1f4e8a, and #8db4e6 in the dark theme), comments in grey italic, strings in a dark grey, and the rest in the ink. No other file sets the colour of a token. From it mhb writes the pandoc theme for `--syntax-highlighting` (all three formats), the Tok macros of the PDF (`mhbcode.tex`, read by `tex/math3.sty`), and the CSS of the reader (`/read/code-<hash>.css`).

- PDF: DejaVu Sans Mono at 0.82 of the text, a little smaller than the text, with no frame and no tint. A line too long for the page breaks at a space, and the next line starts with a grey hook. A listing of at most 16 lines stays on one page (`LINES_KEPT`); a longer one can break across pages.
- EPUB: the system monospace font on a light tint. A long line wraps inside the page, with a hanging indent, so the code never runs off a phone screen.
- Web reader: the same colours, with the dark theme, on the code background of the site and with no border, at no less than 15 px. A long line scrolls inside the listing, never the page. The file name over a listing is a link to the file on GitHub, and the lines have no numbers or anchors, so a copy of the code is only the code.

A work of `refs/<key>.yaml` gives its fields as the docstring of `mhb/refs.py` lists them. `journal` (of an article) and `booktitle` (of a chapter in a book) are other names for `venue`, so the list of works cited prints them.

The figures are Python programs in `figs/<code>/`. Each one gives a TikZ picture or draws its own files, and the cache in `.cache/figs/` keeps a figure until its program, a helper that it imports, or the style changes. A new helper `_*.py` changes only the figures that import it. `mhb figs --rehash` writes the hash of mhb 0.2.17 into the records of the pictures that still have the hash of 0.2.16, which took all the helpers of the folder. `mhb check` gives one F003 warning for each volume that still has such a picture, because each run of `mhb figs` writes the record again and a writer of another volume finds it in the diff.

## What `mhb check` checks

Each problem has a code, a file and a line. A fault makes the check fail; a warning does not.

The list of the rules, with the code, the level and one line for each, is `mhb/rules.py`. `mhb rules` prints it as the tables of `docs/quality.md` of the handbook, `mhb rules --write docs/quality.md` writes the tables into that file, and `mhb rules --check docs/quality.md` exits with 1 when they differ; `mhb check` gives the warning S010 then. A test keeps the list and the codes of the checks the same.

| Codes | What they check |
| --- | --- |
| S001 to S008, S011, S012, S015 to S018 | The folders, the YAML fields, the anatomy of a chapter (index with a figure and goals, sections, notes, summary, exercises), and the text rules. S006 is a `$` that pandoc does not read as inline math, so the page prints the dollar sign: an opening `$` must have no space after it, a closing `$` no space before it and no digit after it. Code, display math and `\$` are not checked. S007 is a curly quote in the braces of pandoc attributes, as `{.idx sub=“...”}`, which pandoc prints as text. S008 is a line of solutions.md outside its solution, hint and answer blocks, which the build drops. S004 is also a `{#...}` that is no label (a label has lower-case letters, digits and hyphens after its kind, as `eq:nsqz-k`): after `$$`, as `$$ ... $$ {#eq:nsqz-K}`, which the page and the books printed as text (G16 in v0.1.74, with no fault from mhb 0.2.52), at the end of a heading, after the kind of a `:::` block, in the braces of a block, as `::: theorem {#thm:x}`, where the converter does not read it, or after a display in an `::: algorithm`, which has no number. S011 is a bare `|` in the inline math of a row of a pipe table, as `$A|z|^2$`: pandoc and mhb read the math as one piece, but GitHub ends the cell at the bar; the message gives the fix with `\lvert`, `\rvert` and `\mid`. S015 is a letter that no font of the books has, with its line and column; the check reads the table `mhb/letters.txt` and needs no TeX. S012 is a fence that prints no code block: a fence with text after it where mhb ends a block (pandoc does not end it there, so the rest of the page prints as code), and a code block inside display math or a figure. S016 is a list, a heading, a table or a quote directly under a line of a paragraph or a display with no blank line, which pandoc prints as text of the paragraph. S017 is an ordered list whose numbers do not run on, as 1, 2, 3, 5, which pandoc prints as 1, 2, 3, 4. S018 is a line, a list item, a quote or a definition whose text starts with a citation and a colon, as `- [@marker2002, Section 3.1]: text`: pandoc reads it as a link reference definition, so mhb 0.2.52 and older printed the item empty; the converter now escapes the colon, and the rule asks for the words first |
| S019 | A warning: a `::: proof` block whose last line ends in a hand-written end mark: `∎`, `□` or `■` after the text, inline math with the mark only, as `$\square$`, or a display that ends in one, as `\qquad \square $$`, also when the closing `$$` stands alone on the next line. The converter puts its own mark at the end of each proof block, so the page, the PDF and the EPUB printed two (F4, F7, D4, P3 and G14 of the handbook). A formula that uses `\Box` as an operator, and a proof written as an ordinary section outside a `::: proof` block, get no warning |
| W001 to W006 | Dashes and the ellipsis character, words on the banned list (the handbook's `style/banned.yaml` with `entries:`, else the list of mhb), sentences of more than 35 words, too many passive sentences, informal words, and words banned only in one sense (a warning). A phrase that an entry allows is not a hit: each phrase of its `allow` list, and each phrase in quotes in its `context` with the word and more words (`'simply connected' in topology is allowed`), with a space or a hyphen between the words |
| W008 | A warning: a box title with a subscript outside `$...$` and backticks, as `(The group S_4)`. The PDF prints the underscore; the title wants `$S_4$`, or `` `le_of_lt` `` for a name of code |
| W009 | A dash made of hyphens: `--` or `---` in the prose of a page (English or a translation) outside code, math, HTML comments, link targets and attributes, or in a text field of `volume.yaml`, `chapter.yaml`, the front matter, `refs/` or `concepts/`. Pandoc prints `--` as an en dash and `---` as an em dash, so W001 does not see them in the source. An em or en dash in `refs/` or `concepts/` is W009 too, since W001 reads only `content/` and `i18n/`. Write a hyphen for a range, and a comma, a colon or brackets for a break in a sentence |
| B001, B002 | The page budget of each chapter and volume: a warning at more than 10% over, a fault at more than 25% over in pages that come from a build (counted, or scaled from the last count) |
| C001 to C009 | The concepts: bold terms, their homes, `[[...]]` references, the order of the homes, prerequisites and Link sections, the symbols of the notation tables |
| I001 | With `--lang`: a translated file has the structure of its English file. The blocks, their kinds, labels and attributes, the headings with attributes, the display math and the code come in the same order, and each stretch of prose between them has the same cross references, citations and concept references. The front matter names its English file in `source` and has `source_hash`, `translator` and `reviewed_by`; a YAML file keeps every English key but `title`. A file below `i18n/<folder>/` that translates no English file is also a fault. When the translation is behind its English file (`source_hash` is not the hash of the English file now), a difference of the structure, of the references or of a kept key is a warning, so an English fix never breaks the check; a release leaves out a volume with such a file. A wrong `source` or a missing field stays a fault |
| I002 | With `--lang` (a warning): a bold term at a home is the term of the language in the concept registry (`term: vi:` in `concepts/<shelf>.yaml`), and a `[[id]]` with no text names a concept that has a term in the language |
| I003 | The strings of each language: each message parses and uses the values of the English message |
| I004, I005 | With `--lang`: a word of `i18n/<folder>/banned.yaml` (I004), and text that is not in Unicode NFC (I005) |
| I006 | With `--lang` (a warning): a label of a figure program with no entry in its file of labels `i18n/<folder>/figs/<code>/<name>.yaml`, or an entry for a label that the program does not have. The list is the work that is left for the translators of the figures. Also a picture of the language beside the program, `figs/<code>/<name>.<folder>.svg`, that is missing or drawn from another version of its program (the sha256 in its record, never the file times) |
| I007 | With `--lang`: a name in the map `alt:` of a file of labels that is no figure of its program, or whose alt is no text |
| R001 to R006 | Labels, references, citations, released labels, works cited nowhere, figures that come before the text refers to them, and the records of `refs/`. R006 is a fault for a record that is not YAML or whose `key` is not its file name, and a warning for a record with no title, year or authors, with no doi, url, isbn or publisher, or with a field that is not in the schema of `mhb/refs.py` (mhb does not print such a field) |
| R010 | A warning: an open reference, `@label` with no label yet, in a draft volume (a volume whose `volume.yaml` lists a chapter folder that does not exist yet). Writers write chapters in parallel, so a later chapter can come before the earlier chapter that defines what it cites. The PDF, the EPUB and the web reader print the kind and the words of the label, as "Theorem (limit algebra)" for `@thm:limit-algebra`, with names of people as names: "Theorem (Bolzano-Weierstrass)" for `@thm:bolzano-weierstrass`. The names come from a list in `mhb/md.py` and from the words with a capital in the English terms of `concepts/`. In a complete volume the same reference is the fault R002, and a label that a release had and that is gone is the fault R003 |
| R011 | A warning: a kind word right before a reference, as `Exercise @exr:x`, `Section @sec:x` or `Theorem @thm:x` (in Vietnamese `Bài tập @exr:x`, `Mục @sec:x`, `Định lý @thm:x`). The reference prints its kind word itself, so the page reads "Exercise Exercise 6.3". The plural (`Theorems @thm:a and @thm:b`) and a word in lower case count too. An equation prints only its number, so `Equation @eq:x` is correct |
| R012 | A warning: another noun of a numbered thing right before a reference, as `Weyl's theorem @cor:man-weyl`, which prints "Weyl's theorem Corollary 8.2". The nouns are theorem, lemma, proposition, corollary, definition, figure, section and chapter with their plurals, and in Vietnamese định lý, bổ đề, mệnh đề, hệ quả, định nghĩa, hình, mục and chương. Put the reference in parentheses, `Weyl's theorem (@cor:man-weyl)`, or leave out the noun. A reference in parentheses or brackets, an equation, which prints only its number, and a word that ends in such a syllable (mô hình, danh mục) give no warning. When the noun is the kind word of the reference itself, the warning is R011 alone |
| R013 | A reference with a capital in its kind, as `@Thm:x` or `@Def:x`. The kind of a label is lower case (`@thm:x`), so this is no reference: the page and the book print "@Thm:x" as it is, and before mhb 0.2.50 the check said nothing. The fault is in the text of the pages and in the captions of the figures, in English and in each language, and not in code or formulas. Write the kind in lower case |
| F006 | A warning: an SVG picture of a figure in `figs/<code>/`, English or a language (`<name>.vi.svg`), over 300 KB, with its size. The reader and the EPUB carry each picture as it is |
| F007 | A warning: a figure program, or a helper of its folder, that writes a colour as hex (`"#1D4ED8"`, with the palette name or tint of the same colour as the hint) or gives an xcolor colour such as `"black!8"` to `color=`, `fill=` or `tint()`; and a figure that uses the accent and a series colour, by name or by hex. The check reads the program with `ast` and runs nothing, so it also sees a raw TikZ program and the module constants that a figure function uses |
| P001 | A dry run of the web reader, the step `mhb site pages` of a deploy, on the checked volumes: a figure with no picture that the reader can use, or an error of the reader, is a fault at the program of the figure or the `volume.yaml` of the volume. Markup of the format left in the text of a page is a fault at its file, whatever the cause: a `[[...]]` concept reference, and a `{#`, a `[[` or `]]` or a `:::` at the start of a line outside code, math and SVG (a citation in brackets, `[[@x]]`, is none). The check of English also runs the reader of each language of the site on its translated volumes. It needs pandoc (with no pandoc there is no dry run), and it runs again only for a volume whose Markdown, pictures or strings changed after its last dry run that passed (the keys are in `$MHB_WEB_DIR`, else `~/.cache/mhb/web`). `--no-web` or `MHB_NO_WEB=1` skips it |
| P002 | A blurb of the plan, the paragraph **Why read it.** of `docs/plan/roadmap/*.md` that the site shows on the shelf and the volume page: a `$` with no partner, a math part whose braces do not close, TeX outside `$...$`, or a dash, which the check of the site refuses |
| P003 | Each formula of the pages of the dry run of P001 goes through KaTeX as the site renders it (`site/texrender.mjs`, the code of `site/tex.mjs`, in strict mode): a formula that KaTeX refuses, as a `δ` inside `\text{...}`, is a fault at its file and line. With no dry run (`--no-web`, `MHB_NO_WEB=1` or no pandoc), each formula of the source files of the checked volumes goes through KaTeX in the same way, with the macros of the registry written out as the build writes them, and a translated file as text of a page in its language. KaTeX comes from the lock file of the site in `$MHB_NODE_DIR`, else `~/.cache/mhb/node` (`npm ci` once for each lock file), and a formula that rendered is kept by its hash in the check store. With no node or npm, the check prints "P003 skipped: no node" once, and a letter that KaTeX does not know inside `\text{...}` is a warning. `mhb release` and `mhb publish` set `MHB_KATEX=need`: with no KaTeX, P003 is a fault there |
| X001 | Each Go listing is a region of a file of `examples/`: the fence gives `file=` and `region=`, the file has the lines `// region <name>` and `// endregion`, and the listing is the same as the lines between them, apart from the indent of the whole listing. The fault gives the first line that differs |
| L001 | In a volume with `lean_lib`, each definition, theorem, proposition, lemma and corollary has a tie in `lean/book.json` or `lean="none: <reason>"` with a reason, but not both. An entry with `deprecated: true` is no tie. A statement with neither is a warning, because the text does not wait for Lean: the Lean follower adds the tie later. An empty reason, or a tie and a reason, is a fault |
| L002 | Each entry of `book.json` whose volume is in the series names a label of that volume, of a matching kind: a definition takes a Lean definition, inductive type, structure, instance or `def ... : Prop`; a theorem, proposition, lemma or corollary takes a theorem or a `def ... : Prop`; an algorithm takes a definition or a theorem; an exercise takes an exercise or a solution. An entry whose label is not in the book is a warning, because Lean can be ahead of the text or a label can be renamed; a label of another volume or of a kind that does not match is a fault. Entries of other volumes and deprecated entries are not checked |
| L003 | At the elementary, middle, high and undergraduate levels, each tie is complete, has no `sorry` and uses only `propext`, `Classical.choice` and `Quot.sound`; a theorem, proposition, lemma or corollary has a proof, not only a `def ... : Prop` (a theorem with the same label, or one whose `proves` names it). The stubs of the library Exercises are exempt |
| L004 | At the graduate and research levels, a theorem, proposition, lemma or corollary whose tie is only a `def ... : Prop` (a warning) |
| L005 | `book.json` comes from the pin of `EDITION`: `commit` is `lean_commit` (the full hash, or a prefix of 7 or more characters), `toolchain` is `lean_toolchain` (`leanprover/lean4:v4.36.0`, `v4.36.0` and `4.36.0` are the same), and `mathlib.rev` is `mathlib_tag` (with or without `v`). A pin that is still `pending` gives one warning; `dirty: true` is a fault. A volume with `lean_lib` and no `book.json` is a fault |
| L006 | Each `::: lean` box names a label with a tie (a fault). At each level but elementary, where the reader sees no Lean, a section (one file) that has tied formal statements has at least one box (one warning for the section, as `docs/writing.md`, section 6, has "at most one box for each section"). A box under each tie is also correct, and the number of boxes in a section is not checked. The appendix "How to read Lean" is not checked yet, because no volume has it |

Each PDF build counts the pages of each chapter from the table of contents and keeps them, with a hash of the source of the chapter, in `.cache/pages/<code>.json` of the handbook and in a store that all the clones on the computer share: `$MHB_PAGES_DIR`, else `$XDG_CACHE_HOME/mhb/pages`, else `~/.cache/mhb/pages`. So a new clone, a new worktree and the clone of `mhb publish` know the pages of the last build. `mhb check` takes the pages of a chapter in this order, and its message says which one it took:

1. "counted in the last build": a build of the same source of the chapter.
2. "scaled from the N pages of its last build by its words": the chapter changed after its last build, so the count of that build times the words of the chapter now, divided by its words at that build.
3. "estimated from the words": no build of the chapter on this computer. The words, the displays and the figures, divided by the words of a page that the builds measured (500 before any build). An estimate can be wrong by a third, so it gives only a warning; build the volume to count the pages.

1 and 2 give the fault at more than 25% over. Exactly 25% over (30 pages against 24) is a warning.

The writers plan the series before they write it. A volume of `series.yaml` with no folder in `content/` is not started, and a chapter of `volume.yaml` with no folder is not written yet: neither is a problem, and the written chapters keep the numbers of their places in `volume.yaml`.

### Concepts

Each concept is an entry in `concepts/<shelf>.yaml`:

```yaml
- id: linear-map
  term: {en: linear map}
  forms: {en: [linear maps]}
  home: A1/03-maps/01-linear-maps
  prerequisites: [vector-space]
  first_met: A1
```

The home section writes the term in bold once, as `**linear map**`. Every other place writes `[[linear-map]]`, or `[[linear-map|linear maps]]` for other words. The PDF prints the term with a link to its home, and at the first use in a chapter whose home is elsewhere, "A1 §3.1" in the margin. A reference before the home is a fault, unless it is marked forward: `[[linear-map>]]`. A concept of a volume that is not a prerequisite may appear only in a Link section, a heading with `{#sec:... link=A1}`.

The `prerequisites` of the concepts make a graph with no cycle (C005); `requires` is an older name for the same field. A home in a chapter or a section that is not written yet is a warning, and the check of its bold term waits for the section. A home in a volume that is not in `series.yaml`, or in a chapter that `volume.yaml` does not list, is a fault, and so is a written home section without the bold term.

### Notation

`notation/registry.yaml` lists each symbol with its LaTeX, its macro, its meaning, the volume that introduces it and the concept it belongs to: a list, or a map whose `symbols:` holds the list. The macros are written out in the mathematics of the PDF and the EPUB. In the LaTeX, a dot stands for each argument, as `\operatorname{rank} .` or `\mathbf{.}`; a table finds such an entry with any argument. A macro that is a command of LaTeX itself, as `\le`, the way the text writes the symbol, as `\{ \}`, or a command inside the LaTeX, as `\leftarrow` for `. \leftarrow .`, only names the symbol and is not replaced. A command that LaTeX or KaTeX knows (site/katex-commands.txt) may not get another body: that is a fault (S003). The table of symbols in the summary of a chapter must agree with the registry, and a meaning that differs in one chapter needs a `local` entry for that scope. A pull request checks only its own volume, but an entry of the registry reaches every volume: [docs/notation.md](docs/notation.md) gives the rule.

### Allowances

A comment on the line before a problem allows it, with a reason:

```markdown
<!-- mhb:allow W003 the list of steps reads best as one sentence -->
```

A comment with no reason is a fault, and a comment that allows nothing is a warning. `mhb check --allowed` lists the allowances that were used.

## Languages

English is the source, and the other languages follow it file by file. `mhb/i18n/languages.yaml` lists them in order: English, then Vietnamese, Chinese (Simplified, `zh-CN`) and Japanese, which are planned. A handbook can replace the list with its own `i18n/languages.yaml`: a list, or a map whose `languages:` holds the list. Each language has a state: `source` for English, then `planned`, `active` or `released`. The handbook may also give `full_tag`, `terminology`, one `reviewer`, `url` and `order`, and a folder as `i18n/vi`.

Every fixed word of the PDF and the EPUB, such as "Theorem", "Contents" or "Solution to Exercise 1.2", is a message in `mhb/i18n/en/strings.yaml`; the code and the LaTeX style hold none. A language gives its own messages in `mhb/i18n/<folder>/strings.yaml`, and a handbook can change them in `i18n/<folder>/strings.yaml`. A translated message must use the same values as the English one, or the check gives I003.

The translation of `content/<path>` is `i18n/<folder>/<path>`. Its front matter records the first 8 hexadecimal digits of the sha256 of the English file it comes from, and the reviewer:

```yaml
source_hash: 9c1f4e2a
reviewed_by: Duc-Tam Nguyen
```

`mhb i18n status` gives each file one of four states: missing (no file), draft (no reviewer yet), current (reviewed, and the hash is the hash of the English file now) or stale (reviewed, but the English file has changed since). A draft whose hash is not the hash of the English file now is "behind". With `--files` it lists each file that is not current, with the hash to record.

A full front matter of a translated file is:

```yaml
---
title: Chẵn và lẻ
source: content/Z0-even-and-odd/01-parity/01-even-and-odd.md
source_hash: 2fbb6f33
translator: <name>
reviewed_by: ""
---
```

`--lang vi` makes the book of a language. It is the English book, with its structure, labels, numbers, figures, references, concept graph and Lean ties, and the prose of each file comes from `i18n/vi/` when that file exists. A file with no translation stays English: the build puts the note "Chưa dịch" (not translated) before it, and in the PDF a mark in the margin. The copyright page says when a reviewer has not read the translation yet, and how many files stay English or follow an older English text. The files of a build are `<code>-<slug>-<version>-vi.pdf` and `.epub`; English keeps its names. The citations and the works cited use the words of the language: "Graham và cs. 1994", "Ấn bản thứ 2.", "Luận án tiến sĩ" (the messages `cite.*` of `strings.yaml`).

`mhb check --lang vi` checks only the translated files: I001 to I006 above, the text rules (dashes, the ellipsis character), the references of the converter (R002, and R010 in a draft volume), and the strings (I003). The checks of the English files are the business of `mhb check`.

`mhb check --lang vi` gives I001 for a translated file whose structure or references are not those of its English file. When the English file changed after the translation (its hash is not `source_hash`), the I001 is a warning, and the hint says so and gives the `git log -p` command that shows the change. The summary line counts the files that are behind English, by volume: `0 faults, 112 warnings, 3 allowed; 14 files behind English (S5 2, A1 12)`.

The Vietnamese PDF has no hyphenation. Its text font is Libertinus Serif, which has every Vietnamese letter; its bold italic has no Ơ, ơ, Ư and ư, so the Vietnamese build takes the semibold italic of Libertinus 7.051 from `tex/` for bold italic. The index sorts terms in the Vietnamese order of letters (a ă â b c d đ e ê ... o ô ơ ... u ư ...), then by tone. The EPUB has `xml:lang="vi"`.

### The labels of the figures

A figure program keeps its English labels. A translator puts the labels of a language in a file of labels beside the translated text: `i18n/vi/figs/S23/s23-unity-sum-zero.yaml` for `figs/S23/s23-unity-sum-zero.py`. The file maps each English label to its translation, one line for each label:

```yaml
# The labels of figs/S23/s23-unity-sum-zero.py in Vietnamese.
"(a) from $0$": "(a) từ $0$"
"(b) head to tail": "(b) nối đuôi"
```

`mhb figs --lang vi`, and `mhb figs` with no `--lang` for each active language that has a folder `i18n/<folder>/figs/`, draws each figure that has such a file again, with the translated labels, into `.cache/figs/<code>/<name>.vi.pdf` and `.vi.svg`, and writes `figs/<code>/<name>.vi.svg` (or `.vi.png`) beside the English picture, with the same record, for readers of the repository. A picture is drawn again only when its program, a helper that the program imports, or its file of labels changed, so a change of a helper reaches the pictures of the languages in the same run of `mhb figs`. Commit it with the file of labels. A label with no entry or with an empty entry stays English. The Vietnamese PDF, EPUB and web reader use the Vietnamese picture when there is one, and else the English picture. `mhb build --lang vi` and `mhb site sync` draw them first. The labels of a TikZ figure are the texts of its nodes, and the labels of a matplotlib figure are its texts, such as titles, axis labels and notes. Only a text with a word of two letters or more outside its math is a label, so numbers and formulas need no entry. A word in the text of a formula also makes a label: in `\text{...}` (and `\textrm`, `\textit`, `\textbf`, `\mbox`) any word, as in `$\text{saddle}$`, and in `\mathrm{...}` a word in small letters with a vowel, as in `$\log_{10}\,\mathrm{off}$`. Operator names (rank, rref, tr, det, span, Re, ...), units (km, cm, kg, ...) and `\operatorname{...}` are not words, and neither are names such as `\mathrm{Even}` or `\mathrm{hn}`. An entry of the file that is the exact text of a label is a label too, even a single letter such as the column head `h`, so the file can translate it. `mhb check --lang vi` lists with I006 each label that has no entry, so a translator can copy the list into the file.

## The test volume

`testdata/handbook/` is a handbook with one volume, Z0 "Even and Odd". Its two chapters are about the parity of whole numbers and the sums of odd numbers, and between them they use each block kind, each kind of note, each kind of reference, citations, index marks, concepts, both registries, two figure programs, a Lean box from `lean/book.json`, exercises of each level with solutions and hints, and the front and back matter. Each chapter has its own figure because the opening of every chapter needs one.

`tests/test_z0.py` checks that the volume still uses each form, that `mhb check` finds no fault and no warning in it, and that it builds to a PDF. `scripts/ci.sh` checks and builds it too:

```sh
uv run mhb check --root testdata/handbook
uv run mhb build --root testdata/handbook --volume Z0     # testdata/handbook/build/Z0-even-and-odd-<version>.pdf
```

When the format gets a new form, add it to Z0 and to the list in `tests/test_z0.py`.

## The pack for learn3

[learn3](https://github.com/tamnd/learn3) is a place to learn with other people, and it shows the handbook in its own reader. `mhb pack` writes the handbook as one file for it, `build/math-<edition>.pack`: a zip file with tables in JSON (volumes, chapters, concepts, theorems, exercises, Lean statements, notation) and one piece of HTML for each section, hint and solution, in each language. The format is in [docs/pack.md](https://github.com/tamnd/learn3/blob/main/docs/pack.md) of learn3, and `learn3 pack check <file>` checks a pack.

```sh
mhb pack                                            # all volumes that have a chapter, all languages
mhb pack --volume S1,A1 --lang en                   # two volumes in English
mhb pack --edition 2026.12.28 --after OLD.pack      # fail when a name of the edition before is gone
```

The edition is the date of the commit, unless `--edition` gives another one, and the same commit gives the same bytes. The pack has the committed pictures of the figures, so `mhb pack` draws nothing and needs only pandoc. A tag, a link or a picture that the format does not have is a fault, with the name of the file, and then there is no pack.

People write about theorems and exercises in learn3, and what they write points to a label. So a label that is in one edition must be in the next one, or its new name must be in `redirects.yaml` at the root of the handbook. `--after` with the pack of the edition before finds each name that is gone:

```yaml
labels:
  thm:old-name: thm:new-name
sections:
  A1/02-systems/03-old: A1/02-systems/03-new
concepts:
  old-id: new-id
```

An exercise can name the concepts that it trains, as `::: exercise exr:rank-of-sum {level=2 concepts=basis,dimension}`. The books and the site do not print them. The pack has them, and learn3 shows the exercise on the pages of these concepts. `mhb check` gives C003 for an id that is not in the registry, and C006 for a concept whose home is in a volume that is not a prerequisite.

## Releases

`mhb release` publishes the PDF and the EPUB of each volume that has written chapters as a GitHub release of the handbook. Run it in a clean checkout of main of tamnd/math3-handbook, with `gh` logged in.

```sh
mhb release v0.1.0 --dry-run     # check, build into .cache/release/0.1.0/, write NOTES.md, publish nothing
mhb release v0.1.0               # the same, then gh release create (or upload --clobber when the release is on HEAD)
mhb release v0.1.1 --volume S11  # only some volumes
```

It refuses when `mhb check` gives a fault or a build fails; warnings, such as L001 for a statement with no tie yet, do not stop it. It also refuses when the tag exists on another commit than HEAD, so the files of a release always come from the commit of its tag. It prints the faults of the check and the count of warnings. The files of the release have stable names without the version, `<code>-<slug>.pdf` and `<code>-<slug>.epub`, so that `https://github.com/tamnd/math3-handbook/releases/latest/download/S11-expressions-and-equations.pdf` always gives the newest file; the website links there. The notes list each volume as complete or as a draft with the count of written chapters, with its pages, figures and exercises, the commit of the handbook and the version of mhb. The command does not need GitHub Actions.

A release also holds the translations. For each language whose state is `active` or `released`, it runs `mhb check --lang` and builds each volume that has at least one whole chapter in the language (chapter.yaml and all the pages of the chapter, with its solutions, are translated) and no fault of the check in its files. A part that is not translated yet is in English, with a note in the book, as on the website; a stale file or a draft of an older English text stays in, as on the website, and the check of the language reports it. A draft that no reviewer has read yet is allowed, and its copyright page says so. These files are `<code>-<slug>-vi.pdf` and `.epub`. The notes have a section for each language, with the state of each volume, how many of its chapters are in the language ("5 of 7 chapters in Tiếng Việt; the rest in English") and the count of translated files. The page of the volume on the website says the same.

## The website

The site https://math3.tamnd.com is built and deployed from here. Its static sources (the HTML, CSS, JavaScript, fonts and page layout in `shell/`, and `wrangler.jsonc`) are in [tamnd/math3](https://github.com/tamnd/math3); the tools that turn them into the deployed folder are in `site/` of this repository. Give the checkout of tamnd/math3 with `--site`, or set `$MATH3_SITE`, or run the command in that folder.

```sh
git clone https://github.com/tamnd/math3 ../math3
mhb site gen --site ../math3            # write the computed figures and tables into the pages of shell/
mhb site build --site ../math3 --check  # assemble ../math3/public/, render the math with KaTeX, check the pages
mhb site check --site ../math3          # check public/ as it is
mhb site deploy --site ../math3         # build, check, then npx -y wrangler@4 deploy
mhb site deploy --site ../math3 --dry-run  # the same, but wrangler uploads nothing
```

The build needs Python 3, rsync, and Node with npm. It installs KaTeX from `site/package-lock.json` with `npm ci` into `$MHB_NODE_DIR` (default `~/.cache/mhb/node`), once for each version of the lock file. `tex.mjs` replaces each `<span class="tex">` and `<div class="tex-d">` of a page with the output of KaTeX, and keeps the punctuation after a formula on its line in a `<span class="nobr">`. `check_site.py` fails on a broken local link, a page without language, title or main landmark, an inline script or style, math that KaTeX did not render, a dash, a word of the banned list of `mhb check` on a page outside the reader (the handbook's `style/banned.yaml` with `--root` or `$MHB_ROOT`, else the list of mhb), a style or script link without the hash of its file, or a style attribute outside KaTeX (the covers and the spines take their colours from the classes `cloth-<code>` of `covers-<hash>.css`). After the math, `fingerprint.py` gives each link to a `.css` or `.js` file of the site the query `?v=<hash of the file>`, so that a browser never keeps an old style sheet; the pages of tamnd/math3 need no hand-set `?v=`. `mhb site check` and `mhb site build --check` also check the Content-Security-Policy of `_headers` against what the pages load (`mhb/csp.py`).

The deploy needs `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. When they are not in the environment, `site/deploy.sh` reads them from `$HOME/data/.env`, or from the file in `MATH3_ENV`, and never prints them. Each script also runs without `mhb`, for example `bash site/build.sh --check ../math3`.

### The reader

`mhb site pages` turns the handbook into web pages under `site/read/` of the site checkout: a page for each chapter (or for each section, when the sections are long; `--split section|chapter` sets it), a page for each volume with its contents and the links to its PDF and EPUB (marked as a draft until all its chapters are written), and `/read/` with the list of volumes. Math goes to KaTeX at build time, figures are the SVG pictures of `mhb figs` with a link to their program, hints, solutions, answers and Lean code open in place, and each page has a link to its source. `site/read/volumes.json` lists the written chapters; `site/home.py` puts them on the home page between the markers `<!-- read:CODE -->` and `<!-- read:more -->`. The generated pages are not committed to tamnd/math3.

An SVG picture of at most 200 KB (`MHB_INLINE_FIG_MAX`, in bytes) goes into the page as an `<svg class="fig-img" role="img">`, not into a file of its own, because Cloudflare Workers Free deploys at most 20,000 static files. Each id in the picture, and each `url(#...)`, `href="#..."` and `xlink:href="#..."` that names one, gets the prefix `<name>--` (`<name>-2--` for the second copy on a page), so two pictures on a page never share an id. The alt text of the figure is the `aria-label` of the picture, and the picture gets no `<title>`, which a browser shows as a tooltip; a picture that has a title and a description of its own keeps them. The alt text is the alt of the record of the figure (in another language, that of the map `alt:` of its sidecar, else the English one), or the caption when there is none. The EPUB gives its pictures the same alt. A larger SVG picture, and each PNG picture, stays a file in `read/<code>/figs/`. The caption links the program of the figure on GitHub.

A chapter with a page for each section has a page for its opening and one for its exercises. The notes and the summary are the last parts of the chapter page, after the list "In this chapter", in a `<section>` with the id `notes` or `summary`: `/read/<code>/<chapter>/#summary`. They are short, and a page of their own would cost a static file each. `mhb site pages` writes `site/_redirects` with a 301 from the old URLs `/read/<code>/<chapter>/notes/` and `summary/`, for each language, to these anchors (`reader.redirects`), and verify checks the one of the first chapter that it reads. How to use the book, the test "Are you ready?", its answers and where next are on the page of the first of them, and the appendix Index is on the page of the appendix Notation (`#index`), when a group has no more than 700,000 bytes of HTML (`reader.joint`, `JOIN_MOST`). `_redirects` has a static rule from the old URL of each such part to its anchor, and the build stops over 1,900 static rules (Cloudflare takes 2,000). A translated reader links the style sheets, the scripts, the figures and the covers of the English reader that are the same, so the site has one copy of each.

The sections of such a chapter share pages: the sections in the order of reading, and the exercises as the last of them, go on one page while the page is `MHB_JOIN_KB` kilobytes or less (700 by default; 0 gives each section its own page). The size is that of the page after KaTeX, less the template: the math as `reader.rendered` estimates it from the signs of each formula, and the hints, solutions, answers and figures that go in the page (`reader.page_weight`). A chapter gets the fewest pages, and the cut makes them as even as possible (`reader.pieces_of`). The page has the URL of its first section and lists its sections at its top ("On this page"); each section keeps its heading, its anchor and its ids, and the contents of the volume link each section at its anchor. A translated reader joins the same sections as English. The old URL of each other section goes to its anchor with no Worker code: `_redirects` has a 301 rule for as many as fit, English first in the order of the volumes, while the static rules stay 200 under 1,900 (`reader.section_rules`, `SPARE_RULES`). The 404 page sends the others: `mhb site pages` writes the map `site/read/moved.json` (`reader.moved_map`, the same URLs for each language), and `build.sh` copies `site/moved.js` to `public/js/moved.js` and puts it into the head of `404.html` (the build stops when `404.html` has no `</head>` and `</main>`), with a link to `/map/` for a browser without JavaScript. The script also takes each old URL without the slash at the end, which no rule of `_redirects` takes, and the old `notes` and `summary` pages in that form. An unknown path in a volume links the first page of the volume, with the Vietnamese text under `/vi/`. After a deploy, verify checks one old URL with no rule (`publish.relocated_page`): the 404 page must have the script, and `moved.json` must send it to its anchor. Each reader also has `sitemap.xml` with the canonical URL of each of its pages and no dates, and `build.sh` adds a `Sitemap:` line to `robots.txt` for each.

The pages of a chapter go into one file. Before wrangler, `site/pack.py` puts the page of each chapter that has sections, and the pages of its sections, into `<chapter>/pack.txt`, and removes their `index.html` files: the site has one file for each such chapter, not one for each page. A pack is a first line `MHBPACK 1 <n>`, a JSON header of n bytes with the offset, the length and the SHA-256 of each page, and the pages one after the other. The same pages give the same bytes, so wrangler uploads only the packs of the chapters that changed. A chapter with more than 1 MiB of pages (`MHB_PACK_PART`, in bytes) goes into parts, `pack.txt`, `pack-2.txt` and so on, each with 1 MiB of pages or less, and the head of `pack.txt` names the part of each page in another part: the Worker then reads only the head of `pack.txt` and the part of the page. A chapter of one page stays a file. The URL of each page does not change. Cloudflare gives a URL that names a static file with no Worker code; the other URLs go to the Worker of the site (`site/worker.js`, which `build.sh` copies to `public/_worker.js`). The Worker reads the pack of the chapter and gives the page with the same bytes, the security headers of `_headers`, an ETag and a 304, the redirect of `/x` to `/x/`, and the 404 page for a URL with no page. Workers static assets do not serve a Range request (each one gives 200 and the whole file), so the Worker reads the pack from its start, into one buffer in few steps (the CPU time of a Worker goes up with each chunk that passes through JavaScript). Each page has `<meta name="mhb-pack">`, and `/read/nav.js` loads the pack of the chapter, with all its parts, when the browser is idle (not with Save-Data or on 2G). A link to a page of the same chapter then shows that page from the pack, with no new request: the title, the description, the canonical and hreflang links, the breadcrumbs, the links to the other languages and the page itself change, and the back and forward buttons, the scroll and the `#` anchors work. Any other link, a page with a script of its own, and any fault load the page as usual. With no script the site works as before. `MHB_PACK=0` deploys each page as a file of its own, and `pack.py` packs nothing when `wrangler.jsonc` names no Worker (`main`), or when its `not_found_handling` is not `"none"`: with `"404-page"`, Cloudflare gives a page load (a navigation) with no file the 404 page and never runs the Worker. So with packs, a URL with no page also runs the Worker, which gives `/404.html` with status 404. With no packed chapter (`MHB_PACK=0`) the Worker only gives the 404 page, so `deploy.sh` deploys with the settings of `pack.py --static-config`: those of `wrangler.jsonc` with no `main` and no binding, and with `"not_found_handling": "404-page"`, in a file of a temporary folder. The static files then give `/404.html` with status 404, and no request runs Worker code. Workers Free allows 100,000 requests of Worker code a day for all the Workers of the account together, and over it a URL that runs Worker code gets the 429 page of Cloudflare; a site with no Worker code does not count against it. The name and the routes stay as they are.

Each language of `i18n/languages.yaml` in the state `active` or `released` gets its own reader, at `/vi/read/` for Vietnamese, with the same paths as the English pages and `lang="vi"`. It has the volumes with at least one translated file. Each page has `hreflang` links to the same page in each language, with `x-default` for English, and a switcher in the masthead that names each language in its own words ("English", "Tiếng Việt"). The site never redirects by the language of the browser. A page of a draft that no reviewer has read has a note. A page whose English file changed since the translation (a stale file, or a draft that is behind) keeps the older text and has a short note that says so, with a link to the English page. A file that is not translated yet is in English, in a `<div lang="en">`, after the note "Chưa dịch". The pages of a language split as the English pages do, so the paths are the same. `site/<folder>/read/volumes.json` gives the count of translated files of each volume, and `site/home.py` writes the volumes into the home page of the language, `shell/vi/index.html`; a chapter with no translation yet keeps its English title there, marked "(chưa dịch)". On a page that is not English, `tex.mjs` puts the text of `\text{...}` in the text font, since KaTeX has no Vietnamese letters. `--lang en` writes only the English reader. A figure of another language whose picture has the same bytes as the English one (a figure with no labels of that language, or with the same labels) is not copied: the page links the English file, `/read/<code>/figs/<name>.svg`, so the site has one copy of it.

```sh
mhb site sync --site ../math3                  # the handbook at main (in ~/.cache/mhb/handbook), its figures, the reader, build --check
mhb site sync --site ../math3 --ref v0.1.0     # the same at a tag or a commit
mhb site pages --site ../math3 --root ../math3-handbook --downloads no   # the reader of a local checkout only
mhb site deploy --site ../math3                # then deploy
```

## Publishing

One command on the coordinator's Mac publishes the handbook: it checks main, builds the books, makes a release when you ask for one, builds and deploys the site, and then checks the live site.

```sh
mhb publish --dry-run              # every step but the release and the deploy
mhb publish                        # deploy the site of handbook main
mhb publish --release patch        # also release the books as the next patch version (v0.1.3 gives v0.1.4)
mhb publish --release v0.2.0       # or as a version you name
mhb publish --release v0.1.9 --ref 3df8c4c --no-books   # the site of a release that exists, with no book built
bash site/publish.sh --dry-run     # the same from any folder, with the locked environment of a copy of this checkout
bash site/publish.sh --remote server1   # build on server1, then deploy and verify from here (see below)
```

The run never uses a working copy that a person or an agent edits. It fetches handbook main and tamnd/math3 main into two clones of its own, with a forced checkout and a clean, so a figure that a build redrew never blocks the next run. Then it runs `mhb check` on that commit and stops with the list of faults. A page budget over its limit (B001, B002) is a fault of `mhb check` for a pull request, but it does not stop `mhb publish` or `mhb release`: the run gives it as a warning in the summary, lists it in the notes of the release, and ships. The other faults (references, labels, builds, a stale translation) stop the run. It builds the PDF and the EPUB of each volume with written chapters, in English and in each language of `i18n/languages.yaml` in the state `active` or `released` (`--lang en,vi` chooses the languages). A language other than English goes through the same `translations()` as `mhb release`: only the volumes that have a whole chapter in the language and no fault of `mhb check --lang`, as `<code>-<slug>-<lang>.pdf` and `.epub`. The caches keep all that did not change (see "The caches of a release" below). Without `--release`, the version in the files is the next patch.

With `--release`, the run makes the GitHub release of tamnd/math3-handbook on the commit that it checked and built, with the code of `mhb release`. A tag that exists already on another commit stops the run. With `--no-books`, the release must exist on the commit of `--ref`: the run builds no book, and the files of the release on GitHub are the downloads of the site. Next it writes the reader, `version.json` and the site, and marks with the build id in `<meta name="math3-build">` only the pages that the check after the deploy fetches (the home page, `/read/` and two or three pages of the reader). The other pages keep the same bytes from run to run, so wrangler uploads only the files that changed. No page of the reader holds the commit or the date of the build: `/read/build.js` puts them in the footer from `/version.json`. A page of a volume links a `covers-<hash>.css` with the colour of that volume only, so a new volume in `series.yaml` changes the list of volumes and the home pages, and no other page. The checks of the site follow: links, anchors, the text rules, and the Content-Security-Policy of `shell/_headers` against each script, style sheet, image, font and connection of the pages. The check knows that the beacon of Cloudflare Web Analytics, which the edge injects, posts to cloudflareinsights.com. Then `site/pack.py` puts the pages of each chapter into one pack (see the reader above), and `npx wrangler@4 deploy` uploads the site, with `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` from the environment or from `$HOME/data/.env`. Each request for a page in a pack runs Worker code. Workers Free allows 100,000 such requests a day for all the Workers of the account together (the day starts at 00:00 UTC). Over that, Cloudflare answers those pages with 429 (Error 1027) until the next day, and the static files still work. Just before the pack, the run reads the requests of all the Workers of the account today from the GraphQL API of Cloudflare (`mhb publish --worker-requests` prints them). Over 60,000 (`MHB_WORKER_WARN`) it warns. Over 75,000 (`MHB_WORKER_MAX`) it deploys each page as a file of its own (`MHB_PACK=0`), which runs no Worker code. The analytics of Cloudflare can lag, so verify also takes a 429 or the 1027 page as the limit: the run then puts the pages back into their files (`site/pack.py --unpack`), deploys again at once and verifies again. The check after the deploy also fetches the last page of a pack and compares its bytes and its Content-Security-Policy with the pack. It first takes out the beacon of Cloudflare Web Analytics, which the edge puts before `</body>` in some responses.

Last, the run fetches https://math3.tamnd.com/version.json until it gives the new build id (up to 90 seconds). It fetches the home page and some reader pages and checks that each gives 200 and carries that build id. It also checks that the CSP header that the server sends allows what the home page loads. After a release it checks that each file downloads from `releases/download/<tag>/` and from `releases/latest/download/`, 8 requests at a time.

Only one publish runs at a time. The lock is `~/.cache/mhb/publish/lock`; a run breaks a lock that is older than 2 hours, or whose process on this host has ended, and says so. The folder (`$MHB_PUBLISH_DIR`, else `$XDG_CACHE_HOME/mhb/publish`) also keeps the clones, a log for each run in `logs/`, `last.json` with the summary of the last run and `history.jsonl` with a line for each run. The log and the terminal show the same text, and each secret and each string that looks like a token is replaced by `[redacted]`.

#### One site for each shelf

Cloudflare Workers Free takes at most 20,000 static files in one site. With `MHB_SHELVES=1`, `mhb publish` and `mhb site deploy` split the built and checked site just before the deploy (`mhb/shelves.py`): the pages inside the books of shelf A go to https://math3-a.tamnd.com, those of shelf G to https://math3-g.tamnd.com, and so on, each one a site with its own limit. The home pages, `/read/`, the map, the notation, the tales and the other top pages stay at https://math3.tamnd.com. Without the setting nothing is split, and the site is one Worker as before.

```sh
export MHB_SHELVES=1
mhb site shelves --site ../math3           # split the built ../math3/public/ and print the numbers of each site
mhb site deploy --site ../math3 --dry-run  # build, check, split, and let wrangler check each site
```

- The letters come from the volumes in `public/`. The tool writes the settings of each shelf (`shelves/<letter>/wrangler.jsonc`) from those of the main site: `math3-a` with the custom domain `math3-a.tamnd.com`. The first deploy of a shelf makes its DNS record and its certificate.
- The paths stay as they are. The files are moved, not copied, and a link to a page of another host becomes absolute, also the canonical, `hreflang` and `og:url` addresses. A page loads its scripts, style sheets and pictures from its own host, as the Content-Security-Policy asks: each shelf has the shared files, and the main site keeps the pictures of volumes on its pages below `/books/`.
- `_redirects` of the main site sends each old address of a page to its shelf, with status 302, so the split can be taken back. `MHB_SHELVES_REDIRECT=301` makes the redirects permanent; a browser keeps those. The rules inside a shelf (joined sections, `notes/`, `summary/`) stay 301. No request runs Worker code, so there are no packs (`MHB_PACK=0`).
- The split stops the run when a link that had its page has none, when a file is lost, when a rule takes the address of a file, or when the policy of a host blocks what a page loads. Before any upload, the run also stops when a shelf has no settings, when a site has more than `MHB_ASSET_MAX` files, or when the number of pages is not the one before the split.
- The shelves go first. The run waits until each one serves the new build (up to 10 minutes, for a new certificate), checks its pages, and then deploys the main site. When a shelf fails, the main site keeps its version, and the next hourly run does the rest without a new release.
- `last.json` has the files of each site in `sites`, and in `assets` those of the largest one.
- To go back, unset `MHB_SHELVES` and publish again: the main site then has each page at its old address. Keep the sites of the shelves for the links that people saved.
- A browser keeps the choice of the dark theme for each host, so a reader makes it once on each shelf.

#### The caches of a release

A release builds only what changed since the last run, so a patch release after some merges takes minutes. Each output has a key, a hash of all its inputs, and a run reuses an output whose key did not change:

- A figure: its program, the helper modules of its folder that it imports (and those that they import), the files of `figs/<code>/data/`, the shared style (`figlib`), and the renderer (the versions of tectonic and matplotlib). The cache is `.cache/figs/<code>/` of the clone of the handbook, and a store that all the clones on the computer share, `$MHB_FIG_DIR`, else `$XDG_CACHE_HOME/mhb/figs`: a new clone, or a clone that lost its `.cache/`, takes each figure that did not change from the store. A program that reads a data file in another folder does not see a change of that file; `mhb figs --force` draws it again.
- A book (the PDF and the EPUB of a volume in a language) has two keys, in a store that all the clones and runs on the computer share: `$MHB_BOOK_DIR`, else `$XDG_CACHE_HOME/mhb/books` (`mhb/bookstore.py`). The input key is quick: the Markdown of the volume in its language, its figures, its title page, copyright page and metadata, `content/series.yaml`, `i18n/languages.yaml`, the strings of the handbook, and the modules of mhb that write a book. When the store knows it (`keys/<input key>`), the book comes at once, with no pandoc. When it does not (a new mhb, a new volume in `series.yaml`), the build writes the LaTeX and EPUB sources and hashes them for the output key: `body.tex`, `main.tex` and the cover without the version and the date, the style files, `epub.md` and its CSS, the figures (a PDF without its dates, its `/ID` and the record of `mhb figs`), `tex/`, `filters/`, the code that runs tectonic and pandoc, and their versions. Only a missing output key runs tectonic, so a new mhb whose books come out the same builds no book. A change of `tex/` builds every book. The version and the date are not in either key: a book that did not change is the book of the release that built it, with its version and date on the title page, under the file name of the new release. `<store>/aux/<volume>/` keeps the aux, toc and bookmark files of the last good build of each volume; tectonic starts from them and still runs until they are stable, so a small change takes one or two passes in place of three.
- The HTML of a volume for the web reader: its Markdown, the filter, the code style and the version of pandoc. Both the dry run of `mhb check` (P001) and the site use this store, `$MHB_PANDOC_DIR`, else `$XDG_CACHE_HOME/mhb/pandoc`. The dry run of a volume that passed keeps its key in `$MHB_WEB_DIR`, else `$XDG_CACHE_HOME/mhb/web`; that key has the modules of mhb that shape the pages, and paths relative to the clone, so all the clones and copies on a computer share it.
- The result of `mhb check`: the files of the handbook (those that git tracks or would track), all of mhb, the version of pandoc, the page counts of the budgets and the names of the drawn pictures. A check with the same key gives the diagnostics of the last one at once, from `$MHB_CHECK_DIR`, else `$XDG_CACHE_HOME/mhb/check`. `MHB_NO_CHECK_CACHE=1` checks again.
- A page of the site after KaTeX (`site/tex.mjs`): the page as it comes in, the script and the version of KaTeX. The store is `$MHB_TEX_DIR`, else `$XDG_CACHE_HOME/mhb/tex`, gzipped. A page with a formula that KaTeX refuses is not kept.
- The checks of the site: `check_site.py --cache FILE` and `csp.check_tree(cache=FILE)` read again only the pages whose bytes changed, without the mark of the build and the hashes in the links, in `$MHB_SITE_CHECK_DIR`, else `$XDG_CACHE_HOME/mhb/sitecheck`. The links, the anchors and the hashes of the style sheets are checked on each run, over all pages. `check_site.py` reads the pages in `--jobs N` processes (default `$MHB_SITE_CHECK_JOBS`, else `$MHB_JOBS`, else the cores less two), so a check with no cache takes minutes. `mhb site build --check` and `mhb publish` run `gen.py`, `check_site.py` and the CSP check at the same time.

The caches are in the state folder of `mhb publish` (`~/.cache/mhb/publish`, and `<dir>/cache` and `<dir>/state` on a server), never in a temporary copy. A run touches each entry that it reuses. After a release that succeeded, the run removes the entries of the books, the figures, the HTML and the dry runs that neither this release nor the release before it used. The books also stay under a size cap, `$MHB_BOOK_CAP_MB` (default 3000 MB), least recently used first; a book that this run used always stays, and a failed run removes nothing. At the end of each run that is not a dry run, the computer that ships also removes `handbook/.cache/release/` (the books are copies of the books store, and a run that resumes a release takes them from GitHub), and after a deploy the site in `site/public/` and `site/site/` (the next fetch of the site clone removes it anyway). On macOS a figure or a book that comes from the store, or goes into it, is a clone of the file (APFS), so the two copies share their blocks: the books in `handbook/.cache/release/` take almost no space. The site of a run is on the disk once: `mhb publish` runs `build.sh --move`, which moves the pages that `mhb site pages` wrote in `site/site/` into `public/` in place of a copy (a build by hand still copies them). The summary has a line of counts:

```
  cache     books: 3 rebuilt, 31 reused; figures: 12 drawn, 1460 reused; pages: 40 converted, 900 reused
```

| Exit code | Meaning |
| --- | --- |
| 0 | Done |
| 1 | A check or a build fails |
| 2 | A wrong command line |
| 3 | Another publish holds the lock |
| 4 | A fetch fails, or a tool or a secret is missing |
| 5 | The release fails |
| 6 | The deploy fails |
| 7 | The live site or a release file is not as built |

#### The hourly release

`site/hourly/` makes a patch release each hour on a Mac, with launchd:

```sh
bash site/hourly/install.sh       # copy hourly.sh to ~/.cache/mhb/publish/hourly/ and load com.math3.hourly-release
bash site/hourly/uninstall.sh     # unload it; the state and the logs stay
bash ~/.cache/mhb/publish/hourly/hourly.sh --force    # one run now, a new patch release even with no change
bash ~/.cache/mhb/publish/hourly/hourly.sh --dry-run  # say what a run would do, and do nothing
```

Each run takes a lock of its own (`hourly.lock`), so runs never overlap. A run is done only when it goes to the end: the release is published, the site is deployed and the verify step finds the new build in `/version.json`. Then `hourly.last` keeps the commit of main, the pin and the tag, and the next run on that same main writes `skip` and stops in a few seconds. When a release tag is on main but no run went to the end with it (the deploy or the verify failed), the next run makes no new tag: when the live `/version.json` already gives that commit and that tag it only records that, else it runs `site/publish.sh --release <tag> --no-books --ref <main>`, which builds the site of that release, deploys it and verifies it. Else it runs `site/publish.sh --release patch`. Both use the math3-agent that the EDITION of main pins (a clone in `hourly/agent`). With `MHB_HOURLY_REMOTE="server1"` (hosts with spaces between them) in `~/.cache/mhb/publish/hourly.env`, the build runs on the first host that answers and has 5 GB free, with `--remote`; the secrets stay on the Mac. The default is no remote, and server2, server3 and server4 do not belong in that list: their disks are too full for the stores (see below). A page budget over its limit ships as a warning. Any other fault stops the release; when that fault comes before the tag and is not one of `mhb check`, a run of the site alone follows and deploys if its own checks pass. Each run appends a line to `~/.cache/mhb/publish/status.tsv` (time, commit, version, books rebuilt/reused, minutes, result) and writes `logs/hourly-<time>.log`. A failed run opens the issue "Hourly release failing" in math3-handbook, or adds a comment to it, and the next run that goes to the end closes it. From the second failed run in a row on the same commit of main, each failed run also writes a row `alert: <n> failed runs in a row on <commit>: <reason>` to `status.tsv` and puts a notification on the screen of the Mac (`osascript`), or runs `$MHB_HOURLY_NOTIFY <title> <text>` when that is set. Cloudflare Workers Free deploys at most 20,000 static files in a version of the Worker. `mhb publish` counts the files of `public/` (`assets` in `history.jsonl`, and in the deploy line) and warns over 18,000 (`MHB_ASSET_WARN`). Over 19,500 (`MHB_ASSET_MAX`) it does not deploy: the step stops with the count and the limit, before wrangler. Over 18,000 (`MHB_HOURLY_ASSET_WARN`), the hourly run opens the issue "Site near the Cloudflare file limit", or adds a comment to it, and a run under that closes it. Each run reads the requests of all the Workers of the account today at its start, and `mhb publish` reads them again just before the deploy. Over `MHB_WORKER_MAX` (75,000) the run deploys with `MHB_PACK=0`. A run with nothing new deploys the site of the last release with `MHB_PACK=0` when packs are live and the count is over `MHB_WORKER_MAX`. When no packs are live and a new UTC day began since they went off, it deploys the site with packs again. `status.tsv` gives each switch: `(packs off: <n> Worker requests on <day>, over 75000)`, `(packs off: 1027)` and `(packs on: a new UTC day (<day>), ...)`. `hourly.pack` keeps the choice of the last deploy: `on` or `off`, the UTC day and the reason. Before it builds, the run reads the free space of `/System/Volumes/Data` (`MHB_HOURLY_DISK`). With less than 6 GB (`MHB_HOURLY_MIN_FREE_GB`) it builds nothing, writes `skip: low disk` to `status.tsv` and opens the issue "Hourly release low disk", or adds a comment to it. The next run with enough space closes it. `tests/test_hourly.py` runs the script with stand-ins for git, gh, curl, uv and `publish.sh`.

`mhb site sync` and `mhb release` use the same functions for their steps: the fetch of `mhb/gitsync.py`, `faults()`, `build_files()` and `publish()` of `mhb/release.py`, and `sync()`, `check()` and `deploy()` of `mhb/website.py`.

### The build on a server

With `--remote HOST` (or `MHB_PUBLISH_REMOTE=HOST`), the heavy part of the run goes to HOST over ssh: the check, the PDF and the EPUB, the notes of a release, the site build and its checks. The Mac keeps the lock, the release, the deploy and the verify step. It needs only some megabytes of free disk.

```sh
bash site/publish.sh --remote server1 --dry-run
bash site/publish.sh --remote server1 --release patch
```

1. The Mac takes its lock and checks its own tools and secrets: ssh, rsync, npx, `gh auth status` for a release, and the Cloudflare secrets unless it is a dry run.
2. rsync copies the code of this mhb (no `.git`, `.venv`, tests or caches) to `<dir>/agent` on HOST. `<dir>` is `--remote-dir`, default `~/math3/publish/mhb`.
3. ssh runs `nice -n 10 uv run --locked mhb publish --stage build` there, with the state folder `<dir>/state` and the options of the run (`--release`, `--lang`, `--volume`, `--no-books`, `--ref`, `--site-ref`, `--repo`). It first reads `--remote-env` (default `~/math3/publish/env.sh`) when that file is there, so that PATH finds pandoc, tectonic and uv. The caches of mhb on HOST (`XDG_CACHE_HOME`) are in `<dir>/cache`. The build on HOST has its own lock, and it writes `<dir>/state/stage.json` with the commits, the build id, the tag and the paths of the files.
4. The Mac fetches tamnd/math3 at the same commit into its state folder, and rsync copies only `public/` of HOST into it.
5. For a release, rsync copies the files of the release and NOTES.md to `<state>/assets` just before the upload with `gh`, because gh is not logged in on the servers. The Mac deletes them right after the upload, also when it fails.
6. The Mac deploys with `npx wrangler@4 deploy` and verifies the live site as above. Then it deletes `public/`.

No secret goes to HOST: the Cloudflare secrets and the gh login stay on the Mac, and the command line of the build on HOST has no secret. HOST keeps its clones and its build cache, so the next run builds only the volumes that changed. The exit codes are the same. An exit 1 to 4 of the build on HOST is the exit of the run, and when ssh fails (exit 255) the exit is 4.

The default is no `--remote`: the books build on the Mac. A measure on 2026-12-15, the same books and the same versions of tectonic and pandoc: one English book took 25 s of tectonic on the Mac (S1, 10 cores, a load of 15 to 20 from other work) and 111 s on server1 (4 cores, 5 GB, three books at a time). The 34 English books of a cold build took 25 min on server1 with `--jobs 3`, after 37 min to draw all the figures; the Mac built 30 of them one at a time in 35 min, and builds `--jobs 8` by default now. server1 has room for its caches (184 GB free), but it is slower for every book and has little memory for more than three at a time. A remote build pays off only when the Mac must stay free. server2, server3 and server4 have too little free disk for the stores of books and figures (about 400 MB for the English books and their figures, and more with each release, up to the cap): do not use them for `--remote`.

## Layout

| Path | What it holds |
| --- | --- |
| `mhb/` | The Python package `mhb` |
| `mhb/i18n/` | The list of languages, and for each language the fixed words of the outputs and the word lists of the prose checks |
| `tex/math3.sty` | The LaTeX style of the PDF |
| `filters/mhb.lua` | The pandoc filter from the Markdown of a volume to LaTeX and EPUB |
| `filters/site.lua` | The pandoc filter from the Markdown of a volume to the HTML of the web reader |
| `web/book.css` | The style of the EPUB |
| `mhb/publish.py`, `mhb/gitsync.py`, `mhb/csp.py`, `mhb/stamp.py` | `mhb publish`: the lock, the log, the clones, the check of the CSP, the build stamp and the checks after a deploy |
| `mhb/shelves.py` | One static site for each shelf of the library (`MHB_SHELVES=1`): the split of the built site, its checks and the order of the deploy |
| `mhb/learnpack.py` | `mhb pack`: the pack of the handbook for learn3 |
| `site/` | The tools of the website: `build.sh`, `deploy.sh`, `publish.sh` (`mhb publish` from any folder, run from a copy of the committed files so that a move of the checkout during a publish does not mix two versions), `gen.py` (the computed figures of the home page), `home.py` (the written chapters on the home page), `tex.mjs` (KaTeX at build time), `fingerprint.py` (the hash of each style sheet and script in its links), `check_site.py`, and the package files of KaTeX |
| `tests/` | The tests, run with pytest |
| `testdata/handbook/` | The test volume Z0, a small handbook that uses each form of the format |
| `scripts/ci.sh` | The checks that CI runs: ruff, pytest, the text rules and the build of the test volume |
| `scripts/style.py` | The text rules on the Markdown and YAML files of this repository |
| `scripts/volcheck.sh` | The full `mhb check --no-web` of one volume, in English and in Vietnamese, at a pushed branch or commit of the handbook, on a shared check host: it waits for a slot, takes a checkout of a pool that the checks share, writes only the files that differ, and writes a log and a line RESULT for each language, also when the run stops early or its ssh connection is lost. Run `scripts/volcheck.sh -h` for the arguments and the environment |
| `scripts/hbstore.sh` | Saves disk on a host with many clones of the handbook: the clones under one folder share one object store through `objects/info/alternates`, and the script prints lost=0 for each clone when no object is lost. Run `scripts/hbstore.sh -h` for the details |
| `scripts/registry_merge.py` | The merge of notation/registry.yaml of the handbook, entry by entry: run `uv run python scripts/registry_merge.py HANDBOOK` at a conflict in the registry, then `git add notation/registry.yaml`; with `--check` it says what a merge lost against main |
| `scripts/roadmap_status.py` | The `status` of each volume in the roadmap of the handbook, from the chapters on disk and in the latest release: run `uv run python scripts/roadmap_status.py HANDBOOK --write` after a volume starts or is complete, and after a release |
| `scripts/roadmap_paths.py` | The roadmap of the handbook against `roadmap.yaml`: the `budget` and the `prerequisites` in the `volume.yaml` of each volume with a folder; the reading paths (`paths.md`); the list of volumes (`volumes.md`); the summary table and the totals of each shelf file; the table of `docs/roadmap.md`. Run `uv run python scripts/roadmap_paths.py HANDBOOK` after each change of the roadmap or of a budget; `--write` corrects the rows, but never a `volume.yaml`. It also names the redundant prerequisites |
| `scripts/tabcheck.py` | The tables of symbols of every volume against notation/registry.yaml, and labels that two volumes define: run `uv run python scripts/tabcheck.py HANDBOOK` on a full checkout before the full check, when a branch adds a symbol, a label or a folder. With `--volume CODE` it reads the tables of one volume, also in a sparse checkout |
| `scripts/altpatch.py` | Corrects the English alt texts of figures without a draw: it edits the string of the alt in each program and writes the new alt and the new hash into the record of the committed pictures, in English and in each language, and it stops when anything else would change. Run `uv run python scripts/altpatch.py HANDBOOK EDITS.tsv` with lines of volume, figure, old piece, new piece |
| `scripts/f003.py` | Lists the committed pictures, in English and in each language, that are behind their programs, for whole volumes and in seconds: run `uv run python scripts/f003.py HANDBOOK [VOLUME ...]` after each change of a figure program, since a program that holds several figures needs a new draw of all of them |
| `scripts/overfull.py` | The boxes that are too wide in the books of a build, from the logs of TeX, with the source line of each one |
| `scripts/termcheck.py` | The bold terms of one translated chapter against the concept registry, with the forms of the language, as `mhb check` reads them (I002) |
| `scripts/tiekind.py` | The kinds of the Lean ties in a checkout of math3-lean, from the source and before its build, as `mhb check` matches them to the kinds of the labels (L002): run `uv run python scripts/tiekind.py LEAN_ROOT [PATH ...]` before each merge of Lean ties |
| `.github/` | The workflow, Dependabot and the pull request template |

## License

The code is under the MIT license (see `LICENSE`).
