# BRF10 (AER-7767, pyEfis#791): SVS and map pack memory on a Pi 5

Peak resident memory of the SVS and moving-map pack readers in one
process, reading one terrain tree and one airports pack, before
(`dev` at 2b431744) and after (this branch).

## Results (Pi 5, `pyefis` bench, 2026-12-10)

Three runs per tree, alternating dev / branch. All three runs of each tree
gave the same figures (raw: `pi5_rss_results.jsonl`).

| | dev | branch | change |
|---|---|---|---|
| Peak RSS (`ru_maxrss`) | 1748.9 MB | 1400.6 MB | -348.3 MB (-20%) |
| RSS at end of route | 1704.3 MB | 1356.0 MB | -348.3 MB |
| TileCaches over the tree | 2 | 1 | |
| Native GLO-30 tiles held | 16 | 9 | |
| Native tile bytes held | 791.5 MB | 445.2 MB | -346.3 MB |
| Pyramid tile bytes held | 147.0 MB | 147.0 MB | |
| Water-mask bytes held | 36.8 MB | 36.8 MB | |
| Connections to `airports.sqlite` | 3 | 1 | |

The whole RSS drop is the second copy of the native tiles: both widgets
read the same 18 tiles along the route, and each kept its own nine.

## What the probe does and does not cover

`rss_probe.py` builds an `SVSRenderer` and the map's terrain and airports
layers on the Pi's live packs (`/data/makerplane-data/terrain/tiles`,
`/data/makerplane-data/navdata/current/airports.sqlite`). It flies a
28-step straight route from 34.43N 119.84W to 36.60N 116.20W. At each step
it reads what the widgets read: the SVS heightmap patch's 2 x 2 native
tiles, the airport-proximity test and the airports in range, then one map
terrain window (range cycling 2.5 to 160 NM, so every pyramid level is read)
and one map airports collect.

It does not run GL, the live pyEfis app or the water and highway layers.
Those are the same on both trees, so they would add the same amount to both
figures. The SVS heightmap's own 52 MB patch and its texture are not counted.
The live service was not restarted: the probe ran offscreen beside it, under
the bench lock.

## Reproduce

On the Pi, with a `dev` tree's `src` in `dev/` and this branch's in
`branch/`:

```sh
cd ~/bench-scratch/aer-7767
flock -w 600 /tmp/pyefis-bench.lock sh ./run_rss.sh
```

`run_rss.sh` runs, three times for each tree:

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=$PWD/<tree>/src \
  ~/pyEfis/.venv/bin/python rss_probe.py \
  --tiles /data/makerplane-data/terrain/tiles \
  --nasr /data/makerplane-data/navdata/current/airports.sqlite
```
