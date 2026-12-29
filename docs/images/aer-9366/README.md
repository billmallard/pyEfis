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

`fix` in the four-variant run (`*/run-variants.log`, `go.sh` + `run.sh`) was
the branch while it still turned the window smoothly. That run is why the
shipped branch turns a 1:1 window by nearest pixel. The final run
(`*/run.log`, `go2.sh` + `run2.sh`, `TREES="dev fix"`) is dev against the
shipped branch.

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

## Results: layer paint, ms (median of two runs of 60 paints)

KCOS (38.81 N, 104.70 W), track 23. Pi 5 (us-west pack), Beelink (all four
packs). Terrain relief on under the chart.

| | Pi 5 dev | Pi 5 fix | Beelink dev | Beelink fix |
|---|---|---|---|---|
| track up 5 NM | 12.2 | 9.2 | 9.4 | 9.4 |
| track up 10 NM | 12.1 | 9.1 | 9.0 | 10.2 |
| track up 20 NM | 13.4 | 9.4 | 9.3 | 10.0 |
| track up 40 NM | 12.4 | 9.4 | 9.3 | 9.7 |
| north up 5 NM | 9.3 | 4.2 | 6.2 | 3.2 |
| north up 10 NM | 9.8 | 4.3 | 6.2 | 3.1 |
| north up 20 NM | 9.3 | 4.7 | 6.4 | 3.2 |
| north up 40 NM | 9.3 | 6.1 | 6.3 | 3.1 |

From the four-variant run, track up, the smooth turn the item first asked
for: Pi 5 13.0 / 12.9 / 13.0 / 14.6 ms at 5 / 10 / 20 / 40 NM; Beelink
17.8 / 18.7 / 18.9 / 19.7. Without the covered-layer skip (`noskip`): Pi 5
16.9-18.5, Beelink 21.3-22.4.

The GUI thread's longest wait while a window built (max of two runs):
dev 5-13 ms, fix 6-25 ms (25 once, Beelink north up 10 NM, a cold build).
The build settles in 0.15-0.9 s.

## Files

- `pi5/`, `beelink/`: `<bench>-<orientation>-<range>.png`, dev | fix
  (| the source tile at its own pitch, north up). 300 x 200 screen px
  around the ground ahead, 2x nearest-neighbour.
- `pi5/turn-nearest-vs-smooth-*.png`: the shipped 1:1 nearest turn beside
  the smooth turn that was not shipped, 3x.
- `beelink/overlays-*.png`: dev | fix with the airspace and airports
  layers on (bench packs) at KCOS, 2x: the runway and Class C overlays sit
  on the chart's own symbols in both.

These are offscreen renders with the bench's fonts and data, not photos of
its glass.
