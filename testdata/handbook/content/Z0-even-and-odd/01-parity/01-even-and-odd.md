---
title: Even and odd
---

A whole number is an **even number** when its coins pair off with none left, and an **odd number** when one coin is left. Whether a number is even or odd is its **parity**. The coins only work for numbers above zero, so the definition uses multiplication instead.

::: definition def:even (Even and odd numbers) {lean="none: Mathlib has Even and Odd, and the sample library adds no declaration for them"}
An integer $n$ is even when $n = 2k$ for an integer $k$. It is odd when $n = 2k + 1$ for an integer $k$.
:::

The integers are the numbers $\dots, -2, -1, 0, 1, 2, \dots$, and we write $\Z$ for all of them together. So $0$ is even because $0 = 2 \cdot 0$, and $-3$ is odd because $-3 = 2 \cdot (-2) + 1$. Later you meet [[square-number>|square numbers]], which have a parity too.

::: theorem thm:even-or-odd (Even or odd) {lean="none: Mathlib has it as Int.even_or_odd, and the sample library does not state it again"}
(a) Each integer is even or odd. (b) No integer is both.
:::

::: proof
Divide $n$ by $2$. The remainder is $0$ or $1$, so $n = 2k$ or $n = 2k + 1$. If an integer were both, then $2k = 2j + 1$ and $2(k - j) = 1$. Twice an integer is $0$, or $2$ or more away from $0$, so it is never $1$.
:::

::: pitfall pit:zero-even
Zero is even. It is $2 \cdot 0$, and the pairs test leaves nothing over because there is nothing to pair.
:::

::: check chk:fifteen
Is $15$ even or odd? Write it in the form of @def:even.
:::

::: note {for=parents}
Give your child a handful of buttons and ask for pairs. Talk about the button left over, or about why there is none.
:::

### The last digit {#sec:last-digit}

You do not have to pair a large number of coins. The last digit of a number tells its [parity]{.idx}.

::: proposition prop:last-digit (The last digit) {lean="none: the sample library has no decimal digits"}
A whole number is even exactly when its last digit is $0$, $2$, $4$, $6$ or $8$.
:::

::: proof
Write $n = 10a + d$, where $d$ is the last digit. If $d = 2e$, then $n = 2(5a + e)$ is even. If $d = 2e + 1$, then $n = 2(5a + e) + 1$ is odd. The digits $0$, $2$, $4$, $6$, $8$ have the first form and the others have the second. No digit has both forms, by @thm:even-or-odd[(b)].
:::

The proposition gives a test that reads one digit, whatever the size of the number.

::: algorithm alg:parity (Parity of a whole number)
1. let $d$ be the last digit of $n$
2. if $d$ is $0$, $2$, $4$, $6$ or $8$
3. | return even
4. else
5. | return odd ▷ $d$ is $1$, $3$, $5$, $7$ or $9$
:::
