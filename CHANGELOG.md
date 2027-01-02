# Changelog

All notable changes to math3-agent are in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.58] - 2027-01-03

The site check takes the texts of the Classics tab as they are. No book gets a new key and no figure is drawn again.

### Changed

- The check of the site accepts the dashes and the words of the old works on the pages `classics/read/` and `<lang>/classics/read/`, which math3 takes from math3-classics.

## [0.2.57] - 2026-12-31

With `MHB_SHELVES=1`, the pages inside the books of each shelf go to a site of their own, as https://math3-a.tamnd.com, and the home pages and lists stay at https://math3.tamnd.com, so that each site has its own limit of 20,000 static files. Without the setting the site is built and deployed as before. No book gets a new key and no figure is drawn again.

### Added

- `mhb publish` and `mhb site deploy` with `MHB_SHELVES=1` split the built site into the main site and one static site for each shelf (`mhb/shelves.py`), check it, deploy the shelves first and the main site last. `mhb site shelves` only splits, and prints the pages and files of each site. The old addresses redirect from the main site with status 302 (`MHB_SHELVES_REDIRECT`).
- `last.json` of `mhb publish` has `sites`, the static files of each site, when the site is split. `assets` is then the number of the largest one.

### Changed

- The script of the 404 page (`site/moved.js`) finds the links of the page by their path, so that it also works on the site of a shelf, where they name the main site. At https://math3.tamnd.com it does the same as before.

## [0.2.56] - 2026-12-29

A long title of a box breaks into lines in the PDF, and a line past the right margin is a warning of `mhb build`, also for a book taken from the store. `mhb check` gives S004 for a `{#...}` that is no label, the dry run of the reader (P001) finds markup left on a page, and the new warning S019 finds a proof block that ends in a hand-written end mark, which printed two marks. A reference to an equation alone in parentheses prints one pair, "(1.11)", not "((1.11))", and the index of a book in a language other than English takes a long bold term: the Vietnamese books get 686 more entries, and three of them give I002, a warning. `tex/math3.sty` changed, so every book gets a new key and builds again, in English and in Vietnamese; no figure is drawn again. The dry runs of the reader in `mhb check` run once again (`reader.py` changed), and so do the text rules of each file (S019). The tables of `docs/quality.md` of the handbook get the row of S019 with `mhb rules --write docs/quality.md`.

### Added

- `mhb build`: a line past the right margin of the PDF by 5 pt or more is a warning in the log of the build. It gives the width, the kind (text, a display, a table or code) and the line in the Markdown source, at most 10 of them for each volume, and the last line of the build counts them in each volume. The build still passes. The list goes into `report.json` (`overfull` of the volume), and it is kept with the book in the store, so a release that takes a book from there names them again. v0.1.74 had formulas up to 60 pt past the margin (G16, N24), and its log said nothing (#149). `scripts/overfull.py` uses the same code, now in `mhb/overfull.py`.
- `mhb check`: S019, a warning, for a `::: proof` block that ends in a hand-written end mark, in English and in each language: `∎` after the text, inline math with the mark only, as `$\square$`, or a display that ends in `\qquad \square $$`, also with the closing `$$` alone on the next line. mhb puts its own mark at the end of each proof block, so these proofs printed two marks; G14 Chapter 5 has 24 of them in each language. A formula with `\Box` as an operator and a proof outside a `::: proof` block get no warning. The tables of `docs/quality.md` get the row with `mhb rules --write docs/quality.md` (#153).

### Changed

- `mhb check` gives S004 for a `{#...}` that is no label after `$$`, as `$$ ... $$ {#eq:nsqz-K}`: the converter reads only a label in lower case, so the page and the EPUB of G16 in v0.1.74 printed "{#eq:nsqz-K}" as text, and mhb 0.2.52 said nothing. The same for a `:::` block whose label is no label (before, "is not a block of the format") and for a `{#...}` in the braces of a block, which the converter does not read. A labelled display in a step of an `::: algorithm`, which the converter does not number, gets S004 too (G8 `eq:jac-program`, G9 `eq:trnv-krawczyk` and P7 `eq:mnlb-cv` printed their labels in v0.1.74). A heading had the fault already; it now gives the form of a label.
- The dry run of the reader (P001) finds markup left in the text of a page, whatever the cause: a `{#`, a `[[` or `]]` that is no concept reference, and a `:::` at the start of a line, outside code, math and SVG. One fault at each file, with the marks and their number, beside the fault for a concept reference that prints as written.

### Fixed

- A reference to an equation alone in parentheses, as `(@eq:sum)`, prints one pair: "(1.11)", not "((1.11))", in the PDF, the EPUB and the reader, in each language. The reference prints its own parentheses, so the converter leaves out those of the text. Handbook main has 540 of them in English and 540 in Vietnamese, in 72 volumes (N23 31, G3 24, G14 16, ...). Parentheses with more text, as `(by @eq:sum)` or `(@eq:a and @eq:b)`, stay as they are. An equation of another volume prints its code once: `N4 (@eq:x)` is "N4 (7.3)".
- The PDF: a long title of a box breaks into lines inside its tab. A title of more than about 70 letters ran past the right edge of the page, as "Một chứng minh trước một kiểu tấn công không phải là chứng minh trước mọi kiểu tấn công" of C9 §5.7 and a box of G9 §11.9 in Vietnamese (v0.1.74). The tab is now at most 30 pt narrower than the box, the lines break at spaces only, and the text of the box starts below a title of two lines. A title of one line, also with the stacked marks of Vietnamese, is as before, and so is the page count: F1 in English, with 369 boxes, has 455 pages before and after, with the same text on each page and, at 40 dpi, the same picture of each page. `tex/math3.sty` changed, so each book gets a new key and builds again; no figure is drawn again.
- The index of a book in a language other than English takes a long bold term. Up to mhb 0.2.55 it took no bold text of more than 6 words, in each language, and Vietnamese writes each syllable as a word: "Bài toán kích thước mạch nhỏ nhất" (7 words) is "Minimum circuit size problem" (4), so the Vietnamese index of D14 had neither it nor "họ hàm giả ngẫu nhiên đối với các mạch". Now a term of the concept registry in the language of the book, or bold inside a concept reference, goes in at any length, and other bold up to 10 words. English keeps its 6, and its books do not change. On handbook main the Vietnamese books get 686 more entries (18,681 to 19,367) in 95 volumes (G13 25, G7 24, G8 22, D14 22, G14 21, ...), none less; 683 of them are terms of the registry. The other three now give I002, a warning, as each is not the term of a concept homed there: A1 §13.2 "phân tích giá trị kỳ dị rút gọn", P2 §4.2 "giá trị ước lượng hợp lý cực đại" and D11 §1.2 "Thử dự đoán trên một mục mới".

## [0.2.55] - 2026-12-28

The fault of the reader for a concept reference that prints as written reads only the text of a page, not the attributes of its tags. With mhb 0.2.54 the alt of a picture with `[[` in it gave P001 with no reference in the text. No book gets a new key and no figure is drawn again; the dry runs of the reader in `mhb check` run once again (`reader.py` changed). The fix can only take faults away: a volume with no fault under 0.2.54 has none under 0.2.55.

### Fixed

- The reader: a concept reference that prints as written (new in 0.2.54) was looked for in the attributes of the tags too, as the alt of a picture. The alt of the figure f6-mnd-laws of F6 (v0.1.72), "with [[a, b]] above and [[a], [b]] below", a list of lists, gave P001 at `content/F6-category-theory/08-monads/02-mnd-definition.md`, where the text has no reference. The attributes are now left out, also an attribute in quotes with `>` in it; a `[[` in the text of a page, also right after such a picture or in a caption, is a fault as before.

## [0.2.54] - 2026-12-28

A term in bold inside a concept reference, as `[[derandomization|**Derandomization**]]`, prints as a link on the site, in the PDF and in the EPUB, and `mhb check` finds a `[[...]]` that prints as written: C003 for an id that is not valid, as `[[nilpotent group]]`, and a fault of the reader for a reference left on a page. `mhb pack` writes the handbook as one file for learn3. Only the books of D14, T3 and G12 (English and Vietnamese) get a new key; no figure is drawn again. The dry runs of the reader in `mhb check` run once again.

### Added

- `mhb pack`: the handbook as one file for [learn3](https://github.com/tamnd/learn3), `build/math-<edition>.pack`. It has the volumes, chapters and sections, the concepts, the items (statements, exercises, figures and equations) with what each one uses, the Lean statements and the notation as JSON, and each section, hint and solution as HTML, in English and in each language with a translated file. A reference in the HTML is the label itself (`thm:x`) and a concept is its id, also into another volume. `--volume` and `--lang` take a part of the handbook, and `--edition` gives the number of the edition. `--after OLD.pack` fails when a label, a section or a concept of the older pack is gone and `redirects.yaml` of the handbook does not say its new name.
- An exercise can name the concepts that it trains: `{level=2 concepts=basis,dimension}`. `mhb check` gives C003 for an id that the registry does not have, and C006 for a concept with its home in a volume that is not a prerequisite. The books and the site do not change.
- `mhb check` and `mhb check --lang`: C003 for a `[[...]]` that the converter does not read as a concept reference, so that the site, the PDF and the EPUB print it as written. That is an id that is not one of the registry, as `[[nilpotent group]]` with a space or `[[Group]]` with a capital (an id has lower-case letters, digits and hyphens only), or a text after `|` with a bracket in it or that goes on to the next line. The hint gives the id of the form of the registry, as `[[nilpotent-group]]`. The forward form, `[[id>]]` and `[[id>|text]]`, is a reference and gives no fault; code and mathematics, as `$k[[x]]$`, are not read. On the handbook of 2026-12-28 it finds the 5 places of A15 Chapter 2 in each language, and nothing else.
- The reader: a concept reference that prints as written, with `[[`, in the text of a page is a fault. `mhb site pages` stops, and `mhb check` gives P001 at the file of the reference. The text of `pre`, `code`, `svg` and the mathematics are not read, so `[[2]int` of a program and $[[a, b], [c]]$ give none. Of the books of v0.1.72, D14, T3, G12 and A15 had such references (134, 12, 3 and 5 in English).

### Changed

- The text of the rule C003 in `mhb rules` and docs/quality.md: each `[[...]]` names a concept of the registry by its id, so that it does not print as written.

### Fixed

- A term in bold inside a concept reference, as `[[derandomization|**Derandomization**]]`, prints as a link to the home of the concept on the site, in the PDF and in the EPUB. The converter put the anchor of the index for the bold term right before the term, inside the reference (`[[derandomization|[]{#idx-0}**Derandomization**]]`), and a reference with a bracket in its text is no reference, so it printed as written, with its brackets and its `|`; `mhb check` gave no fault. The anchor now goes before the `[[`. It was so in all versions of mhb. On the handbook of 2026-12-28 this changes the books of D14 (136 references), T3 (12) and G12 (3), in English and in Vietnamese, and no other Markdown: the other books keep their key. The dry runs of the reader in `mhb check` run once again (`md.py` and `reader.py` changed).

## [0.2.53] - 2026-12-27

A citation and a colon at the start of a line prints on the site, in the PDF and in the EPUB, with the new fault S018 for that text and a fault of the reader for a list item that prints empty; a picture of a language that did not draw is the committed one of the language on the page, and the pages give rc 1. Only the two books of F8 (English and Vietnamese) get a new key; no figure is drawn again. The dry runs of the reader in `mhb check` run once again. The CI installs pandoc 3.15, the pandoc of the rebuild.

### Added

- `mhb check`, `mhb check --lang` and `scripts/precheck.py`: the fault S018 for a line, a list item, a quote or a definition whose text starts with a citation and a colon, as `- [@marker2002, Section 3.1]: quantifier elimination`. Pandoc reads that as a link reference definition (see Fixed), and so does an older mhb. The hint says to put the words first and the citation after them. On the handbook of 2026-12-27 it finds 11 lines, all in the notes of F8 (8 English, 3 Vietnamese).
- The reader: a list item that prints empty (`<li></li>`) is a fault. `mhb site pages` stops, and `mhb check` gives P001 at the file of the item. On the build of 2026-12-27 only the four F8 pages of the notes of Chapters 2 and 4 had one, out of 13,112 pages.

### Changed

- The CI of math3-agent installs pandoc 3.15 (it was 3.14), the pandoc of the rebuild of the handbook. 3.12 and 3.15 give the same books.

### Fixed

- A line, a list item, a quote or a definition whose text starts with a citation and a colon prints its text on the site, in the PDF and in the EPUB. The converter writes a citation as `[[Marker 2002](#ref-...), Section 3.1]`, and pandoc read that with the colon after it as a link reference definition with the rest of the line as its address. So the item printed empty (`<li></li>`), and another citation on the page with the same text became a link to that address. This stopped the site step of v0.1.63 at the notes of F8 Chapters 2 and 4: 8 items in English and 8 in Vietnamese (the Vietnamese Chapter 4 prints the English notes), and `mhb check` gave no fault. A plain `pandoc -f markdown` of the source does not show it; the brackets of md.py make it. The converter now escapes the colon after a citation that opens the text of a line (`]\:`, which prints a colon). A citation further in a line stays as it was: on the handbook of 2026-12-27 the Markdown of only the two F8 books (English and Vietnamese) changes, so only those get a new key; the other 210 are byte for byte the same. The dry runs of the reader in `mhb check` run once again (`md.py` and `reader.py` changed).
- `mhb site pages`, `mhb site sync` and `mhb publish`: a picture of a language that the cache does not have (its draw failed) is the committed `figs/<code>/<name>.vi.svg` (or `.png`) on the page and in the EPUB, not the English picture; the English one is taken only when the language has none. When a picture of a language fails to draw, the pages are still written but the command gives rc 1, so `mhb publish` does not deploy them; before, the run printed the count and went on with the English picture. A run in which all pictures draw writes the same Markdown as before, so no book and no page gets a new key. The dry runs of the reader in `mhb check` run once again (`reader.py` changed).

## [0.2.52] - 2026-12-27

New faults of `mhb check` for lists that pandoc prints wrong (S016, S017), `scripts/f003.py` for the pictures that are behind their programs, and a run of `mhb publish` that builds all again with less free disk. No book gets a new key; no figure is drawn again. The dry runs of the reader in `mhb check` run once again.

### Added

- `mhb check` and `scripts/precheck.py`: the faults S016 and S017 for lists that pandoc prints wrong, in English and in each language. S016: a list, a heading, a table or a quote directly under a line of a paragraph or a display, with no blank line; the page prints it as text of the paragraph ("Then 1. the set is open 2. the set is closed"). The handbook had 255 such places in 196 files. S017: an ordered list whose numbers do not run on, as 1, 2, 3, 5, which prints as 1, 2, 3, 4, so that a reference to part 5 names nothing (tamnd/math3-handbook#3483). `mhb/lists.py` has both. No book gets a new key.
- `scripts/f003.py HANDBOOK [VOLUME ...]` lists the committed pictures, in English and in each language, whose record does not have the hash of their program. It reads a shelf in seconds and needs no full check. When one program holds several figures, a change of it makes all of them old, and a draw of only one leaves the others behind.

### Changed

- `mhb publish` needs less free disk for a run that builds all again (a new mhb that changes the filters or the templates). A new book, a new HTML of a volume from pandoc and a new page of `site/tex.mjs` now remove at once the old ones of the same volume or page that the run did not use, as soon as the new one is built and passes. Before, the old ones stayed until the prune after the release, so the books (about 1.5 GB), the HTML (about 1.3 GB) and the pages (up to 0.6 GB) were on the disk twice. The run sets `MHB_REPLACE_SINCE` to its start time for its steps; `MHB_REPLACE=0` turns this off. An entry that the run used is never removed, so a run that fails keeps all that the next run reuses. A book takes its volume and language from its EPUB, and an HTML from its first page, so the entries of an older mhb are replaced too. A page of `tex.mjs` uses `pages.json` in its store, which the first run writes. The key of `tex.mjs` leaves out the lines of its store code, so no page is rendered again. The dry runs of the reader in `mhb check` run once again (`reader.py` changed); no book gets a new key.

## [0.2.51] - 2026-12-27

New rules of `mhb check` (S015, R012, R013 and the empty caption of a figure as P001), the whole text of a caption or a box title that starts with "(a) " on the site, a Vietnamese book for each volume with a whole chapter in Vietnamese, and a PDF that keeps a bold head with what follows it and gives the right page of a reference. Each book is built again once; no figure is drawn again.

### Added

- The reader: a figure whose caption has no text after its number is a fault: `mhb site pages` stops, and `mhb check` gives P001 with the file of the figure. Before, about 958 English and 952 Vietnamese figures had an empty caption on the site and nothing told of it.
- `scripts/roadmap_paths.py HANDBOOK [--write]` compares the roadmap with `roadmap.yaml`: the budget and the prerequisites in the `volume.yaml` of each volume with a folder, the volumes of each reading path with their order, count and pages, the rows and totals of `volumes.md` and of the shelf files, and the table of `docs/roadmap.md`. `--write` corrects the rows of the pages, but never a `volume.yaml`. It names the redundant prerequisites. No book gets a new key.
- `mhb check` and `scripts/precheck.py`: the fault S015, a letter that no font of the books has, with its file, line and column, in the text (English and translations) and in `refs/`. Before, only the build of the PDF found it. The check reads a table of the letters of the fonts, `mhb/letters.txt` (`python -m mhb.letters` writes it), so it needs no TeX. No book gets a new key.
- `mhb check`: the warning R012, a noun of a numbered thing right before a reference of another kind: "Weyl's theorem @cor:man-weyl" prints "Weyl's theorem Corollary 8.2". The hint puts the reference in parentheses. R011 stays the warning for the kind word of the reference itself. No book is built again (#106).
- `mhb check`: the fault R013, a reference with a capital in its kind, as `@Thm:x`. The kind of a label is lower case, so this was no reference: the page and the book printed "@Thm:x" as it is, and the check said nothing. The fault is in the text of the pages and in the captions of the figures, in English and in each language, and not in code or formulas. The hint gives the reference in lower case. No book gets a new key (#121).
- `MHB_JOBS` counts for `mhb check` too: the processes of a check are `--jobs`, else `MHB_CHECK_JOBS`, else `MHB_JOBS`, else the cores less two (#121).
- The reader: a translated page whose English file changed since the translation (a stale file, or a draft that is behind) shows the older text, as before, and now has a short note that says so, with a link to the English page (`site.page_stale`, in `WEB_ONLY`: no book is built again).

### Changed

- The key of the dry runs of the reader in `mhb check` (P001, P003) now holds only what shapes them: `reader.py`, `texcheck.py` and each module of mhb that they import, found from the import statements (`web_modules`, 34 files with `figlib/`), the functions of `check.py` that run the dry run (`WEB_CODE`), the data files of mhb, the assets that they read and the version of pandoc. A new mhb that changes only other modules (the rules, the other checks, the releases, the books) keeps the stored dry runs. Before, each module of mhb but eight was in the key; the files of `figlib/` and `letters.txt` were not, and now are. A test runs the reader and finds no module of mhb that the list does not hold. This release changes `md.py`, so each dry run runs once again (#121).
- A release of a language (`mhb release`, `mhb publish`) includes each volume with at least one whole chapter in the language: chapter.yaml and all the pages of the chapter, its solutions too, are translated, and `mhb check --lang` gives no fault in the files of the volume. Before, every file of the volume had to be translated and none stale, so no Vietnamese book came out. A part that is not translated is in English with the note "not translated yet", and a stale file or a draft of an older English text stays in, as the website shows it. The notes say how many chapters are in the language ("1 of 2 chapters in Tiếng Việt; the rest in English"), and so does the page of the volume on the website, with a line under the downloads (#121).
- `check_site.py` reads the pages in processes: `--jobs N`, else `MHB_SITE_CHECK_JOBS`, else `MHB_JOBS`, else the cores less two; a site of fewer than 200 pages is read in one process. A check with no cache (a new account, a new version of the script or of the banned list) took more than an hour for 19,096 pages; the same functions in 8 processes took 605 s (#121).

### Fixed

- The site: a caption or a box title that starts with a list marker, as "(a) ", "(i) ", "1. ", "A.  " or "a) ", shows its whole text, with each marker printed once as written. Pandoc reads such a text as an ordered list, and `filters/site.lua` took only a paragraph, so the caption was empty. The PDF and the EPUB (`filters/mhb.lua`) now also keep the later items of a list on more lines, the paragraphs after the first and the roman markers after "(x)".
- The reader: the note on the page of a translated volume gives the count of translated files and "The rest is in English" only while some files are English. With every file translated it says only that the translation is a draft, or nothing.
- `mhb check`: two processes of a check that write the store of the rendered formulas at the same time lose no formula of the other. They now read the store again and write it while they hold a lock file (`katex-*.txt.lock`). Before, a process could write over the formulas that the other one had just added, and the next check rendered them again (#121).
- The PDF: a paragraph that is only a bold head (for example "**Hints.**" or "**What you need.**") stays with the list, the table, the display or the listing after it. Before, the head could stand by itself at the foot of a page.
- The PDF: the page number of a reference ("Exercise 1.18, p. 44") is the page of the head it names. When an environment moved to the next page, its anchor stayed on the page before, so about 1 in 20 of these numbers was one too small. The same change puts right the pages of the solutions, of the check boxes and of the figures.
- `scripts/overfull.py` reads the new command `\mhbstheadline`, so it names the head near a wide line.

These changes are in `tex/` and `filters/`, so each book (PDF and EPUB, each language) gets a new key and is built again once. No figure is drawn again: the figure keys do not change.

## [0.2.50] - 2026-12-26

A patch of 0.2.49 for `mhb publish` on a Mac, so that the build of the site needs less free space on the disk. The books, the figures and the pages of the site do not change, and they keep their keys: only mhb/publish.py and site/squeeze.py change.

### Added

- `mhb publish`: the summary has a line "disk": the free space of the disk of the state folder at the start, the least during the run (read every 10 s, with its time and the step before it) and at the end. So the log of a run tells which step needs the space.

### Fixed

- `mhb publish` on a Mac: the disk peak of the site build. tex.mjs wrote the pages faster than site/squeeze.py compressed them, so in the run 20261225-214337 about 4 GB of the disk came back only with the last pass after tex.mjs, and the hourly releases stopped for want of space. Now the command that squeeze.py watches (tex.mjs, fingerprint.py) stops while more than `MHB_SQUEEZE_MB` megabytes (default 256) of the files it wrote are plain, and goes on when they are compressed. The line of squeeze.py gives the most plain megabytes that waited. No byte of the site changes.

## [0.2.49] - 2026-12-24

### Added

- `MHB_FIG_JOBS`: the processes that draw the figures of the volumes (`mhb figs`, `mhb build`, the site); the default is the cores, as before. Each process now draws one volume and ends, so that it does not keep the memory of the programs of a large volume (about 1 GB) for the next one: on a Mac, 10 processes filled the memory and the disk. No drawing and no key changes: the key of the stored labels reads the line of the pool of 0.2.48 (`FIG_POOL_AS_HASHED`).
- `mhb check`: the warning S013, TeX in a row of a pipe table outside `$...$` and code: a command such as `\alpha`, a power `x^2`, a group `x^{n}` or `a_{ij}`, or a subscript of one letter `F_p`. The reader, the EPUB and the PDF print it as it is. No page and no key changes.
- `mhb check`: the warning S014, a formula in words in a row of a pipe table of `summary.md`: the name of a Greek letter (alpha) or a sign `=`, `<`, `>`, `->` outside `$...$`, code and references. Names of the subject that are words ("gamma function", "Dirac delta", "beta numbers", "số beta") do not count, and in Vietnamese the names that are also Vietnamese words (phi, pi, ...) do not count. A row with S013 gives no S014.
- A Lean box of a tie whose docstring has "Partial:" has the title "In Lean (partial)" and a line under it: in English, "The Lean statement covers only part of the text:" and the text after "Partial:"; in another language, a fixed sentence and a link to the statement in math3-lean, since the docstring is English. Only the books of the volumes with such a box get a new key: `book_builder_hash` leaves out the new messages (`IN_MARKDOWN`), which the Markdown of the volume holds.
- `scripts/altpatch.py` corrects English alt texts of figures without a draw. It edits the alt in the program (the rest of the syntax tree stays the same) and writes the new alt and hash into the record of each committed picture, in English and in each language. It stops at a picture that was not current, a PNG, or an alt that is no plain string.

### Changed

- The reader: in a chapter with a page for each section, the sections in the order of reading, and the exercises as the last of them, share pages of up to `MHB_JOIN_KB` kilobytes (700 by default; 0 gives each section its own page, as before). The size is that of the page after KaTeX, less the template: each formula counts about 311 bytes and 141 for each sign inline (633 and 137 on a line of its own), as measured on 939 pages of the reader, and the hints, solutions and answers and each figure count as they go in the page. A phone shows a joined page as fast as the slowest pages of one section: their math is mostly in closed solutions, which the browser does not lay out until the reader opens them. A chapter gets the fewest pages, and the cut makes them as even as possible. The English reader chooses the pages; a translated reader has the same pages. The opening of the chapter keeps its page. Each section keeps its heading, its anchor and each id in it; a joined page lists its sections at its top ("On this page"), and the contents of the volume and the list of the chapter link each section at its anchor. The site has fewer static files (Cloudflare Workers Free takes 20,000). The figures and the books keep their keys.
- The old URL of a section on the page of another section goes to its anchor there with no Worker code: `_redirects` has a 301 rule for as many as fit (English first, in the order of the volumes; the static rules stay 200 under the limit of 1,900), and the 404 page sends the others. `build.sh` puts the script of the 404 page (`site/moved.js`, from the map `/read/moved.json`) into the head of `404.html`, with a link to the map of the site for a browser without JavaScript, and stops when `404.html` has no place for it. An unknown path in a volume links the first page of the volume, and a Vietnamese path gets the Vietnamese text. After a deploy, `mhb publish` checks one old URL that has no rule.
- Each reader has a sitemap of its pages (`/read/sitemap.xml`, `/vi/read/sitemap.xml`), with the canonical URL of each page and no old URL of a section; `build.sh` names them in `robots.txt`.

## [0.2.48] - 2026-12-24

The figures and the books of 0.2.46 and 0.2.46.1 keep their keys: with the pages of v0.1.50 this release finds the drawing of each figure in the store and gives each book the input key of 0.2.46. It also has the changes of the site of 0.2.46.1 (below), which 0.2.47 did not have.

### Fixed

- `mhb check`: a process of the pool that a signal or a crash ends (a library on macOS can stop a fork of a process that has threads) no longer stops the check. Its volume and the volumes after it run in the check itself, one after another, with the same diagnostics and the same output, and a note on stderr says so.
- The input key of a book (`book_builder_hash`) does not take `latex.nice()`, the priority of pandoc and tectonic: it reads the `nice()` of mhb 0.2.46 in its place. With mhb 0.2.47 the new `MHB_NICE` gave each volume a new input key, so the first release with it wrote the LaTeX and EPUB sources of every book again (no tectonic, since the output keys were the same).

### Changed

- The store of drawings keeps the alt that a run of a figure program gave (`alt.json` beside the drawing, under its stamp, with a hash of the source of figlib and the version of numpy). A pass of `mhb figs` with nothing to draw ran each program whose alt is no plain string, to write the record of its picture: about 11,000 program files of the handbook, in `mhb figs`, again in the site build of `mhb publish`, and in the pass of each language. Now it runs none.
- In one `mhb publish`, a volume whose figures a pass finished with no failure, at the same commit of a clone with no change, is not looked at again by the next pass (the books, then `website.sync`). A pass over many volumes prints a line each minute, so that a long pass is told from one that hangs.

## [0.2.47] - 2026-12-23

### Fixed

- I006 of `mhb check --lang`: a figure whose program fails (or whose sidecar does not read) gives a warning, "figure NAME: its program does not run here (ValueError: ...), so its labels were not looked at". Before, the label report left the figure out with no line, and the check said 0 faults although it did not look at its labels (#114). The labels of the volume are then not kept in the store, so the next check runs the programs again.

### Changed

- The stamp of a figure that uses figlib (its key in the cache and in the store of drawings) has `figs.FIGLIB_DRAWING`, a number that goes up by hand when a change of figlib changes a drawing that exists, and no more the sha256 of the source of figlib. Before, each new feature of figlib drew all the figures that use it again: with 0.2.46 that was 9558 of the 10033 programs of the handbook in the release, as `scatter` and `halo=` came in. A drawing in the store under the stamp of mhb 0.2.43 to 0.2.46 (`figs.OLD_LIBRARIES`) serves the new stamp, in English and in each language, so the new formula draws no figure again. A raise of `FIGLIB_DRAWING` draws them.
- `mhb check` runs the work of each volume in a pool of processes: the converter and the checks of a volume, the dry run of the reader with KaTeX (P001, P003) in English and in each language, and the terms and the figure programs of a translation (I006). `--jobs N` (or `MHB_CHECK_JOBS`) sets the count, the default is the cores less two (as for `mhb build`) and never more than the cores, and `--jobs 1` checks one volume after another as before. Each process is a fork of the check after the first pass that does one volume and ends, so the memory of the figure programs of a volume goes back to the system after it (in one process, the programs of all the volumes of `mhb check --lang vi` grew to 4.9 GB in a release on the Mac). The check adds the results and the printed lines in the order of the volumes, so the diagnostics and the messages do not change. Where the system has no fork, the check uses one process. In a cold `mhb check --lang vi` of the whole handbook on server4 (with the dry run of the reader, at a load near 140), the one process of 0.2.46 grew to 2.4 GB (PSS); with 6 processes the sum stayed under 3.1 GB and one process under 1 GB.
- The labels of the figures that `mhb check --lang` keeps (check_store()/figlabels/) have a key from the code that runs the figure programs (mhb/figs.py, mhb/figlib/ and the modules they import), and not from all of mhb. The key also has the program, the files beside it, its sidecar of the language, and the versions of numpy and matplotlib. Of a picture (.svg, .png) the key takes only the hash of the program in its record, which I006 compares, and of a PDF nothing. A draw writes other metadata into the pictures, so with their bytes the key changed after each draw (24 volumes on the Mac after the figures of a release, C6 and F5 during a check on server4) and the programs ran again. Before, each new mhb ran every figure program of every volume again in the first check of each language.
- Two processes of a check that render formulas with KaTeX keep the formulas that the other one rendered in the store (texcheck.py).
- `scripts/precheck.py` stops with "precheck: FAULT S003, a concept is defined twice (keep the one that is on main)" when two files of concepts/ define one id, also against the files of origin/main, and with a fault for an entry of notation/registry.yaml whose LaTeX holds its own macro. In a sparse checkout it leaves out the S003 of a symbol whose volume is only not checked out. It also stops on a key that one entry of concepts/*.yaml or notation/registry.yaml has two times (double_keys).
- S003 of `mhb check`: a key that one entry of concepts/*.yaml or notation/registry.yaml has two times, at the line of the second key. YAML keeps the last value and drops the first without a word, and a rebase left the old and the new Vietnamese term in entries of main (#3108, corrected in #3110).
- The YAML of the check (the concepts, the references, the registry, the front matter of each file) is read with libyaml, the C reader of PyYAML, when PyYAML has it (mhb/yamlio.py). The data is the same: the constructor and the resolver of the types are those of yaml.SafeLoader, and a text that libyaml does not read goes to the Python reader, so an error has the words of yaml.safe_load. In a profile of `mhb check --volume N7` the Python reader of YAML was about a third of the time.
- The dry run of the reader (P001) takes the hash of the Markdown of a volume that the check made before, and does not convert the volume a second time for its key.
- site/hourly/com.math3.hourly-release.plist.in runs the hourly release at Nice 0 and without LowPriorityIO, so the release gets the cores when the Mac has work beside it.
- The tools of a book build (pandoc, tectonic) run at `nice -n $MHB_NICE`, 10 when it is not set, and with no nice for 0. `mhb publish` sets `MHB_NICE=0`, so the builds of a release run at the priority of the release. On 2026-12-23 the release at nice 10 on a loaded Mac got almost no CPU: in the figure phase its 10 workers had 7 to 17 s of CPU each in 13 minutes, while three helpers at nice 0 drew the 230 figures of S16 in 188 s.

## [0.2.46.1] - 2026-12-23

A patch of 0.2.46 for the site, so that the reader stays under the 20,000 files that Cloudflare takes for the static files of a site. The site of v0.1.50 had 19,715 files.

### Changed

- The web reader puts some parts of a volume on one page. How to use the book, the test "Are you ready?", the answers to the test and where next are on the page of the first of them, and the appendix Index is on the page of the appendix Notation, at `#index`. Each part keeps its anchor, and its heading is one level lower. The contents of the volume list each part at its place with a link to its anchor, the links of the pages go to the anchor, the pager goes over the parts, and the links to the same page in the other languages give the new URL. The `_redirects` of the site sends the old URL of each part to its anchor, with one static rule for each URL. A group with more than 700,000 bytes of HTML keeps a page for each part, and a translated reader takes the choice of English, so the URLs are the same in each language. With the pages of v0.1.50 the reader has 444 files fewer for the guide and 152 fewer for the appendices, and `_redirects` has 596 static rules.
- The build stops when `_redirects` would have more than 1,900 static rules (Cloudflare takes 2,000) or more than 100 dynamic rules, and `mhb site pages` prints the count of the static rules.
- A translated reader links the English `cover.svg` of a volume when the picture is the same, and only the comment at its top is different. In v0.1.50 that was 88 of the 89 Vietnamese covers.

The figures, the books and their keys do not change: mhb/cover.py and the strings are as in 0.2.46.

## [0.2.46] - 2026-12-23

### Added

- `mhb check` gives F008, a warning, for a picture of a figure with a decorator, in English or in a language, whose record has no alt. The hint tells you to run `mhb figs` when the decorator has an alt, and to give the decorator an `alt=` when it has none. A `tikz()` or `draw()` program has no place for an alt and gives no F008. The tables of docs/quality.md of the handbook get the new row with `mhb rules` (#86).
- `scripts/registry_merge.py HANDBOOK` merges notation/registry.yaml of the handbook entry by entry, by symbol, field and `local` scope, in place of a merge of its lines by hand. It stops when both sides changed the same field, when the branch lost an entry, a field or a scope that the merge base has, and when an entry has no `volume` or no `meaning`. With `--check` it compares the registry on disk with main and changes nothing. A merge by text dropped a `volume:` line of C8 where two added blocks met, and only the full check found it.
- `scripts/roadmap_status.py HANDBOOK [--write]` sets the `status` of each volume in the roadmap from the chapters of the checkout: `released` when the latest release has every chapter, `review` when only the checkout has them all, `writing` when the volume has a volume.yaml but not every chapter, and `planned` for the rest. It keeps `redirect` and `withdrawn`. With `--write` it changes the shelf files and exports roadmap.yaml again.
- `scripts/tabcheck.py HANDBOOK` checks the tables of symbols of every volume against the registry, and finds a label that two volumes define, in about one minute and with no slot. A new symbol of D5 took the symbols of tables in A8 and C5, and a chapter folder had the name of one in A5; `scripts/precheck.py` prints the lines of one volume only. With `--volume CODE` it reads the tables of one volume in a few seconds, also in a sparse checkout: two symbols of N11 had a concept with its home in another chapter (C007), and one of them cost a full check.
- `scripts/tiekind.py` checks the kinds of the Lean ties in a checkout of math3-lean from the source, with no Lean and before the build: for each `@[book "label"]` it finds the declaration, gives it the kind that `BookExport.lean` writes to book.json (a theorem, a statement for a def whose type ends in `Prop`, a definition, a structure and so on) and checks it against the table of L002, so a `def:` label on a theorem is a fault before the pin of the handbook. It skips comments and docstrings, so the examples in the docs of `Math3/Core/Book.lean` give no fault. On math3-lean v0.2.20 it gives no fault, and on the main branch after #229 it gives the 2 faults of C5 that `mhb check` would give at the next pin.
- figlib: `scatter(pts, color, r)` draws a cloud of many dots. Each dot is a line of no length with a round cap, and one path of TikZ holds 500 dots, so a dot takes about 30 bytes of the SVG and not about 200 as with `point`, and TeX draws tens of thousands of them (with `point`, TeX stopped near 7500). Labels keep clear of the dots.
- figlib: `number_line(..., halo=True)` puts its numbers on a white box, and `angle(..., halo=True)` its label. Without the option, the TikZ of a figure is the same as before, byte for byte.
- A sidecar of the labels of a figure, `i18n/<folder>/figs/<code>/<program>.yaml`, can give the alt of each figure in the language, in a map `alt:` from the name of the figure to its alt. `mhb figs --lang vi` writes it into the record of the Vietnamese picture, and a figure that is not in the map keeps the English alt. A sidecar with only `alt:` and no label draws no second picture: the Vietnamese books and pages show the English picture with the Vietnamese alt. A new alt changes the record of a picture, not its drawing. `mhb check --lang vi` gives I007, a fault, for a name in `alt:` that is no figure of the program, or whose alt is no text.
- The web reader and the EPUB give each figure the alt of its record, in a translated book the alt of the sidecar and else the English one, and the caption when there is none. Before, the alt was the caption in the web reader and "Figure N" in the EPUB, so the alt of the programs reached no reader. The alt is in the Markdown of the volume, so an edit of an alt in a sidecar builds the pages and the books of that language and volume again, and no other. The PDF does not change.

- `mhb check` reports a heading that prints its attributes (P001, a fault, at the source file of the page): a title whose text in the HTML still has `{#id`, because pandoc read a part of the title as emphasis and so did not see the attributes at its end.

- `mhb check` gives S003, a fault in every check, for a macro of notation/registry.yaml that LaTeX or KaTeX already knows, when the registry gives it another body (`\\deg` for `\\operatorname{degree}`). The build would put that body for the command in every book. A body that KaTeX gives the command too, as `\\mathbb{N}` for `\\N`, is no fault. The list of the commands is site/katex-commands.txt, which site/katex-commands.mjs makes from the KaTeX of the site, and a test compares the two.
- `scripts/volcheck.sh REF VOLUME [en|vi|both]` runs the full check of one volume at a pushed branch or commit of the handbook on a shared check host, in a slot and in a checkout of a small pool. The checkout stays on the disk, so the next check writes only the files that differ and not the whole handbook (1 GB, 30,000 files). It writes a RESULT line with the real exit code for each language, also when the run times out, gets a TERM or INT, or loses its ssh connection. `scripts/hbstore.sh` lets the clones of the handbook on a host share one object store, and it shows for each clone that no object is lost. Both scripts were in use on the check hosts and are now in the repository, with a usage text (`-h`) and no data of a host: the folder, the mhb and the slot command come from the environment.
- `mhb check --no-web` (and a check with `MHB_NO_WEB=1` or no pandoc) renders each formula of the source files of the checked volumes with the KaTeX of the site (P003), with the macros of the registry written out as the build writes them. A fault is at the file and the line of the formula, and a file of a translation is text of a page in its language. Before, only the dry run of the reader rendered the formulas, and the volume checks of the pull requests run with `--no-web`, so a formula that KaTeX refused showed first in the release: on December 22 the release stopped with 480 P003 faults from two entries of the registry. With no node the check prints one line "P003 skipped: no node", as before. A formula that rendered is kept by its hash, so the next check renders only new formulas. On server2 the first render of A1 (22197 formulas) took 45 s, and C9 took 13 s.
- docs/notation.md gives the rule for a change to notation/registry.yaml: a pull request checks only its own volume, the check of the registry and S003 run in every check, and the release renders every formula.
- `mhb check` gives W009, a fault, for `--` or `---` in the prose of a page (outside code, display math and comments) and in the text fields of the YAML files, and for an en or em dash in the text fields of refs/ and concepts/, which W001 does not read. Pandoc prints `--` as an en dash and `---` as an em dash, and the style of the books has no dashes. The row for W009 in docs/quality.md of the handbook comes with the joint branch.
- A build stops with a fault when the PDF has a missing glyph: the log names each letter, its code point and count, and up to five source places (`file:line`) where it stands, so a failed release run can be fixed fast. Before, the PDF showed nothing in place of the letter and the build passed. The fix is a font in `CHAIN` or a drawing in `LOOKALIKE` of mhb/fonts.py.
- In a Vietnamese book (PDF, EPUB and site) the kind words of a citation locator are in Vietnamese, from the same `kind.*` words that the cross-references use: `[@x, Theorems 2.1 and 2.3]` prints `Định lý 2.1 và 2.3`, `Chapters 4-6` prints `Chương 4-6`. A word that is not a kind, page locators such as `pp. 12-15`, and the title of the cited work do not change.
- On a Mac the site build keeps its pages compressed on the disk (site/squeeze.py, called by `reader.run` after each volume and by build.sh around tex.mjs and fingerprint.py), so the site takes about 1.7 GB and not 4.1 GB. On Linux it does nothing, and site/tex.mjs does not change, so the tex cache stays valid.

### Changed

- `mhb check` takes the ids of the files for its cache key from the index of git, for each file that git finds unchanged, and reads only the changed and the new files. Before, it read every file of the handbook, 30,000 with the pictures of all volumes, before it looked in the cache. On a check host with a busy disk that was most of the time of a check of one volume: 2 minutes of work in 26 minutes.
- A figure in a page of the web reader has its alt in the `aria-label` of the `<svg>`, and no `<title>`, since a browser shows a `<title>` as a tooltip over the figure. A picture with a `<title>` of its own keeps it, and with no alt that title names it. `site/check_site.py` accepts an `aria-label` in place of a `<title>`.

### Fixed

- A macro of notation/registry.yaml that the LaTeX of its symbol holds, as `\\leftarrow` for `. \\leftarrow .` or `\\Pr` for `\\Pr[.]`, or that is the LaTeX without its dots, only names the symbol: the build does not replace it, and it gives no C007. Before, such a macro got one argument for each dot and a body that held the macro again, and the build put the body in its place five times in each formula of every book. C9 Chapter 1 had these two entries (math3-handbook#2823), and the release of 13:49 on December 22 stopped with 480 P003 faults.
- A `*` or `_` of a page title that opens or closes no emphasis is escaped before the title goes to pandoc, so a title such as `C*-algebras` keeps its anchor and its attributes. Before, pandoc read the star as the start of emphasis and printed the attributes as text: in N7 of v0.1.46 the site showed `C*-algebras {#sec-gelf-c-star num="11.5"}` as the title of Section 11.5 and in the menu, and the 4 links to the section had no anchor. A title that pandoc read correctly gives the same output as before (#94).
- `mhb figs` writes the alt of each figure record from the program: the alt that the run gave, else the alt of the `@figure` decorator, read from the text of the program with no run when it is a plain string. Before, a drawing that was current or that came from the store took the alt of the old English picture, and each Vietnamese record took it too, so a picture that had lost its alt kept the gap on every redraw (the en and vi pictures of `s5-parts-opening`). The key of a figure does not change (#86).
- `mhb figlint` no longer reports a big dot on an axis as `fill-axis`. A round fill at most 12 pt wide (`DOT`), as TikZ draws a dot, is a point on the axis. Before, a dot wider than about 6 pt hid more than `RUN` (6 pt) of the axis, so big filled dots on number lines, as in s2-est-practice and s8-chc-line, gave faults where nothing was wrong.
- mhb sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to 1 when the environment does not have them, so the figure programs run with one BLAS thread, also in the worker processes of `mhb figs`. A value of the user wins. numpy started one thread per core, and on a host with a high load these threads waited for each other: in `mhb check --volume C5 --lang vi` one SVD of `c5-mcp-als` took 12 s and not 0.06 s, and the check was not finished after 50 minutes (#92).
- The PDF prints `ᗮ` (U+15EE), which Mathlib writes for the orthogonal complement, as in `Kᗮ`. No font of the fallback chain has the letter, so the build of C5 reported it as a missing glyph and the PDF showed nothing. Now the LaTeX draws a raised `⊥` of the mono font in one cell of the code font, so the columns of a listing stay in line, and the PDF outline keeps the letter. The source does not change. Only a volume that has the letter gets another body.tex: C5 now, and G6 later (#89).
- `scripts/registry_merge.py` reads a `local:` block that stands below a two-space comment inside an entry, as that of `c_{.}(.)` of D2. Before, the entry ended at the comment, so a merge dropped the block and `--check` did not see it. The script now also stops when it did not read a part of an entry.
- An escaped `\$` in a formula or in the text no longer ends inline math. The pattern of inline math in texcheck, the EPUB, the index, the notation scan and the converter skips `\$`, so F5 Section 2.5 gives no false P003 (17 in en and 17 in vi before).
- A volume code that the author wrote right before a cross-volume reference, as `P4, Theorem 1.2` or `(P4, Theorem 1.2)`, prints once. Before, the book printed `P4, P4, Theorem 1.2`. The author writes only the reference; README.md says so.
- Margin notes do not overlap: a note that would cover the note above it moves down, and a second note with the same home on one page is dropped (P4 en of v0.1.49, pages 54, 86, 114, 178, 240 and 270).
- An algorithm title, a subsection title or a paragraph title is not left alone at the foot of a page: it goes to the next page with the lines after it (P4 en of v0.1.49, pages 55, 96, 157, 337, 344 and 388). An algorithm title asks for room for the lines at the top of its box that do not break, the line of the source and a short listing (`\begin{mhbalgo}[n]` from filters/mhb.lua), since the box moves to the next page as one block when they do not fit. A title right after another title does not ask for space again, so two titles stay together.
- A code block with no language that has a letter beyond ASCII takes the font fallback of the code font, as a highlighted block does. Before, such a letter was a missing glyph.
- The PDF prints `ー` (U+30FC, the long vowel mark of パーセント in S6), which no font of the chain has, as the em dash of FandolSong. The source does not change.
- On the site, `≠`, `∉`, `≢` and the other negated signs are one letter of the text font (site/texrender.mjs). Before, KaTeX drew the slash of its own font over the narrower sign of the text font, so the slash stood beside the sign. All formulas of the site are drawn again once.
- The alt text of a figure on the site, when the record of the figure and the sidecar of the language have no alt, is its caption without the number, with the formulas as plain text (mhb/textmath.py): `$z \mapsto z^3$` gives `z ↦ z³` and `$\frac{2\pi}{3}$` gives `2π/3`. Before, the formulas were missing from it.
- The alt text of a figure in the EPUB, when the record of the figure has no alt, says the formulas of the caption as plain text in the same way (figure_math() in mhb/epub.py, filters/mhb.lua). Before, a screen reader read the TeX source, as `z \mapsto z^3`.

## [0.2.45] - 2026-12-20

### Added

- `mhb check` reports a fence that prints no code block (S012, a fault): a fence with text after it where mhb ends a code block, as ```` ```text ```` used to end one block and open the next (pandoc ends a block only at a fence with nothing after it, so the rest of the page printed as code), and a code block inside display math or inside a figure, whose body is its caption. On the handbook it gives no fault, in English and in Vietnamese.

### Fixed

- A code block inside an `::: algorithm` block prints as code in the PDF, the EPUB and the site. The converter read each line of an algorithm as prose, so a fence there went to pandoc as it was: ```` ```go file=... region=... ```` is no code block for pandoc, the PDF printed the fence as text with curly quotes, and a listing right after the line that opens the block took the blocks after it into its paragraph. Now a fence in an algorithm opens a code block as in the text, with or without a blank line before it: a Go listing gets the box with its file name and the check against its region (X001), and its lines are no longer read as prose. This fixes 24 listings of P3 and 2 of N10 (in each language); the 2 of N10 were empty, and handbook PR #2342 fills them so that they pass X001.
- A Go listing right after a line of text prints its file name as a box, not as the text `::: codesrc`: the converter puts a blank line before the box, since pandoc reads a div only after one. Two solutions of N2 had this form; handbook PR #2333 also puts the blank line in their source.

## [0.2.44] - 2026-12-20

### Fixed

- B001 and B002 judge a chapter without its `::: lean` boxes. The budgets of docs/plan are for the prose, the displays, the figures and the exercises, and the boxes come with the Lean ties of a volume. A build now keeps the words of the boxes of each chapter (`"lean_units"` in the page store), and the check takes off the pages of the boxes: the pages times `LEAN_PAGE` (1.4) times the share of the boxes in the words. A count with no `"lean_units"` (a build before this version), a scaled count and an estimate take the share from the source. The message gives both numbers, as "31 pages (counted in the last build, 38 with its Lean boxes)". Handbook PR #2190 added 201 boxes to F3 and its chapters grew by 10 to 15 percent with no change of the prose, so Chapter 3 had 38 pages against a budget of 30, a fault; it now has 31, under the 10 percent of a warning, and no F3 chapter gives B001. The 1.4 is measured on F3: the boxes (16,116 words in 539 lines) added 46 pages, 1.4 times their share of the words, because of their frames and the space round them; with it the chapters come to 277 pages, and their last build before the boxes had 278. The PDF, the EPUB and the site keep the boxes.

## [0.2.43] - 2026-12-20

### Fixed

- B001 estimates a volume that has no build yet with the words of a page pooled over the built volumes of its own track (school S1 to S24, or university), else over all built volumes. Before, it took the rate of the first built volume in series order, which is S1 at about 455 words a page, so every new university volume (built ones run 537 to 596) showed about 20 percent over its budget: N7 Chapter 3 at 36 pages for about 29, and G5 Chapter 1 at 37 for about 31.

## [0.2.42] - 2026-12-20

### Added

- `mhb check` warns of a colour that is not from the palette in a figure program (F007): a hex colour such as `"#1D4ED8"` (the hint gives the palette name or tint of the same colour), an xcolor colour such as `"black!8"` at `color=`, `fill=` or `tint()`, and a figure that uses the accent and a series colour, by name or by hex. `make` stops only for the names, so the accent with `"#1D4ED8"` passed the build; D11 review found this in three figures. The check reads the program with `ast`. On the handbook it gives 7 warnings in 4 programs (d11-php-patterns, d11-php-schur, n10-apm-area, s18-logl-slide), and it finds the three D11 figures as they were before their fix.

### Fixed

- A deploy with no packed chapter (`MHB_PACK=0`) goes up with no Worker code: `deploy.sh` gives wrangler the settings of `pack.py --static-config`, which are those of `wrangler.jsonc` with no `main` and with `"not_found_handling": "404-page"`. The static files then give the 404 page, and no request of the site runs Worker code. The daily limit of Workers Free (100,000 requests) counts all the Workers of the account; on 2026-12-20 other Workers of the account passed it at 07:55 UTC, and from then on each URL of the site with no file got the 429 page of Cloudflare, not the 404 page of the site. In `wrangler dev`, the two settings give the same status, body and headers for pages, redirects, a missing URL, HEAD and POST.

## [0.2.41] - 2026-12-20

### Added

- figlib: `point`, `brace` and `arrow3` (also `linalg.arrow3`) take `halo=True`, which puts their label on a white box, and `point` takes `gap`, the distance of its label from the dot. `axes` takes `halo`, the names of single numbers that get a halo (as `"x4"`, `"y-1"` or `"0"`), or `True` for all numbers and the letters, and `bare`, the names of numbers to leave out (the tick stays). Each figure had its own helper for these. `HALO` is the style of the white box.
- `figlib.lang()` gives the language a figure is drawn in: `"en"`, or the code of the translation under `mhb figs --lang`.
- `mhb figs` writes a picture over 100 KB in a compact form (`compact_svg`): a run of paths that share a colour, a width, a mitre limit or a transform gets one `<g>` with them, a clip path with the same shape as an earlier one is left out, and the move at the end of a closed path goes. On the 133 SVG pictures of the handbook over 300 KB (F006, English and Vietnamese), the bytes go from 95.2 MB to 50.9 MB (0.53), with 0 different pixels in rsvg-convert at 2x, and figlint gives the same faults. A picture gets the compact form when it is drawn again.
- `mhb figlint` reports a filled or tinted region that is drawn after an axis and hides a part of it (`fill-axis`), such as the tint over the S axis of s15-vieta-sp-plane. figlint draws each axis again on top and measures the length that a fill covers with one colour on both sides, in runs of at least 6 pt; the score is that length in pt and the limit is 3 pt. A bar that stands on an axis, a point or a curve on an axis and a white halo do not count. On 108 English pictures with axes and fills (every fourth of 434), it flags 13, and each of the 13 has an axis under a fill.

### Changed

- figlib changed, and its source is a part of the cache key of a figure, so each figure drawn with figlib is due for a redraw once a handbook pins this version. The owners of the volumes redraw them, one volume at a time.
- `axes` of figlib puts the letter of the y axis above the tip of the axis. It was at the lower left of the tip when the x range goes left of the y axis, where it hit the top number on a small plane.
- The canvas of figlib draws the lines of `axes()` and `number_line()` in a new layer `AXES` (1.5), over the fills and under the main lines. They were in the back layer, so a region hid the axes under it. The layers 0 to 4 keep their numbers, and the items in space stay over the axes. A program that draws its axes with `path(..., layer=0)` keeps them in the back.

### Fixed

- `mhb figlint` reads the colour, the width and the transform of a path also from the group round it, as in a compact picture. A TeX rule in such a group was a line of the drawing.
- `mhb figlint` no longer reports `text-text` for the pieces that TeX makes a tall bracket of a matrix or a long arrow of `\overrightarrow` from: the pieces of one sign are one glyph. This removes the faults of a1-special-solutions (35.75 twice) and of four s23 pictures (2.5 to 4.31).
- `mhb figlint` takes a fraction bar over a denominator shorter than the bar as a part of the label, when the numerator and the denominator together span the bar. This removes the `text-drawing` faults of d2-lbl-dictionary and s24-sql-kinds.
- `mhb figlint` takes the thin outlines of the cells of a mesh (at least 40 filled cells) and the thin lines of its wire frame as a texture of the surface, not as lines under a label. This removes the `text-drawing` faults of g1-spq-torus, g3-ffm-area, g3-lgb-opening, d2-acf-opening and one of g4-smf-opening. On a sample of 326 English pictures (every twentieth), the only other change is a new `fill-axis` fault of n5-cif-taylor-disc.

## [0.2.40] - 2026-12-20

### Changed

- `mhb publish` keeps one copy of each book and of each site page, so the peak of disk use is lower. The books in `handbook/.cache/release` and in a delivered release are APFS clones of the books store (`figs.copy`), not copies: they take no new space until one of them changes. The site step runs `site/build.sh --move`, which moves the pages of `site/site` into `site/public` instead of copying them; without `--move`, `build.sh` copies as before. In the hourly run of 2026-12-20 01:39 (mhb 0.2.39) the state took 7.27 GB at the peak: the books in `handbook` 3.56 GB, of which the release copy was about 1.7 GB, and `site` 3.61 GB, of which the pages copied into `public` were about 1.0 GB. In the dry run with 0.2.40, deleting the 1.78 GB (as `du` counts it) of release books gave back no measurable space, and `site/site` was empty while `site/public` held 2.5 GB. The dry run was stopped in the site step, before KaTeX, because another job took the free space under 3 GB, so the peak of a full site step with 0.2.40 is not measured yet; the expected cut is about 2.7 GB.

## [0.2.39] - 2026-12-20

### Added

- `mhb check` renders each formula of the web reader with KaTeX as the site renders it (P003). The dry run of the reader (P001) gives the formulas of its pages to `site/texcheck.mjs`, which uses the code of `site/tex.mjs`, now in `site/texrender.mjs`: strict mode, the Vietnamese letters and the plain words of a translated page. A formula that KaTeX refuses is a fault at its file and line, so a pull request shows it. On 2026-12-19 a `δ` inside `\text{...}` in N6 passed `mhb check` and stopped the site build of each hourly run for 19 hours. KaTeX comes from the lock file of the site, as in `build.sh`, in `$MHB_NODE_DIR` (else `~/.cache/mhb/node`). A formula that rendered is kept by its hash in the check store, so the next check renders only new formulas. With no node or npm, the check prints "P003 skipped: no node" once, and a rule of thumb gives a warning for a letter that KaTeX does not know inside `\text{...}`. `mhb release` and `mhb publish` set `MHB_KATEX=need`, so a release always renders each formula with KaTeX, and with no KaTeX P003 is a fault.
- The hourly run alerts from the second failed run in a row on the same commit of main: a row `alert: <n> failed runs in a row on <commit>: <reason>` in `status.tsv`, a notification on the screen of the Mac (or the command `$MHB_HOURLY_NOTIFY <title> <text>`), and a line in the comment on the issue "Hourly release failing".
- `mhb check` warns of an SVG picture of a figure over 300 KB, in English or in a language, with its size (F006). The reader and the EPUB carry each picture as it is; N2 had pictures of 1.3 MB, 1.0 MB and 590 KB.
- `mhb figlint` checks the layout of the figure pictures: text on lines or fills of the drawing (`text-drawing`), text on text (`text-text`) and text or drawing outside the viewBox (`outside`). Each fault has a score and a place. On the 74 English pictures of the layout PRs 1992, 2002, 2003, 2005, 2009, 2010, 2000 and 1999 of tamnd/math3-handbook, it flags 52 pictures before the fix and 17 after it. A label on a white box on a filled region, and a label drawn twice at the same place, are not faults. See docs/figures.md. It reads the colour behind a label from the area under the label, and keeps one copy of a glyph drawn twice (tamnd/math3-agent#70).

### Fixed

- `mhb figs --index` writes the files `figs/<code>/README.md` and draws nothing. With no `--volume` it drew the figures of every volume first, so it rewrote pictures of other volumes and removed some Vietnamese pictures in the clone of a writer.

## [0.2.38] - 2026-12-18

### Changed

- The notes and the summary of a chapter that has a page for each section are the last parts of the chapter page, each in a `<section>` with the id `notes` or `summary`, and no longer pages of their own. The list "In this chapter", the contents at the side and each link to a part go to `/read/<code>/<chapter>/#notes` and `#summary`. The exercises keep their page. Each page of a part was a static file, and Cloudflare Workers Free deploys at most 20,000: the site of 2026-12-18 had 583 notes pages and 583 summary pages in each of English and Vietnamese, 2,332 files. The chapter page grows by the two parts, about 4 KB and 5 KB with gzip.
- `mhb site pages` writes `site/_redirects` with 4 rules, a 301 from the old URLs `/read/<code>/<chapter>/notes/` and `summary/` (and the same in `/vi/read/`) to their place on the chapter page. `build.sh` copies it into `public/`. Cloudflare does not count `_redirects` as a static file.
- A translated reader links the style sheets and the scripts of the English reader (`/read/code-<hash>.css`, `/read/covers-<hash>.css`, `/read/build.js`, `/read/nav.js`) when they have the same bytes, as it does for the figures, and writes no copy of its own: about 64 fewer static files.
- Verify after a deploy fetches the old summary URL of the first chapter that it reads, with no redirect followed, and wants a 301 to `#summary` on the chapter page.

## [0.2.37] - 2026-12-18

### Fixed

- The daily switch to `MHB_PACK=0` counts the Worker requests of all the Workers of the account, not of the math3 Worker only. Workers Free takes 100,000 requests a day for the whole account. On 2026-12-18 the other Workers of the account had used the limit, Cloudflare answered each page in a pack with 429 (Error 1027), and the count of math3 alone was 11,142. `mhb publish --worker-requests` prints the count of the account.
- Verify takes a 429, or the 1027 page of Cloudflare, as the daily limit of the Workers. On a site with packs the run then puts the pages back into their files (`site/pack.py --unpack`, the same bytes as a build with `MHB_PACK=0`), deploys again at once, verifies again and records `off: 1027`. status.tsv gives `(packs off: 1027)`.

### Changed

- The warning comes over 60,000 Worker requests of the account in a UTC day (`MHB_WORKER_WARN`), and the switch to `MHB_PACK=0` over 75,000 (`MHB_WORKER_MAX`).

## [0.2.36] - 2026-12-17

### Changed

- C003 compares the place of a `[[id]]` with the place of its home only when the home is in the same volume. A concept of a volume in the prerequisite closure of the volume of the text counts as read first, wherever that volume stands in series.yaml. series.yaml is in shelf order, so F6 Category Theory comes before its prerequisites A4 and G1, and every `[[group]]` or `[[ring]]` in F6 was a C003 fault. A concept of a volume that is not a prerequisite is still C006, and a use before the home in the same volume is still C003.

## [0.2.35] - 2026-12-17

### Changed

- A `::: lean` box in the PDF and the EPUB shows at most 8 lines of the Lean statement (`LEAN_LINES` in `mhb/md.py`). Under a longer statement it gives "... (full statement: math3-lean, <file>, line N)", with a link to the line in math3-lean at the commit of lean/book.json. The site still shows the full statement in its closed box. The Markdown has the two forms in `.lean-short` and `.lean-full` divs; filters/mhb.lua keeps the first and filters/site.lua the second.
- The words of a chapter for the page budget (B001, B002) count each `::: lean` box as the lines it shows in the PDF: 4 lines of frame and the lines of its statement, at 12 words a line. Before, a box counted as its label alone, so a count scaled by the words did not see a box that came or went. In P1 Chapter 13, 8 boxes with 121 lines of statements added 4 pages, and the words changed by 35.
- A page count of a build now has `"lean": 1`. A count of an older build has no box in its words, so the check scales it by the words without the boxes, until the next build of the volume.

## [0.2.34] - 2026-12-17

### Changed

- The deploy has each page as a file of its own (`MHB_PACK=0`, no Worker code) over 50,000 Worker requests in a UTC day (`MHB_WORKER_MAX`), not 80,000. The warning comes over 40,000 (`MHB_WORKER_WARN`). An external client sent about 115 Worker requests a minute, about 165,000 a day, and Workers Free takes 100,000.
- The hourly run reads the Worker requests of today at its start, also for a new release, and `mhb publish` reads them again just before the deploy. Over the limit at the start, the run deploys with `MHB_PACK=0`.
- The packs come back on the next UTC day: a run with nothing new deploys the site of the last release with packs again when no packs are live and a new UTC day began since they went off. Before, it waited for 50,000 or fewer requests.
- `status.tsv` gives each switch: `(packs off: <n> Worker requests on <day>, over 50000)` and `(packs on: a new UTC day (<day>), ...)`. `hourly.pack` has `on` or `off`, the UTC day and the reason. `history.jsonl` has `pack_day`.

## [0.2.33] - 2026-12-17

### Changed

- A chapter of the reader with more than 1 MiB of pages (`MHB_PACK_PART`, in bytes) goes into parts: `pack.txt`, `pack-2.txt` and so on, each with 1 MiB of pages or less, in the order of their keys. The head of `pack.txt` has `"parts"`, the file of each page in another part. The Worker reads the head of `pack.txt` and then only the part of the page, so it reads at most 1 MiB before a page. With one buffer (0.2.31), the last page of the largest pack (4.2 MB, 4.1 MB before the page) still took 6.8 ms of CPU time at p50 and 12.1 ms at p99, over the 10 ms of Workers Free. `nav.js` loads all the parts of the chapter when the browser is idle. A chapter under the limit has the same pack as before.

## [0.2.32] - 2026-12-17

### Fixed

- The normal form of a symbol reads `\lvert`, `\rvert`, `\vert` and `\mid` as `|`, and `\lVert`, `\rVert` and `\Vert` as `\|`. S011 asks a row of a table for `$\lvert x\rvert_p$`, and C007 then found no such symbol in the registry (`|x|_p`) and no row for the `|x|_p` of the text.

## [0.2.31] - 2026-12-17

### Fixed

- The Worker of the site reads the start of a pack into one buffer with a BYOB reader (`readAtLeast` on Workers), not chunk by chunk in JavaScript, and gives the page as a slice of that buffer. The CPU time of a request went up with each chunk that passed through JavaScript (about 5 ms for each MB before the page): on the live site the last page of the largest pack (4.2 MB) took 20 ms at p50 and 60 ms at p99, over the 10 ms of Workers Free.

## [0.2.30] - 2026-12-17

### Added

- S011 (a fault): a bare `|` in the inline math of a row of a pipe table. Pandoc and mhb read the math as one piece, but GitHub and other Markdown readers end the cell at the bar. The message gives the fix, as `write $A\lvert z\rvert^2 = B$`: `\lvert` and `\rvert` for a pair of bars, `\mid` for one bar; `\|` stays right.

### Fixed

- The symbol tables of a chapter (the appendix Notation and the check of the symbols) read inline math and code as one piece each, as pandoc does: a bar in `$A|z|^2$` no longer ends the cell, so the notation page no longer printed half the math and a TeX dollar sign (G2, en and vi). `\|` in math stays the TeX of a double bar, and the appendix escapes a bar outside math only.
- The symbols of a cell split at a comma outside brackets only, and `\{ \}`, `\lbrace \rbrace`, `\lfloor \rfloor` and `\lceil \rceil` now count as brackets, so the Schläfli symbol `$\{p, q\}$` is one symbol, not two.
- W006 no longer reports a phrase that the entry allows: each phrase of its new list `allow`, and each phrase in quotes in its `context` that has the word and more words, with a space or a hyphen between the words. "simply connected" (80 warnings in N5 and G3) is no longer a hit; "simply" alone still is.
- The verify step of `mhb publish` takes the beacon of Cloudflare Web Analytics out of a packed page before it compares the bytes with the pack. The edge puts that `<script>` before `</body>` in the HTML responses for some clients, so the first deploy with packs stopped with "not the bytes of the page in its pack" on a page that the Worker gave right.

## [0.2.29] - 2026-12-17

### Changed

- The pages of a chapter of the web reader go into one file, `read/<code>/<chapter>/pack.txt` (and `/vi/read/...`): the page of the chapter and the page of each of its sections. A first line `MHBPACK 1 <n>`, an index of n bytes of JSON (the offset, the length, the start of the SHA-256 and a flag of each page) and then the pages. `site/pack.py` packs `public/` after the checks, in `site/deploy.sh` and in the deploy step of `mhb publish`. A chapter with no section pages stays a file. An unchanged chapter gives a pack with the same bytes, so wrangler uploads only the packs that changed.
- Each page URL works as before: a URL with no static file goes to a Worker (`site/worker.js`, copied to `public/_worker.js`), which reads the pack of the chapter and gives the page with the same bytes, the security headers of `_headers`, an ETag (and 304), HEAD, and the 307 of `/x` and `/x/index.html` to `/x/`. Other URLs get the 404 page from the Worker: `wrangler.jsonc` of tamnd/math3 has `"not_found_handling": "none"`, because with `"404-page"` Cloudflare gives a navigation with no file the 404 page and does not run the Worker. `pack.py` packs nothing with another value. A request of a static file runs no Worker code and does not count against the 100,000 requests a day of Workers Free. Workers static assets do not give 206 to a Range request (they give 200 and the whole file), so the Worker reads the pack from the start and stops after the page.
- `nav.js` in each page of the reader loads the pack of the chapter when the browser is idle. A click on a link to another page of that chapter then shows the page from the pack, with no new request: it puts the parts of the new page in place, sets the title, the description, the canonical and language links and the lang, and keeps the back and forward buttons and the `#anchors` working. A page with a script, a page of another build, or a click with a key held goes to the server as before. With no JavaScript, each link is a normal link.

### Added

- `mhb publish` reads the Worker requests of today from the Cloudflare analytics before the deploy. Over 50,000 (`MHB_WORKER_WARN`) it warns. Over 80,000 (`MHB_WORKER_MAX`) it deploys each page as a file of its own (`MHB_PACK=0`), so no page needs the Worker. `mhb publish --worker-requests` gives the count. The verify step also fetches a page from a pack and compares its bytes.
- The hourly run with nothing new also reads the Worker requests: over `MHB_WORKER_MAX` with packs live it deploys the site of the last release with no packs, and the next day, with `MHB_WORKER_WARN` or fewer, with packs again. `hourly.pack` keeps the choice of the last deploy.
- Before it builds, the hourly run reads the free space of `/System/Volumes/Data` (`MHB_HOURLY_DISK`). With less than 6 GB (`MHB_HOURLY_MIN_FREE_GB`) it builds nothing, writes `skip: low disk` to `status.tsv` and opens the issue "Hourly release low disk", or adds a comment to it. The next run with enough space closes it. The 07:10 run of 2026-12-17 failed when the disk was full.
- At the end of a run that is not a dry run, `mhb publish` removes `handbook/.cache/release/` (967 MB for v0.1.20; the books are copies of the books store) and, after a deploy, the site in `site/public/` and `site/site/`.
- On macOS a figure that comes from the figure store, or goes into it, is an APFS clone of the file, so the clone of the handbook takes no new space for it. Before, `handbook/.cache/figs/` of the publish state kept 742 MB of copies.

## [0.2.28] - 2026-12-17

### Changed

- The web reader puts each SVG picture of a figure of at most 200 KB (`MHB_INLINE_FIG_MAX`) into the page, as an `<svg class="fig-img" role="img">`, and not into a file in `read/<code>/figs/`. Cloudflare Workers Free deploys at most 20,000 static files, and the site of v0.1.17 had 19,045, of which 7,841 were pictures. With the hourly writing the next runs would go over the limit.
- Each id in such a picture, and each `url(#...)`, `href="#..."` and `xlink:href="#..."` that names one, gets the prefix of the figure (`<name>--`, `<name>-2--` for a second copy on a page), so no two pictures on a page share an id.
- The picture has a `<title>` with the alt text of the figure and `aria-labelledby` names it. A picture with its own title and description keeps them. The `<?xml?>` line and the comments go, and a picture with no viewBox gets one from its width and height.
- A larger SVG picture and each PNG picture stay files, and the Vietnamese reader links the English file when the bytes are the same, as before. The caption link to the program on GitHub does not change.

### Added

- `mhb publish` does not deploy a site of more than 19,500 static files (`MHB_ASSET_MAX`). It stops at the deploy step with the count and the limit, before wrangler. Set `MHB_ASSET_MAX` higher after a move to Workers Paid.

## [0.2.27] - 2026-12-16

### Changed

- A page of the Vietnamese reader links the English picture of a figure (`/read/<code>/figs/<name>.svg`) when the picture has the same bytes: a figure with no Vietnamese labels, or with the same labels. Before, each such picture was copied into `/vi/read/<code>/figs/`. The 13:30 hourly run of handbook c50c9041 failed at the deploy: the site had 20,791 static files, over the limit of 20,000 of Cloudflare Workers Free, and 3,114 of them were Vietnamese copies of English pictures. With this change the Vietnamese reader of that commit has 6,991 files, not 10,104, and each link to an English picture resolves. The PDF and the EPUB do not use the reader, so they do not change. The reader prints, for each Vietnamese volume, how many figures link the English file.

### Added

- `mhb publish` counts the static files of `public/` before the deploy (all files but `_headers` and `_redirects`), keeps the count as `assets` in `history.jsonl`, puts it in the deploy line, and warns over 18,000 (`MHB_ASSET_WARN`).
- Over 18,000 static files (`MHB_HOURLY_ASSET_WARN`), the hourly run opens the issue "Site near the Cloudflare file limit" in math3-handbook, or adds a comment to it. A run under that closes the issue.

## [0.2.26] - 2026-12-16

### Fixed

- The reader asks GitHub which release files exist (`reader.released`, for the PDF and EPUB buttons) with 8 HEAD requests at a time. One after the other, the 90 files of the English reader took 55 s, and the Vietnamese reader did the same again, in each hourly run; now they take 7 s.

## [0.2.25] - 2026-12-16

### Changed

- The figures of all the volumes are drawn in one pool of processes, one volume to a process, the volumes with the most programs first (`figs.run_volumes`). `mhb build`, `mhb figs` and the site build call it with all their volumes at once. Before, one process drew the volumes one after the other, and the Python programs of a volume ran one after the other in it. A volume whose process cannot start or dies is drawn again in the main process. On server1 (4 cores) with empty stores, the figures of the 38 volumes of handbook main: English 1721 s before, 714 s now (4242 drawn); Vietnamese 761 s before, 338 s now (1651 drawn). The same pictures, and no figure failed.
- The vi check (`check_lang`) keeps I006 for each volume in the check store (`figlabels/`), under a key of the files of `figs/<code>/`, of its sidecars, and of the Python files of another volume that its helpers import from (D3 from D1). I006 runs every figure program to read its labels, and it took most of the vi check; now it runs only for the volumes whose programs or sidecars changed. `concepts.load` finds the line of each concept id in one pass (it compiled one pattern for each id, for each of 2241 ids). On server1, the release checks after an edit of one S2 section in English and Vietnamese: vi 264 s before, 80 s now; en 124 s as before. With no change, en 12 s and vi 17 s as before. The diagnostics are the same (en 4811 warnings, vi 164). What is left in the vi check is the Markdown of all the volumes (about 30 s), the load and the translation check; these read across volumes, as in the en check.
- The README and `site/hourly/hourly.sh` give `MHB_HOURLY_REMOTE="server1"` as the example, and say that server2, server3 and server4 have too little disk for the stores. The `--remote` examples use server1.
- F003 gives one warning for each volume with a picture whose record still has the hash of mhb 0.2.16 (all the helpers of the folder), with the hint `mhb figs --rehash --volume <code>`. Such a picture is current, so the check was silent, but each run of `mhb figs` wrote its record again: 10 D11 pictures (d11-cgt-*) came into the diff of writers of other volumes until handbook #1393. A scan of the 6942 pictures of handbook main at 3b8cf8c6 finds no such record now, so the warning fires nowhere today.

## [0.2.24] - 2026-12-16

### Changed

- `mhb figs` with no `--lang` also draws the pictures of each active language that has sidecars (`i18n/<folder>/figs/`), after the English ones. Before, a change of a helper redrew the English pictures, and the Vietnamese pictures stayed stale until someone ran `mhb figs --lang vi`: after #1093 changed `d3kit.py`, 40 D3 pictures of vi were drawn from another version and I006 warned on each. A picture that is current is not drawn again, so the extra pass costs little. `--lang en` draws only English, and `--lang vi` works as before.

### Fixed

- A deploy uploads only the pages that changed. Before, each page held the commit and the date of the handbook in its footer and the build id in `<meta name="math3-build">`, so each run changed all 8187 pages: wrangler uploaded 8702 files (164 s), KaTeX rendered each page again (1 page from its cache), and the site check read 8183 pages again. Now the meta tag goes only into the pages that the check after the deploy fetches (the home page, `/read/` and some pages of the reader). The footer has the text "Built from math3-handbook" with no commit; `/read/build.js` (and `/vi/read/build.js`) fills in the commit and the date from `/version.json`. A page of a volume links a `covers-<hash>.css` with the colour of that volume only; the list of volumes and the home pages keep the file with all the volumes of the series. A new test builds Z0 for two commits, the second with a new volume in `series.yaml`, and finds the same bytes in each page but `/read/`. On handbook main, the English reader of 204ebe79 (v0.1.13) and of 12536d7b, 52 commits later, differ in 616 of 4375 pages (the volumes that changed); before, all of them differed.
- The reader runs pandoc on 8 volumes at a time (`convert_all`), and then cuts the pages of each volume as before. One volume after the other, pandoc took most of the time of `mhb site pages` and of the dry run of the reader in `mhb check` (P001). A volume whose Markdown did not change still comes from the store of pandoc. The English reader of handbook main with an empty store: 153 s before, 66 s now, with the same pages.
- The check after a deploy sends the HEAD requests for the files of a release 8 at a time. One after the other, the 128 files of v0.1.13 took 4 minutes.

## [0.2.23] - 2026-12-16

### Fixed

- The Vietnamese S16 had an appendix Notation that the English S16 does not have, so the site check failed with the broken link `/read/s16/notation/` and the hourly run did not deploy v0.1.12. The cause: in a translated summary, a table of three columns whose third column refers to sections is read as a symbol table, because its header is in the language. The S16 summaries have a table | Fact | Label | Section | (in Vietnamese | Sự kiện | Nhãn | Mục |), which is not a symbol table, and its translation gave 17 rows of notation. Now a translated summary gives rows only when its English file has a symbol table. On the handbook at main this changes only vi S16 (17 rows to 0); the other volumes keep their rows.
- A page of the reader links the same page in another language only when that language has it. `mhb site pages` writes the readers of all the languages, then looks at each such link: the language switch to a page that is missing links the home page of that language, and the `<link rel="alternate">` lines of the page go (all of them when fewer than two languages are left). The site check reads the links of each page again on each run, so no old fault stays. The tests build a Z0 whose English table is not a symbol table (no Notation in either language), and a Z0 with a Notation only in English (its switch links `/vi/`). The test of the Vietnamese pages checks that each link to another language finds its page.

## [0.2.22] - 2026-12-16

### Added

- W008 (a warning): a box title with a subscript outside `$...$` and backticks, as `(The group S_4)`. The PDF printed the underscore in 15 titles (fixed in handbook #1046); the scan of main for this rule found 3 more, fixed in handbook #1050 before this release. A new rule of a check starts as a warning and comes with the scan of main, so that a release is never the first place where it fires.

### Fixed

- The hourly release skips a commit of main only when a run went to the end with it: the release published, the site deployed and verified (`hourly.last`). Before, it skipped each main with a release tag, so a release whose deploy or verify failed never reached the site. Now the next run makes no new tag: it deploys and verifies the site of that tag (`--release <tag> --no-books --ref <main>`), or only records it when the live `/version.json` already gives it. `hourly.sh --dry-run` says what a run would do. `tests/test_hourly.py` covers the skip, the release, the resume, `--force` and the dry run.
- A figure label that is a word of the front matter of a sidecar (the label "source" of F4 `f4-ide-cache`) is a label again. `source` is the front matter only when its value is a path, and `source_hash` only when its value is a hash. Before, the entry `source: mã nguồn` was dropped, so the Vietnamese picture kept "source" and I006 asked for an entry that was already there.
- The message of F003 and I006 for a picture that does not match its program says what the check compares: the sha256 in the record of the picture and the hash of the program and its helpers. It said "older than its program", which read as a comparison of file times; no check compares file times. The false I006 and F003 warnings after a pull came from mhb 0.2.15, the pin of EDITION, which did not know the hashes of mhb 0.2.16 and later (legacy_hash).

## [0.2.21] - 2026-12-16

### Added

- `scripts/termcheck.py ROOT CHAPTER --volume A3 [--lang vi]` checks the bold terms of one translated chapter, as the I002 check of `mhb check` does: the term of the language or one of its forms (`forms: vi: [...]` in concepts/*.yaml). The translators ran an older copy of this script from a temporary folder. It read only `term: vi:`, so it reported 3 false faults in A3 vi Chapter 9 (tamnd/math3-handbook#1076) that `mhb check` accepts. The script still reads the volume from `$VOL` when `--volume` is not given.
- S007 (fault): a curly quote (“ ” ‘ ’) in the braces of pandoc attributes, as `[độ dài]{.idx sub=“của vectơ”}`. Pandoc does not read such attributes, so the page prints the mark as text. In the vi text of S23 seven marks of this kind showed on six pages, and one became a link to `#` (tamnd/math3-handbook#1117). The check runs on every volume in every language. It skips code and inline math, and it accepts a curly apostrophe inside a value in straight quotes, as `title="Euclid’s lemma"`. On the handbook at main it finds nothing.
- S008 (fault): a line of solutions.md outside its solution, hint and answer blocks. The build keeps only these blocks: the solutions and hints go to the appendix, and the answers go to the end of the chapter. A loose figure or paragraph was in neither the PDF nor the site, with no warning: S7 Chapter 4 lost a figure this way (tamnd/math3-handbook#1133, and #1135 for vi). Blank lines, headings and comments are not printed, so they give no fault. On the handbook at main the check finds nothing in en or vi; at the commit before #1135 it finds the figure of vi S7 Chapter 4.
- `mhb rules` prints the list of the rules of `mhb check`: the code, the level (fault, warning, listed, or planned for a rule that mhb does not check yet) and one line for each. The list is `mhb/rules.py`, the one source of the table of rules. `mhb rules --write docs/quality.md` writes the tables of section 1 of that file of the handbook, between two marks, and `mhb rules --check docs/quality.md` exits with 1 when they differ. `mhb check` gives the warning S010 when the tables of docs/quality.md of the handbook differ from the list. A test keeps the list and the codes of the checks the same. The table of docs/quality.md had drifted: its S006, E002, W006 and others had the meaning of rules that mhb does not check, and it had no S007, S008, R010, R011, I, P or X rows. The rules that only the table had are planned now, and the three of them whose code mhb uses for another rule get a new code: S009 (math uses only the commands of the MathML table), E005 (each exercise has its solution, by its level) and W007 (spelling).
- The hourly release (`site/hourly/`): a launchd job on the Mac runs `hourly.sh` each hour. It takes a lock, skips when a tag is already on handbook main, makes a patch release, writes a log in `~/.cache/mhb/publish/logs/` and a row in `status.tsv`, and opens or updates the issue "Hourly release failing" on a failure. The next success closes the issue. `install.sh` and `uninstall.sh` put the job in and take it out.
- P002: `mhb check` finds a blurb of the plan ("Why read it.") that the site cannot show: an unpaired `$`, a brace that does not close, TeX outside `$...$`, or a dash.
- A shared store of drawn figures (`$MHB_FIG_DIR`, else `~/.cache/mhb/figs`): a new clone takes each figure that did not change from the store.
- A store of built books that all the clones and runs on a computer share, `$MHB_BOOK_DIR`, else `$XDG_CACHE_HOME/mhb/books` (`mhb/bookstore.py`), in place of `.cache/build/` of each clone. A book has two keys. The input key (the Markdown, the figures, the strings and the modules of mhb that write a book) finds a book with no pandoc. When it misses, the build writes the LaTeX and EPUB sources, and their hash is the output key: `body.tex`, `main.tex` and the cover without the version and the date, `epub.md`, the style files, the figures without their dates, `/ID` and record, `tex/`, `filters/`, and the versions of tectonic and pandoc. A new mhb whose sources come out the same runs no tectonic; a change of `tex/` builds every book.
- `mhb build --jobs N`, `mhb release --jobs N` and `mhb publish --jobs N` build the books that changed N at a time (default `$MHB_JOBS`, else the cores less two), under `nice`. A volume that fails does not stop the others: each volume writes its own `build.log` and prints its lines in one block, and the run ends with a line such as `mhb build: 3 built, 25 from the store, 1 failed: A1` and exit 1.
- tectonic starts from the aux, toc and bookmark files of the last good build of the volume (`<store>/aux/<volume>/`), and still runs until they are stable, so a small change takes one or two passes in place of three.
- A store of the pages that KaTeX rendered (`site/tex.mjs`, `$MHB_TEX_DIR`): a page that did not change is not rendered again.

### Changed

- `mhb check` keeps its result by a key of all that it reads. A second check with nothing changed takes the result from the store (`$MHB_CHECK_DIR`, else `~/.cache/mhb/check`). The faults of style and prose are kept file by file, so a check after a change to one chapter reads the style of that chapter only. `MHB_NO_CHECK_CACHE=1` checks all again.
- `mhb check` reads the imports of each helper of the figures once, not once per figure. This part took 180 s of a check of 330 s.
- The check of the site and the CSP check read again only the pages whose bytes changed. A page whose only change is the hash of a style sheet or a script is not read again: only its links are checked.
- After a release, `mhb publish` also prunes the book, figure, check and KaTeX stores. It keeps the entries that this release or the one before it used.
- The prune of the books removes those that neither this release nor the one before it used, then the least recently used ones while the store is over `$MHB_BOOK_CAP_MB` (default 3000). A book that this run used always stays. A failed run prunes nothing.
- `mhb figs` uses all the cores by default, not 4. The key of a figure has its program and the helpers it imports, not the version of mhb.
- `mhb figs` does not make the picture beside a program smaller and stamp it again when it is newer than the drawing and has the same record. This took 2.6 s of the 4.4 s of a `mhb figs` of A1 with nothing to draw.

### Fixed

- v0.1.10 built all 30 English books again, though most did not change. Three parts of the old key changed for every volume: the modules of mhb in the key (0.2.19 changed `cover.py` for the site and the banned words of the check, and no book prints either), `content/series.yaml` (the list of volumes of the edition grew), and the bytes of every figure (new dates, a new `/ID` and a new record of `mhb figs` from 0.2.17, while the drawings were the same). The keys now leave out the dates, the `/ID` and the record of a figure, the input key takes only the title, author and license of `series.yaml`, and the output key makes a change of mhb that writes the same sources harmless. The first run of 0.2.21 builds every book once, as the store is new. The `/ID` of xdvipdfmx is binary and can hold a `]`; a pattern that stops at the first `]` missed those, and left 62 of the 127 figures of S1 different.
- The fallback fonts are also looked for in the tectonic cache under `$XDG_CACHE_HOME` and `$TECTONIC_CACHE_DIR`. With another `XDG_CACHE_HOME`, mhb found no fallback font, so the sources of a book depended on what other jobs had put in `~/.cache` (a `∎` with or without `\mhbfb`), and the same books were built again.
- The theme of the code style is written whole (a temporary file and a rename), so builds in parallel never read half a file.
- The I002 check of a translated volume finds the home of a concept again. In a translated book the home of a concept is the translated file (`i18n/vi/...`), and the check looked it up by the English path, so it never warned that a home has no bold term in the language. The check now maps the translated path back to the English path. A bold text that is the term of the language or one of its forms counts at the home whatever its length: the index takes a bold text of at most 6 words as a term, so a long vi term, as "phân tích ra thừa số nguyên tố", gave no match before. On the vi text of the handbook of 2026-12-15 the check gives 2 new warnings, both in D1 Chapter 13 (coloring, edge-coloring).

## [0.2.20] - 2026-12-15

### Fixed

- The blurb of a volume page of the reader (the paragraph "Why read it." of the plan) gives its $...$ math to KaTeX, and the meta description gives it as text. Before, the dollar signs stayed in the text: the blurb of T1 stopped the check of the site on 2026-12-15 ("a dollar sign of TeX in the text").

## [0.2.19] - 2026-12-15

### Added

- The site build gives each link to a style sheet or a script the hash of the file (`site/fingerprint.py`): `/css/math3.css?v=613d522e01` in place of the `?v=7` that was set by hand in tamnd/math3. A changed file gets a new address, so no browser shows old styles from its cache. On 2026-12-15 a cached `math3.css` of the day before gave the home page 220 px of overflow on a phone, because the change of the spines did not change `?v=7`. The check of the site refuses a link without the hash of its file. A file whose name holds a hash (`covers-<hash>.css`) keeps its name.
- `mhb publish --release vX.Y.Z --no-books` puts the site of a release that exists on GitHub again, without a build of the books: the files of the release on GitHub are the downloads of the site. `--ref` must be the commit of the tag.

### Changed

- One banned list. The check of the site takes its banned words from the list of `mhb check` (W002): `style/banned.yaml` of the handbook (`mhb site build --check --root DIR`, or `$MHB_ROOT`), else the list of mhb. The list of mhb has the words that only the check of the site knew (comprehensive, elevate, empower, streamline, cutting-edge, vibrant, boast, "it's worth noting", alone, without a teacher, no teacher). A writer sees each banned word in the pull request, and not first in a release.
- The check of the site looks for the banned words only on the pages of the site, not on the pages of the reader (`read/` and `<lang>/read/`). The text of the reader is the text of the handbook, which `mhb check` checks on each pull request.

### Fixed

- The covers and the spines have no style attribute. Each volume has a class `cloth-<code>` in `covers-<hash>.css` of the reader with its colour, in place of `style="--cloth:#873222"` (0.2.11). The check of the site refused the style attributes, so each publish from 0.2.11 stopped in its site step: v0.1.9 stopped there with 132 faults after it built all the books. The check stays strict, and a test of the reader checks that its pages have no style attribute.
- W002 and the other checks of words read the titles of the boxes (`::: pitfall pit:x (Title)`). Before, `mhb check` did not read them, so "alone" in two titles of pitfalls (S2 and S14) passed each pull request and stopped v0.1.9 in the check of the site.

## [0.2.18] - 2026-12-15

### Changed

- A page budget over its limit (B001, B002) stays a fault of `mhb check`, but it no longer stops `mhb publish` or `mhb release`. The run gives each one as a warning in its summary, lists them in the notes of the release under "Over the page budget", and ships. The other faults (references, labels, builds, a stale translation) still stop a release. On 2026-12-15 the pages that the build of v0.1.9 counted made three chapters of P1 and D1 faults of B001, and these would have stopped the next release.

## [0.2.17] - 2026-12-15

### Changed

- The hash of a figure (the record of its picture and the key of its cache) has only the helper modules of the folder that the program imports, found through the import graph, and no more all the helpers `_*.py` of the folder. A new helper changes only the figures that import it: S6 (handbook #719) had to draw all its figures again, in English and Vietnamese, for one new helper. A record with the hash of 0.2.16 stays current, so no picture needs a new commit, and `mhb figs --rehash` writes the new hash into those records without a change to the pictures (1069 files of the handbook on 2026-12-15).

## [0.2.16] - 2026-12-15

### Added

- `mhb publish --remote HOST` (or `MHB_PUBLISH_REMOTE=HOST`) runs the heavy part of a publish on HOST over ssh, with `nice -n 10`, in `--remote-dir` (default `~/math3/publish/mhb`): the check, the books, the notes of a release, the site build and its checks. The Mac keeps the lock, takes back only `public/` with rsync, and deploys and verifies with its own secrets. No secret goes to HOST. For a release, the files and NOTES.md come to the Mac just before the upload with `gh` and are deleted right after it. The exit codes stay the same: the exit of the build on HOST is the exit of the run, and a failed ssh gives 4. On 2026-12-15 a publish on the Mac stopped with ENOSPC in the site build, with about 200 MB free.
- The preflight of a release checks `gh auth status`.
- Releases are incremental. A book (the PDF and the EPUB of a volume in a language) has a key of all its inputs: its Markdown, its figures, its title page, copyright page and metadata, the strings of the handbook, the modules of mhb that write a book, the templates, fonts and filters, and the versions of pandoc and tectonic. The version and the date are not in the key, so a book that did not change is reused under the name of the new release, and a change of mhb outside the book modules builds no book again. Before, the key had the version, the date and all of mhb, so each release built all the books again (about 45 minutes on the Mac).
- The HTML that pandoc gives for a volume of the web reader is in a store (`$MHB_PANDOC_DIR`, else `~/.cache/mhb/pandoc`) for the dry run of `mhb check` (P001) and for the site. The key of a dry run that passed has only the modules of mhb that shape the pages, and paths relative to the clone, so a new mhb or another clone keeps the dry runs. Before, a cold dry run took 14 minutes of `mhb check` on the Mac and about 30 minutes on server3.
- The key of a figure has the files of `figs/<code>/data/` and the renderer (the versions of tectonic and matplotlib).
- The summary of `mhb publish` has a line such as `cache     books: 3 rebuilt, 31 reused; figures: 12 drawn, 1460 reused; pages: 40 converted, 900 reused`. A build on a server sends the line to the Mac.
- After a release, `mhb publish` removes the entries of the book, HTML and dry-run caches that neither this release nor the one before it used.

### Fixed

- I006 no longer says "is no label" for an entry of a sidecar that is the exact text of a label, even a single letter: the column heads h, t, o of `i18n/vi/figs/S2/s2-carry-columns.yaml` and the S and C of S9. A matplotlib label of a single letter with an entry is now translated too.
- The helpers of a folder of figure programs leave `sys.modules` after the load, so two volumes can each have a helper of the same name. On a cold figure cache, the P1 pictures of Markov chains failed with "cannot import name 'chain' from 'c12kit'": they got `figs/A1/c12kit.py`.

## [0.2.15] - 2026-12-15

### Changed

- I001 is a warning, not a fault, when the translated file is behind its English file (its `source_hash` is not the hash of the English file now). This covers a difference of the structure, of the references, of a kept field of the front matter, or of a kept key of a translated `volume.yaml` or `chapter.yaml`. An English fix then never breaks `mhb check --lang vi`: on 2026-12-15 the new Lean boxes of A1 Chapters 11 and 12 gave 12 I001 faults in the Vietnamese files. A release still leaves out a volume with a file that is behind (`languages.whole`). A wrong `source`, a missing field, a field that English does not have, and a file that translates no English file stay faults. A difference in a translation that is current stays a fault.
- The summary line of `mhb check --lang vi` counts the translated files that are behind English, by volume: `0 faults, 112 warnings, 3 allowed; 14 files behind English (S5 2, A1 12)`.

## [0.2.14] - 2026-12-15

### Changed

- `mhb check --volume X` now checks the tables of symbols of every volume against `notation/registry.yaml` (C007, C008), not only those of X. A new form of the registry can take the symbols of a table in another volume: on 2026-12-15 the S10 entry `-.` took `$-\mathbf{v}$` of S23, and a check of S10 alone did not show the C007 fault of S23. The check of all the tables takes less than a second (0.16 s on the handbook).

## [0.2.13] - 2026-12-15

### Fixed

- A symbol of a table can match more than one form of the registry. The form `-.` of S10 matched `-\mathbf{v}` before the form `-\mathbf{.}` of S23 did, so C007 said that the table of S23 chapter 1 did not list `-\mathbf{.}`, and the deploy stopped. Now the form with the most fixed text wins. Each argument of a form must also have its braces in pairs, so `\mathbf{u} \times \mathbf{v}` is a case of `. \times .` and not of `\mathbf{.}`.

## [0.2.12] - 2026-12-15

### Fixed

- The check of the built site (`site/check_site.py`) took the fragment of a link to another site for an id of the page that has the link. A link such as `https://adam.math.hhu.de/#/g/leanprover-community/nng4` in F1 then gave the fault "names no id of its page", and the deploy stopped. The check now looks up a fragment only in a page of the site.

## [0.2.11] - 2026-12-15

### Added

- Each school volume has a cover picture of its own subject: a number line with jumps for S2, a fraction wall for S5, a grid of a hundred squares for S6, a double number line for S9, a balance for S11, a parabola for S15 and the complex plane for S23. A school volume with no picture of its own keeps the square of dots. P1 has a Galton board.
- The number of a volume makes its cloth a little darker than the colour of its shelf, so two volumes of a shelf side by side differ. The cream type keeps a contrast of 4.5 or more. The web cover and the spine on the home page carry the colour in `style="--cloth:#..."`.
- `catalogue.writing_order` reads the order of writing of `docs/plan/roadmap/phases.md`: the university track and the school track. "Coming next" on the home page now shows 12 volumes: those of the series with no chapter yet, then the two tracks in turn. With no `phases.md`, it takes the roadmap in shelf order.
- `volume.yaml` can have an optional `description`: one paragraph on what the volume gives the reader. The page of the volume shows it in place of the text of the plan. A translated `volume.yaml` in `i18n/<lang>/` can have its own `description`, and the page of the volume in that language shows it. I001 accepts this key in a translated `volume.yaml`, also when English has none. A page in another language never shows the English description.

### Changed

- The cover image on the web is not lazy now, so a cover at the end of a long shelf is never blank.

## [0.2.10] - 2026-12-15

### Fixed

- `site/publish.sh` now runs `mhb publish` from a copy of the committed files of its checkout, in a temporary folder that it removes at the end. A publish takes 20 minutes or more, and a shared checkout can move to another release in that time. mhb reads its data files (strings.yaml, the filters, site/*) while it runs, so a move mixed two versions: on 2026-12-15 the deploy of the handbook stopped with "no message 'site.download' in strings.yaml", because the Python of 0.2.8 read the strings of 0.2.9. `MHB_PUBLISH_SNAPSHOT=0` runs the checkout as it is.
- The dry run of the reader in `mhb check` (P001) now makes the volume pages with the links to the PDF and the EPUB, as a deploy does, so a fault in that part of the page shows too. Before, it made the pages with no downloads.
- The link references at the end of CHANGELOG.md each have a blank line after them, as `scripts/style.py` asks (S005).

## [0.2.9] - 2026-12-15

### Added

- A cover for each volume, made from its data: the colour of its shelf, its code, its title, its level and a mathematical picture for the shelf (a grid of dots for School, circles for Foundations, a sheared grid for Algebra, a curve with its rectangles for Analysis, and so on). `mhb/cover.py` draws the picture as SVG for the site, with the type in HTML over it, and the whole cover as PNG for the PDF and the EPUB. The level on the cover is in the language of the book.
- `mhb/catalogue.py` reads `roadmap.yaml` and the paragraph "Why read it." of each volume in `docs/plan/roadmap/`. The page of a volume shows this text, and the home page lists the next volumes with their titles.
- The page of a volume in the web reader (`/read/<code>/`) opens like the book: the cover, the shelf and level, the title, what the volume teaches, its state ("Complete, 14 chapters" or "7 of 12 chapters written"), a button to start reading, the PDF and the EPUB, then the contents. The reader writes `<code>/cover.svg` and `covers-<hash>.css` with the colours of the shelves.
- New messages in `strings.yaml`: `site.start`, `site.status_complete`, `site.status_draft`, `site.status_translated`, `site.files`, `site.files_draft`, `site.no_files`, `site.read_in_english`, `site.shelf_level`, `level.*` and `shelf.*`.

### Changed

- The home page is a bookshelf. `site/home.py` fills the marker `<!-- shelf:books -->` with a row of covers for each stage (school, university, beyond), each with its code, title, state, languages and the links Read, PDF and EPUB, and `<!-- shelf:next -->` with the spines of the volumes to come. `<!-- shelf:css -->` becomes the link to the colours of the shelves. The Vietnamese home page lists the volumes with no translation yet in English, with a link to the English book.
- `/read/` is the same shelf of covers.
- `site/gen.py` writes its marked parts into any page of `shell/`, not only `shell/index.html`, so the map and the about page can move to their own pages. It fails when a marker is on no page.

### Removed

- The messages `site.download`, `site.download_draft`, `site.draft`, `site.no_release`, `site.written` and `site.all_written`, which nothing uses now.

## [0.2.8] - 2026-12-15

### Added

- P001: `mhb check` now runs the web reader (the step `mhb site pages` of a deploy) on the checked volumes as a dry run, in a temporary folder. A fault of the reader, as a figure with no picture that the reader can use, or an error of the reader, is a fault of the check. Before, such a fault showed only at the deploy: v0.1.6 of the handbook had its release and then stopped at `mhb site pages` with "the figure a1-compression-ranks is not drawn". The check of English also runs the reader of each language of the site (active or released) on its translated volumes, because the deploy writes those pages too, and `mhb check --lang vi` runs the reader of Vietnamese. `mhb publish` runs the check before it makes a release, so the fault now stops a publish before the release.
- A dry run that passed keeps a key (mhb, the Markdown of the volume, its pictures and the strings of the language) in `$MHB_WEB_DIR`, else `$XDG_CACHE_HOME/mhb/web`, else `~/.cache/mhb/web`, so the next check runs the reader only on the volumes that changed. On the handbook a check with no keys takes about 130 seconds in place of 27, and a check of the same text again about 36. `mhb check --no-web` or `MHB_NO_WEB=1` skips the dry run, and with no pandoc on PATH there is none.

## [0.2.7] - 2026-12-15

### Changed

- A word in the text of a formula now makes a figure label, so a translator can translate it. Before, `$\text{saddle}$`, `$\text{eye}$`, `$\mathbf{u}\ \text{first}$` and `$\mathrm{sweep}$` had no word outside their math, and stayed English in the Vietnamese pictures of A1. Any word in `\text{...}` (and `\textrm`, `\textit`, `\textbf`, `\mbox`) counts. In `\mathrm{...}`, only a word in small letters with a vowel counts. Operator names (rank, rref, tr, det, span, Re, ...), units (km, cm, kg, ...) and `\operatorname{...}` do not count, and neither do names such as `\mathrm{Even}` or `\mathrm{hn}`. In the handbook this adds 9 labels in S11 and 13 in A1 to translate, and some in F1, N1 and D1. `mhb check --lang vi` lists them with I006.

## [0.2.6] - 2026-12-15

### Fixed

- The web reader knew only SVG figures, so a figure program that draws a PNG (as `mhb/figs.py` allows) stopped `mhb site pages`, `mhb site sync` and `mhb publish` with "the figure a1-compression-ranks is not drawn". The reader now copies the PNG to `<code>/figs/<name>.png` with its own colours and gives its size at its resolution. It also takes the PNG of a language (`<name>.vi.png`).

## [0.2.5] - 2026-12-15

### Added

- `mhb figs --lang vi` also writes the picture of the language beside the English one, `figs/<code>/<name>.vi.svg` (or `.vi.png`), with the same record, so a reader of the repository finds it next to the program. Before, it was only in `.cache/figs/`. It goes away with its file of labels. I006 now also warns when this picture is missing or older than its program.

### Changed

- The citations and the works cited of a translated book use the words of the language: "và" for "and", "và cs." for "et al.", "Ấn bản thứ 2." for "2nd edition." and "Luận án tiến sĩ" for "PhD thesis". The words are the new messages `cite.two`, `cite.many`, `cite.ordinal`, `cite.edition` and `cite.thesis` of `strings.yaml`.
- On the home page of a language, a written chapter with no translation yet keeps its English title, now with `lang="en"` and the mark "(chưa dịch)". Before, A1 Chapters 11 and 13 showed English titles on the Vietnamese home page with no word on why. `volumes.json` marks such a chapter with `"english": true`.

## [0.2.4] - 2026-12-15

### Added

- R011, a warning: a kind word right before a reference, as `Exercise @exr:x`, `Section @sec:x` or `Theorem @thm:x`, or in Vietnamese `Bài tập @exr:x`, `Mục @sec:x` or `Định lý @thm:x`. The reference prints its kind word itself, so the page read "Exercise Exercise 6.3". The word may be plural or in lower case. `Equation @eq:x` is correct, because an equation prints only its number.
- The store of page counts that all the clones of the handbook on a computer share: `$MHB_PAGES_DIR`, else `$XDG_CACHE_HOME/mhb/pages`, else `~/.cache/mhb/pages`. A PDF build writes the pages of each chapter there and to `.cache/pages/<code>.json`, as before.

### Changed

- B001 and B002 take the pages of a chapter from a build of its source in any clone on the computer, else from the last count of the chapter scaled by its words, else from an estimate. Before, only a build in the same clone of the same source counted, so a new clone, a new worktree, and the clone of `mhb publish` after a merge had only estimates, and an estimate never gives a fault. A count and a scaled count give the fault at more than 25% over.
- The estimate of the pages divides by 500 words a page before a build measures them, not 320. The builds of the handbook measure 455 to 551, so before a build every chapter of A1, N1 and F1 had a B001 warning (A1 Chapter 1 "59 pages" for 32 counted), and the real warnings were lost among them.
- An open reference to an equation prints only the words of its label, as "(sum rule)", as it prints only its number "(4.1)" once the label exists. Before, it printed "Equation (sum rule)", so `Equation @eq:sum-rule` printed the word twice.

### Fixed

- An open reference (R010) printed a name of a person in lower case, as "Theorem (bolzano weierstrass)". It now prints "Theorem (Bolzano-Weierstrass)": the names of a list of mathematicians in `mhb/md.py` and the words with a capital in the English terms of `concepts/` ("Cauchy sequence", "LU decomposition") keep their capital, and two names in a row keep the hyphen.

## [0.2.3] - 2026-12-15

### Added

- The website in Vietnamese. `mhb site pages` and `mhb site sync` write a reader for each language of `i18n/languages.yaml` in the state `active` or `released`, at `/vi/read/` with the same paths as the English pages and `lang="vi"`. Each page has `hreflang` links to the same page in each language (`x-default` is English) and a switcher in the masthead that names each language in its own words. The site never redirects by the language of the browser. A draft that no reviewer has read has a note on each page, and a file that is not translated yet is in English in a `<div lang="en">` after the note "Chưa dịch". `--lang en` writes only the English reader.
- `site/home.py` writes the translated volumes into the Vietnamese home page `shell/vi/index.html` of tamnd/math3, from `site/vi/read/volumes.json`, which now gives the count of translated files of each volume. `site/build.sh` runs it for each language.
- `tex.mjs` puts the text of `\text{...}` in the text font on a page that is not English, since the fonts of KaTeX have no Vietnamese letters. Before, KaTeX in strict mode stopped on such a letter.
- The labels of the figures in other languages. A file of labels `i18n/<folder>/figs/<code>/<name>.yaml` maps each English label of a figure program to its translation. `mhb figs --lang vi` draws the figure again with the translations into `.cache/figs/<code>/<name>.vi.pdf` and `.vi.svg`; the Vietnamese PDF, EPUB and web reader use that picture when there is one, and else the English one. `mhb build --lang vi` and `mhb site sync` draw them first. The code is in `mhb/figlib/i18n.py`.
- I006 (a warning) of `mhb check --lang`: a label of a figure with no entry in its file of labels, or an entry for a label that the figure does not have. On the handbook at 3377524 it lists 211 figures of S1, S11, S23 and A1, which is the work that is left for the translators.
- The hint of I001 says when the English file changed after the translation (its hash is not `source_hash`) and gives the `git log -p` command that shows the change.
- The messages `site.byline`, `site.licence`, `site.font`, `site.languages` and the other words of the page layout in `strings.yaml`, in English and in Vietnamese.

### Fixed

- The Vietnamese books had no notation appendix: the table of symbols did not find the headings of a translated file.

## [0.2.2] - 2026-12-15

### Changed

- A reference to no label in a draft volume, a volume whose `volume.yaml` lists a chapter folder that does not exist yet, is now R010, a warning ("an open reference"), and not the fault R002. Writers write the chapters of a volume in parallel, so a later chapter often merges before the earlier chapter that defines what it cites; such references of N1 Chapter 4 to Chapters 2 and 3 (23 faults on the handbook before N1 Chapter 2 merged, 12 warnings at 945a33b) stopped `mhb release` and `mhb publish` for hours. In a complete volume a reference to no label is still the fault R002, and a label that a release had and that is gone is still the fault R003.

### Fixed

- The PDF, the EPUB and the web reader printed a reference to no label as `??` and the label. They now print the kind and the words of the label, as "Theorem (limit algebra)" for `@thm:limit-algebra`, from the new message `ref.open` of `strings.yaml` (in English and in Vietnamese).

## [0.2.1] - 2026-12-15

### Added

- `mhb publish`: one command on the Mac that publishes Math 3.0 from clean clones. It takes a lock (one run at a time; a lock older than 2 hours, or of a process of this host that has ended, is broken with a message), fetches handbook main and tamnd/math3 main into two clones of its own with a forced checkout and a clean, runs `mhb check` and stops on a fault with the list, builds the PDF and the EPUB of each volume with the build cache, makes the GitHub release with `--release vX.Y.Z` or `--release patch` (the next patch after the highest tag), builds the site and runs its checks, deploys it with wrangler, and verifies the live site over HTTPS. `--dry-run` runs every step but the release and the deploy, and lets wrangler check its settings with `deploy --dry-run`. Each run writes a log in `~/.cache/mhb/publish/logs/`, with each secret and each string that looks like a token replaced by `[redacted]`, and a summary in `last.json` and `history.jsonl`. The exit codes are in the README, section "Publishing".
- The languages of `mhb publish`: English and each language of `i18n/languages.yaml` in the state `active` or `released`, or the list of `--lang`. Other languages than English go through `translations()` of `mhb release`, so `mhb publish` builds the same Vietnamese files as `mhb release`: the volumes that are whole in the language and have no fault of `mhb check --lang`, with the names `<code>-<slug>-<lang>`.
- The build stamp: `mhb site sync` and `mhb publish` write `/version.json` (the build id, the commits of the handbook and of the site, the version of mhb and the time) and put `<meta name="math3-build" content="...">` into the head of each page. After a deploy, `mhb publish` waits until the site gives the new build id, then checks that the home page and some reader pages give 200 with that id (it waits for each page too, because the edge can give the old copy of a page for some seconds after version.json is new), that the CSP header that the server sends allows what the home page loads, and, after a release, that each file downloads from `releases/download/<tag>/` and `releases/latest/download/`.
- The CSP check (`mhb/csp.py`): `mhb site check`, `mhb site build --check`, `mhb site sync` and `mhb publish` fail when a page loads a script, a style sheet, an image or a font, or a script connects to a host, that the Content-Security-Policy of `_headers` does not allow, or when a page has an event handler attribute. It knows that the beacon of Cloudflare Web Analytics, which the edge injects, posts to cloudflareinsights.com, the case that broke the site before.
- `mhb site deploy --dry-run`, and `bash site/publish.sh`, which runs `mhb publish` from the checkout of math3-agent that holds it, for cron.

### Changed

- `mhb site sync`, `mhb release` and `mhb publish` share their steps: the fetch of `mhb/gitsync.py`, `faults()`, `build_files()`, `translations()`, `write_notes()` and `publish()` of `mhb/release.py`, and `sync()`, `check()` and `deploy()` of `mhb/website.py`.
- `mhb release` refuses a tag that exists on another commit than the one it builds, so the files of a release always come from the commit of its tag. Before, it replaced the files of the old release with files of another commit. It now prints the faults of `mhb check` and the count of warnings, not each warning.
- `mhb site deploy` without `--no-build` runs the build and the checks of mhb, the CSP check included, before the deploy.

### Fixed

- A volume that `mhb build` took from its cache had no page count, so the table of the release notes had an empty Pages cell, as S1 in the notes of handbook 0.1.4. `mhb build` now counts the pages of the cached PDF (with `pdfinfo` of poppler, else from the page objects of the file), and `mhb release` counts the pages of each PDF that still has no count. A test builds a small PDF and checks both.

## [0.2.0] - 2026-12-15

### Added

- `--lang` for `mhb check` and `mhb build`. A translated book is the English book, with its structure, labels, numbers, figures, references, concept graph and Lean ties, and the prose of each file comes from `i18n/<folder>/` when that file exists. A file with no translation stays English, with the note "Chưa dịch" (not translated) before it and a mark in the margin of the PDF.
- `mhb build --volume X --lang vi` writes `<code>-<slug>-<version>-vi.pdf` and `.epub`. English keeps its names. The figures stay English for now.
- The copyright page of a translated volume says when a reviewer has not read the translation yet, and in a draft build how many files stay English and how many follow an older English text.
- `mhb check --lang vi` checks the translated files. I001 (fault): the same blocks, kinds, labels and attributes in the same order, the same headings with attributes, display math and code, the same cross references, citations and concept references in each stretch of prose, and a full front matter (`source`, `source_hash`, `translator`, `reviewed_by`); a YAML file keeps every English key but `title`; a file that translates no English file. I002 (warning): a bold term at a home that is not the term of the language in `concepts/<shelf>.yaml`, or a `[[id]]` whose concept has no term in the language. I004: a word of `i18n/<folder>/banned.yaml`. I005: text that is not in Unicode NFC. The text rules (dashes, the ellipsis character) and R002 apply to the translated files too.
- `mhb/i18n/vi/strings.yaml` translates every message: Định lý, Chứng minh, Trong Lean, Mục lục, Chỉ mục, and the words of the website.
- Vietnamese typography: no hyphenation, Libertinus Serif with the semibold italic of Libertinus 7.051 for bold italic (the bold italic has no Ơ, ơ, Ư, ư), Vietnamese letters kept in the text font inside code, `lang="vi"` and `xml:lang="vi"` in the EPUB, and an index in the Vietnamese order of letters and tones.
- `mhb release` builds the volumes that are whole in each `active` or `released` language and attaches `<code>-<slug>-vi.pdf` and `.epub`. A volume is whole when every file is translated, no file is stale, no draft follows an older English text, and `mhb check --lang` gives no fault in it. A draft that no reviewer has read is allowed. The notes have a section on each language.
- `mhb i18n status` says "behind" for a draft of an older English text, and says when a release can include a volume.
- Z0 has a Vietnamese translation of some of its files in `testdata/handbook/i18n/vi/`. The other files test the fallback to English. `tests/test_translation.py` tests the fallback, each check and the build.

### Changed

- `vi` in `mhb/i18n/languages.yaml` now has Libertinus Serif as its text font.

## [0.1.11] - 2026-12-15

### Changed

- Code listings, such as the Go listings of `examples/`, now look the same in the PDF, the EPUB and the web reader, in the colours of the book: keywords in the one blue, comments in grey italic, strings in a dark grey, and the rest in the ink. There is no red and no other colour. Before, the PDF used brown, green and purple, the EPUB used the colours of pygments, and the web reader had no highlighting.
- The style is in one place, `mhb/codestyle.py`. From it mhb writes the pandoc theme for `--syntax-highlighting` of the three formats, the Tok macros of the PDF (`mhbcode.tex`, read by `tex/math3.sty`), and the CSS of the web reader. `tex/math3.sty` no longer has colours of its own for code.
- PDF: the code has no frame, no tint, and comments in DejaVu Sans Mono Oblique. A line that is too long breaks at a space and the next line starts with a grey hook, so no line goes past the margin. A listing of at most 16 lines stays on one page; a longer one can break across pages. The gap between the file name and the code is smaller.
- EPUB: the code uses the monospace font of the system on a light tint, the file name is in small grey type, and a long line wraps inside the page with a hanging indent, so no line runs off a phone screen.
- Web reader: each page links `/read/code-<hash>.css`, with the light and the dark colours. A long line scrolls inside the listing and never the page, the code is at least 15 px, and on a wide screen a listing can take some of the empty column at the right, so a line of 80 characters needs no scroll bar. The file name over a listing is a link to the file on GitHub. The lines have no anchors, so a copy of the code is only the code.

### Fixed

- A straight quote `"` in code printed as a curly quote in the PDF, in listings and in inline code. The monospace font now has `Ligatures=TeXOff`.

## [0.1.10] - 2026-12-15

### Changed

- Writing no longer waits for Lean. Writers write the text, and a Lean follower adds the ties later, so the Lean checks now let a statement come before its tie.
- L001 is a warning, not a fault, at every level, when a formal statement of a volume with `lean_lib` has no tie in `lean/book.json` and no `lean="none: <reason>"`. The message is the same, and the hint says that the Lean follower adds the tie. An empty reason, or a tie and a reason on the same block, is still a fault.
- L002 is a warning, not a fault, when an entry of `lean/book.json` names a label that the book does not have, because Lean can be ahead of the text or a label can be renamed. A tie to a label of another volume, or of a kind that does not match, is still a fault.
- L003, L005 and the box rule of L006 do not change: a tie at the school and undergraduate levels that has `sorry`, an axiom beyond the three standard ones, or only a statement is a fault, and a `::: lean` box that names a label with no tie is a fault.
- `mhb release` refuses only on faults, so these warnings do not stop a release. A test checks that `mhb check` exits with 0 when it gives only the warnings of L001 and L002.

## [0.1.9] - 2026-12-15

### Added

- S006 (fault): a `$` that pandoc does not read as inline math, so the page prints the dollar sign. Pandoc opens inline math only at a `$` with no space after it, and closes it only at a `$` with no space before it and no digit after it, so `the lines $c_1 = $ constant` printed two dollar signs in the PDF of A1. The check skips code, display math and `\$`, and it reads each line on its own. On the handbook at main it finds nothing; at the commit before the fix of A1, Chapter 5, it finds that line.
- X001 (fault): a Go listing is the region of its file. The fence names `file=` and `region=`, the file is in `examples/` and has the lines `// region <name>` and `// endregion`, and the listing is the same as the lines between them, apart from the indent of the whole listing. The fault gives the first line that differs and the line of the file, and says to copy the region again. On the handbook at main the 10 listings of A1 match their regions.
- R006: the records of `refs/` are checked. A record that is not YAML, or whose `key` is not its file name, is a fault. A record with no title, year or authors, or with no doi, url, isbn or publisher, or with a field out of the schema, gives a warning. The schema is in the docstring of `mhb/refs.py`, and it now lists `last_names`, `school`, `number`, `isbn`, `accessed` and `open`, and the fields that are allowed and not printed (`series`, `address`, `version`, `commit`). On the handbook at main it finds nothing.
- Z0 has a Go listing of `examples/Z0/oddsum/oddsum.go`, a web page with `~` in its URL, and an article with `journal:`.

### Fixed

- A Go listing written as ```` ```go file=... region=... ```` printed as one line of inline code in the PDF, the EPUB and the web reader, because pandoc does not read a fence with more than one word as code. mhb now writes the fence as `{.go data-file="..." data-region="..."}`, so each format shows a listing in colour, with the name of its file over it in small grey type. A fence whose words are not all `key=value` is a fault (S004).
- `journal` and `booktitle` are other names for `venue`, so the works cited now give the journal of an article. Before, 14 works of the handbook, such as turing1948 in A1, printed with no journal.
- `break_names` could put a break into the argument of `\url` or into the target of `\href`, where it prints as text. It now leaves both as they are, so a URL such as `https://mathcs.clarku.edu/~djoyce/java/elements/bookI/bookI.html` prints as it is. The URLs of joyce1996 print correctly in the PDFs of 0.1.8 too, so this was not the cause of the report about them; it is the one way mhb could break such a URL.

## [0.1.8] - 2026-12-15

### Changed

- L006 now gives its warning for each section, not for each tie, as `docs/writing.md`, section 6, asks for "at most one box for each section" in school and undergraduate volumes. A section (one file) that has tied formal statements and no `::: lean` box gives one warning, at its first tied statement, with the labels of its ties. Elementary volumes give none, because the reader sees no Lean. A box under each tie, as in S11 and S23, is also correct, and mhb does not count the boxes of a section. On the handbook at main, A1 has 6 such warnings (it had 43), and S11 and S23 have none.

## [0.1.7] - 2026-12-15

### Added

- The Lean checks L001 to L006 of `mhb check`, as the handbook gives them in `docs/lean.md`, section 7. Before, `mhb check` had none of them, and a formal statement with no Lean tie passed with no diagnostic. A volume has Lean when its `volume.yaml` gives `lean_lib`. An entry of `lean/book.json` with `deprecated: true` is no tie.
  - L001 (fault): each definition, theorem, proposition, lemma and corollary of a volume with Lean has a tie, or `lean="none: <reason>"` with a reason that is not empty. A block with both is a fault. A theorem of math3-lean whose docstring says "Part of `label`" has no attribute, so it is not in `book.json`; the label is tied by the main theorem, and `proves` (the name of a `def ... : Prop` that a theorem proves) has nothing to do with it.
  - L002 (fault): each entry whose volume is in the series names a label of the book in that volume, with a matching kind. A definition takes a Lean definition, inductive type, structure, instance or `def ... : Prop`. A theorem, proposition, lemma or corollary takes a theorem or a `def ... : Prop`. An algorithm takes a definition or a theorem. An exercise takes an exercise or a solution. So a definition of the book that is tied to a Lean theorem is a fault, as `docs/content-format.md`, section 10, says. Entries of other volumes and deprecated entries are not checked.
  - L003 (fault): at the elementary, middle, high and undergraduate levels, each tie is complete, has no `sorry`, and uses only the axioms `propext`, `Classical.choice` and `Quot.sound`. A theorem, proposition, lemma or corollary needs a proof: a Lean theorem with its label, or a theorem whose `proves` names its `def ... : Prop`. A definition may be a `def ... : Prop`. The stubs of the library Exercises are exempt.
  - L004 (warning): at the graduate and research levels, a theorem, proposition, lemma or corollary whose only tie is a `def ... : Prop`.
  - L005: `book.json` comes from the pin of `EDITION`. `commit` must be `lean_commit` (the full hash, or a prefix of 7 or more characters). `toolchain` must be `lean_toolchain` after `leanprover/lean4:` and a leading `v` are removed, so `leanprover/lean4:v4.36.0` and `4.36.0` are the same. `mathlib.rev` must be `mathlib_tag`, with or without `v`. A pin that differs is a fault. While a pin is still `pending`, there is one warning, so that the handbook can be checked until the pin lands. `dirty: true` is a fault, and so is a volume with `lean_lib` when there is no `book.json`.
  - L006: each `::: lean` box names a label with a tie (a fault). Each tied formal statement has a box, at each level but elementary, where the reader sees no Lean (a warning, not a fault: A1 has boxes for 14 of its 60 ties, and `docs/writing.md`, section 6, makes the box optional). The appendix "How to read Lean" is not checked, because no volume has it yet.
- `mhb/lean.py` holds the Lean checks, and `tests/test_lean.py` tests each code.

### Changed

- The test volume Z0: `lean_lib` is `Z0`, `lean/book.json` has the fields of an export of math3-lean, the theorem `thm:odd-sum` has a complete proof, and the five formal statements with no tie give their reason with `lean="none: ..."`. So Z0 still checks clean.

### Fixed

- `mhb site sync` stopped with "Your local changes would be overwritten by checkout" when the pictures redrawn in its clone of the handbook differed from those of the next ref. The clone belongs to mhb, so the checkout is now forced and the clone cleaned.

## [0.1.6] - 2026-12-15

### Fixed

- A citation in the front matter or in an appendix linked to an anchor that did not exist, because only chapters had a list "Works cited". Now each file of the front matter and each appendix that cites a work ends with its own list, and the anchors of the front matter carry the name of the file (`ref-front-<slug>-<key>`), so two files can cite the same work.
- The web reader named only the number of links without a target. It now gives each one as `page#anchor`.

## [0.1.5] - 2026-12-15

### Fixed

- `mhb check` read the handbook's `style/banned.yaml` only in the older form (`banned:` with `word`). The handbook writes `entries:` with `phrase`, so the banned list was empty and W002 found nothing. Now both forms are read; an entry with `context` (banned in one sense only, as "deep" as praise) gives the new warning W006, and the entries of the group `marks` are left to W001.

## [0.1.4] - 2026-12-15

### Added

- `mhb site pages` and `mhb site sync`: the web reader of the handbook, a page for each chapter or section with math, figures, solutions in place and links to the PDF and EPUB; `sync` takes the handbook at a ref and builds the site with it.
- `mhb.figlib`, the figure library of the handbook (called `math3fig` in the plan): the style of the book (colours, line widths, sizes for the 5.35 in text block), a TikZ canvas with labels kept in the frame, panels (a), (b), (c), a camera for figures in space with depth order, a matplotlib backend, a kit for school figures and a kit for linear algebra. A program may hold several figures with `@figure(name, size=...)`; `tikz()` and `draw(base)` still work. See `docs/figures.md` and the gallery in `docs/figures/gallery.md`.
- `mhb figs` writes the picture `figs/<code>/<name>.svg` beside its program, small and the same at each run, with a record of its program, function and labels (SVG `<metadata id="m3-figure">`, PDF key `M3Figure`, PNG text `m3-figure`).
- `mhb figs --where NAME|fig:LABEL` and `mhb figs --index`, which writes `figs/<code>/README.md`.
- Check F003: a picture beside a program is missing or older than its program. Pictures with no record give one warning for each volume.

### Fixed

- A figure is drawn again when a helper of its folder changes (the files `_*.py` and each module of the folder that the program imports), or, for a program that uses `mhb.figlib`, when the library changes. Before, only the program and the preamble were in the stamp, and the cache had to be cleared by hand. A module of the folder that a program imports and that has no figure is no longer taken for a figure.

## [0.1.3] - 2026-12-14

### Added

- `mhb release vX.Y.Z [--volume] [--repo] [--dry-run]`: check, build each volume with written chapters, and publish the PDF and the EPUB as a GitHub release of the handbook, with the stable names `<code>-<slug>.pdf` and `<code>-<slug>.epub` and notes that mark each volume complete or draft.

## [0.1.2] - 2026-12-14

### Fixed

- A table of symbols may list a sign on its own, as `$=$`, `$<$` or `$\le$`; before, `mhb check` dropped such a row and reported the symbol as missing from the table (C007).

## [0.1.1] - 2026-12-14

### Added

- `mhb site build|check|gen|deploy`: the tools of the website (from tamnd/math3) in `site/`, which build, check and deploy https://math3.tamnd.com from a checkout of tamnd/math3.

### Changed

- Concepts take `prerequisites` and the optional `first_met`, and the graph check C005 uses `prerequisites`; `requires` is still read.
- `notation/registry.yaml` may be a map with `symbols:`, and `i18n/languages.yaml` a map with `languages:`, as the handbook writes them.
- The LaTeX of a symbol may have a dot for each argument, as `\operatorname{rank} .`; a macro may be a command of LaTeX itself, as `\le`, or the symbol as the text writes it, as `\{ \}`.
- The languages take the fields of the handbook (`full_tag`, `terminology`, `reviewer`, `url`, `order`, a folder as `i18n/vi`) and the state `released`.
- A volume of `series.yaml` with no folder is not started, and a chapter of `volume.yaml` with no folder is not written yet: neither is a fault (S001).
- A concept whose home is not written yet gives a warning (C002); a written home without the bold term is still a fault.
- A page budget gives a fault (B001, B002) only for pages counted in a build; an estimate from the words gives a warning.
- When `agent_version` in `EDITION` differs from the version of `mhb`, the first line of the output is a warning.

### Fixed

- The table of contents no longer lists the page "Contents" itself; the page keeps its PDF bookmark.

## [0.1.0] - 2026-12-14

### Added

- The layout of the repository: `pyproject.toml` for Python 3.14 with uv, the license, the contributing guide, the security policy and this file.
- `scripts/ci.sh`, which runs ruff, pytest, the text rules and the build of the test volume.
- The workflow of GitHub Actions, Dependabot for actions and uv, and the pull request template.
- `mhb.style`: the text rules W001, S004 and S005 on Markdown and YAML files, with tests.
- The builder `mhb` with the commands `check`, `build`, `figs` and `number`, and the option `--root`.
- The loader of `series.yaml`, `volume.yaml` and `chapter.yaml`, with volume codes, levels, budgets and prerequisites (faults S001 and S003).
- The blocks of the format with their numbers and heads: statements, proofs, examples, algorithms, figures, exercises with a level from 1 to 4 printed as stars, checks with answers, notes for parents, teachers and history, informal boxes, pitfalls and Lean boxes.
- Cross references with the kind and number of the target, and with the volume code for a target in another volume (faults R001, R002, R005, E002 and S004).
- The PDF through pandoc and Tectonic with `tex/math3.sty`: a cover, a title page and PDF metadata with the series "Math 3.0" and the author, the appendices Solutions, Notation and Index, and output names `<code>-<slug>-<version>.pdf` and `.epub`.
- The figure programs in `figs/<code>/` with a cache by content hash.
- The concept registry in `concepts/<shelf>.yaml`, the references `[[id]]`, `[[id|text]]` and `[[id>]]`, the check of bold terms, and Link sections with `{link=A1}` (faults C001 to C006 and C009).
- The notation registry `notation/registry.yaml` with macros, meanings and local meanings, and the check of the tables of symbols against it (C007 and C008).
- The prose checks W002 to W005 with the word lists in `mhb/i18n/en/style.yaml`, and an own banned list in `style/banned.yaml`.
- The anatomy of a chapter (S002), released labels (R003), figures referred to before they appear (R004) and works cited nowhere (R005).
- Page budgets for chapters and volumes (B001 and B002), from the pages of the last build or an estimate.
- `<!-- mhb:allow CODE reason -->` on the line before a problem, and `mhb check --allowed`.
- The languages in `mhb/i18n/languages.yaml`: English first, then Vietnamese, Chinese (Simplified) and Japanese as planned, with their folders, plural rules and fonts.
- The states of the translated files (current, stale, draft and missing) from the first 8 hexadecimal digits of the sha256 of the English file, and the command `mhb i18n status`.
- The check I003 of the strings of each language, the plural rule of each language, and the fixed words "Symbols" of the index and the landmarks of the EPUB in `strings.yaml`.
- The test volume Z0 in `testdata/handbook/`, two short chapters on parity and sums of odd numbers that use each form of the format, with tests that it checks clean and builds to a PDF.

[Unreleased]: https://github.com/tamnd/math3-agent/compare/v0.2.57...HEAD

[0.2.57]: https://github.com/tamnd/math3-agent/compare/v0.2.56...v0.2.57

[0.2.56]: https://github.com/tamnd/math3-agent/compare/v0.2.55...v0.2.56

[0.2.55]: https://github.com/tamnd/math3-agent/compare/v0.2.54...v0.2.55

[0.2.54]: https://github.com/tamnd/math3-agent/compare/v0.2.53...v0.2.54

[0.2.53]: https://github.com/tamnd/math3-agent/compare/v0.2.52...v0.2.53

[0.2.52]: https://github.com/tamnd/math3-agent/compare/v0.2.51...v0.2.52

[0.2.51]: https://github.com/tamnd/math3-agent/compare/v0.2.50...v0.2.51

[0.2.50]: https://github.com/tamnd/math3-agent/compare/v0.2.49...v0.2.50

[0.2.49]: https://github.com/tamnd/math3-agent/compare/v0.2.48...v0.2.49

[0.2.48]: https://github.com/tamnd/math3-agent/compare/v0.2.47...v0.2.48

[0.2.47]: https://github.com/tamnd/math3-agent/compare/v0.2.46...v0.2.47

[0.2.46.1]: https://github.com/tamnd/math3-agent/compare/v0.2.46...v0.2.46.1

[0.2.46]: https://github.com/tamnd/math3-agent/compare/v0.2.45...v0.2.46

[0.2.45]: https://github.com/tamnd/math3-agent/compare/v0.2.44...v0.2.45

[0.2.44]: https://github.com/tamnd/math3-agent/compare/v0.2.43...v0.2.44

[0.2.43]: https://github.com/tamnd/math3-agent/compare/v0.2.42...v0.2.43

[0.2.42]: https://github.com/tamnd/math3-agent/compare/v0.2.41...v0.2.42

[0.2.41]: https://github.com/tamnd/math3-agent/compare/v0.2.40...v0.2.41

[0.2.40]: https://github.com/tamnd/math3-agent/compare/v0.2.39...v0.2.40

[0.2.39]: https://github.com/tamnd/math3-agent/compare/v0.2.38...v0.2.39

[0.2.38]: https://github.com/tamnd/math3-agent/compare/v0.2.37...v0.2.38

[0.2.37]: https://github.com/tamnd/math3-agent/compare/v0.2.36...v0.2.37

[0.2.36]: https://github.com/tamnd/math3-agent/compare/v0.2.35...v0.2.36

[0.2.35]: https://github.com/tamnd/math3-agent/compare/v0.2.34...v0.2.35

[0.2.34]: https://github.com/tamnd/math3-agent/compare/v0.2.33...v0.2.34

[0.2.33]: https://github.com/tamnd/math3-agent/compare/v0.2.32...v0.2.33

[0.2.32]: https://github.com/tamnd/math3-agent/compare/v0.2.31...v0.2.32

[0.2.31]: https://github.com/tamnd/math3-agent/compare/v0.2.30...v0.2.31

[0.2.30]: https://github.com/tamnd/math3-agent/compare/v0.2.29...v0.2.30

[0.2.29]: https://github.com/tamnd/math3-agent/compare/v0.2.28...v0.2.29

[0.2.28]: https://github.com/tamnd/math3-agent/compare/v0.2.27...v0.2.28

[0.2.27]: https://github.com/tamnd/math3-agent/compare/v0.2.26...v0.2.27

[0.2.26]: https://github.com/tamnd/math3-agent/compare/v0.2.25...v0.2.26

[0.2.25]: https://github.com/tamnd/math3-agent/compare/v0.2.24...v0.2.25

[0.2.24]: https://github.com/tamnd/math3-agent/compare/v0.2.23...v0.2.24

[0.2.23]: https://github.com/tamnd/math3-agent/compare/v0.2.22...v0.2.23

[0.2.22]: https://github.com/tamnd/math3-agent/compare/v0.2.21...v0.2.22

[0.2.21]: https://github.com/tamnd/math3-agent/compare/v0.2.20...v0.2.21

[0.2.20]: https://github.com/tamnd/math3-agent/compare/v0.2.19...v0.2.20

[0.2.19]: https://github.com/tamnd/math3-agent/compare/v0.2.18...v0.2.19

[0.2.18]: https://github.com/tamnd/math3-agent/compare/v0.2.17...v0.2.18

[0.2.17]: https://github.com/tamnd/math3-agent/compare/v0.2.16...v0.2.17

[0.2.16]: https://github.com/tamnd/math3-agent/compare/v0.2.15...v0.2.16

[0.2.15]: https://github.com/tamnd/math3-agent/compare/v0.2.14...v0.2.15

[0.2.14]: https://github.com/tamnd/math3-agent/compare/v0.2.13...v0.2.14

[0.2.13]: https://github.com/tamnd/math3-agent/compare/v0.2.12...v0.2.13

[0.2.12]: https://github.com/tamnd/math3-agent/compare/v0.2.11...v0.2.12

[0.2.11]: https://github.com/tamnd/math3-agent/compare/v0.2.10...v0.2.11

[0.2.10]: https://github.com/tamnd/math3-agent/compare/v0.2.9...v0.2.10

[0.2.9]: https://github.com/tamnd/math3-agent/compare/v0.2.8...v0.2.9

[0.2.8]: https://github.com/tamnd/math3-agent/compare/v0.2.7...v0.2.8

[0.2.7]: https://github.com/tamnd/math3-agent/compare/v0.2.6...v0.2.7

[0.2.6]: https://github.com/tamnd/math3-agent/compare/v0.2.5...v0.2.6

[0.2.5]: https://github.com/tamnd/math3-agent/compare/v0.2.4...v0.2.5

[0.2.4]: https://github.com/tamnd/math3-agent/compare/v0.2.3...v0.2.4

[0.2.3]: https://github.com/tamnd/math3-agent/compare/v0.2.2...v0.2.3

[0.2.2]: https://github.com/tamnd/math3-agent/compare/v0.2.1...v0.2.2

[0.2.1]: https://github.com/tamnd/math3-agent/compare/v0.2.0...v0.2.1

[0.2.0]: https://github.com/tamnd/math3-agent/compare/v0.1.11...v0.2.0

[0.1.11]: https://github.com/tamnd/math3-agent/compare/v0.1.10...v0.1.11

[0.1.10]: https://github.com/tamnd/math3-agent/compare/v0.1.9...v0.1.10

[0.1.9]: https://github.com/tamnd/math3-agent/compare/v0.1.8...v0.1.9

[0.1.8]: https://github.com/tamnd/math3-agent/compare/v0.1.7...v0.1.8

[0.1.7]: https://github.com/tamnd/math3-agent/compare/v0.1.6...v0.1.7

[0.1.6]: https://github.com/tamnd/math3-agent/compare/v0.1.5...v0.1.6

[0.1.5]: https://github.com/tamnd/math3-agent/compare/v0.1.4...v0.1.5

[0.1.4]: https://github.com/tamnd/math3-agent/compare/v0.1.3...v0.1.4

[0.1.3]: https://github.com/tamnd/math3-agent/compare/v0.1.2...v0.1.3

[0.1.2]: https://github.com/tamnd/math3-agent/compare/v0.1.1...v0.1.2

[0.1.1]: https://github.com/tamnd/math3-agent/compare/v0.1.0...v0.1.1

[0.1.0]: https://github.com/tamnd/math3-agent/releases/tag/v0.1.0
