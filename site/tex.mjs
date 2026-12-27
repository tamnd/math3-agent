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
// mhb-store {
//
// In a run of mhb publish (MHB_REPLACE_SINCE, the time it started, in seconds), <store>/pages.json gives the file of
// the store of each page, and a page rendered again removes its old file when no one used it since the start of the
// run. So a build that renders all the pages again needs about no more space than the files it replaces. The lines
// between "mhb-store {" and "mhb-store }" keep the store and change no page: the key reads this script without them
// (hashed), so a change of them renders no page again.
// mhb-store }
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { render as renderTeX } from "./texrender.mjs";

const require = process.env.MHB_NODE_DIR
  ? createRequire(path.join(path.resolve(process.env.MHB_NODE_DIR), "package.json"))
  : createRequire(import.meta.url);
const katex = require("katex");

const out = path.resolve(process.argv[2] || "public");
const dist = path.dirname(require.resolve("katex/dist/katex.min.css"));

function render(tex, displayMode, where, plain = false) {
  try {
    return renderTeX(katex, tex, displayMode, plain);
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
// mhb-store {
const READ = 'fs.readFileSync(fileURLToPath(import.meta.url), "utf8")';
const hashed = (text) =>
  text.replace(/^[ \t]*\/\/ mhb-store \{\n[\s\S]*?^[ \t]*\/\/ mhb-store \}\n/gm, "").replace(`hashed(${READ})`, READ);
// mhb-store }
const salt = katex.version + "\0" + hashed(fs.readFileSync(fileURLToPath(import.meta.url), "utf8")) + "\0" +
  fs.readFileSync(fileURLToPath(new URL("./texrender.mjs", import.meta.url)), "utf8");
// mhb-store {
const since = Number(process.env.MHB_REPLACE_SINCE || "") * 1000; // 0 or NaN out of mhb publish: replace nothing
const named = path.join(store, "pages.json");
let files = {};
if (since) {
  try {
    files = JSON.parse(fs.readFileSync(named, "utf8"));
  } catch {
    files = {};
  }
}

// The page `where` is in `file` now: remove the file that it had before, if no one used it since the start of the run.
function replace(where, file) {
  if (!since) return;
  const rel = path.relative(store, file);
  const was = files[where];
  files[where] = rel;
  if (typeof was !== "string" || was === rel || !/^[0-9a-f]{2}\/[0-9a-f]{64}\.html\.gz$/.test(was)) return;
  try {
    const p = path.join(store, was);
    if (fs.statSync(p).mtimeMs < since) fs.unlinkSync(p);
  } catch {
    // gone already
  }
}
// mhb-store }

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
    // mhb-store {
    replace(where, file);
    // mhb-store }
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
  // mhb-store {
  if (!process.exitCode) replace(where, file);
  // mhb-store }
  process.exitCode = process.exitCode || faults;
}
// mhb-store {
if (since) {
  try {
    const tmp = `${named}.${process.pid}.tmp`;
    fs.mkdirSync(store, { recursive: true });
    fs.writeFileSync(tmp, JSON.stringify(files));
    fs.renameSync(tmp, named);
  } catch {
    // the store is a help: the next run replaces less
  }
}
// mhb-store }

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
