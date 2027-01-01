# BRF26 evidence: the airways layer on the CIFP airway legs (AER-8967)

Every artifact here was made at `e2f7e210` on the Pi 5 bench
(`10.110.10.199`), offscreen (`QT_QPA_PLATFORM=offscreen`) in a scratch clone
beside the live display, from the bench's installed packs: procedures
`procedures-conus` cycle 2613, and navaids, airports, airspace, roads, water
and terrain from `/data/makerplane-data`. The Beelink was not used: it was held
for a hand-flown session.

## Pictures

`capture.py` writes, per scene, the composed moving map (650x1040, north up,
every data layer on) with NASR airways and with CIFP airways, and a diff of
the airways layer alone on black (grey where both draw, red NASR only, green
CIFP only). `*_side_by_side.png` puts them together: NASR left, CIFP middle,
diff right.

| scene | range | diff pixels: NASR only / CIFP only / both |
|---|---:|---|
| `los_angeles` (33.95, -118.0) | 40 nm | 2,657 / 7,427 / 25,004 |
| `raleigh` (35.8, -78.8) | 40 nm | 11 / 1 / 23,908 |
| `kansas_80nm` (37.5, -97.5) | 80 nm | 6,562 / 10,034 / 24,140 |

`kansas_ict_hub_2x.png` is the Wichita VORTAC (ICT) from the Kansas pair,
cropped and enlarged 2x nearest-neighbour: NASR left, CIFP right. NASR
`awy_segments` has no point at ICT, so V77 draws TEROY-FLOSS and J21 starts at
PEABO; CIFP routes them through ICT. In Los Angeles the green lines out of LAX
are each airway's first leg, which NASR leaves out (V210 starts at DOWNE).

## Paint cost

`paint_ab.py` is `tests/perf/measure.py`'s `measure_paint_p95` (the
map_gesture_perf_plan section 5 row "map paint p95 @ 40 NM, all layers":
Raleigh, 650x1040, the 3 s 60 Hz rotate sweep) with the airways layer on,
NASR and CIFP arms interleaved, 6 runs each. `section5` is that row's layer
set (terrain, water) plus navaids and airways; `all` adds airports, fixes,
airspace and roads. `ab_pi5.json` holds every run.

| layers | NASR p95 median (max) | CIFP p95 median (max) |
|---|---:|---:|
| section5 | 13.91 ms (15.68) | 12.03 ms (12.49) |
| all | 24.91 ms (26.80) | 24.94 ms (29.58) |

An earlier 6+6 run on the uncommitted tree had section5 the other way round
(NASR 12.67, CIFP 13.78): the arms differ by noise. The `all` set is over
15 ms with either source.

`airways_paint_only.py` times the airways layer alone, same scene and size,
300 interleaved paints per arm (`paint_only_pi5_{1,2,3}.json`):

| | NASR | CIFP |
|---|---:|---:|
| segments collected | 424 | 429 |
| paint median | 1.33-1.40 ms | 1.34-1.40 ms |
| collect, warm | 2.9 ms | 0.07 ms |
| collect, first | 3.5 ms | 44-47 ms (one-time build) |

## What disappears and appears, nationally

`source_diff.py procedures.sqlite navaids.sqlite`, matching segments by ident
and endpoint fix idents (the bench packs):

```
procedures pack: procedures-conus cycle 2613
airways: cifp 1244, nasr 1463
segments: cifp 15652, nasr 17228, same ident+ends 14996
nasr only (no longer drawn): 2232 by region {'alaska': 1389, 'hawaii': 250, 'conus': 149, 'oceanic/other': 444}
cifp only (newly drawn): 656 by region {'conus': 654, 'oceanic/other': 2}
```

## Commands

```bash
# on the Pi, in a scratch clone at the commit
export PYTHONPATH=$PWD/src:$PWD QT_QPA_PLATFORM=offscreen
~/pyEfis/.venv/bin/python docs/aer-8967-evidence/paint_ab.py --reps 6 --out ab_pi5.json
~/pyEfis/.venv/bin/python docs/aer-8967-evidence/airways_paint_only.py > paint_only_pi5_1.json
~/pyEfis/.venv/bin/python docs/aer-8967-evidence/capture.py --out .
# side-by-sides and the ICT crop were assembled from capture.py's PNGs with QImage
python3 docs/aer-8967-evidence/source_diff.py procedures.sqlite navaids.sqlite
```
