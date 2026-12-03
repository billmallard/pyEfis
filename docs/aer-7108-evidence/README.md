# WXD4a evidence: ownship over the radar, and the radar under the symbols

Every frame is the real `MovingMap` widget, painted offscreen at 800x480 on the Pi 5
bench (`pyefis`, Linux 6.18.29+rpt-rpi-2712, Qt 6.8.2, the bench's own fonts), with the
bench's GLO-30 terrain, and, for the layer-order frames, its airports and navaids packs
(`/data/makerplane-data/navdata/current/airports.sqlite`,
`/data/makerplane-data/navaids/current/navaids.sqlite`). The radar is the golden tg30
reply #683's frames used, through `docs/aer-7045-evidence/render_evidence.py`'s own
helpers. The Pi 5 has no screenshot of the glass (bench_deploy.md), so these are offscreen
renders of the widget, not grabs of the panel.

"Before" is the same widget state with the radar halo switched off, which is the widget as
#683 merged it. "After" is this change. The `crop4x` files are an 80 px square round
ownship from the matching frame, scaled 4x nearest-neighbour.

| Frame | Shows |
|---|---|
| `1_ownship_yellow_{before,after}_800x480` | 20 NM track-up, ownship on a 30-39 dBZ (yellow) cell of the regional image, 41.208N 81.596W |
| `2_ownship_red_{before,after}_800x480` | 20 NM, ownship on a 40-49 dBZ (red) cell of the CONUS image, 38.300N 76.228W |
| `3_layer_order_radar_on_800x480` | 40 NM, KCLE DJB MFD KMFD with the DJB-MFD leg active: range rings, airports, navaids and the route all over the radar |
| `3_layer_order_radar_off_800x480` | The same, radar off |

There is no airspace layer on the map yet, so the layer-order frame has none.

The two ownship positions are where one colour fills at least a 2.5 NM radius round
ownship in the golden reply: `nexrad.rasterize` over a 160-200 NM window at 4 px/NM, then
a disk minimum filter. No red cell in the regional image is that large, so the red frame
uses the CONUS returns off the Delmarva coast.

To regenerate, from the repo root (sandbox or bench):

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7108-evidence/render_evidence.py \
    out 800x480 --tiles /data/makerplane-data/terrain/tiles \
    --nasr /data/makerplane-data/navdata/current/airports.sqlite \
    --navaids /data/makerplane-data/navaids/current/navaids.sqlite
```

Provenance: run 2026-12-01T21:53:37Z on the Pi 5 with `~/pyEfis/.venv/bin/python`, from a
tar of this branch's working tree at `a76a5988` plus this script (`src/`, `tools/`,
`tests/mock_db`, the goldens, both evidence scripts), unpacked in
`~/bench-scratch/aer7108` and deleted afterwards. The live display, the gateway and the
checkout were not touched or restarted.
