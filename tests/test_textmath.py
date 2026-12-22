"""mhb/textmath.py: a formula as plain text."""
import pytest

from mhb.textmath import tex_text


@pytest.mark.parametrize("tex, text", [
    (r"z \mapsto z^3", "z ↦ z³"),
    (r"\frac{2\pi}{3}", "2π/3"),
    (r"\frac12 + \frac\pi2", "1/2 + π/2"),
    (r"\frac{a}{b+1}", "a/(b+1)"),
    (r"\sqrt{\frac{a}{b}}", "√(a/b)"),
    (r"\sqrt[3]{x}", "∛x"),
    (r"\binom n2", "C(n, 2)"),
    (r"|z| < 1", "|z| < 1"),
    (r"w \neq 0", "w ≠ 0"),
    (r"A \not\subseteq B", "A ⊈ B"),
    (r"\mathbb{R}^{n+1}", "ℝⁿ⁺¹"),
    (r"\mathcal{O}_X", "O_X"),
    (r"e^{2i\theta}", "e^(2iθ)"),
    (r"\hat{f}(\xi)", "f̂(ξ)"),
    (r"\{x \in X : f(x) \le 0\}", "{x ∈ X : f(x) ≤ 0}"),
    (r"a \equiv b \pmod{n}", "a ≡ b (mod n)"),
    (r"\gcd(a, b) = 1", "gcd(a, b) = 1"),
    (r"90^\circ", "90°"),
    (r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}", "a b; c d"),
])
def test_tex_text(tex, text):
    assert tex_text(tex) == text
