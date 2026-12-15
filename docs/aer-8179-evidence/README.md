# FUELC4 evidence (pyEfis#814, AER-8179)

## Bench frames: a real `fuel` plugin (`bench_*.png`, 1920x1080)

Rendered on the Beelink (10.110.10.241) on 2026-12-15, from this branch's tree
and fix-gateway `dev` 0ca58cd. The bench display and its gateway were left
alone: another review had a branch staged on them. So `bench_frames.py`
starts a private gateway from fix-gateway's source on its own netfix port
(3591), from a copy of the stock config with only netfix, compute and fuel
running. A feeder writes FUELF1 = 9.5 gal/hr, TACH1 = 2400 rpm and 15 gal
per tank. The stock EMS2 screen is built offscreen at the kiosk's resolution,
through the real pyavtools client. The panel's touch targets are pressed, so
every line goes over netfix to the plugin, and every answer shown is the
plugin's. Button bars are stripped, as in `tests/screenshots`. Gauges other
than RPM and the tanks read the private gateway's unwritten keys.

| Frame | What it shows |
|---|---|
| `bench_no_load` | Gateway up, no load: REM and END in the failed look, NO LOAD SET |
| `bench_panel_set_48` | SET, 48 typed, AS OF START on: SENDS `SET 48 @START` |
| `bench_panel_accepted` | The plugin's answer: DONE `SET 48.0 @START` |
| `bench_panel_refused` | ADD 20 on a 63 gal capacity: REFUSED `OVER CAPACITY` |
| `bench_gap_before_same` | The private gateway booted with the engine running, so the plugin set GAP and `@START` kept the run gap (brief sections 2-3): FLOW GAP, REM and END stale grey |
| `bench_panel_same` | SAME: DONE `CONFIRMED` |
| `bench_load_set` | LOAD SET; REM 48.0, END 5:02 (the plugin's ENDUR at 9.5 gal/hr) |

```sh
# on the bench, in a tree at the branch, with fix-gateway's src copied beside it
QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python docs/aer-8179-evidence/bench_frames.py \
    <fix-gateway>/src <out_dir> 1920x1080
```

## Sandbox frames: every state, keys seeded (`ems2_*.png`, `panel_*.png`, 1280x720)

The same EMS2 screen and panel, with the fuel keys defined with fix-gateway's
types and seeded with what the plugin publishes in each state (no gateway).
They add the RESTORED state, which needs a gateway restart to show on the
bench, and a FULL @START.

```sh
GENERATE_SCREENSHOTS=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
    python -m pytest docs/aer-8179-evidence/render_evidence.py --no-cov -q
```
