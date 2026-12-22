#!/usr/bin/env node
// The list of commands that KaTeX knows, for notation.py (S003: the registry may not give a known command another
// body). It reads each `\name` in the source of KaTeX and keeps those that KaTeX does not call an undefined control
// sequence. A command that KaTeX defines as a plain macro, as `\N` for `\mathbb{N}`, has its body after a tab. The
// list is site/katex-commands.txt; make it again after a new KaTeX in package-lock.json (a test compares the two):
//
//   MHB_NODE_DIR=<folder with node_modules/katex> node site/katex-commands.mjs > site/katex-commands.txt
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = process.env.MHB_NODE_DIR
  ? createRequire(path.join(path.resolve(process.env.MHB_NODE_DIR), "package.json"))
  : createRequire(import.meta.url);
const katex = require("katex");
const src = fs.readFileSync(require.resolve("katex/dist/katex.js"), "utf8");

console.log = () => {};      // \show and \message of KaTeX write to the console
console.warn = () => {};
const bodies = new Map();
for (const m of src.matchAll(/defineMacro\("(\\\\[A-Za-z]+)", ("(?:[^"\\\n]|\\.)*")\);/g)) {
  let body;
  try {
    body = JSON.parse(m[2]);
  } catch {
    continue;      // an escape of JavaScript that JSON does not take: no body to compare
  }
  if (!/[\t\n]/.test(body)) bodies.set(JSON.parse(`"${m[1]}"`), body);
}
const names = new Set();
for (const m of src.matchAll(/\\\\([A-Za-z]+)/g)) names.add("\\" + m[1]);
const known = [...names].filter((name) => {
  for (const tex of [name, `\\text{${name}}`]) {
    try {
      katex.renderToString(tex, { throwOnError: true, strict: "ignore" });
      return true;
    } catch (err) {
      if (!/Undefined control sequence/.test(String(err.message || err))) return true;
    }
  }
  return false;
});
known.sort();
const out = [`# The commands of KaTeX ${katex.version} (site/katex-commands.mjs makes this file).`];
for (const name of known) out.push(bodies.has(name) ? `${name}\t${bodies.get(name)}` : name);
process.stdout.write(out.join("\n") + "\n");
