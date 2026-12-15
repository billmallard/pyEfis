# MAPORIENT2 bench frames (AER-8173)

Beelink (X11), 2026-12-15, configurator panel as configured: the map tab is
`nd_mode: expanded`, `orientation: north_up`, `orientation_key: MAPORIENT`
(the active `screens/managed.yaml`). There is no `nd_mode_key`, so the
configured mode is the screen's `nd_mode`. Position is stale (NO POS, X-Plane
off), so the track symbols draw grey; TRK 022 MAG, about 034 true.

- `b0.png` 15:59:04Z: MAPORIENT 1 (seeded by the screen's north_up). The CTR
  rose and the map are north up, and the lubber sits on the rose at the track.
- `b1.png` 16:00:08Z: after one Tessera ORIENT press (`AD_PRESS 15`). MAPORIENT
  is 0, and the configured EXPANDED arc is back, track up.
- `b2.png` 16:00:13Z: after a second press. MAPORIENT is 1, north up again.
- `maporient2_strip.png`: the map tab of b0, b1 and b2 side by side.
- `north_up_rose_top_x3.png`: the top of the rose in b0, at 3x nearest-neighbour.

Code: pyEfis `aer-8173/maporient2` @ a34eca6d. The b0 process started at
15:58:32Z and the b1/b2 process at 15:59:25Z. Both were before another session
switched the pyEfis checkout at 16:00:15Z. The frames also prove their own
source: no other build draws CTR north up over an `expanded` map. fix-gateway
was `dev` for b0 and the TESSND1 staging (`aer-8180/tessnd1`) for b1/b2; the
ORIENT key and MAPORIENT are the same on both.

How (bench `~/bench-scratch/aer8173/s.sh`, here as `session.sh`, each step
under `flock /tmp/pyefis-bench.lock`):

    bench-deploy.sh --ref aer-8173/maporient2 --owner AVIONICS --issue AER-8173
    sh s.sh setup     # back up connections/tessera.yaml, put MAP first on the rail
    sh s.sh restart && sh s.sh state && sh s.sh grab b0
    sh s.sh press; sh s.sh grab b1; sh s.sh press; sh s.sh grab b2
    sh s.sh restore   # rail back from the backup (cmp clean), then restart fixgw

Each frame is an `ffmpeg -f x11grab` of display :0 at 1920x1080. The strip
crops x 1258-1920 and y 0-1045 from each frame.
