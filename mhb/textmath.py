"""A formula as plain text, for the places that hold no formula: the title of a page in the tab of the browser and the
alternative text of a figure, which a screen reader says. z \\mapsto z^3 gives z ↦ z³, \\frac{2\\pi}{3} gives 2π/3."""
import re
import unicodedata


def _pairs(text: str) -> list[tuple[str, str]]:
    words = text.split()
    return list(zip(words[::2], words[1::2], strict=True))


# The commands that have a letter of their own. A command that is not here gives its name: \gcd gives gcd.
TEX_CHARS = dict(_pairs(
    "alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ iota ι kappa κ lambda "
    "λ mu μ nu ν xi ξ pi π varpi ϖ rho ρ varrho ϱ sigma σ varsigma ς tau τ upsilon υ phi ϕ varphi φ chi χ psi ψ "
    "omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ Upsilon Υ Phi Φ Psi Ψ Omega Ω mapsto ↦ to → "
    "rightarrow → longrightarrow → leftarrow ← gets ← leftrightarrow ↔ Rightarrow ⇒ Leftarrow ⇐ Leftrightarrow ⇔ "
    "iff ⇔ implies ⇒ hookrightarrow ↪ twoheadrightarrow ↠ longmapsto ↦ uparrow ↑ downarrow ↓ le ≤ leq ≤ leqslant "
    "≤ ge ≥ geq ≥ geqslant ≥ ne ≠ neq ≠ ll ≪ gg ≫ lt < gt > equiv ≡ sim ∼ simeq ≃ cong ≅ approx ≈ propto ∝ prec ≺ "
    "succ ≻ preceq ⪯ succeq ⪰ in ∈ notin ∉ ni ∋ subset ⊂ supset ⊃ subseteq ⊆ supseteq ⊇ subsetneq ⊊ cup ∪ cap ∩ "
    "bigcup ⋃ bigcap ⋂ setminus ∖ emptyset ∅ varnothing ∅ times × cdot · div ÷ pm ± mp ∓ ast ∗ star ⋆ circ ∘ "
    "bullet • oplus ⊕ otimes ⊗ wedge ∧ land ∧ vee ∨ lor ∨ neg ¬ lnot ¬ forall ∀ exists ∃ nexists ∄ vdash ⊢ models "
    "⊨ perp ⊥ bot ⊥ top ⊤ parallel ∥ mid ∣ nmid ∤ angle ∠ triangle △ infty ∞ partial ∂ nabla ∇ sum ∑ prod ∏ int ∫ "
    "oint ∮ surd √ aleph ℵ ell ℓ hbar ℏ Re Re Im Im wp ℘ langle ⟨ rangle ⟩ lfloor ⌊ rfloor ⌋ lceil ⌈ rceil ⌉ "
    "lvert | rvert | vert | lVert ‖ rVert ‖ Vert ‖ ldots … dots … cdots ⋯ dotsc … dotsb ⋯ vdots ⋮ prime ′ degree "
    "° colon : backslash ∖ trianglelefteq ⊴ triangleleft ◁ rtimes ⋊ ltimes ⋉ square □ sqcup ⊔ dashv ⊣ ulcorner ⌜ "
    "urcorner ⌝ Box □ Diamond ◇ lbrack [ rbrack ] dagger † "))
TEX_CHARS |= {"quad": " ", "qquad": " ", "lbrace": "\x01", "rbrace": "\x02"}
# The commands that change only the look: they give nothing, and what follows them stays
TEX_LOOK = set((
    "Big Bigg Bigl Bigr bar big bigg biggl biggr bigl bigm bigr boldsymbol ddot displaystyle dot hat left limits "
    "mathbb mathbf mathbin mathcal mathclose mathfrak mathit mathop mathopen mathord mathrel mathring mathrm "
    "mathscr mathsf mathtt mbox middle nolimits operatorname overline overrightarrow right scriptstyle smash text "
    "textbf textit textrm textstyle tilde underline vec widehat widetilde ").split())
SUPER = dict(zip("0123456789+-=()abcdefghijklmnoprstuvwxyzT",
                 "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻᵀ", strict=True))
SUB = dict(zip("0123456789+-=()aehijklmnoprstuvx",
               "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ", strict=True))
BOARD = dict(zip("RCQZNHP",
                 "ℝℂℚℤℕℍℙ", strict=True))
ACCENT = {"hat": "\u0302", "widehat": "\u0302", "bar": "\u0304", "overline": "\u0304", "tilde": "\u0303",
          "widetilde": "\u0303", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308"}
_ARG = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
_TOKEN = r"(\{(?:[^{}]|\{[^{}]*\})*\}|\\[A-Za-z]+|[^\s{}\\])"


def tex_text(t: str) -> str:
    """A formula as plain text: z \\mapsto z^3 gives z ↦ z³, and \\frac{2\\pi}{3} gives 2π/3."""
    def group(x: str) -> str:
        return x if re.fullmatch(r"\w*|\|[^|]*\|", x) else f"({x})"

    def bare(x: str) -> str:
        return tex_text(x[1:-1] if x.startswith("{") else x)

    def pair(m: re.Match) -> str:
        above, below = bare(m.group(1)), bare(m.group(2))
        return f"C({above}, {below})" if "binom" in m.group(0)[:7] else f"{group(above)}/{group(below)}"

    def root(m: re.Match) -> str:
        sign = {None: "√", "2": "√", "3": "∛", "4": "∜"}.get(m.group(1), f"{m.group(1)}√")
        return sign + group(bare(m.group(2)))

    def accent(m: re.Match) -> str:
        body = tex_text(m.group(2) or m.group(3))
        return unicodedata.normalize("NFC", body + ACCENT[m.group(1)]) if len(body) == 1 else body

    def script(m: re.Match) -> str:
        body = tex_text(m.group(2) if m.group(2) is not None else m.group(3)).strip()
        table = SUPER if m.group(1) == "^" else SUB
        if body in ("′", "°", "∗"):
            return body
        if body == "∘" and m.group(1) == "^":
            return "°"
        if body and all(c in table for c in body):
            return "".join(table[c] for c in body)
        return m.group(1) + (body if len(body) < 2 or body.isalpha() and m.group(1) == "_" or
                             body.isdigit() or re.fullmatch(r"\([^()]*\)", body) else f"({body})")

    t = t.replace("\\\\", "; ")
    t = re.sub(r"\\mathbb\s*(?:\{([A-Z])\}|([A-Z]))", lambda m: BOARD.get(m.group(1) or m.group(2), m.group(0)), t)
    t = re.sub(r"\\(" + "|".join(sorted(ACCENT, key=len, reverse=True)) +
               r")(?![A-Za-z])\s*(?:\{\s*(\\?[A-Za-z]+)\s*\}|(\\[A-Za-z]+|[A-Za-z]))", accent, t)
    for _ in range(4):              # a fraction in a fraction: the inner one first
        t, n = re.subn(r"\\(?:[dtc]?frac|d?binom)(?![A-Za-z])\s*" + _TOKEN + r"\s*" + _TOKEN, pair, t)
        t, k = re.subn(r"\\sqrt(?:\[(\w+)\])?\s*" + _TOKEN, root, t)
        if not n + k:
            break
    t = re.sub(r"\\pmod\s*(?:" + _ARG + r"|(\w))", lambda m: f" (mod {m.group(1) or m.group(2)})", t)
    t = re.sub(r"\\bmod\b", " mod ", t)
    t = re.sub(r"\\(?:begin|end)\{[^{}]*\}", " ", t)
    t = re.sub(r"\\not\s*(?=\\|[=<>])", "\0", t)
    t = re.sub(r"\s*([_^])\s*(?:" + _ARG + r"|(\\[A-Za-z]+|[^\s{}\\]))", script, t)
    t = re.sub(r"\\([A-Za-z]+)[ ]?",
               lambda m: "" if m.group(1) in TEX_LOOK else TEX_CHARS.get(m.group(1), f" {m.group(1)} ")
               + (" " if m.group(0).endswith(" ") else ""), t)
    t = re.sub(r"\\[,;:!> ]", " ", t).replace("\\{", "\1").replace("\\}", "\2").replace("\\|", "‖")
    t = re.sub(r"[{}\\]", "", t).replace("\1", "{").replace("\2", "}").replace("&", " ").replace("~", " ")
    t = re.sub("\0" + r"\s*(\S)", lambda m: unicodedata.normalize("NFC", m.group(1) + "\u0338"), t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\b([a-z]{2,}) \((?!mod)", r"\1(", t)
    return re.sub(r"(?<=[(\[{⟨]) | (?=[)\]}⟩,.;])", "", t)
