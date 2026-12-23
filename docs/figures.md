# Figures

A figure of Math 3.0 is a Python program in `figs/<code>/` of the handbook. `mhb figs` runs the program and writes the picture beside it, so a reader of the repository sees the picture and the code that drew it in the same folder. This page gives the rules of a good figure, the library that helps to keep them, how the pictures are traced back to their programs, and how to start. The gallery of every helper, with its program, is [figures/gallery.md](figures/gallery.md).

The library is the package `mhb.figlib` of this repository. The plan of the handbook (docs/plan/10_figures.md) calls it `math3fig`; it is the same thing, kept inside `mhb` so that one `uv` environment and one version pin serve the tool and the figures.

## How a writer starts

1. Put a file in `figs/<code>/` of the handbook, for example `figs/S1/s1-counting.py`. A helper shared by the programs of a folder goes in a file whose name starts with `_`, such as `figs/S1/_s1.py`.
2. Write the first line of the docstring as the place where the figure is used: `"""S1, Chapter 1, fig:tally-cars."""`.
3. Register each figure with `@figure`, and draw on the canvas that the function gets:

```python
"""S1, Chapter 1, fig:tally-cars. Eight cars go past; each car gets one tally mark."""

from mhb.figlib import FULL, figure
from mhb.figlib import school as s


@figure("s1-tally-cars", size=(FULL, 1.75), panels=2, ratios=(2.3, 1))
def tally_cars(cars, marks):
    s.kid(cars)
    s.kid(marks)
    ...
    s.tally(marks, 8, h=1.5)
    cars.caption = "the cars"
    marks.caption = "the marks"
```

4. Use the figure in the text with `::: figure fig:tally-cars {fig=s1-tally-cars width=1}`.
5. Run `mhb figs --volume S1`. It draws the figure into `.cache/figs/S1/` for the build, and writes `figs/S1/s1-tally-cars.svg` beside the program.
6. Look at the SVG. Then run `mhb check --volume S1` and commit the program and the SVG together.

The width in the text is a fraction of the text block, and `\mhbfig` makes a figure smaller only when it is wider than that fraction. A figure drawn at its print size (the size of `@figure`) wants `width=1`; a smaller width makes the figure smaller than drawn, and its labels too.

## The rules of a good figure

- One idea. The figure shows what its caption says, and no more. A second idea is a second panel or a second figure.
- Data from computation. The program computes the points, the meeting sets and the counts, and checks them with `assert`, so the figure and the text agree. The kits do this for their own drawings: `planes_meet` finds the kind of the meeting set from the ranks in exact fractions, and `row_reduction` takes its steps from `rref_steps`.
- One accent. The main object is in the accent of the volume. The rest is ink, grey (`muted`) and `light`. A figure uses the accent or the series colours, not both; `make` stops with an error when a figure uses both. Name each colour from the palette, never as hex (`"#1D4ED8"`) or as an xcolor colour (`"black!8"`): a hex colour goes into the picture as RGB, so `make` does not see it, and `mhb check` warns of it (F007), also of a figure that uses the accent and the hex of a series colour.
- Light fills. A region is a tint of a colour (`tint("accent", 0.85)`), never a new colour.
- Colour is not the only carrier of meaning. Two series differ also by a dash, a marker or a label next to them.
- Labels next to what they name, at 9 pt (tick labels at 8 pt). The school kit (`kid`) sets labels at 12 pt or 10 pt for young readers. No legend when a direct label fits.
- No words in the picture that the caption or the text says. A figure in panels has a short caption under each panel, and the letters (a), (b), (c) come by themselves.
- Sizes at print size, in inches. The text block is 5.35 in wide. Use `FULL` (5.3), `WIDE` (4.25), `HALF` (2.6) or `MARGIN` (1.5) for the width, and at most 3.6 in for the height. `@figure` refuses a larger size.
- Space with care. A figure in space has a view in which no plane is seen edge on (`best_view`), and its surfaces are drawn in depth order. Panels of one figure in space use the same camera and the same box, so that the eye sees what changes from panel to panel; choose the view that shows that change.
- Alt text. `@figure(..., alt="...")` gives the text for readers who cannot see the picture. It goes into the record of the picture.

## The library in short

`from mhb.figlib import figure, FULL, WIDE, HALF, MARGIN, Canvas, picture, render, tint`

`@figure(name, size=(w, h), panels=1, cols=None, ratios=None, share=True, view=None, target=(0, 0, 0), aspect="equal", backend="tikz", alt="")` registers a figure. One module can register several figures. The function gets one `Canvas` for each panel; with `view=(azimuth, elevation)` the canvases have a camera for figures in space. With `share=True` the panels have one scale; `ratios` gives the relative widths of the columns. With `backend="mpl"` the function gets a matplotlib `Figure` in the style of the book (`mhb.figlib.mpl`).

The canvas (`mhb.figlib.tikz.Canvas`) works in the units of the drawing and fits them to the size of the figure. It writes TikZ in layers, so that fills are under the axes, the axes are under the lines and labels are on top, and it places each label where it is clear of the lines, the points and the other labels.

| Group | Methods |
| --- | --- |
| Lines | `segment`, `helper` (dashed grey), `construction`, `line` (cut to the window), `polyline`, `curve`, `function`, `path` |
| Shapes | `polygon`, `region` (a light tint), `circle`, `arc`, `rounded_rect` |
| Arrows and points | `arrow`, `vector`, `point`, `points`, `scatter` (a cloud of many dots in few bytes) |
| Text | `label` (pos `auto`, a direction name or an angle; `halo=True` puts it on a white box), `text` |
| Marks | `angle`, `right_angle`, `brace`, `tick`, `equal_marks` |
| Frames | `axes` (nice ticks, grid, arrows), `grid`, `number_line`, `view` (a window that clips) |
| Space | `polygon3`, `segment3`, `arrow3`, `axes3`; points in space go through the camera, and polygons and segments are drawn in depth order (a BSP tree); a segment on a polygon, as the line where two planes meet, is drawn over the polygons it touches |
| Panels | `caption`; `render(canvases, width, height, cols, ratios)` puts panels in rows with (a), (b), (c) |

Other modules:

- `style`: the palette (`ink` 1F2328, `muted` 6B7280, `light` C9CED6, the accent of the volume, the series 1D4ED8, B45309, 0D9488, 86198F, BE123C in this order), the line widths (`CURVE` 1.2 pt, `VECTOR` 0.8, `AXIS` 0.5, `CTRL` 0.5, `CONSTR` 0.4, `GRID` 0.4), the sizes, `tint` and `shade`, and `check_series`, which checks the contrast with white and the distance of the series for protanopia, deuteranopia and tritanopia. The fourth series colour of the plan, 7C3AED, is too near 1D4ED8 for deuteranopia; 86198F passes.
- `geom`: lines, angles, clipping, planes and their meeting sets, exact ranks and Gauss-Jordan steps in fractions, nice ticks and sampling of functions.
- `space`: `Camera(azimuth, elevation, target)`, depth order, `box_edges` and `best_view(normals)`.
- `school`: `kid`, counters and `dots`, `die`, `ten_frame`, `tally`, `base_ten`, `number_track` and `jumps`, `hundred_square`, `bar` and `compare_bars`, `balance`, `machine` and `machine_box`, `array`, `fraction_strip`, `fraction_circle`, `coordinate_grid`, and the icons `car`, `road`, `apple` and `coin`. Each one takes numbers and draws from them.
- `linalg`: `parallelogram`, `lattice`, `combination`, `unit_square` (the image of the unit square and its area), `planes_meet` (three planes in depth order, cut to a box, each in its own light tint and with its own outline through `edges`, the meeting set in the accent), `row_reduction` and `complex_plane`.
- `mpl`: `setup`, `new`, `save` and `accent` for matplotlib, with the fonts of the book and output that is the same at each run.

A label on lines or on a grid can stand on a white box, a halo: `label(..., halo=True)`, and the same for the label of `point`, `angle`, `brace` and `arrow3`, and for the numbers of `number_line`. `point(..., gap=g)` puts its label g points from the dot. `axes(..., halo=("x4", "y-1", "0"))` gives a halo to single numbers of the axes (x4 is the number 4 on the x axis, 0 the number at the origin), and `halo=True` to all of them and to the letters; `bare=("x1",)` leaves out the number 1 of the x axis and keeps its tick. The letter of the y axis is above the tip of the axis, clear of the top number.

`scatter(pts, color, r)` draws many dots of radius r points, for a cloud of data. Each dot is a line of no length with a round cap, and the dots go in one path for each 500 of them, so a dot takes about 30 bytes of the SVG and not about 200 as with `point`, and TeX draws tens of thousands of them. Labels keep clear of these dots as of the points.

`figlib.lang()` gives the language a figure is drawn in: `"en"`, or `"vi"` when `mhb figs --lang vi` draws the Vietnamese picture. A figure can use it to make room for a longer label. Read it in the figure function, not at the top of the module: the module runs once, and its figures are drawn again for each language.

The old forms of a program still work: a module with a function `tikz()` that gives back the body of a TikZ picture, or with `draw(base)` that writes `base.pdf` and `base.svg` (or `base.png`) itself. `picture(canvas, w, h)` gives the TikZ of a canvas for a `tikz()` function.

## Pictures beside the programs

`mhb figs` compiles the TikZ figures of a volume in one Tectonic run, cuts the pages apart and converts each to SVG. The PDF and the SVG for the build stay in `.cache/figs/<code>/`, which is not committed. The picture for readers of the repository is `figs/<code>/<name>.svg`, beside the program; a figure of the decorator form gives one SVG for each figure. The SVG is small (numbers rounded to 1/100 pt, no blank space) and the same at each run, so a commit shows only real changes. A picture over 100 KB is also compact: a run of paths that share a colour, a width or a transform gets one group with them, a clip path that is the same as an earlier one is not written again, and the move at the end of a closed path goes. The picture stays the same to the pixel, and a heavy picture of a surface takes about half the bytes. A `draw(base)` program that makes only a PNG gets `figs/<code>/<name>.png` beside it.

A figure is drawn again only when what it comes from changes. The stamp in `.cache/figs/<code>/<name>.hash` covers the program, its helpers, the preamble of the volume and, for a program that imports `mhb.figlib`, the version of the drawings of the library, `FIGLIB_DRAWING` in `mhb/figs.py`. Raise that number by one in a change of figlib that changes a drawing that exists (a new default, style or font, a fix of a mark); a change that only adds a function or an option that is off by default keeps it, and no figure is drawn again. The helpers of a program are the files `_*.py` of its folder and each module of the folder that it imports, as `figs/S23/header.py` for `from header import ...`, with the modules those import. A module of the folder that another program imports and that has no figure (no `@figure`, `tikz()` or `draw(base)`) is a helper, not a figure. So a change of a helper, or a raise of `FIGLIB_DRAWING`, draws the figures again, and the cache does not need to be cleared by hand.

The store of drawings (`$MHB_FIG_DIR`, else `~/.cache/mhb/figs`) keeps each drawing under its stamp, and beside it the alt that the last run of the program gave (`alt.json`), with a hash of the source of figlib and the version of numpy. The record of a picture needs the alt of its figure, and an alt that is no plain string in the decorator (`alt=WORDS + "."`) comes only from a run of the program. With the stored alt, a pass of `mhb figs` with nothing to draw runs no program. In one `mhb publish`, a volume whose figures a pass finished with no failure, at the same commit of a clean clone, is not looked at again by the next pass (the figures of the books, then those of the site). A pass over many volumes prints a line each minute.

Each picture carries a record of where it comes from:

- The SVG has a comment and a `<metadata id="m3-figure">` element just after the `<svg>` tag. The element holds JSON with the keys `name` (the name of the figure), `source` (the program, from the root of the handbook), `function` (the decorated function, or empty for the old forms), `labels` (the labels of the `::: figure` blocks that use the figure), `sha256` (the hash of the program and its helpers) and, when there is one, `alt`.

```xml
<!-- figure s1-tally-cars from figs/S1/s1-tally-cars.py, function tally_cars; fig:tally-cars -->
<metadata id="m3-figure">{"name": "s1-tally-cars", "source": "figs/S1/s1-tally-cars.py", "function": "tally_cars", "labels": ["fig:tally-cars"], "sha256": "..."}</metadata>
```

- The PDF has the same record in its document information: `Title` is the name, `Subject` is the source and the function (`figs/S1/s1-tally-cars.py:tally_cars`), `Keywords` are the labels, and the key `M3Figure` holds the JSON.
- A PNG has the JSON in a text chunk with the key `m3-figure`.

The check F003 of `mhb check` faults when the picture beside a program is missing, or when its `sha256` is not the hash of the program now. The fault points at the program and says to run `mhb figs --volume <code>` and commit the picture. Pictures drawn before `mhb` wrote records have no record; they give one warning for each volume until `mhb figs` draws them again.

## The labels in other languages

A figure program keeps its English labels. The labels of a language are in a file beside the translated text, `i18n/<folder>/figs/<code>/<name>.yaml` for `figs/<code>/<name>.py`, which maps each English label to its translation:

```yaml
# The labels of figs/S11/s11-bal-equals-chain.py in Vietnamese.
"(a) one line": "(a) một dòng"
"(b) two lines": "(b) hai dòng"
```

Write the label as `mhb check --lang vi` prints it in I006, with its math as it is. A label with no entry or with an empty entry stays English. `mhb figs --volume S11 --lang vi` draws each figure that has a file of labels again with the translations, into `.cache/figs/<code>/<name>.vi.pdf` and `.vi.svg`, writes `figs/<code>/<name>.vi.svg` beside the English picture with the same record, and removes the pictures whose file of labels is gone. Commit the picture with the file of labels; I006 warns when it is missing or older than its program. The stamp of a picture covers its file of labels, so a change of a translation draws it again. The Vietnamese PDF, EPUB and web reader use the picture of the language when there is one, and else the English picture. The file of labels can also give the alt text of each figure in the language, in a map `alt:` from the name of the figure to its alt. The record of the picture of the language takes it, and the pages and the EPUB of the language use it; a figure that is not in the map keeps the English alt. A file with only `alt:` and no label draws no second picture, and the books of the language use the English picture with that alt. A new alt does not draw the picture again. I007 is a fault for a name in `alt:` that is no figure of the program. The code is in `mhb/figlib/i18n.py`.

## From a figure to its program, and back

`mhb figs --where NAME` and `mhb figs --where fig:LABEL` print the program of a figure, with its line, and each place in the text that uses it:

```text
$ mhb figs --where fig:tally-cars
s1-tally-cars: figs/S1/s1-tally-cars.py:13 (function tally_cars)
  used at content/S1-numbers-to-100/01-how-many/04-see-at-once.md:33 fig:tally-cars
```

`mhb figs --index` writes `figs/<code>/README.md` for each volume (or for `--volume A1` only) and draws nothing: a table with the picture, the program and its line, the labels and the places that use each figure, and at the end the figures that no text uses. GitHub shows this page when a reader opens the folder. Do not edit it; run `mhb figs --index` again.

The first line of the docstring of each program (or of each decorated function) names the chapter and the label, so that the program also points to the text.

## The layout check

`mhb figlint` looks at the picture of each figure and reports the faults of its layout. It reads the SVG that `mhb figs` writes. It draws the picture without its text (rsvg-convert, or cairosvg when rsvg-convert is not installed) at 4 pixels to the point, puts the glyphs of the text on that drawing, and reports:

- `text-drawing`: the ink of a label touches a line or a fill of the drawing. A label on a white box, also on a filled region, or on a region of one even tint, does not count: the check compares the pixels round the label with the colour that is most of the area under it. Fraction bars and root bars in the math of a label are part of the label, also a bar over a short denominator. On a mesh, a surface of at least 40 small filled cells, the thin outlines of the cells and the thin lines of the wire frame are a texture of the surface, not lines of the drawing: a label on the mesh counts only when it touches other lines.
- `text-text`: two labels overlap or touch, or two glyphs of one label overlap. A label drawn twice at the same place is not a fault. TeX makes a tall bracket (of a matrix) and a long arrow (of `\overrightarrow`) from pieces that overlap; the pieces of one sign are one glyph.
- `outside`: text or drawing runs outside the viewBox of the picture, or is cut at its edge.
- `fill-axis`: a filled or tinted region drawn after an axis covers a part of the axis. An axis is a long dark straight line, level or upright, at most 1.2 pt wide, that is at least a quarter of the width or height of the picture. The check draws the axis again on top and finds where it shows: the length of the axis, in runs of at least 6 pt, that a fill covers with the same colour on both sides. A region that only ends at the axis, such as a bar that stands on it, a point or a curve on the axis (a round dot up to 12 pt wide), and a fill over an end of the line, such as a node at the end of an edge of a graph, do not count. The canvas draws the axes above the fills (see "The library in short"), so the fix is to draw the figure again.

Each fault has a score, the area of the fault in square points (for `fill-axis`, the length of the axis that is hidden, in points), and its place as a box in the points of the viewBox (x and y of its top left corner, w and h, with y down). A fault counts when its score is over its limit: 0.6 for `text-drawing`, 0.3 for `text-text`, 2.0 for `outside` and 3.0 for `fill-axis`.

```text
$ mhb figlint figs/G4/g4-vff-sphere-rotation.svg
figs/G4/g4-vff-sphere-rotation.svg: score 62.96
  text-drawing 55.16 pt^2 at 307.8,68.0 13.0x8.5
  text-drawing 5.89 pt^2 at 73.5,10.5 6.0x1.8
  text-drawing 1.91 pt^2 at 226.0,67.0 4.2x4.2
mhb figlint: 1 picture, 1 with faults, 0 not read, 0.7 s
```

With no volume it checks all volumes. `--only NAME` checks one figure, `--lang vi` checks the Vietnamese pictures, and SVG files given on the command line are checked as they are. `--format tsv` gives one line for each fault (volume, figure, kind, score, x, y, w, h) and `--format json` gives a list. `--min-score` hides small faults, and `--jobs` sets the number of processes. The command returns 1 when it finds a fault.

The check finds most faults that a reader sees, but not all of them. A label 1 to 2 points from an arrowhead does not touch it and is not a fault, and a label on a shaded surface or a dense mesh can give a fault that is not one. Look at the picture before you change the program.

## Tools

- `uv sync --extra plots` installs matplotlib for `backend="mpl"`. The TikZ figures need only numpy, Tectonic and poppler (`pdfseparate`, `pdftocairo`).
- `uv run python scripts/gallery.py` draws every example of `docs/figures/examples/` into small PNGs in `docs/figures/` and writes [figures/gallery.md](figures/gallery.md).
- `uv run pytest tests/test_figlib.py` tests the geometry, the depth order, the colour check, the canvas, the kits, the records and F003.
- `uv run pytest tests/test_figlint.py` tests `mhb figlint` on the small pictures in `testdata/figlint/`.
