# MAPPAINT2 tables

Built by `make_tables.py` from the run directories in `raw-*.tgz`. Repeats min-max.

- Left out: `beelink-lay-fix4-b`: the gateway's MAPNDMODE was 0 for this run (no ND drawn); another writer, fix-gateway not restarted; rerun as -c and -d.
- Left out: `beelink-lay-final-b`: as beelink-lay-fix4-b, the next run.

## Pi 5: map paint per step (per-layer probe runs)

| Step | Runs | Map paint ms/s | ms a paint | Paints/s | Layer redraws/s | SVS /s |
|---|---|---|---|---|---|---|
| `dev` + the probe (`6446933c`) | 2 | 167.6-176.7 | 16.89-17.83 | 9.91-9.92 | 9.91-9.92 | 15.05-15.20 |
| 1. north-up turn reuses the layer image (`b97ca4df`) | 3 | 85.6-87.7 | 8.66-8.80 | 9.89-9.96 | 3.79-3.91 | 15.27-15.49 |
| 2. fixes layer allocations (`d3c9fa77`) | 2 | 85.6-85.7 | 8.62-8.72 | 9.83-9.93 | 3.81-3.95 | 15.21-15.36 |
| 3. north-up turn repaints only ownship (`29bfbf0d`) | 2 | 80.3-81.5 | 8.12-8.20 | 9.89-9.94 | 3.72-3.81 | 15.51-15.52 |
| 4. radar halo cached (`75aaa326`) | 2 | 78.5-79.9 | 7.91-8.07 | 9.90-9.93 | 3.80-3.86 | 15.33-15.58 |
| 5. a pose already drawn is not drawn again (`c1517224`) | 2 | 62.1-63.0 | 6.29-6.34 | 9.87-9.94 | 2.56-2.59 | 15.39-15.56 |

## Pi 5: per layer, base and final (mean of the repeats)

| Section | base ms/s | base calls/s | final ms/s | final calls/s |
|---|---|---|---|---|
| layer fixes | 34.8 | 9.91 | 7.1 | 2.58 |
| layer airways | 17.6 | 9.91 | 4.5 | 2.58 |
| layer flight_plan | 15.9 | 9.91 | 4.1 | 2.58 |
| layer airspace | 13.7 | 9.91 | 3.5 | 2.58 |
| image redraw (fill, blit) | 11.9 | 9.91 | 3.1 | 2.58 |
| layer roads | 11.5 | 9.91 | 2.9 | 2.58 |
| layer nexrad | 8.9 | 9.91 | 2.3 | 2.58 |
| rest of the paint (ownship, chip, painter) | 8.7 | 9.91 | 6.3 | 9.90 |
| overlay nexrad | 8.1 | 9.91 | 7.6 | 9.90 |
| layer terrain | 8.0 | 9.91 | 2.0 | 2.58 |
| layer range_rings | 7.9 | 9.91 | 2.0 | 2.58 |
| overlay flight_category | 6.0 | 9.91 | 4.9 | 9.90 |
| layer traffic | 5.0 | 9.91 | 1.9 | 2.58 |
| perf chip | 3.4 | 9.91 | 4.2 | 9.90 |
| layer airports | 3.7 | 9.91 | 0.9 | 2.58 |
| layer navaids | 3.1 | 9.91 | 0.8 | 2.58 |
| overlay traffic | 1.8 | 9.91 | 1.4 | 9.90 |
| overlay glide | 1.7 | 9.91 | 1.7 | 9.90 |
| image reuse (blit) | - | - | 1.0 | 7.33 |
| layer glide | 0.2 | 9.91 | 0.1 | 2.58 |
| layer flight_category | 0.1 | 9.91 | 0.0 | 2.58 |
| layer panel | 0.1 | 9.91 | 0.0 | 9.90 |
| **Total** | **172.0** | | **62.4** | |

## Pi 5: FRAME1 row 2 (plain attribution runs)

| Tree | Runs | Row 2, map paint ms/s | ms a paint | Share of busy | SVS /s | GUI busy ms/s |
|---|---|---|---|---|---|---|
| `dev` + the probe (`6446933c`) | 2 | 160.6-165.5 | 16.15-16.68 | 16.4%-16.9% | 15.09-15.27 | 979-981 |
| 1. north-up turn reuses the layer image (`b97ca4df`) | 2 | 88.2-94.5 | 8.90-9.52 | 9.0%-9.7% | 15.02-15.17 | 978-979 |
| 5. a pose already drawn is not drawn again (`c1517224`) | 2 | 60.7-60.9 | 6.14-6.16 | 6.2% | 15.50-15.54 | 978-979 |

## Beelink: map paint per step (per-layer probe runs)

| Step | Runs | Map paint ms/s | ms a paint | Paints/s | Layer redraws/s | SVS /s |
|---|---|---|---|---|---|---|
| `dev` + the probe (`6446933c`) | 3 | 126.0-132.2 | 12.60-13.22 | 10.00 | 10.00 | 30.12-30.17 |
| 1. north-up turn reuses the layer image (`b97ca4df`) | 2 | 104.9-105.5 | 10.50-10.57 | 9.98-9.99 | 7.38-7.47 | 30.19-30.25 |
| 2. fixes layer allocations (`d3c9fa77`) | 2 | 99.1-101.0 | 9.91-10.10 | 10.00 | 7.37-7.38 | 30.22-30.24 |
| 3. north-up turn repaints only ownship (`29bfbf0d`) | 3 | 102.3-104.5 | 10.23-10.45 | 10.00 | 7.07-7.52 | 30.13-30.22 |
| 4. radar halo cached (`75aaa326`) | 3 | 99.9-104.4 | 10.00-10.46 | 9.98-9.99 | 7.24-7.48 | 30.06-30.24 |
| 5. a pose already drawn is not drawn again (`c1517224`) | 3 | 92.9-98.4 | 9.29-9.84 | 10.00 | 6.25-6.37 | 30.14-30.26 |

## Beelink: per layer, base and final (mean of the repeats)

| Section | base ms/s | base calls/s | final ms/s | final calls/s |
|---|---|---|---|---|
| layer fixes | 33.4 | 10.00 | 16.4 | 6.31 |
| nd | 23.7 | 10.00 | 23.1 | 10.00 |
| layer airways | 17.3 | 10.00 | 11.2 | 6.31 |
| image redraw (fill, blit) | 6.9 | 10.00 | 4.5 | 6.31 |
| overlay nexrad | 6.8 | 10.00 | 6.8 | 10.00 |
| rest of the paint (ownship, chip, painter) | 6.5 | 10.00 | 4.9 | 10.00 |
| layer airports | 4.9 | 10.00 | 3.1 | 6.31 |
| layer traffic | 2.9 | 10.00 | 4.5 | 6.31 |
| layer terrain | 4.1 | 10.00 | 2.7 | 6.31 |
| layer flight_plan | 4.1 | 10.00 | 2.6 | 6.31 |
| overlay flight_category | 3.9 | 10.00 | 3.8 | 10.00 |
| layer nexrad | 3.8 | 10.00 | 2.5 | 6.31 |
| layer range_rings | 3.7 | 10.00 | 2.4 | 6.31 |
| perf chip | 2.5 | 10.00 | 3.2 | 10.00 |
| overlay traffic | 1.6 | 10.00 | 1.4 | 10.00 |
| overlay glide | 1.1 | 10.00 | 1.1 | 10.00 |
| image reuse (blit) | - | - | 1.1 | 3.70 |
| layer flight_category | 0.7 | 10.00 | 0.5 | 6.31 |
| layer glide | 0.1 | 10.00 | 0.1 | 6.31 |
| **Total** | **128.1** | | **95.6** | |

## What forced each layer redraw (`why_patch.py`)

| Bench, tree | Seconds | Layer redraws | Reuses | Redraws by what changed (top 4) |
|---|---|---|---|---|
| beelink base | 135 | 1302 | 0 | layer_gen + frame_seq + pose:track: 493; layer_gen + pose:track: 466; layer_gen + frame_seq + pose:lon + pose:track: 93; layer_gen + frame_seq + pose:lat + pose:track: 89 |
| beelink final | 135 | 761 | 543 | layer_gen + frame_seq: 426; layer_gen + frame_seq + pose:lon: 121; layer_gen + frame_seq + pose:lat: 118; layer_gen + pose:lat: 45 |
| pi5 base | 135 | 1275 | 0 | layer_gen + pose:track: 933; layer_gen + pose:lat + pose:track: 164; layer_gen + pose:lon + pose:track: 163; layer_gen + frame_seq + pose:track: 7 |
| pi5 fix1 | 135 | 514 | 760 | layer_gen: 174; layer_gen + pose:lon: 143; layer_gen + pose:lat: 124; pose:lat: 38 |
| pi5 final | 135 | 339 | 945 | layer_gen + pose:lat: 162; layer_gen + pose:lon: 160; layer_gen + pose:lat + pose:lon: 6; layer_gen + frame_seq: 5 |

