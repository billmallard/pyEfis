# SVSFOV2 bench evidence (AER-9257, pyEfis #1061)

Beelink bench (X11 kiosk, Intel ADL-N), 2026-12-28, pyEfis staged on
`aer-9257/svsfov2-30-default` with `bench-deploy.sh --ref`. Each frame is one
`ffmpeg -f x11grab` grab of the real glass (page flipping is off on this bench,
so the X root image matches the panel).

Bill's live panel was copied three times (`~/makerplane/pyefis/config` is only
read, never edited). In each copy the `virtual_vfr` block of the screen
`SCREEN_PFD` names (`screens/managed.yaml`) had `pitchDegreesShown` and
`visiblePitchAngle` removed, then:

| Frame | `pitchDegreesShown` |
|---|---|
| `pfd-unset.png` | not set (the new default) |
| `pfd-30.png` | 30 |
| `pfd-50.png` | 50 (the old default) |

Pose, held on the live gateway at 10 Hz by `bench/feed.py`: level at 1500 ft MSL
over KSBA, heading 020 toward the Santa Ynez range. Horizon position 63, as on
Bill's panel.

`strip_unset_30_50.png` is the attitude panel (left 1248 px) of the three,
half scale, in that order.

Result: the unset and explicit-30 attitude panels are pixel-identical (mean
absolute difference 0.0 over 1248x1080). The 50 panel differs in 17.5% of its
pixels: the ladder is compressed and the ridge is drawn at 60% of its height.

Reproduce (from this directory, on the bench):

    scp bench/*.{py,sh} pyefis@10.110.10.241:bench-scratch/aer9257/
    ssh pyefis@10.110.10.241 'flock -w 900 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer9257/ab.sh'

`ab.sh` stops `pyefis.service`, shows each copy with a scratch kiosk
(`bench/kiosk.sh`, the bench's own launch minus the configurator pull,
`AuralEnabled: false`), grabs one frame after 60 s, then starts the service
again.
