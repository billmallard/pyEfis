# Described Instruments: wiki images

Images for `docs/wiki/Described-Instruments.md`, made 2026-12-14.

| File | What it is | Source |
|---|---|---|
| `device_states.png` | The oil pressure dial on the Beelink bench: live 62, bad, 95 (past the bench key's `highWarn`), failed, old | Cropped from `docs/evidence/ins9_described_instruments/beelink_*.png` (pyEfis's own `main()` on the Beelink, 2026-11-29; that folder's README has the setup) |
| `invalid_placeholder.png` | The `INVALID INSTRUMENT` placeholder for `invalid/b6_literal_orange.yaml` | Cropped from `docs/evidence/ins9_described_instruments/offscreen_oil_live_fail_bad_invalid.png` |
| `map_dial_states.png` | `map_dial.yaml` at 24 live, 29.5 live, 24 bad, 24 failed | `tools/render_description.py` at pyEfis `dev` `449bf6ab`, pyEfis's evaluator and QPainter painter, offscreen |
| `configurator_*.png` | The configurator's palette, properties panel, four preview states and a refused upload | `capture.mjs`, headless Chromium on makerplane-data `dev` `7250a03` `configurator/public/`, `/assets` from the dev configurator, `/api` mocked as a signed-in user with no saved design |

`map_dial.yaml` is the page's example without its `license` line (files in this
repository carry the repository's licence); `map_dial_refused.yaml` is the same file
with a literal orange caption, refused under B6.

Regenerate, from the pyEfis root (fonts: DejaVu Sans and DejaVu Sans Condensed installed):

```bash
S=/tmp/described; mkdir -p $S
for v in "24 live" "29.5 live" "24 bad" "24 fail"; do set -- $v
  QT_QPA_PLATFORM=offscreen PYTHONPATH=src python tools/render_description.py \
    docs/images/described/map_dial.yaml --value $1 --flags $2 \
    --aux Min=10,Max=35,highWarn=29,highAlarm=30 --span 300x300 -o $S/map_$1_$2.png
done
PLAYWRIGHT=/path/to/playwright/index.mjs node docs/images/described/capture.mjs \
  <makerplane-data>/configurator/public \
  conformance/instrument_description/valid/oil_pressure_dial.yaml \
  docs/images/described/map_dial.yaml docs/images/described/map_dial_refused.yaml $S
python docs/images/described/compose.py $S docs/images/described
```
