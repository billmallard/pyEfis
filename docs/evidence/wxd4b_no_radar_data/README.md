# WXD4b evidence: radar no-coverage drawn as no coverage (pyEfis #710)

Every frame is the real `MovingMap` widget, painted offscreen at 800x480 on the Pi 5 bench
(`pyefis`, Linux 6.18.29+rpt-rpi-2712, the bench's `~/pyEfis/.venv` Python, DejaVu Sans
Condensed), with the bench's own GLO-30 terrain (`/data/makerplane-data/terrain/tiles`). The
radar layer's own worker thread asked for its blocks. The Pi 5 has no screenshot of the
glass (bench_deploy.md), so these are offscreen renders of the widget, not grabs of the
panel.

`pi5/after/` is this branch (`cd77b7b3`, the code commits; only the docs changed after it).
`pi5/before/` is `dev` at `b55cb9f0`, the same script and answers. Each frame has a
`_centre_x3` crop beside it: the middle quarter of the frame, enlarged 3x nearest-neighbour,
to show the pattern pixel for pixel.

The answers are the tg30 golden reply (`tests/instruments/weather/data/
nexrad_reply_tg30.json.gz`: fix-gateway's own decoder, store and `@xnexrad` box reply over
fisb-decode's tg30 capture, 2,274 real blocks), cut to the box the layer asked for the way
the gateway cuts it, with `"held": 2274` added (the gateway's count of current blocks, see
WX-RADAR-015). Frames 4 to 6 change the answer as the caption says.

| Frame | Shows |
|---|---|
| `1_gulf_edge_160nm` | 160 NM north-up over the Gulf south of Louisiana: the CONUS image's level-0 bins past the coastal radars' reach hatched, beside the empty blocks (coverage, no precipitation) nearer the coast drawn clear. Before: both look the same |
| `2_gulf_edge_40nm` | 40 NM on the same edge: the staircase is the CONUS bins' 7.5' x 5' grid |
| `3_north_edge_160nm` | 160 NM over North Dakota toward Canada. The 8-minute tg30 capture did not receive every CONUS block row, so the rows it lacks are hatched as ground with no current block, beside the rows it has |
| `4_synthetic_hole_80nm` | The capture's DC-area picture with every CONUS bin in 38.0-38.7N, 76.4-75.4W set to level 0 (no data) and the regional blocks there dropped, as a radar outage leaves them. Before: the hole reads as a clear gap in the line |
| `5_waiting_for_radar` | The gateway holds no block (`"held": 0`, no blocks): all hatched, `RADAR: waiting for radar`. Before: clear, `RADAR: no blocks in view` |
| `6_not_updated_stale` | No good answer for three refresh periods: no returns, all hatched, `RADAR NOT UPDATED` and the reason. Before: clear |

To regenerate, from the repo root (sandbox or bench), once per tree:

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/evidence/wxd4b_no_radar_data/render_evidence.py \
    out 800x480 --tiles /data/makerplane-data/terrain/tiles \
    --font /usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf
```

Provenance: run 2026-12-28T22:05:51Z on the Pi 5 from `git archive`s of this branch and of
`dev` (`src/`, `tools/`, `tests/mock_db`, the goldens, plus this script), unpacked in
`~/bench-scratch/aer9298` under the bench lock. The live display, the gateway and the
checkout were not touched or restarted (`pyefis.service` active before and after).

## Where tg30's empty blocks and CONUS level-0 bins lie

Why an empty block is read as coverage (`docs/weather_radar_spec.md` section 3.1). One
character per 2.5 deg of latitude by 4 deg of longitude, 55N at the top, 132W at the left:
`e` only empty CONUS blocks, `#` a CONUS block with 96 or more of its 128 bins at level 0,
`+` one with fewer, blank a cell with only data blocks or none.

```
55.0 # # # # # # # # # # # # # # # # # #
52.5 # # # # # # # # # # # # # # # # # #
50.0 #     e e e e e e e e + # # # + + #
47.5 +                       + +       +
45.0 # + e e e e e e e e     e e     + #
42.5 + e e e e e e e e e e e e       + #
40.0 #                             + # #
37.5 # + e e e e e e e e e e e     # # #
35.0 # # e e e e e e e e e e e e + # # #
32.5 # # # e e e e e e e e e e + # # # #
30.0 # # # # # + + e e e e e e + # # # #
27.5 # # # # # # # + e + # +   + # # # #
25.0 # # # # # # # # # # # + e + # # # #
22.5 # # # # # # # # # # # # # # # # # #
```

The empty blocks fill the interior of the radar network; the level-0 bins ring it, over the
Pacific, the Gulf, the Atlantic, Mexico and Canada. Made with:

```
python3 - <<'PY'
import gzip, json
r = json.load(gzip.open("tests/instruments/weather/data/nexrad_reply_tg30.json.gz"))
cen = lambda b: ((b["north"] + b["south"]) / 2, (b["west"] + b["east"]) / 2)
grid = {}
for b in r["blocks"]:
    if b["product"] != 64:
        continue
    la, lo = cen(b)
    k = (int((55 - la) // 2.5), int((lo + 132) // 4))
    if b["bins"] is None:
        grid.setdefault(k, set()).add("e")
    elif "0" in b["bins"]:
        grid.setdefault(k, set()).add("#" if b["bins"].count("0") >= 96 else "+")
for i in range(14):
    row = ""
    for j in range(18):
        s = grid.get((i, j), set())
        d = s - {"e"}
        row += ("#" if "#" in d else "+") if d else ("e" if s else " ")
        row += " "
    print("%4.1f %s" % (55 - i * 2.5, row))
PY
```
