# WXD4 evidence: FIS-B NEXRAD radar on the moving map

Every frame is the real `MovingMap` widget, painted offscreen at 800x480 on the Pi 5
bench (`pyefis`, Linux 6.18.29+rpt-rpi-2712, Qt 6.8.2, DejaVu Sans Condensed), with the
bench's own GLO-30 terrain (`/data/makerplane-data/terrain/tiles`). The radar layer's own
worker thread asked for its blocks. The Pi 5 has no screenshot of the glass
(bench_deploy.md), so these are offscreen renders of the widget, not grabs of the panel.

The answers are the golden reply in `tests/instruments/weather/data/
nexrad_reply_tg30.json.gz`: fix-gateway's own decoder, store and `@xnexrad` box reply over
fisb-decode's tg30 capture (2,274 real blocks, received 2020-10-30 08:52-09:00 UTC; CONUS
image 08:54, regional 08:58), cut to the box the layer asked for the way the gateway cuts
it. Frames 4 to 8 change one field of that answer, as the caption says.

| Frame | Shows |
|---|---|
| `1_radar_160nm` | 160 NM track-up east of Washington DC: the capture's CONUS returns in all four colours, the legend |
| `2_radar_80nm` | 80 NM: the strongest cells (levels 6 and 7, magenta) ahead |
| `3_radar_20nm_regional` | 20 NM over the regional image's strongest returns (41.2N 82.0W): the 1.5' x 1' regional bins over the coarser CONUS ones |
| `4_partial_truncated` | The gateway cut the answer at its block cap: `PARTIAL: zoom in for all` |
| `5_no_fisb_last_uplink` | The gateway reports FIS-B not received: `NO FIS-B: last uplink 300900Z`, the current blocks still drawn |
| `6_not_updated_stale` | No good answer for three refresh periods: the radar is off, `RADAR NOT UPDATED` and the reason |
| `7_no_fisb_no_store` | The gateway has no FIS-B receiver (`!005`): nothing drawn, the reason |
| `8_older_gateway` | A gateway from before `@xnexrad` (`!001`): nothing drawn, the reason |
| `9_radar_off_toggle` | The pilot turned the radar off: `RADAR OFF`, which turns it back on |
| `10_nd_expanded_wxr` | ND EXPANDED: `WXR` in the option list |
| `live` | Nothing substituted: the Pi bench's running fix-gateway (`127.0.0.1:3490`, `~/fix-gateway` at `d9561ff`, before WXD3) answered `!001`, so the legend says `NO RADAR: gateway too old` |

To regenerate, from the repo root (sandbox or bench):

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7045-evidence/render_evidence.py \
    out 800x480 --tiles /data/makerplane-data/terrain/tiles
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7045-evidence/render_evidence.py \
    out 800x480 --tiles /data/makerplane-data/terrain/tiles --live 127.0.0.1:3490
```

Provenance: run 2026-11-30T21:56:55Z on the Pi 5 from a `git archive` of this branch at
the commit that added `render_evidence.py` (`src/`, `tools/`, `tests/mock_db`, the
goldens), unpacked in `~/bench-scratch/aer7045` with the bench's venv and deleted
afterwards. The live display, the gateway and the checkout were not touched or restarted.

## Cost on the Pi 5

The layer's worker, timed on the same bench (best of 5, 2026-11-30T21:59Z, load 0.16), over
the same golden reply (680 kB gzipped JSON, 2,274 blocks):

| Step | When | Time |
|---|---|---|
| `json.loads` of the reply | every refresh (15 s) | 8.0 ms (worst 13.2) |
| `blocks_signature` | every refresh | 3.6 ms |
| `rasterize`, 1024 px window, 10 NM (4 blocks drawn) | on a window or block change only | 19.0 ms |
| the same, 40 NM (20 blocks) | | 22.5 ms |
| the same, 160 NM (545 blocks) | | 32.1 ms |
| the same, 300 NM (1,283 blocks) | | 39.3 ms |
| `levels_image` (QImage from the grid) | with each render | 6.6 ms |

All of it runs on the worker thread; `paint()` only blits. A still mosaic costs the refresh
row and no render and no repaint (WX-RADAR-009).
