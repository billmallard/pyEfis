# SECT7 bench evidence (AER-8474, pyEfis #819)

The Pi 5 bench (`10.110.10.199`, eglfs, 1920x1200), 2026-12-19, with branch
`aer-8474/sect7-vfr-chart-layer` staged by `bench-deploy.sh --bench pi5 --ref`
and restored to `dev` afterwards.

## The chart pack (installed by hand, nothing published)

A SECT4 smoke build of two charts, Denver SEC and Denver TAC, edition
2026-10-29, made with makerplane-data `dev` at `61932fd`:

```bash
packtool fetch-pack airports-conus --dest build/airports
packtool make-charts --edition current --region us-west --region us-central \
    --charts Denver "Denver TAC.tif" --work build/work2 --out build/out2 -j 8 \
    --report build/report2.json --airports build/airports/airports-conus-2612.pack
```

Palette and registration checks passed (Denver SEC median 130 m over 122
airports, Denver TAC median 40 m over 13). Two packs,
`charts-us-west-261029-partial.pack` (944 tiles) and
`charts-us-central-261029-partial.pack` (74 tiles), copied to
`/data/makerplane-data/charts/261029-test/` with `charts/current` pointing at
that directory.

## Files

| File | What it is |
|---|---|
| `map_ranges.jpg` | The live map panel, layer on, cropped from kmsgrab frames. Top: 2, 5, 10 NM. Bottom: 20, 40 NM, and 5 NM again with TRACK 37 (this screen is `north_up`, so that frame is not rotated) |
| `kapa_2nm_x2.png` | Centennial (KAPA) at 2 NM, 2x nearest-neighbour: the map's NASR runways (magenta lines) over the TAC's own runway outlines |
| `ds_nobanner_800x480.png`, `ds_nobanner_1920x1080.png` | Data Status, offscreen on the Pi with its fonts: the bench's live pack list plus two chart region packs |
| `ds_banner_800x480.png` | The same with the panel-change banner the bench's status.json carries: the list already ran under the buttons before this change (9 rows ended at y=429, buttons at 408) |
| `guiprobe_ab.txt` | GuiProbe A/B summary, `parse.py` over the two journals |
| `journal_off.txt`, `journal_on.txt` | The pyEfis journal for each 150 s run (`map_perf_log` reports every 2 s) |
| `scripts/` | Everything run on the Pi |

## GuiProbe A/B

The served screen is `screens/managed.yaml` (`SCREEN_MAP_CTL_TEST`): SVS and
moving map side by side. `phase.sh off|on` sets `map_perf_log: true`,
`range_ladder: 2,5,10,20,40` and `layer_charts` on the map, restarts pyEfis,
holds ownship 100 s while it boots, then flies 150 s from 39.50 N 105.00 W on
045 at 130 kt, 9,500 ft (position, TALT and attitude written over netfix at
10 Hz by `feed.py`), with MAPRANGE 5, 10, 20, 2, 40 NM, 30 s each.

```bash
flock -w 300 /tmp/pyefis-bench.lock sh scripts/phase.sh off
flock -w 300 /tmp/pyefis-bench.lock sh scripts/phase.sh on
python3 scripts/parse.py journal_off.txt journal_on.txt
flock -w 300 /tmp/pyefis-bench.lock sh scripts/shots.sh    # map_ranges frames
```

The first five reports (the boot render burst) are left out of the steady
figures. The screen file was backed up first and restored with `cmp`.
