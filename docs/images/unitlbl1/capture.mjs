// UNITLBL1 (pyEfis#876): a CHT bar gauge's properties panel, as the real
// configurator editor (makerplane-data configurator/public/editor.html)
// draws it, served the schema.json built from a pyEfis tree. Adapted from
// makerplane-data configurator/tools/map_range_options_capture.mjs: /api/* is
// answered here, /assets/editor/schema.json is the local SCHEMA file, and the
// rest of /assets/editor/* is proxied to the dev site.
//
//   PW=/path/to/playwright-core CHROME=/path/to/chrome-headless-shell \
//   PUBLIC=/path/to/configurator/public SCHEMA=/path/to/schema.json \
//   node capture.mjs OUT.png

import { readFileSync } from "node:fs";
import { resolve, extname } from "node:path";

const { chromium } = await import(resolve(process.env.PW, "index.mjs"));
const PUBLIC = process.env.PUBLIC;
const SCHEMA = process.env.SCHEMA;
const ASSET_ORIGIN = process.env.ASSET_ORIGIN || "https://pyefis-dev.aerocommons.org";
const [out] = process.argv.slice(2);
if (!out || !PUBLIC || !SCHEMA) throw new Error("usage: PW=... CHROME=... PUBLIC=... SCHEMA=... node capture.mjs OUT.png");

const DESIGN = `main: {screenWidth: 1920, screenHeight: 1080, defaultScreen: ENGINE}
screens:
  ENGINE:
    module: pyefis.screens.screenbuilder
    title: ENGINE
    layout: {rows: 110, columns: 200}
    instruments:
      - type: vertical_bar_gauge
        row: 0
        column: 0
        span: {rows: 60, columns: 20}
        options:
          dbkey: CHT11
          name: CHT1
`;

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml" };
const browser = await chromium.launch({ executablePath: process.env.CHROME });
const page = await browser.newPage({ viewport: { width: 1400, height: 6000 }, deviceScaleFactor: 2 });
page.on("dialog", (d) => d.accept());
await page.route("http://editor.local/**", async (route) => {
  const p = new URL(route.request().url()).pathname;
  if (p === "/api/me") return route.fulfill({ json: { id: 1, email: "capture@local" } });
  if (p === "/api/devices/1/config") return route.fulfill({ body: DESIGN, contentType: "text/yaml" });
  if (p.startsWith("/api/")) return route.fulfill({ status: 404, body: "" });
  if (p === "/assets/editor/schema.json")
    return route.fulfill({ body: readFileSync(SCHEMA), contentType: "application/json" });
  if (p.startsWith("/assets/")) {
    const r = await fetch(`${ASSET_ORIGIN}${p}?capture=${Date.now()}`);
    return route.fulfill({ status: r.status, body: Buffer.from(await r.arrayBuffer()),
                           contentType: r.headers.get("content-type") || "" });
  }
  const file = p === "/editor" ? resolve(PUBLIC, "editor.html") : resolve(PUBLIC, p.slice(1));
  try {
    return route.fulfill({ body: readFileSync(file), contentType: TYPES[extname(file)] || "application/octet-stream" });
  } catch { return route.fulfill({ status: 404, body: "" }); }
});
await page.goto("http://editor.local/editor?device=1");
await page.waitForFunction(() => typeof state !== "undefined" && state.instruments && state.instruments.length === 1);
await page.evaluate(() => { const c = $("codeToggle"); if (c.checked) c.click(); select(0); });

// The panel's full width, from the FIX key field down to the pressure
// switch (the field before "Tank"), shown at 2x.
const r = await page.evaluate(() => {
  const fields = [...document.querySelectorAll("#props .field")];
  const at = (l) => fields.findIndex((f) => f.querySelector("label")?.textContent === l);
  const top = fields[at("FIX key")].getBoundingClientRect();
  const bottom = fields[at("Tank") - 1].getBoundingClientRect();
  const p = document.getElementById("props").getBoundingClientRect();
  return { x: p.x, y: top.y - 6, width: p.width, height: bottom.bottom - top.y + 12 };
});
await page.screenshot({ path: out, clip: r });
console.log(JSON.stringify(await page.evaluate(() =>
  [...document.querySelectorAll("#props .field label")].map((l) => l.textContent))));
await browser.close();
