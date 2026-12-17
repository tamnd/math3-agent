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

const PAGE_HEADERS = ["content-security-policy", "strict-transport-security", "cross-origin-opener-policy",
  "permissions-policy", "referrer-policy", "x-content-type-options", "x-frame-options"];
const MAGIC = "MHBPACK 1 ";
const MOST_HEAD = 1 << 20;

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

async function notFound(request, env) {
  const url = new URL(request.url);
  url.pathname = "/404.html";
  const r = await env.ASSETS.fetch(new Request(url, {method: "GET"}));
  return new Response(request.method === "HEAD" ? null : r.body, {status: 404, headers: r.headers});
}

// Read the header of the pack from the stream: {pages, rest, used} where rest are the bytes read after the JSON.
async function readHead(reader) {
  let buf = new Uint8Array(0);
  let need = -1;
  let start = 0;
  for (;;) {
    if (need < 0) {
      const nl = buf.indexOf(10);
      if (nl >= 0) {
        const line = new TextDecoder().decode(buf.subarray(0, nl));
        if (!line.startsWith(MAGIC)) throw new Error("not a pack");
        need = parseInt(line.slice(MAGIC.length), 10);
        start = nl + 1;
        if (!(need > 0 && need < MOST_HEAD)) throw new Error("bad pack header");
      }
    }
    if (need >= 0 && buf.length >= start + need) {
      const head = JSON.parse(new TextDecoder().decode(buf.subarray(start, start + need)));
      return {pages: head.pages || {}, headers: head.headers || {}, rest: buf.subarray(start + need)};
    }
    const {value, done} = await reader.read();
    if (done) throw new Error("short pack");
    const next = new Uint8Array(buf.length + value.length);
    next.set(buf);
    next.set(value, buf.length);
    buf = next;
    if (buf.length > MOST_HEAD + 64) throw new Error("bad pack header");
  }
}

// The bytes [offset, offset + length) of the data, as a stream: the chunks before are read and dropped.
function slice(reader, rest, offset, length) {
  let pos = 0;           // the offset in the data of the first byte of the next chunk
  let left = length;
  let first = rest;
  return new ReadableStream({
    async pull(controller) {
      for (;;) {
        let chunk = first;
        first = null;
        if (!chunk) {
          const r = await reader.read();
          if (r.done) {
            controller.error(new Error("short pack"));
            return;
          }
          chunk = r.value;
        }
        const end = pos + chunk.length;
        if (end <= offset) {
          pos = end;
          continue;
        }
        const from = Math.max(0, offset - pos);
        const part = chunk.subarray(from, Math.min(chunk.length, from + left));
        pos = end;
        left -= part.length;
        if (part.length) controller.enqueue(part);
        if (left <= 0) {
          controller.close();
          reader.cancel().catch(() => {});
        }
        return;
      }
    },
    cancel() {
      return reader.cancel();
    },
  });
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
  const where = locate(path);
  if (!where) return notFound(request, env);

  const packUrl = new URL(url);
  packUrl.pathname = where.pack;
  packUrl.search = "";
  const r = await env.ASSETS.fetch(new Request(packUrl, {method: "GET"}));
  if (r.status !== 200 || !r.body) {
    if (r.body) r.body.cancel().catch(() => {});
    return notFound(request, env);
  }
  const reader = r.body.getReader();
  let head;
  try {
    head = await readHead(reader);
  } catch (e) {
    reader.cancel().catch(() => {});
    return new Response("The page cannot be read now.\n", {status: 500});
  }
  const page = Object.prototype.hasOwnProperty.call(head.pages, where.key) ? head.pages[where.key] : null;
  if (!page) {
    reader.cancel().catch(() => {});
    return notFound(request, env);
  }
  if (redirect) {
    reader.cancel().catch(() => {});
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
    reader.cancel().catch(() => {});
    return new Response(null, {status: 304, headers});
  }
  if (request.method === "HEAD") {
    reader.cancel().catch(() => {});
    return new Response(null, {status: 200, headers});
  }
  return new Response(slice(reader, head.rest, offset, length), {status: 200, headers});
}

export default {fetch: handle};
