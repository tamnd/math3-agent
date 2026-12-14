"""Seven dots in pairs: three pairs and one dot left over."""


def tikz():
    out = []
    for i in range(3):
        x = 1.2 * i
        out.append(rf"\draw[muted, rounded corners=4pt] ({x - 0.35},-0.35) rectangle ({x + 0.35},1.35);")
        out.append(rf"\fill[ink] ({x},0) circle (0.18); \fill[ink] ({x},1) circle (0.18);")
    out.append(r"\fill[accent] (3.6,0) circle (0.18);")
    out.append(r"\node[muted, font=\small, anchor=west] at (3.9,0) {left over};")
    return "\n".join(out)
