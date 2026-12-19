// How the site renders a formula with KaTeX: the options, the strict rule and the words of other languages in
// \text. tex.mjs renders the pages of a build with it, and texcheck.mjs checks formulas for `mhb check` (P003) with
// it, so the check and the site take the same formulas.
//
// render(katex, tex, displayMode, plain) gives the HTML of a formula (tex is as in the page, with HTML escapes), or
// throws the error of KaTeX.

export const unescape = (s) =>
  s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");

// KaTeX knows the letters of Latin-1 but not the other letters of Vietnamese (U+1EA0 to U+1EF9 and
// Ơ, ơ, Ư, ư). They come in \text{...} of the translated pages. KaTeX sets them in the font of the
// page (math3.css), so they are allowed here; every other strict fault stays an error.
const VI = /^(Unrecognized Unicode character "|No character metrics for ')[\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]["']/;
const strict = (code, msg) =>
  (code === "unknownSymbol" || code === "symbolNotInFont") && VI.test(msg) ? "ignore" : "error";

const escape = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// On a page in another language (lang is not en), the words in \text{...} are set as plain text in the
// font of the page: KaTeX would build à, é or ô from a letter and an accent, but print ộ or ữ as they are,
// so one word would mix two styles. Each such \text body becomes a placeholder of plain letters for KaTeX,
// and the words come back in its HTML and MathML.
const mark = (i) => `zqx${i.toString(26).replace(/./g, (c) => "abcdefghijklmnopqrstuvwxyz"[parseInt(c, 26)])}xqz`;

export function render(katex, tex, displayMode, plain = false) {
  const words = [];
  let src = unescape(tex.trim());
  if (plain) {
    src = src.replace(/\\text\{([^{}\\$]*)\}/g, (all, body) => {
      const m = body.match(/^(\s*)(.*?)(\s*)$/s);
      if (!/[^\x00-\x7f]/.test(m[2])) return all;
      words.push(m[2]);
      return `\\text{${m[1]}${mark(words.length - 1)}${m[3]}}`;
    });
  }
  let html = katex.renderToString(src, {
    displayMode,
    output: "htmlAndMathml",
    throwOnError: true,
    strict,
    trust: false,
  });
  words.forEach((w, i) => {
    // In the MathML, in its TeX annotation, then in the HTML, in this order.
    const parts = html.split(mark(i));
    if (parts.length !== 4) throw new Error(`the placeholder of "${w}" came out ${parts.length - 1} times, not 3`);
    const last = parts.pop();
    html = parts.join(escape(w)) + `<span class="plain">${escape(w)}</span>` + last;
  });
  return html;
}
