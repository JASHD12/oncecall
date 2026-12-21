// The link-preview image (T195): 1200x630, drawn from site.json so its numbers are the
// published ones. Run from web/: `node scripts/og-image.mjs` (needs Playwright's Chromium;
// PW_CHROMIUM points at a preinstalled one). Writes public/og.png.
import { readFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const logo = readFileSync(new URL("../app/icon.svg", import.meta.url), "utf-8").replace("<svg ", '<svg width="44" height="44" ');
const site = JSON.parse(readFileSync(new URL("../data/site.json", import.meta.url), "utf-8"));
const a = site.audit.summary;
const f = site.frameworks;
const html = `<!doctype html><html><body style="margin:0">
<div style="width:1200px;height:630px;box-sizing:border-box;padding:64px 72px;background:radial-gradient(900px 420px at 0% 0%,rgba(99,102,241,.45),transparent),radial-gradient(600px 300px at 100% 0%,rgba(220,38,38,.22),transparent),#0b1020;color:#fff;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;display:flex;flex-direction:column;justify-content:space-between">
  <div style="display:flex;align-items:center;gap:14px;font-size:30px;font-weight:700">
    ${logo}oncecall
  </div>
  <div>
    <div style="font-size:64px;font-weight:800;line-height:1.08;letter-spacing:-1.5px">Your AI agent retried.<br><span style="color:#fca5a5">Did the customer pay twice?</span></div>
    <div style="margin-top:22px;font-size:26px;color:#cbd5e1">Test whether an interrupted tool call is safe to retry.</div>
  </div>
  <div style="display:flex;gap:18px">
    ${[
      [`${a["repeats, no claim"]} of ${a.cases}`, "MCP write-tool cases repeated", "#fca5a5"],
      [`${f.repeated} of ${f.cases}`, "agent-framework cases repeated", "#fca5a5"],
      [`${site.replication.episodes}`, "episodes with a real model", "#a5b4fc"],
    ]
      .map(([v, l, c]) => `<div style="flex:1;border:1px solid rgba(255,255,255,.15);background:rgba(255,255,255,.06);border-radius:16px;padding:18px 22px"><div style="font-size:38px;font-weight:800;color:${c}">${v}</div><div style="font-size:19px;color:#cbd5e1">${l}</div></div>`)
      .join("")}
  </div>
</div></body></html>`;

const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, colorScheme: "dark" });
await page.setContent(html);
await page.screenshot({ path: new URL("../public/og.png", import.meta.url).pathname });
await browser.close();
console.log("wrote public/og.png");
