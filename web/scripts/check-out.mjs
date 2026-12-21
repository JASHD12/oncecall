// The built site (T213): every internal link and anchor leads somewhere, and no page loads
// more than 190 KB of JavaScript (compressed). Run from web/ after `npm run build`, with the
// NEXT_PUBLIC_BASE_PATH of the build: `node scripts/check-out.mjs`.
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const OUT = new URL("../out/", import.meta.url).pathname;
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const LIMIT = 190 * 1024;

const pages = readdirSync(OUT, { recursive: true }).filter((f) => f.endsWith("index.html"));
const html = new Map(pages.map((f) => [f, readFileSync(join(OUT, f), "utf-8")]));
const ids = new Map([...html].map(([f, text]) => [f, new Set([...text.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]))]));
const sizes = new Map();
const problems = [];
let links = 0;

for (const [page, text] of html) {
  const here = new URL(`http://site${BASE}/${page.replace(/index\.html$/, "")}`);
  for (const [, raw] of text.matchAll(/<a\b[^>]*?\shref="([^"]*)"/g)) {
    const url = new URL(raw.replaceAll("&amp;", "&"), here);
    if (url.origin !== here.origin || url.pathname.startsWith(`${BASE}/api/`)) continue;
    links++;
    const path = url.pathname.startsWith(`${BASE}/`) ? url.pathname.slice(BASE.length + 1) : null;
    const file = path === null ? null : path === "" || path.endsWith("/") ? `${path}index.html` : path;
    if (file === null || !existsSync(join(OUT, file)) || statSync(join(OUT, file)).isDirectory()) {
      problems.push(`${page}: ${raw} leads nowhere`);
    } else if (url.hash && !ids.get(file)?.has(decodeURIComponent(url.hash.slice(1)))) {
      problems.push(`${page}: ${raw} has no such anchor`);
    }
  }
  let total = 0;
  for (const src of new Set([...text.matchAll(/<script\b(?![^>]*nomodule)[^>]*?\ssrc="([^"]+)"/gi)].map((m) => m[1]))) {
    const file = join(OUT, src.slice(BASE.length + 1).split("?")[0]);
    if (!sizes.has(file)) sizes.set(file, gzipSync(readFileSync(file)).length);
    total += sizes.get(file);
  }
  console.log(`${String(Math.round(total / 1024)).padStart(4)} KB of scripts  ${page}`);
  if (total > LIMIT) problems.push(`${page}: ${Math.round(total / 1024)} KB of scripts, more than ${LIMIT / 1024}`);
}
if (pages.length < 10 || links < 100) problems.push(`only ${pages.length} pages and ${links} links found: is this a build?`);
console.log(problems.length ? problems.join("\n") : `OK: ${links} internal links in ${pages.length} pages`);
process.exit(problems.length ? 1 : 0);
