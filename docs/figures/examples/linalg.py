"""Gallery: the linear algebra kit."""

from mhb.figlib import FULL, HALF, figure
from mhb.figlib import linalg as la
from mhb.figlib.space import best_view

CODE = "A1"


@figure("gallery-vectors", size=(FULL, 1.9), panels=2)
def vectors(a, b):
    """The parallelogram rule, and the combination 2u + v on the grid of u and v."""
    la.parallelogram(a, (2.2, 0.4), (0.8, 1.5))
    a.caption = "the sum"
    la.combination(b, (1.0, 0.3), (0.3, 0.8), 2, 1, grid=(-1, 3, -1, 2))
    b.caption = "a combination"


@figure("gallery-unit-square", size=(FULL, 1.8), panels=2)
def unit_square(a, b):
    """The unit square, and its image under a matrix A with its area det A."""
    a.grid(-0.5, 3.5, -0.5, 2.5)
    la.unit_square(a)
    a.caption = "the unit square"
    b.grid(-0.5, 3.5, -0.5, 2.5)
    la.unit_square(b, [[2, 1], [0.5, 1.5]])
    b.caption = r"its image under $A$"


ROWS = [(1, 1, 1, 6), (2, 1, -1, 1), (1, -1, 2, 5)]


@figure("gallery-planes", size=(HALF, 2.0), view=best_view([r[:3] for r in ROWS]))
def planes(c):
    """Three planes, in depth order, that meet in one point. The kind comes from the ranks, in fractions."""
    assert la.planes_meet(c, ROWS, half=1.5, center=(1, 2, 3), point_label="(1,2,3)") == "one"


@figure("gallery-row-reduction", size=(FULL, 2.6))
def row_reduction(c):
    """The steps of Gauss-Jordan elimination, in exact fractions. TeX sets the table."""
    la.row_reduction(c, [[1, 1, 1, 6], [2, 1, -1, 1], [1, -1, 2, 5]], per_row=3)


@figure("gallery-complex", size=(HALF, 2.0))
def complex_plane(c):
    """The complex plane with z = 2 + i, its modulus and its argument."""
    la.complex_plane(c, 2 + 1j)
