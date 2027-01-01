# SVSNIGHT1 evidence: scene palette x panel dimmer

Each directory holds the same pose rendered in the `day` and `night` scene
palettes at `DIM` 100, 50 and 10, plus `sheet.png` (the six frames at half
scale, day on top, DIM falling left to right). Every PNG has its
`svs_capture` sidecar (`.png.json`); `pyefis_rev` names the commit that drew it.

| Directory | Bench | GPU | Pose |
|---|---|---|---|
| `beelink/` | Beelink, X11 | Intel ADL-N, desktop GL | over the water south of Santa Barbara, 2,600 ft, heading 320: water, the SBA airport flag, obstacles |
| `pi5/` | Pi 5, eglfs | Broadcom V3D, GL ES 3.1 | Montecito, 2,900 ft, heading 350, facing the Santa Ynez ridge: amber, red and magenta bands |

What the frames were checked for (numbers in the PR body):

- `day` at `DIM` 100 is pixel-identical to the same pose rendered from
  `origin/dev` on both benches (and with the option and key absent).
- The magenta (conflict) terrain pixels on the Pi are identical in all six
  frames: alert colours do not move with the palette or the dimmer.

## Commands

On each bench, from a throwaway clone (never the live checkout), under the
bench lock. Data paths are the installed makerplane-data packs.

```sh
git clone https://github.com/billmallard/pyEfis.git && cd pyEfis
git checkout --detach <sha>
M=/data/makerplane-data
for pal in day night; do for dim in 100 50 10; do
  python tools/svs_capture.py --offscreen <POSE> --width 800 --height 480 \
    --range 30 --tiles $M/terrain/tiles \
    --water $M/water/current/water.sqlite \
    --nasr $M/navdata/current/airports.sqlite \
    --dof $M/obstacles/current/obstacles.sqlite \
    --scene-palette $pal --dim $dim --out ${pal}_dim${dim}.png
done; done
```

- Beelink: `DISPLAY=:0`, `~/pyefis-venv/bin/python`,
  `<POSE>` = `--lat 34.38 --lon -119.75 --alt 2600 --heading 320 --pitch -2`.
- Pi 5: the pyEfis unit's own environment
  (`QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_KMS_CONFIG=~/eglfs_hdmi.json`),
  `~/pyEfis/.venv/bin/python`,
  `<POSE>` = `--lat 34.43 --lon -119.70 --alt 2900 --heading 350 --pitch 0`.
  It ran beside the live pyEfis service, which kept running (`NRestarts=0`).

The sheets: `python tools/sheet.py <dir> <dir>/sheet.png` (this directory's
`tools/sheet.py`; needs PyQt6).
