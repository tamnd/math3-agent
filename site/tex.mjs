#!/usr/bin/env node
// Render the math of the built pages with KaTeX, at build time.
//
// In the source of a page, inline math is <span class="tex">TeX</span> and
// display math is <div class="tex-d">TeX</div>. This script replaces each one
// with the HTML and MathML of KaTeX, so the reader gets typeset math without
// running a script. It also copies the KaTeX style sheet and its woff2 fonts
// into <dir>/katex/.
//
//   MHB_NODE_DIR=<folder with node_modules/katex> node tex.mjs <site>/public
//
// build.sh installs KaTeX into MHB_NODE_DIR; without it, KaTeX is looked up next to this script.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = process.env.MHB_NODE_DIR
  ? createRequire(path.join(path.resolve(process.env.MHB_NODE_DIR), "package.json"))
  : createRequire(import.meta.url);
const katex = require("katex");

const out = path.resolve(process.argv[2] || "public");
const dist = path.dirname(require.resolve("katex/dist/katex.min.css"));

const unescape = (s) =>
  s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");

function render(tex, displayMode, where) {
  try {
    return katex.renderToString(unescape(tex.trim()), {
      displayMode,
      output: "htmlAndMathml",
      throwOnError: true,
      strict: "error",
      trust: false,
    });
  } catch (err) {
    console.error(`${where}: cannot render ${JSON.stringify(tex)}: ${err.message}`);
    process.exitCode = 1;
    return tex;
  }
}

function pages(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) => {
    const p = path.join(dir, d.name);
    if (d.isDirectory()) return pages(p);
    return d.name.endsWith(".html") ? [p] : [];
  });
}

let count = 0;
for (const page of pages(out)) {
  const where = path.relative(out, page);
  const src = fs.readFileSync(page, "utf8");
  const html = src
    .replace(/<div class="tex-d">([\s\S]*?)<\/div>/g, (_, tex) => {
      count++;
      return `<div class="math-d">${render(tex, true, where)}</div>`;
    })
    .replace(/<span class="tex">([\s\S]*?)<\/span>([,.;:!?)]*)/g, (_, tex, punct) => {
      count++;
      // Keep a comma or a full stop on the same line as the formula before it.
      const math = render(tex, false, where);
      return punct ? `<span class="nobr">${math}${punct}</span>` : math;
    });
  if (html !== src) fs.writeFileSync(page, html);
}

// The style sheet, with woff2 only (every current browser reads it) and
// font-display: swap, so text shows while a math font loads.
const css = fs
  .readFileSync(path.join(dist, "katex.min.css"), "utf8")
  .replace(/src:url\((fonts\/[^)]+\.woff2)\) format\("woff2"\)(,url\([^)]+\) format\("[^"]+"\))*/g,
    'src:url($1) format("woff2")')
  .replace(/font-display:block/g, "font-display:swap");
const faces = (css.match(/@font-face/g) || []).length;
if (/\.woff\)|\.ttf\)/.test(css) || (css.match(/font-display:swap/g) || []).length !== faces) {
  console.error("katex.min.css: a woff or ttf source or a font-display is left; update the rules above");
  process.exitCode = 1;
}
fs.mkdirSync(path.join(out, "katex", "fonts"), { recursive: true });
fs.writeFileSync(path.join(out, "katex", "katex.css"), css);
for (const f of fs.readdirSync(path.join(dist, "fonts"))) {
  if (f.endsWith(".woff2")) fs.copyFileSync(path.join(dist, "fonts", f), path.join(out, "katex", "fonts", f));
}
fs.copyFileSync(path.join(dist, "..", "LICENSE"), path.join(out, "katex", "LICENSE.txt"));

console.log(`rendered ${count} formulas with KaTeX ${katex.version}`);
