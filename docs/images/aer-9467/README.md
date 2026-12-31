# RENDER1 (AER-9467) images

- `pi5-captures.png`, `beelink-captures.png`: each stack's own framebuffer grab of the spike HSI at t = 3 s, 1:1,
  with dev's real HSI at the same state. Made by
  `python3 tools/render1/compare.py <cap dir> <sheet> --cols 5` from `cap/` in `docs/perf/render1/raw-*.tgz`
  (captures: `bench.py --backend B --layout one --capture X.png --at 3.0`, run by `pi.sh`/`bl.sh`).
- `pi5-screen-*.png`, `pi5-screen-row.png`: `grim -o HDMI-A-2` on the Pi while each stack ran
  (`tools/render1/verify-pi.sh`), cropped to the window at (744, 388, 432x425). RGB565; different moments of the turn.
