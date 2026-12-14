---
title: Adding odd numbers
---

Here are the first sums of odd numbers, written out:

```text
1             =  1
1 + 3         =  4
1 + 3 + 5     =  9
1 + 3 + 5 + 7 = 16
```

Each total is a [[square-number]]. The picture in @fig:gnomons shows why. Each L-shaped piece is a **gnomon**. The gnomon that turns an $n - 1$ by $n - 1$ square into an $n$ by $n$ square has $2n - 1$ dots: $n$ dots along the new column, and $n - 1$ along the new row.

::: theorem thm:odd-sum (Sum of the first odd numbers)
For each whole number $n \ge 1$,
$$
1 + 3 + 5 + \dots + (2n - 1) = n^2.
$$ {#eq:odd-sum}
:::

::: proof
Use induction on $n$. For $n = 1$ both sides are $1$. Suppose the sum of the first $n - 1$ odd numbers is $(n - 1)^2$. Add the next odd number, $2n - 1$:
$$
(n - 1)^2 + (2n - 1) = n^2 - 2n + 1 + 2n - 1 = n^2.
$$
:::

::: lean thm:odd-sum
:::

The formula @eq:odd-sum turns a long sum into one multiplication. The sum of the odd numbers from $1$ to $99$ has $50$ terms, so it is $50^2 = 2500$. Many books prove it with the picture and no algebra [@nelsen1993].

The listing adds the first $n$ odd numbers one at a time, as the table above does. The test beside it checks @thm:odd-sum for each $n$ up to $100$.

```go file=examples/Z0/oddsum/oddsum.go region=sum
s := 0
for k := 1; k <= n; k++ {
    s += 2*k - 1 // the k-th odd number
}
return s
```

::: pitfall pit:last-term
The last odd number of the sum is $2n - 1$, not $n$. The sum $1 + 3 + 5 + 7$ ends at $7$ and has $n = 4$ terms.
:::
