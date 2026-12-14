"""A 4 by 4 square of dots cut into the gnomons 1, 3, 5 and 7."""

N = 4


def tikz():
    out = []
    for k in range(1, N + 1):
        colour = "accent" if k % 2 else "ink"
        # the gnomon k: the dots (i, j) with max(i, j) = k - 1
        for i in range(N):
            for j in range(N):
                if max(i, j) == k - 1:
                    out.append(rf"\fill[{colour}] ({0.6 * i},{0.6 * j}) circle (0.12);")
        a = 0.6 * (k - 1) + 0.3
        out.append(rf"\draw[muted] ({a},-0.3) -- ({a},{a}) -- (-0.3,{a});")
    return "\n".join(out)
