# SVSRWY1 evidence: the terrain meets the runway (pyEfis #1044)

Aspen runway 15, drawn by the real SVS into an offscreen framebuffer on the
Beelink bench (Intel ADL-N, Mesa 25.2.8), 1920x1080, `dev` 6bafcb43 against
the branch at d72c4467 (runway planes on rings 0 and 1, the project owner's
ruling of 2026-12-28). Poses: 1 NM final on a 3 degree path (7998.7 ft, heading
159.71, pitch -3), and on the runway a quarter of the way along with the
camera 5 ft over the drawn runway (7724.7 ft, pitch 0).

| File | What it is |
|---|---|
| `final_1nm_dev.png`, `final_1nm_branch.png` | the full frames |
| `on_runway_25pct_dev.png`, `on_runway_25pct_branch.png` | the full frames |
| `final_1nm_crop_x6.png` | the runway area, before over after, nearest-neighbour x6 |
| `on_runway_25pct_crop_x3.png` | the left horizon beside the runway, before over after, x3 |
| `*_changed_pixels.png` | white where the two frames differ |

The changed pixels sit around the runway only (18,010 on final, 46,771 on
the runway, out of 2,073,600): terrain away from runways is byte-identical
to `dev`. The difference is small in a still frame because overlays paint
over the terrain whatever its height; the float shows as the ground beside
the runway sitting low against it. The measurement is the probe
(`tools/svs_runway_probe.py`), not these pictures.

## Commands

On the bench, one clone per tree under `~/bench-scratch/aer9186/` (`dev`,
`pyEfis` = the branch), the bench lock held:

```sh
export DISPLAY=:0 QT_QPA_PLATFORM=xcb          # Pi 5: QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0
T=/data/makerplane-data/terrain/tiles
N=/data/makerplane-data/navdata/current/airports.sqlite
for tag in dev branch dev branch; do
  tree=dev; [ $tag = branch ] && tree=pyEfis
  PYTHONPATH=$PWD/$tree/src python -u capture.py --out out --tag $tag \
      --tiles $T --nasr $N --frames 300
done
```

The crops and masks were cut from the `out/` frames with PIL (crop boxes
x 860-1060, y 470-560 and x 0-640, y 500-580).

## Timing (`capture.py`, two runs each, interleaved)

The live pyEfis was running on both benches. "Terrain pass" is the frame
with the overlays switched off, wall time with `glFinish` (neither driver
gave a `GL_TIME_ELAPSED` query through PyOpenGL here).

| Bench | Pose | Terrain pass, dev, ms | Terrain pass, branch, ms |
|---|---|---|---|
| Pi 5 (V3D 7.1, wayland) | 1 NM final | 41.2, 40.9 | 41.5, 41.5 |
| Pi 5 | on the runway | 39.9, 39.8 | 40.2, 40.2 |
| Beelink N150 (ADL-N, X11) | 1 NM final | 9.4, 14.2 | 13.5, 12.7 |
| Beelink | on the runway | 12.0, 13.1 | 12.7, 12.5 |

Medians of 200 frames (Pi) and 300 (Beelink), at d72c4467. The Pi pays
about 0.4 ms (1 %) at 1920x1080 in both runs. The Beelink's run-to-run
spread (up to 5 ms, live display on the same GPU) is larger than any
difference. The first build (rings 0 to 2, 77447cc8) measured +0.5 ms on
the Pi the same way.

The patch build is not changed by SVSRWY1 (`_build_patch` is untouched; the
runway planes are computed once per 0.01 degree of movement, from at most a
few dozen runways). Measured anyway, median of 5 with tiles cached: Pi 5
103.9 / 103.5 ms on `dev`, 104.4 / 103.5 ms on the branch; Beelink 60.6 /
60.0 ms on `dev`, 60.2 / 60.4 ms on the branch.

`probe_beelink.txt` is `tools/svs_runway_probe.py` at d72c4467 on the
Beelink's installed packs (its first line is the revision).
