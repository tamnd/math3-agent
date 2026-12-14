---
title: Sums of even and odd numbers
---

Add $3$ and $5$. Each odd number brings one loose coin, and the two loose coins make a new pair, so $3 + 5 = 8$ is even. Euclid gave these rules about 300 BC [@euclid, Book IX]. The table shows all four cases.

| $m$ | $n$ | $m + n$ |
| --- | --- | --- |
| even | even | even |
| even | odd | odd |
| odd | even | odd |
| odd | odd | even |

::: theorem thm:odd-add-odd (Odd plus odd)
The sum of two [[odd-number|odd numbers]] is an [[even-number]].
:::

::: proof
Write $m = 2j + 1$ and $n = 2k + 1$. Then

$$
m + n = 2j + 2k + 2 = 2(j + k + 1),
$$ {#eq:odd-add-odd}

and this is even by @def:even.
:::

::: lean thm:odd-add-odd
:::

::: lemma lem:even-add (Even plus even) {lean="none: Mathlib has it as Even.add"}
The sum of two even numbers is even.
:::

::: proof
If $m = 2j$ and $n = 2k$, then $m + n = 2(j + k)$.
:::

::: corollary cor:odd-count (Count the odd terms) {lean="none: the sample library ties only two theorems"}
A sum of integers is odd exactly when an odd number of its terms are odd.
:::

::: proof
Group the odd terms in pairs. Each pair has an even sum by @eq:odd-add-odd, and the even terms add to an even number by @lem:even-add. One odd term is left over exactly when the count of odd terms is odd, and it makes the whole sum odd.
:::

::: example ex:one-to-five
The sum $1 + 2 + 3 + 4 + 5$ has three odd terms, $1$, $3$ and $5$. Three is odd, so the sum is odd, and indeed it is $15$.
:::

::: remark rem:products
Products follow another rule. A product of integers is even when one factor is even, and odd only when all its factors are odd.
:::

::: informal
An odd number is a set of pairs with one loose coin. Put two loose coins together and they make a pair.
:::

### Parity in a game {#sec:parity-game}

Two friends take turns to take one or two coins from a pile of $10$ [coins]{.idx sub="in a game"}. Each turn changes the pile by an odd or an even number. With @cor:odd-count you can track the parity of the pile after each turn without counting what is left.

::: note {for=teachers}
Ask the group to play the game in pairs first, then to write down the parity of the pile after each turn.
:::
