# EVIDSITE1: the test evidence site's front page and table pages

Rendered on 2026-12-31 from the records the live site published that day
(`pyEfis.json`, `fix-gateway.json`, `fix-gateway-sim.json` from testing.aerocommons.org)
and `docs/safety/` on this branch. The layout is Design's board, which is in the house direction.

| File | What it shows |
|---|---|
| `front-1280.png` | The front page at desktop width. The standing text sits beside the counts |
| `front-390.png` | The front page at phone width. The standing text comes first, then the counts |
| `requirements-1280.png` | The requirements page shell: nav, back link, provenance, standing-text plate, jump strips, table |
| `requirements-pyEfis-open-390.png` | `requirements.html#pyEfis-open` at phone width: the front page's "165 open" tile filters to those rows (CSS `:target`, no script), and the rows become one card each |

Sizes from the same run: `index.html` 18,683 bytes (the live single page was 7,180,363);
`requirements.html` 492 KB; `tests-pyEfis.html` 4.4 MB; `tests-fix-gateway.html` 3.3 MB.

```sh
for n in pyEfis fix-gateway fix-gateway-sim; do curl -s https://testing.aerocommons.org/$n.json -o $n.json; done
python tools/verification_report.py page pyEfis.json fix-gateway.json --expect pyEfis fix-gateway \
  --safety docs/safety --sim fix-gateway-sim.json --out site
chrome-headless-shell --no-sandbox --disable-gpu --hide-scrollbars --window-size=1280,2250 \
  --screenshot=front-1280.png file://$PWD/site/index.html
#   front-390: --window-size=390,4150; requirements-1280: 1280,1300;
#   requirements-pyEfis-open-390: 390,1800 on site/requirements.html#pyEfis-open
```

The sandbox has only DejaVu fonts, so the text renders in DejaVu instead of the visitor's system face.
The blank band above the rows in the filtered capture is headless Chrome
scrolling to the filter anchor in a fixed-height window; the rows above it are hidden by the filter.
