#!/usr/bin/env node
// Check formulas with KaTeX as the site renders them (texrender.mjs, the code of tex.mjs), for `mhb check` (P003).
//
//   MHB_NODE_DIR=<folder with node_modules/katex> node texcheck.mjs < formulas.json
//
// The input is a JSON list of [tex, display, plain]: the TeX as in the page (with HTML escapes), true for display
// math, and true on a page whose language is not English. The output is a JSON object: the version of KaTeX, and for
// each formula "" or the error of KaTeX.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { render } from "./texrender.mjs";

const require = process.env.MHB_NODE_DIR
  ? createRequire(path.join(path.resolve(process.env.MHB_NODE_DIR), "package.json"))
  : createRequire(import.meta.url);
const katex = require("katex");

const formulas = JSON.parse(fs.readFileSync(0, "utf8"));
const errors = formulas.map(([tex, display, plain]) => {
  try {
    render(katex, tex, display, plain);
    return "";
  } catch (err) {
    return String(err.message || err);
  }
});
process.stdout.write(JSON.stringify({ katex: katex.version, errors }));
