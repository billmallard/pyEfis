# CHARTSMOOTH1 (pyEfis #1102, AER-9366): chart sampling evidence

Before/after captures of the moving map's VFR chart layer, and its layer
paint time, on both benches.

## What runs

`run.sh` runs `tools/map_chart_capture.py` (the real `MovingMap`, offscreen,
mock FIX pose, terrain relief under the chart as on the Beelink's live map)
for four trees:

| tree | what it is |
|---|---|
| `dev` | `origin/dev` at the branch point |
| `fix` | this branch |
| `noskip` | this branch with `ChartsLayer.covers` returning False (no covered-layer skip) |
| `near` | this branch blitting the chart window by nearest pixel (`smooth=False`) |

at 5, 10, 20 and 40 NM (the live map's `charts_max_nm` is 40), track up
(ND EXPANDED) and north up (ND CTR), on an 1880 x 1000 map: the Beelink's
live map tab, `screens/managed.yaml`. Each run prints the window size and
format, the screen and window metres per pixel, the build time, the GUI
thread's longest wait on the GIL while the window built, and the median and
p90 of `MovingMap._paint_layers` over 60 repaints (ownship moving a few
metres and, in track up, turning 0.37 deg a frame). Two repeats.

`go.sh` waits for an idle bench (xplane-bench `/health` on the Beelink),
takes `/tmp/pyefis-bench.lock` and runs `run.sh`. It never touches
`pyefis.service` or the live config:

```sh
setsid nohup sh go.sh <dir> <python> /data/makerplane-data/charts 38.81 -104.70 23 <health url or -> > go.log 2>&1 &
```

`make_evidence.py <out dir> <run log> <bench>` builds the strips (dev | fix
| the source tile at its own pitch, north up; 2x nearest-neighbour) and the
timing tables.

These are offscreen renders with the bench's fonts and data, not photos of
its glass.
