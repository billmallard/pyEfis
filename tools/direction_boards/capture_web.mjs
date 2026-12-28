// Direction boards (AER-9284): the live dev editor and the live test evidence
// page, captured as they ship ("today") and with each direction's tokens.
// Usage: DIR=float|frame|slate|today SURFACE=editor|report OUT=dir FONTS=dir node capture_web.mjs
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
const here = path.dirname(new URL(import.meta.url).pathname);
const { DIR = 'today', SURFACE = 'editor', OUT = '.', FONTS = '.' } = process.env;
const b = await chromium.launch({ executablePath: process.env.CHROME,
  args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'] });
const vw = SURFACE === 'editor' ? 1440 : 1280, vh = 900;
const p = await b.newPage({ viewport: { width: vw, height: vh } });
await p.route('**/__design/*.ttf', r => r.fulfill({ status: 200, contentType: 'font/ttf',
  body: fs.readFileSync(path.join(FONTS, path.basename(new URL(r.request().url()).pathname))) }));
const css = DIR === 'today' ? '' : ['fonts.css', `tokens-${DIR}.css`, `${SURFACE}.css`]
  .map(f => fs.readFileSync(path.join(here, f), 'utf8')).join('\n');
async function inject() { if (css) { await p.addStyleTag({ content: css }); await p.waitForTimeout(600); } }

if (SURFACE === 'editor') {
  // The editor needs a signed-in user; answer /api/me in the browser only, so it
  // opens in scratch mode with no device and nothing is saved.
  await p.route('**/api/me', r => r.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ id: 1, email: 'design@bench.invalid' }) }));
  await p.goto('https://pyefis-dev.aerocommons.org/editor', { waitUntil: 'networkidle', timeout: 90000 });
  await p.waitForTimeout(2000);
  await inject();
  const code = p.locator('#codeToggle');
  if (await code.isChecked()) await code.click();
  const src = p.locator('.pal-item', { has: p.locator('.lbl', { hasText: /^HSI$|Horizontal Situation/ }) }).first();
  const box = await p.locator('#canvas').boundingBox();
  await src.dragTo(p.locator('#canvas'), { targetPosition: { x: box.width * 0.5, y: box.height * 0.5 } });
  await p.waitForTimeout(1500);
  await p.screenshot({ path: `${OUT}/${DIR}-editor.png` });
  await p.locator('#props').screenshot({ path: `${OUT}/${DIR}-editor-props.png` });
} else {
  await p.goto('https://avionics-test-evidence.pages.dev/', { waitUntil: 'load', timeout: 180000 });
  await inject();
  await p.screenshot({ path: `${OUT}/${DIR}-report.png` });
  // The deviation register: the section that carries pass, deviation and fail.
  await p.evaluate(() => document.getElementById('deviations').scrollIntoView());
  await p.waitForTimeout(400);
  await p.screenshot({ path: `${OUT}/${DIR}-report-deviations.png` });
}
await b.close();
console.log(`web: ${DIR} ${SURFACE} -> ${OUT}`);
