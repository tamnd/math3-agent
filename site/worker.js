// The Worker of the site of Math 3.0 (made by site/worker.js of tamnd/math3-agent; build.sh copies it to
// public/_worker.js, and public/.assetsignore keeps it out of the static files).
//
// Cloudflare gives each URL that names a static file from the static files, and runs no Worker code for it. Only a
// URL with no file comes here. pack.py puts the pages of a chapter of the reader into one file,
// <chapter>/pack.txt, so the page of a chapter (/read/a1/ch/) and the page of each of its sections
// (/read/a1/ch/sec/) have no file of their own. This Worker reads the pack of the chapter and gives the page with the
// same bytes and headers as the file had. Any other URL gets the 404 page.
//
// The pack: a first line "MHBPACK 1 <n>", then n bytes of JSON {"headers": {...}, "pages": {key: [offset, length,
// sha, full]}}, then the pages one after the other. headers are those of _headers for each URL: the security headers
// come from the response of the pack, else from there. The key of the chapter page is "", the key of a section page is its folder name.
// The offset counts from the first byte after the JSON. sha is the start of the SHA-256 of the page, the ETag.
// A chapter of more than 1 MiB of pages is in parts (pack.txt, pack-2.txt, ...), and pack.txt has "parts": {key: file}
// for each page in another part. The Worker then reads the head of pack.txt and that part, never more than one part
// of pages: the CPU time goes up with the bytes read before the page.
//
// The sections of a chapter share pages (MHB_JOIN_KB of mhb/reader.py). MOVED maps the old URL of each section on the
// page of another one to the new page and the anchor of the section: {"<code>/<chapter>/": {"<section>":
// "<page>/#<anchor>"}}, for the path after /read/ or /<lang>/read/. build.sh writes the map of the site
// (_moved.json of mhb site pages) into public/_worker.js in place of the empty one below. The Worker sends such a URL
// on with a 301, so a link from elsewhere still finds its section. The links inside the site go to the new page.

const PAGE_HEADERS = ["content-security-policy", "strict-transport-security", "cross-origin-opener-policy",
  "permissions-policy", "referrer-policy", "x-content-type-options", "x-frame-options"];
const MAGIC = "MHBPACK 1 ";
const MOST_HEAD = 1 << 20;
const MOVED = {};

// The pack and the key of a URL path: /read/a1/ch/ is the page "" of /read/a1/ch/pack.txt, /read/a1/ch/sec/ is the
// page "sec" of the same pack. A path of a language is the same under /<lang>/. Else null.
export function locate(path) {
  const parts = path.split("/");
  if (parts[0] !== "" || parts[parts.length - 1] !== "") return null;
  const segs = parts.slice(1, -1);
  let at = segs.indexOf("read");
  if (at < 0 || at > 1 || (at === 1 && !/^[a-z]{2,3}(-[A-Za-z0-9]+)?$/.test(segs[0]))) return null;
  const rest = segs.slice(at + 1);
  if (rest.length < 2 || rest.length > 3 || rest.some((s) => s === "" || s === "." || s === ".." || s === "pack.txt")) {
    return null;
  }
  const chapter = "/" + segs.slice(0, at + 3).join("/") + "/";
  return {pack: chapter + "pack.txt", key: rest.length === 3 ? rest[2] : ""};
}

// The new path (with its #anchor) of the old URL path of a section on the page of another section, else null.
export function relocate(path, moved = MOVED) {
  const parts = path.split("/");
  if (parts[0] !== "" || parts[parts.length - 1] !== "") return null;
  const segs = parts.slice(1, -1);
  const at = segs.indexOf("read");
  if (at < 0 || at > 1 || (at === 1 && !/^[a-z]{2,3}(-[A-Za-z0-9]+)?$/.test(segs[0]))) return null;
  const rest = segs.slice(at + 1);
  if (rest.length !== 3) return null;
  const chapter = rest[0] + "/" + rest[1] + "/";
  const there = has(moved, chapter) ? moved[chapter] : null;
  if (!there || !has(there, rest[2])) return null;
  return "/" + segs.slice(0, at + 1).join("/") + "/" + chapter + there[rest[2]];
}

async function notFound(request, env) {
  const url = new URL(request.url);
  url.pathname = "/404.html";
  const r = await env.ASSETS.fetch(new Request(url, {method: "GET"}));
  return new Response(request.method === "HEAD" ? null : r.body, {status: 404, headers: r.headers});
}

// The first bytes of a stream in one buffer, read in few steps: the CPU time of a Worker goes up with each chunk that
// passes through JavaScript (about 5 ms for each MB of a pack read chunk by chunk), not with the bytes. Workers have
// readAtLeast on a BYOB reader, which waits in native code until that many bytes are in the buffer. Elsewhere (node
// for the tests) a BYOB read, else a plain read, fills the buffer.
export class Prefix {
  constructor(body) {
    this.buf = new Uint8Array(1 << 16);
    this.n = 0;
    try {
      this.r = body.getReader({mode: "byob"});
      this.byob = true;
    } catch (e) {
      this.r = body.getReader();
      this.byob = false;
    }
  }

  grow(want) {
    if (want <= this.buf.length) return;
    const b = new Uint8Array(want);
    b.set(this.buf.subarray(0, this.n));
    this.buf = b;
  }

  // At least `want` bytes in buf, or false at the end of the stream.
  async fill(want) {
    this.grow(want);
    while (this.n < want) {
      if (this.byob) {
        const view = new Uint8Array(this.buf.buffer, this.n, this.buf.length - this.n);
        const res = this.r.readAtLeast ? await this.r.readAtLeast(want - this.n, view) : await this.r.read(view);
        if (!res.value) return false;
        this.buf = new Uint8Array(res.value.buffer);     // a BYOB read hands the buffer back as a new view
        if (res.done) return false;
        this.n += res.value.byteLength;
      } else {
        const {value, done} = await this.r.read();
        if (done) return false;
        this.grow(Math.max(want, this.n + value.length));
        this.buf.set(value, this.n);
        this.n += value.length;
      }
    }
    return true;
  }

  cancel() {
    this.r.cancel().catch(() => {});
  }
}

// The head of the pack: {pages, headers, data} where data is the index in buf of the first byte after the JSON.
async function readHead(p) {
  let nl = -1;
  for (let want = 32; nl < 0 && want <= 128; want *= 2) {
    await p.fill(want);
    nl = p.buf.subarray(0, p.n).indexOf(10);
  }
  if (nl < 0) throw new Error("not a pack");
  const line = new TextDecoder().decode(p.buf.subarray(0, nl));
  if (!line.startsWith(MAGIC)) throw new Error("not a pack");
  const need = parseInt(line.slice(MAGIC.length), 10);
  if (!(need > 0 && need < MOST_HEAD)) throw new Error("bad pack header");
  if (!(await p.fill(nl + 1 + need))) throw new Error("short pack");
  const head = JSON.parse(new TextDecoder().decode(p.buf.subarray(nl + 1, nl + 1 + need)));
  return {pages: head.pages || {}, headers: head.headers || {}, parts: head.parts || {}, data: nl + 1 + need};
}

// The response of a pack file and its head, or null when it has no such file.
async function openPack(env, url, file) {
  const at = new URL(url);
  at.pathname = file;
  at.search = "";
  const r = await env.ASSETS.fetch(new Request(at, {method: "GET"}));
  if (r.status !== 200 || !r.body) {
    if (r.body) r.body.cancel().catch(() => {});
    return null;
  }
  const reader = new Prefix(r.body);
  try {
    return {r, reader, head: await readHead(reader)};
  } catch (e) {
    reader.cancel();
    throw e;
  }
}

function has(o, k) {
  return !!o && Object.prototype.hasOwnProperty.call(o, k);
}

export async function handle(request, env) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("Method not allowed\n", {status: 405, headers: {allow: "GET, HEAD"}});
  }
  const url = new URL(request.url);
  let path = url.pathname;
  let redirect = false;
  if (path.endsWith("/index.html")) {          // as the static files do: /x/index.html goes to /x/
    path = path.slice(0, -"index.html".length);
    redirect = true;
  } else if (!path.endsWith("/")) {            // and /x goes to /x/
    path += "/";
    redirect = true;
  }
  const moved = relocate(path);
  if (moved) {
    const to = new URL(url);
    const hash = moved.indexOf("#");
    to.pathname = hash < 0 ? moved : moved.slice(0, hash);
    const anchor = hash < 0 ? "" : moved.slice(hash);
    return new Response(null, {status: 301, headers: {location: to.pathname + to.search + anchor}});
  }
  const where = locate(path);
  if (!where) return notFound(request, env);

  let pack;
  try {
    pack = await openPack(env, url, where.pack);
    if (pack && !has(pack.head.pages, where.key) && has(pack.head.parts, where.key)) {
      const file = pack.head.parts[where.key];
      pack.reader.cancel();
      pack = /^pack-\d+\.txt$/.test(file) ? await openPack(env, url, where.pack.replace(/[^/]*$/, file)) : null;
      if (!pack) return new Response("The page cannot be read now.\n", {status: 500});
    }
  } catch (e) {
    return new Response("The page cannot be read now.\n", {status: 500});
  }
  if (!pack) return notFound(request, env);
  const {r, reader, head} = pack;
  const page = has(head.pages, where.key) ? head.pages[where.key] : null;
  if (!page) {
    reader.cancel();
    return notFound(request, env);
  }
  if (redirect) {
    reader.cancel();
    const to = new URL(url);
    to.pathname = path;
    return new Response(null, {status: 307, headers: {location: to.pathname + to.search}});
  }

  const [offset, length, sha] = page;
  const headers = new Headers();
  for (const name of PAGE_HEADERS) {
    const v = r.headers.get(name) || head.headers[name];
    if (v) headers.set(name, v);
  }
  const etag = `"${sha}"`;
  headers.set("content-type", "text/html; charset=utf-8");
  headers.set("cache-control", "public, max-age=0, must-revalidate");
  headers.set("etag", etag);
  const match = (request.headers.get("if-none-match") || "").split(",").map((s) => s.trim().replace(/^W\//, ""));
  if (match.includes(etag)) {
    reader.cancel();
    return new Response(null, {status: 304, headers});
  }
  if (request.method === "HEAD") {
    reader.cancel();
    return new Response(null, {status: 200, headers});
  }
  const from = head.data + offset;
  const whole = await reader.fill(from + length);
  reader.cancel();
  if (!whole) return new Response("The page cannot be read now.\n", {status: 500});
  return new Response(reader.buf.subarray(from, from + length), {status: 200, headers});
}

export default {fetch: handle};
