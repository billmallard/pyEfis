# GOMISS4: the leg line, rendered

Backlog item GOMISS4 (pyEfis#1157, board AER-9465). Pictures of the real
`leg_line` widget for Bill's look. The moments are GOMISS1's KTRI RNAV (GPS)
RWY 9 missed (`docs/going_missed_spike.md` section 3), coded as the bench's
pack codes it: `TF RW09` (the MAP), `CA 096 +2000`, `DF BOYVA +4600 turn R`,
`HM BOYVA`.

## The line alone: `leg_line_sheet.png`, `leg_line_sheet_2x.png`

The widget's own `paintEvent`, at the Beelink PFD's strip size (691 x 39 px:
72 of 200 columns at 1920 px, 4 of 110 rows at 1080 px) and at 400 px, in the
bundled B612 font. `_2x` is the same, enlarged 2x nearest-neighbour.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src LEG_FIX_PORT=<a fix-gateway port> \
    python3 docs/images/gomiss4/render_leg_line.py docs/images/gomiss4
```

pyavtools waits for a gateway to answer before keys can be defined; every key
is defined and set locally and nothing is written to it.

## The whole PFD: `pfd_<moment>.png`

The Beelink's served PFD (`screens/managed.yaml`, copied read-only from the
bench on 2026-12-30) at 1920 x 1080, with one instrument added: the leg line
at row 7, column 30, 4 rows by 72 columns, under the mode strip, in B612.
Run here (the agent container), offscreen, against a private fix-gateway
(netfix only, no engine, its own port), fed by `feed.py` with the route and
the engine and autopilot keys of each moment. The bench's own gateway and
display were not touched.

What differs from the bench's glass:

- **No synthetic vision.** Offscreen Qt has no OpenGL. The scratch copy sets
  SVS off, and the grab harness (`wrap.py`) gives the attitude a raster
  viewport, so the attitude draws as plain sky and ground.
- **The fonts are this container's** (B612 bundled; DejaVu Sans for any
  widget asking for DejaVu Sans Condensed, which is not installed here).
- **No sensors, no navdata, no engine:** the map, the HSI's flags and the
  annunciators show what a bus with only these keys gives them.

```sh
# a private gateway: database only, netfix on its own port
python3 -m fixgw.server --config-file gw.yaml          # gw.yaml: netfix, port 3700
# the copy of the bench config: FixPort 3700, 1920x1080 window, aural off,
# SVS off, the leg_line instrument added under ap_annunciator
sh run.sh final      # final | map | climb | turn | hold
```

`run.sh`, `feed.py`, `wrap.py` and `gw.yaml` are in this directory.
`strip_<moment>_2x.png` is each grab's mode strip and leg line (x 280-990,
y 0-115), enlarged 2x nearest-neighbour.

The moments: `final` (on the leg to RW09, the MAP), `map` (suspended at
the MAP, NAV dropped to ROL as today), `climb` (Fly the missed from below
2,000 ft), `turn` (the right turn direct BOYVA, as m1 flew it), `hold`.
