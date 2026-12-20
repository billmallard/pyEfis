# SVSSUN1 renders: fixed light vs the real sun (AER-8174)

Evidence for `docs/svs_sun_lighting.md`. One sheet per preview scene, left to
right: fixed light, morning, noon, late afternoon, dusk. Each panel is an
800x600 frame scaled to 400x300.

## How they were made

On the Beelink (X11, Intel ADL-N), in a throwaway clone of the branch, with the
bench venv and `/data/makerplane-data`. Nothing on the live checkout or the
running pyEfis was touched. Frames were rendered at commit `b0a77d6`; every
sidecar recorded `pyefis_rev: b0a77d6` and `capture_mode: offscreen`.

1. `times.txt` holds the UTC instants: for each scene on 2026-12-15, the sun
   rising through 10 deg, the highest sun, setting through 10 deg, and setting
   through 2 deg. They were computed with `sun_position.sun_az_el` at 1-minute
   steps; columns are scene, label, UTC, azimuth, elevation.
2. `render.sh` (run on the bench as
   `flock -w 900 /tmp/pyefis-bench.lock sh render.sh`, with `times.txt` copied
   to `~/aer8174-times.txt`) clones the branch and runs `tools/svs_capture.py
   --offscreen --terrain-only --range 15` once per scene with the fixed light
   and once per instant with `--sun-utc`. All 20 captures exit 0.
3. `python3 compose.py <frames-dir>` (beside `times.txt`) writes the sheets and
   prints the measurement table. It reproduces the committed sheets byte for
   byte from the frames.

The default-unchanged check, after merging SVSNIGHT1: the coastal pose with
`sun_lighting` off, from this branch at `c8a91c0` and from `dev` at `b00bb3c`,
on the Beelink. With the day palette both hash to sha256
`a580621a4801e865dab90af1f78ed01642540a01b594a8d89ec060479ac4561d`. With
`--scene-palette night --dim 30` both hash to
`6914787aac0ad64c9eba78c693d30b1face676625ce264a1ad8183901c9927fa`. `dev`
rendered the day pose three times with the same hash, so the check is not
at the mercy of run-to-run noise.
(Before the merge, `b0a77d6` and `ed48de4` matched at `6c10a272...e632ee`.)

`night_sun_coastal.png`: the same night/dim 30 capture, `sun_lighting` off
(left) and with `--sun-utc 2026-12-15T19:54:25Z` (right), at `c8a91c0`.
Panels are scaled 0.5x.

The 20 full-size frames are not committed (4 MB); re-run `render.sh` for them.
