# Gallery of the figure library

Each picture is drawn by the program under it. The programs are in docs/figures/examples/, and `uv run python scripts/gallery.py` draws them again. The rules and the API are in [figures.md](../figures.md).

## basics.py

Gallery: the canvas. Points, segments, marks, axes, number lines, panels and a figure in space.

### gallery-triangle

Points with labels placed by the canvas, marks of angles and equal sides, and a brace.

![gallery-triangle](gallery-triangle.png)

```python
@figure("gallery-triangle", size=(HALF, 1.9))
def triangle(c):
    A, B, C = (0, 0), (4, 0), (1.2, 2.4)
    c.polygon([A, B, C])
    c.region([A, B, C], k=0.9)
    c.points([A, B, C], ["A", "B", "C"])
    c.angle(A, B, C, r"\alpha")
    H = (1.2, 0)
    c.helper(C, H)
    c.right_angle(H, B, C)
    c.brace((4, -0.12), (0, -0.12), "c")
```

### gallery-graph

Axes with nice ticks, the graph of a function, the region under it, and a marked point.

![gallery-graph](gallery-graph.png)

```python
@figure("gallery-graph", size=(HALF, 1.9))
def graph(c):
    f = lambda x: 0.5 * x * x - 1    # noqa: E731
    c.axes(-2.2, 2.2, -1.4, 1.8, grid=True)
    xs = [i / 20 for i in range(-28, 29)]
    c.region([(-1.4142, 0)] + [(x, f(x)) for x in xs] + [(1.4142, 0)], k=0.85)
    c.function(f, -2.2, 2.2, ymax=1.8)
    c.point((2, f(2)), r"(2,\,1)")
```

### gallery-number-line

A number line with a hollow and a full point.

![gallery-number-line](gallery-number-line.png)

```python
@figure("gallery-number-line", size=(WIDE, 0.8))
def line(c):
    c.number_line(-3, 5)
    c.point((-1.5, 0), "-1.5", pos="above", color="accent", hollow=True, r=2.2)
    c.point((math.pi, 0), r"\pi", pos="above", color="accent", r=2.2)
```

### gallery-panels

Three panels at one scale. Each canvas sets its caption; the panel letters come by themselves.

![gallery-panels](gallery-panels.png)

```python
@figure("gallery-panels", size=(FULL, 1.6), panels=3)
def panels(a, b, c):
    for k, p in enumerate((a, b, c), 1):
        p.grid(0, 3, 0, 2)
        p.vector((0, 0), (k, 2 - k / 2), label=rf"\mathbf{{v}}_{k}", color="accent", width=1.2)
        p.caption = f"$k = {k}$"
```

### gallery-space

Two planes in space in depth order, the line where they meet, and the axes.

![gallery-space](gallery-space.png)

```python
@figure("gallery-space", size=(HALF, 2.0), view=(-50, 22))
def space(c):
    from mhb.figlib.geom import plane_patch
    c.polygon3(plane_patch((0, 0, 1), 0, (0, 0, 0), 1.2), fill="accent", k=0.86)
    c.polygon3(plane_patch((1, 0, 0), 0, (0, 0, 0), 1.2), fill="muted", k=0.7)
    c.segment3((0, -1.2, 0), (0, 1.2, 0), color="accent", width=1.4)
    c.axes3(1.6)
    c.point((0, 0, 0), "O")
```

## linalg.py

Gallery: the linear algebra kit.

### gallery-vectors

The parallelogram rule, and the combination 2u + v on the grid of u and v.

![gallery-vectors](gallery-vectors.png)

```python
@figure("gallery-vectors", size=(FULL, 1.9), panels=2)
def vectors(a, b):
    la.parallelogram(a, (2.2, 0.4), (0.8, 1.5))
    a.caption = "the sum"
    la.combination(b, (1.0, 0.3), (0.3, 0.8), 2, 1, grid=(-1, 3, -1, 2))
    b.caption = "a combination"
```

### gallery-unit-square

The unit square, and its image under a matrix A with its area det A.

![gallery-unit-square](gallery-unit-square.png)

```python
@figure("gallery-unit-square", size=(FULL, 1.8), panels=2)
def unit_square(a, b):
    a.grid(-0.5, 3.5, -0.5, 2.5)
    la.unit_square(a)
    a.caption = "the unit square"
    b.grid(-0.5, 3.5, -0.5, 2.5)
    la.unit_square(b, [[2, 1], [0.5, 1.5]])
    b.caption = r"its image under $A$"
```

### gallery-planes

Three planes, in depth order, that meet in one point. The kind comes from the ranks, in fractions.

![gallery-planes](gallery-planes.png)

```python
@figure("gallery-planes", size=(HALF, 2.0), view=best_view([r[:3] for r in ROWS]))
def planes(c):
    assert la.planes_meet(c, ROWS, half=1.5, center=(1, 2, 3), point_label="(1,2,3)") == "one"
```

### gallery-row-reduction

The steps of Gauss-Jordan elimination, in exact fractions. TeX sets the table.

![gallery-row-reduction](gallery-row-reduction.png)

```python
@figure("gallery-row-reduction", size=(FULL, 2.6))
def row_reduction(c):
    la.row_reduction(c, [[1, 1, 1, 6], [2, 1, -1, 1], [1, -1, 2, 5]], per_row=3)
```

### gallery-complex

The complex plane with z = 2 + i, its modulus and its argument.

![gallery-complex](gallery-complex.png)

```python
@figure("gallery-complex", size=(HALF, 2.0))
def complex_plane(c):
    la.complex_plane(c, 2 + 1j)
```

## school.py

Gallery: the school kit. Every drawing comes from numbers, so a change of a number changes the picture.

### gallery-counting

Counters in a dice pattern, a die, a ten frame for 7, and tally marks for 7.

![gallery-counting](gallery-counting.png)

```python
@figure("gallery-counting", size=(FULL, 1.3), panels=4, ratios=(1.2, 1, 1.5, 0.8))
def counting(a, b, c, d):
    for p in (a, b, c, d):
        s.kid(p)
    s.dots(a, 6, how="dice")
    a.caption = "counters"
    s.die(b, 5)
    b.caption = "a die"
    s.ten_frame(c, 7)
    c.caption = "a ten frame"
    s.tally(d, 7)
    d.caption = "tally marks"
```

### gallery-base-ten

Base ten blocks for 134: one hundred, three tens and four ones.

![gallery-base-ten](gallery-base-ten.png)

```python
@figure("gallery-base-ten", size=(WIDE, 1.2))
def base_ten(c):
    s.kid(c)
    s.base_ten(c, 1, 3, 4)
```

### gallery-tracks

A number track with jumps of 3, and a part of the hundred square.

![gallery-tracks](gallery-tracks.png)

```python
@figure("gallery-tracks", size=(FULL, 1.9), panels=2, ratios=(1.4, 1), share=False)
def tracks(a, b):
    s.kid(a)
    pos = s.number_track(a, 0, 10, marked=(3, 6, 9))
    s.jumps(a, [pos[k][0] for k in (0, 3, 6, 9)], y=pos[0][1] + 0.35, labels=["+3"] * 3)
    a.caption = "jumps of 3"
    s.kid(b)
    s.hundred_square(b, marked=range(5, 51, 5))
    b.caption = "multiples of 5"
```

### gallery-bars

A bar model of 3 + 5 = 8, and two bars compared.

![gallery-bars](gallery-bars.png)

```python
@figure("gallery-bars", size=(FULL, 1.5), panels=2)
def bars(a, b):
    s.kid(a)
    s.bar(a, [3, 5], ["3", "5"], unit=0.6, total="8")
    a.caption = "parts and whole"
    s.kid(b)
    s.compare_bars(b, 7, 4, "7", "4", names=("Ana", "Ben"), unit=0.6)
    b.caption = "compare"
```

### gallery-balance-machine

A balance scale for 2x + 1 = 7, and a function machine for 3n + 2.

![gallery-balance-machine](gallery-balance-machine.png)

```python
@figure("gallery-balance-machine", size=(FULL, 1.6), panels=2)
def balance_machine(a, b):
    s.kid(a)
    s.balance(a, ["x", "x", "1"], ["7"])
    a.caption = "a balance"
    s.kid(b, "normalsize")
    s.machine(b, [r"\times 3", r"+\,2"], ["n", "3n", "3n + 2"], under=["5", "15", "17"])
    b.caption = "a machine"
```

### gallery-arrays-fractions

An array of 3 rows of 4, a fraction strip for 3/5, and a fraction circle for 3/8.

![gallery-arrays-fractions](gallery-arrays-fractions.png)

```python
@figure("gallery-arrays-fractions", size=(FULL, 1.5), panels=3, ratios=(1, 1.6, 0.8))
def arrays_fractions(a, b, c):
    for p in (a, b, c):
        s.kid(p)
    s.array(a, 3, 4)
    a.caption = r"$3 \times 4$"
    s.fraction_strip(b, 5, 3)
    b.caption = "a strip"
    s.fraction_circle(c, 8, 3)
    c.caption = "a circle"
```

### gallery-grid-icons

A coordinate grid with a point, and the icons: car, apple and coin.

![gallery-grid-icons](gallery-grid-icons.png)

```python
@figure("gallery-grid-icons", size=(FULL, 1.6), panels=2, ratios=(1, 1.4), share=False)
def grid_icons(a, b):
    s.kid(a, "normalsize")
    s.coordinate_grid(a, 0, 5, 0, 3)
    a.point((3, 2), r"(3,\,2)", color="accent", r=2.2)
    a.caption = "a grid"
    s.kid(b)
    s.road(b, -0.2, 3.2, -0.05, width=1.0)
    s.car(b, (1.4, 0), s=1.2)
    s.apple(b, (4.2, 0.2), s=1.0)
    s.coin(b, (5.6, 0.2), s=1.0, value="5")
    b.caption = "icons"
```
