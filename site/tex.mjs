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
//
// A rendered page is kept, gzipped, in $MHB_TEX_DIR (default ~/.cache/mhb/tex) under the hash of the page as it came
// in, of this script and of the version of KaTeX, so the next build renders only the pages that changed. A page with
// a fault is not kept.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = process.env.MHB_NODE_DIR
  ? createRequire(path.join(path.resolve(process.env.MHB_NODE_DIR), "package.json"))
  : createRequire(import.meta.url);
const katex = require("katex");

const out = path.resolve(process.argv[2] || "public");
const dist = path.dirname(require.resolve("katex/dist/katex.min.css"));

const unescape = (s) =>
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

function render(tex, displayMode, where, plain = false) {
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
  try {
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

const store = process.env.MHB_TEX_DIR ||
  path.join(process.env.XDG_CACHE_HOME || path.join(process.env.HOME || ".", ".cache"), "mhb", "tex");
const salt = katex.version + "\0" + fs.readFileSync(fileURLToPath(import.meta.url), "utf8");

function kept(file) {
  try {
    const html = zlib.gunzipSync(fs.readFileSync(file)).toString("utf8");
    const now = new Date();
    fs.utimesSync(file, now, now); // in use: the prune of mhb publish keeps it
    return html;
  } catch {
    return null;
  }
}

function keep(file, html) {
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const tmp = `${file}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, zlib.gzipSync(html, { level: 6 }));
    fs.renameSync(tmp, file);
  } catch {
    // the store is a help: the next build renders the page again
  }
}

let count = 0;
let reused = 0;
for (const page of pages(out)) {
  const where = path.relative(out, page);
  const src = fs.readFileSync(page, "utf8");
  if (!src.includes('class="tex')) continue;
  const key = crypto.createHash("sha256").update(salt).update("\0").update(src).digest("hex");
  const file = path.join(store, key.slice(0, 2), `${key}.html.gz`);
  const old = kept(file);
  if (old !== null) {
    fs.writeFileSync(page, old);
    reused++;
    continue;
  }
  const faults = process.exitCode;
  process.exitCode = 0;
  const plain = !/^<html lang="en"/m.test(src) && /^<html lang="/m.test(src);
  const html = src
    .replace(/<div class="tex-d">([\s\S]*?)<\/div>/g, (_, tex) => {
      count++;
      return `<div class="math-d">${render(tex, true, where, plain)}</div>`;
    })
    .replace(/<span class="tex">([\s\S]*?)<\/span>([,.;:!?)]*)/g, (_, tex, punct) => {
      count++;
      // Keep a comma or a full stop on the same line as the formula before it.
      const math = render(tex, false, where, plain);
      return punct ? `<span class="nobr">${math}${punct}</span>` : math;
    });
  if (html !== src) fs.writeFileSync(page, html);
  if (!process.exitCode) keep(file, html);
  process.exitCode = process.exitCode || faults;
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

console.log(`rendered ${count} formulas with KaTeX ${katex.version} (${reused} pages unchanged, from ${store})`);
