---
title: Square numbers
---

Lay out dots in rows and columns, with as many rows as columns. The number of dots is a **square number**. A square with $n$ rows has $n$ dots in each row, so it has $n \cdot n = n^2$ dots.

::: definition def:square (Square number) {lean="none: Mathlib has IsSquare, and the sample library adds no declaration for it"}
A square number is the square $n^2$ of a whole number $n$. We also write $\sq{n}$ for $n^2$.
:::

::: example ex:first-squares
The first square numbers are $0$, $1$, $4$, $9$, $16$, $25$ and $36$.
:::

Their parities alternate, as the [[parity]] of $n$ does: an even $n$ gives an even square, and an odd $n$ gives an odd square.

::: check chk:next-square
Which square number comes after $36$?
:::
