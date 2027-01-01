# FPLTAB1 bench frames (AER-8140, billmallard/pyEfis#878)

Beelink bench, 2026-12-15 about 07:50 UTC. pyEfis was staged on
`aer-8140/fpltab1-reveal-on-page` @ b71e5033. The panel was Bill's (config v81:
`screens/managed.yaml`, a PFD with a tab_section of Map / Flight Plan / Engine /
Radio / Autopilot / CAS / WX tabs). A live X-Plane feed was running, so airspeed and
altitude move between frames.

What each file shows:

- `before-map-tab.png`: the frame before each key, with the Map tab showing. One
  tile per key, at half scale.
- `after-each-key.png`: 3 s after each pulse, at half scale. Left to right, top to
  bottom: TSBTN144 FPL, 145 DIRECT TO, 146 PROC, 147 CATALOG, 148 ADD WPT (the
  Entry page) and 149 MENU. Each opens in the Flight Plan tab, and attitude, tapes
  and HSI stay on screen.
- `after-knob-turn.png`: the tab area only (x 1248-1920), at 0.6 scale, after two
  ENC3 detents. The orange focus ring moves on FPL, PROC, CATALOG and MENU. Direct
  To and ADD WPT spell an ident.
- `tsbtn144-fpl-full.png`: the full 1920x1080 frame after TSBTN144.

## How they were made

`run.sh` ran on the bench under the bench lock, as user `pyefis`:

```sh
flock -w 300 /tmp/pyefis-bench.lock sh ~/bench-scratch/aer8140/run.sh
```

For each key it taps the Map tab (`xdotool`), grabs a frame (`ffmpeg -f x11grab`,
which captures the GL layer on X11), and pulses `TSBTN1<n>` over the FIX bus with
`fixgwc`. A Tessera key takes the same path. The script then grabs again, writes
two ENC3 detents (the Knobster's knob key) and grabs once more. The sheets
are the raw frames tiled with PIL and captioned with the key, nothing else.
