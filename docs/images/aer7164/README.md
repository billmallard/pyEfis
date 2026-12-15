# AER-7164: inland water rings bounded by tolerance, not vertex count

`build_water_db.py` used to give every ring a vertex budget: 32 vertices,
doubled only when hole verification failed. A long, thin, dendritic river
reservoir has a small area and a long shoreline, so Douglas-Peucker raised its
tolerance until the ring fitted the budget. That cut chords across the coves
and drew the arms as triangles (WATERTRI1, pyEfis #716). Inland rings
(`--lake`, `--river`, `--osm-water`) are now simplified at a fixed 40 m
tolerance (`--inland-tolerance-m`). The ocean layer keeps the vertex cap.

## SVS on the Pi 5 bench

Each PNG shows two `tools/svs_capture.py --offscreen` frames from the Pi 5
(eglfs, V3D), 1024 x 600, 4,000 ft MSL, pitch -10, range 10 NM, with
pyEfis running alongside. **Left: before** (dev builder). **Right: after**
(this branch). The terrain, renderer and pose are identical. Only the
builder that made the water rows differs.

| File | Pose | Water in view |
|--|--|--|
| `buzby_svs.png` | 35.83 N 83.92 W, heading 320, just south of BUZBY | Fort Loudoun Lake / the Tennessee River |
| `yobud_svs.png` | 35.91 N 84.31 W, heading 040, south-west of YOBUD | Melton Hill Lake / the Clinch River |

The sidecars give `pyefis_rev 11de3d58`. During the captures, another
run checked out its branch (AER-7156) on the Pi's `~/pyEfis` for one minute,
and all four frames rendered then. That diff touches only moving-map weather
layers and docs, not the SVS or the water code, and both frames of each pair
share the revision. So the comparison is still a builder-only A/B.

## Per row (Tennessee rebuild, Geofabrik pbf 2026-12-02)

| Build | Fort Loudoun (osm 1376517) | Melton Hill (osm 3094280) |
|--|--|--|
| OSM source, unsimplified | 8,920 v, 398.5 km, 22.4 v/km | 3,456 v, 193.4 km, 17.9 v/km |
| bench water-na 2026q4r1 | 518 v, outer 392, 301.0 km, 1.7 v/km | 300 v, outer 53, 119.7 km, 2.5 v/km |
| dev builder, today | 518 v, identical to q4r1 | 300 v, identical to q4r1 |
| this branch | 2,069 v, outer 1,967, 377.3 km, 5.5 v/km | 1,091 v, outer 844, 186.0 km, 5.9 v/km |

Whole state (971 rows either way):

| | dev | branch |
|--|--|--|
| vertex bytes | 3,684,944 | 1,887,648 (-49%) |
| island holes kept (source has 1,418) | 1,409 | 1,418 |
| rows escalated by hole verification | 35 | 14 |
| largest row | 39,720 v | 19,060 v |
| 99th-percentile row | 9,723 v | 3,403 v |

The pack shrinks because the old cap fails hole verification more often, and a
row that fails at every cap is stored raw. Under the tolerance, fewer rows
escalate.

The guard against a small islet collapsing to a line keeps all 1,418 holes.
Without it, an islet of more than 32 vertices but under about 80 m across
collapses at 40 m and is dropped, which paints it as water. The issue's
prototype kept 1,404 holes.

## Timing (Pi 5)

**Moving map**, using the AER-4669 harness (`measure.py timing`). This is
`TerrainLayer._render` at 600 x 600, 20 NM, flat land, 25 reps interleaved
dev / branch, with live pyEfis alongside. The harness labels them `base` /
`s1024`.

| Scene | Variant | Polys | Verts | Query cold ms | Render cold ms | Render warm ms |
|--|--|--|--|--|--|--|
| BUZBY 20 NM | dev | 53 | 120,209 | 14.2 | 180.2 | 166.7 |
| | branch | 53 | 47,818 | 6.1 | 167.2 | 161.6 |
| | branch - dev, median per rep | | | -8.1 | -13.1 | -5.0 |
| YOBUD 20 NM | dev | 78 | 122,086 | 14.1 | 186.4 | 172.7 |
| | branch | 78 | 49,389 | 6.3 | 173.7 | 167.4 |
| | branch - dev, median per rep | | | -7.8 | -12.6 | -5.1 |

**SVS**, from `svs_capture.py --perf-log` at 20 NM (`svs_perf.sh`). Six
interleaved captures per variant and scene. Each value is the median of the
first report window. Raw output is in `svs_perf_pi5.txt`.

| Scene | Counter | dev ms/call | branch ms/call |
|--|--|--|--|
| BUZBY | `water.query` (collector thread) | 47.75 | 24.95 |
| | `water.gl_draw` (buffer upload) | 6.90 | 0.75 |
| | `water` (per frame) | 0.20 | 0.13 |
| YOBUD | `water.query` | 11.55 | 8.95 |
| | `water.gl_draw` | 1.27 | 0.70 |
| | `water` (per frame) | 0.16 | 0.15 |

The issue's concern was the per-row vertex count on big reservoirs. Those rows
grow: Fort Loudoun goes from 518 to 2,069 vertices. But the rows that
dominated the window were the raw-escalated ones, and they shrink, so every
water counter falls or holds. `gl_terrain` is left out: it draws the same
terrain mesh in both variants, and it swings with how many warm-up frames land
in a report window.

## Regenerate

```bash
# 1. Source: tools/fetch_geofabrik_water.py pbf fallback for tennessee, which
#    produces gis_osm_water_a_free_1.shp (Geofabrik no longer serves a TN
#    shapefile).
R="--max-vertices 32 --min-area-km2 0.05 --keep-fclass water reservoir --osm-water src_tn/gis_osm_water_a_free_1.shp"
python <dev checkout>/tools/build_water_db.py db/tn_dev.sqlite   $R
python tools/build_water_db.py                db/tn_tol40.sqlite $R

# 2. Per-row probe, against the bench pack's rows 149873 / 149771 as well.
python docs/images/aer7164/measure.py rows db/tn_dev.sqlite db/tn_tol40.sqlite

# 3. Moving-map timing on the Pi (25 reps, interleaved).
QT_QPA_PLATFORM=offscreen PYTHONPATH=src \
  python docs/images/aer7164/measure.py timing db 25

# 4. SVS frames and SVS timing on the Pi: Knoxville-area cuts, then capture.
python docs/images/aer7164/cut.py . db/tn_dev.sqlite   q4r1_knox.sqlite db/knox_before.sqlite
python docs/images/aer7164/cut.py . db/tn_tol40.sqlite q4r1_knox.sqlite db/knox_after.sqlite
# copy knox_*.sqlite to ~/bench-scratch/aer7164/ on the Pi, then:
sh capture.sh buzby 35.83 -83.92 4000 320 -10 10
sh capture.sh yobud 35.91 -84.31 4000 40 -10 10
sh svs_perf.sh > svs_perf_pi5.txt
```

`q4r1_knox.sqlite` is a cut of the bench pack around Knoxville. It supplies
the published Natural Earth lake and ocean rows, so both variants share
them. This area has none, so in practice the cuts hold only the rebuilt OSM
rows.
