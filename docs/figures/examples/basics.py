"""Gallery: the canvas. Points, segments, marks, axes, number lines, panels and a figure in space."""

import math

from mhb.figlib import FULL, HALF, WIDE, figure

CODE = "A1"


@figure("gallery-triangle", size=(HALF, 1.9))
def triangle(c):
    """Points with labels placed by the canvas, marks of angles and equal sides, and a brace."""
    A, B, C = (0, 0), (4, 0), (1.2, 2.4)
    c.polygon([A, B, C])
    c.region([A, B, C], k=0.9)
    c.points([A, B, C], ["A", "B", "C"])
    c.angle(A, B, C, r"\alpha")
    H = (1.2, 0)
    c.helper(C, H)
    c.right_angle(H, B, C)
    c.brace((4, -0.12), (0, -0.12), "c")


@figure("gallery-graph", size=(HALF, 1.9))
def graph(c):
    """Axes with nice ticks, the graph of a function, the region under it, and a marked point."""
    f = lambda x: 0.5 * x * x - 1    # noqa: E731
    c.axes(-2.2, 2.2, -1.4, 1.8, grid=True)
    xs = [i / 20 for i in range(-28, 29)]
    c.region([(-1.4142, 0)] + [(x, f(x)) for x in xs] + [(1.4142, 0)], k=0.85)
    c.function(f, -2.2, 2.2, ymax=1.8)
    c.point((2, f(2)), r"(2,\,1)")


@figure("gallery-number-line", size=(WIDE, 0.8))
def line(c):
    """A number line with a hollow and a full point."""
    c.number_line(-3, 5)
    c.point((-1.5, 0), "-1.5", pos="above", color="accent", hollow=True, r=2.2)
    c.point((math.pi, 0), r"\pi", pos="above", color="accent", r=2.2)


@figure("gallery-panels", size=(FULL, 1.6), panels=3)
def panels(a, b, c):
    """Three panels at one scale. Each canvas sets its caption; the panel letters come by themselves."""
    for k, p in enumerate((a, b, c), 1):
        p.grid(0, 3, 0, 2)
        p.vector((0, 0), (k, 2 - k / 2), label=rf"\mathbf{{v}}_{k}", color="accent", width=1.2)
        p.caption = f"$k = {k}$"


@figure("gallery-space", size=(HALF, 2.0), view=(-50, 22))
def space(c):
    """Two planes in space in depth order, the line where they meet, and the axes."""
    from mhb.figlib.geom import plane_patch
    c.polygon3(plane_patch((0, 0, 1), 0, (0, 0, 0), 1.2), fill="accent", k=0.86)
    c.polygon3(plane_patch((1, 0, 0), 0, (0, 0, 0), 1.2), fill="muted", k=0.7)
    c.segment3((0, -1.2, 0), (0, 1.2, 0), color="accent", width=1.4)
    c.axes3(1.6)
    c.point((0, 0, 0), "O")
