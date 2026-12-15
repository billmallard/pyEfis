// Configurator captures for the pyEfis wiki page Described-Instruments.
// Serves makerplane-data configurator/public/ from a checkout, answers /api as a
// signed-in user with no saved design, takes /assets from the dev configurator,
// uploads the files named on the command line and captures the editor.
//   node capture.mjs <configurator/public> <oil.yaml> <map.yaml> <refused.yaml> <out dir>
const { chromium } = await import(process.env.PLAYWRIGHT || "playwright");
import fs from "node:fs"; import path from "node:path";
const [PUB, OIL, MAP, BAD, OUT] = process.argv.slice(2);
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".css": "text/css", ".svg": "image/svg+xml" };
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1500, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("dialog", (d) => d.accept());
await page.route("**/*", async (route) => {
  const u = new URL(route.request().url());
  if (u.hostname !== "editor.test") return route.continue();
  if (u.pathname.startsWith("/assets/")) {
    const r = await fetch("https://pyefis-dev.aerocommons.org" + u.pathname);
    return route.fulfill({ status: r.status, body: Buffer.from(await r.arrayBuffer()), headers: { "content-type": r.headers.get("content-type") || "application/octet-stream" } });
  }
  if (u.pathname === "/api/me") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ id: 1, email: "builder@example.org" }) });
  if (u.pathname.startsWith("/api/")) return route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
  const f = path.join(PUB, u.pathname === "/editor" ? "editor.html" : u.pathname);
  if (fs.existsSync(f) && fs.statSync(f).isFile()) return route.fulfill({ status: 200, body: fs.readFileSync(f), headers: { "content-type": types[path.extname(f)] || "application/octet-stream" } });
  return route.fulfill({ status: 404, body: "" });
});
await page.goto("http://editor.test/editor.html?device=1");
await page.waitForFunction(() => typeof state !== "undefined" && state.instrumentDraw && state.schema);
const input = page.locator(".pal-described input[type=file]");
await input.setInputFiles(OIL);
await page.waitForFunction(() => state.schema.instruments["user.oil_press_dial"]);
await input.setInputFiles(MAP);
await page.waitForFunction(() => state.schema.instruments["user.map_dial"]);
await page.evaluate(() => {
  state.instruments.push({ type: "user.map_dial", row: 5, column: 45, span: { rows: 60, columns: 36 }, options: {} });
  state.instruments.push({ type: "user.oil_press_dial", row: 5, column: 5, span: { rows: 60, columns: 36 }, options: {} });
  state.selected = state.instruments.length - 1;
  renderPalette(); renderCanvas(); renderProps();
});
const pal = await page.evaluate(() => { const h = [...document.querySelectorAll("#palette h3")].find((x) => x.textContent === "described"); h.scrollIntoView(); return !!h; });
await page.locator("#palette").screenshot({ path: `${OUT}/cfg_palette.png` });
for (const k of ["live", "bad", "old", "failed"]) {
  await page.evaluate((k) => { state.describedPreview = k; renderCanvas(); }, k);
  await page.locator(".inst.sel").screenshot({ path: `${OUT}/cfg_oil_${k}.png` });
}
await page.evaluate(() => { state.describedPreview = "live"; renderCanvas(); });
await page.locator(".inst").filter({ has: page.locator("svg.described") }).first().screenshot({ path: `${OUT}/cfg_map_live.png` });
await page.locator("#props").screenshot({ path: `${OUT}/cfg_props.png` });
await page.evaluate(() => { const p = document.getElementById("props"); p.scrollTop = p.scrollHeight; });
await page.locator("#props").screenshot({ path: `${OUT}/cfg_props_preview.png` });
await input.setInputFiles(BAD);
await page.waitForTimeout(300);
await page.evaluate(() => document.getElementById("palette").scrollTop = 0);
await page.locator(".pal-described").screenshot({ path: `${OUT}/cfg_refused.png` });
const refused = await page.evaluate(() => document.querySelector(".pal-described .refused")?.textContent);
const help = await page.evaluate(() => [...document.querySelectorAll("#props .cond-help")].map((n) => n.textContent));
console.log(JSON.stringify({ errors, pal, refused, help }, null, 1));
await browser.close();
