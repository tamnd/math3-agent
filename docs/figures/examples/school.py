"""Gallery: the school kit. Every drawing comes from numbers, so a change of a number changes the picture."""

from mhb.figlib import FULL, WIDE, figure
from mhb.figlib import school as s

CODE = "S1"


@figure("gallery-counting", size=(FULL, 1.3), panels=4, ratios=(1.2, 1, 1.5, 0.8))
def counting(a, b, c, d):
    """Counters in a dice pattern, a die, a ten frame for 7, and tally marks for 7."""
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


@figure("gallery-base-ten", size=(WIDE, 1.2))
def base_ten(c):
    """Base ten blocks for 134: one hundred, three tens and four ones."""
    s.kid(c)
    s.base_ten(c, 1, 3, 4)


@figure("gallery-tracks", size=(FULL, 1.9), panels=2, ratios=(1.4, 1), share=False)
def tracks(a, b):
    """A number track with jumps of 3, and a part of the hundred square."""
    s.kid(a)
    pos = s.number_track(a, 0, 10, marked=(3, 6, 9))
    s.jumps(a, [pos[k][0] for k in (0, 3, 6, 9)], y=pos[0][1] + 0.35, labels=["+3"] * 3)
    a.caption = "jumps of 3"
    s.kid(b)
    s.hundred_square(b, marked=range(5, 51, 5))
    b.caption = "multiples of 5"


@figure("gallery-bars", size=(FULL, 1.5), panels=2)
def bars(a, b):
    """A bar model of 3 + 5 = 8, and two bars compared."""
    s.kid(a)
    s.bar(a, [3, 5], ["3", "5"], unit=0.6, total="8")
    a.caption = "parts and whole"
    s.kid(b)
    s.compare_bars(b, 7, 4, "7", "4", names=("Ana", "Ben"), unit=0.6)
    b.caption = "compare"


@figure("gallery-balance-machine", size=(FULL, 1.6), panels=2)
def balance_machine(a, b):
    """A balance scale for 2x + 1 = 7, and a function machine for 3n + 2."""
    s.kid(a)
    s.balance(a, ["x", "x", "1"], ["7"])
    a.caption = "a balance"
    s.kid(b, "normalsize")
    s.machine(b, [r"\times 3", r"+\,2"], ["n", "3n", "3n + 2"], under=["5", "15", "17"])
    b.caption = "a machine"


@figure("gallery-arrays-fractions", size=(FULL, 1.5), panels=3, ratios=(1, 1.6, 0.8))
def arrays_fractions(a, b, c):
    """An array of 3 rows of 4, a fraction strip for 3/5, and a fraction circle for 3/8."""
    for p in (a, b, c):
        s.kid(p)
    s.array(a, 3, 4)
    a.caption = r"$3 \times 4$"
    s.fraction_strip(b, 5, 3)
    b.caption = "a strip"
    s.fraction_circle(c, 8, 3)
    c.caption = "a circle"


@figure("gallery-grid-icons", size=(FULL, 1.6), panels=2, ratios=(1, 1.4), share=False)
def grid_icons(a, b):
    """A coordinate grid with a point, and the icons: car, apple and coin."""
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
