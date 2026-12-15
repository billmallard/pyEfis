# DCLTR7 (AER-7160, billmallard/pyEfis#694): airports far band, before/after

Each `dcltr7_<scene>_<range>nm.png` is two 800x480 moving-map frames side by
side: **left = `dev` @ 3625d7d0, right = this branch @ 7f2bd994**, same pose,
`map_style: standard`, track up, ownship centred.

| Scene | Pose |
|---|---|
| `nv` | central Nevada, 39.0 N 117.0 W, track 000 (sparse) |
| `tx` | central Texas, 31.5 N 97.5 W, track 000 (densest US case) |

The 80 NM frames are byte-identical between dev and the branch (sha256
`2192e043...` for nv, `a4c59cd0...` for tx): the far band starts above
`airports_max_nm`.

## Regenerate

On the Beelink bench (real makerplane-data packs and fonts), in two throwaway
clones under `~/bench-scratch/AER-7160/` (`dev` and this branch):

```sh
QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \
    tools/render_map_style_evidence.py --lat 39.0 --lon -117.0 --track 0 \
    --range 120 --styles standard --out <out>
```

for each scene, range (80, 120, 173) and clone; then paste each dev/branch
pair side by side with an 8 px white gap.
