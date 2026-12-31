# VNAV3: the approach service level and the vertical flag, rendered

Backlog item VNAV3 (pyEfis#619, board AER-9582). Pictures for Bill's look:
the engine's approach service level (`FPLAPRLVL`) under the HSI's GPS source
tab and on the `nav_status` chip, and the glidepath scale under the engine's
vertical flag (`FPLVFLGC`).

No flight plan engine ran. The keys were set by hand, as the issue allows for
LPV until VNAV2c (fix-gateway#664) lands: `GSI`/`GSV` are written as
compute's `GPSSRC`/`NAVSRC` selects would route `FPLGSI`/`FPLGSV` with the
internal plan selected. Values per moment are in `feed.py` (`SCENES`) and
`render_chip.py` (`MOMENTS`).

## The HSI: `vnav3_hsi_sheet_2x.png`

The HSI cropped from each whole-PFD grab (`pfd_<moment>.png`, x 455-800,
y 640-1045), enlarged 2x nearest-neighbour. Moments: LPV armed, LPV active,
LNAV/VNAV active, LNAV+V active, LPV held with a vertical flag (cause 4, VPL
over VAL), and LNAV with no vertical data (`FPLVMODE` empty, `GSV` 0).

## The whole PFD: `pfd_<moment>.png`

The Beelink's served PFD (`screens/managed.yaml`, copied read-only from the
bench on 2026-12-31) at 1920 x 1080. Run in the agent container, offscreen,
against a private fix-gateway (netfix only, its own port, fix-gateway `dev`
database), fed by `feed.py`. The bench's own gateway and display were not
touched.

What differs from the bench's glass:

- **No synthetic vision.** The scratch copy sets `svs_enabled: false`, and
  `wrap.py` gives the attitude a raster viewport (offscreen Qt has no OpenGL).
- **The fonts are this container's** (B612 bundled; DejaVu Sans stands in
  for DejaVu Sans Condensed).
- **No sensors, navdata or engine**: other instruments show what a bus with
  only these keys gives them. The HSI's HDG box reads 360 because no
  `HEADBUG` was fed.

```sh
python3 -m fixgw.server --config-file gw.yaml   # netfix on 3710; database from a fix-gateway dev checkout
# scratch copy of the bench config: FixPort 3710, screenWidth/Height 1920/1080,
# screenFullSize False, AuralEnabled false, svs_enabled false
BCFG=<scratch config> QT_QPA_PLATFORM=offscreen PYTHONPATH=src sh run.sh lpv
#   lpv_armed | lpv | lnav_vnav | lnav_plus_v | lpv_flagged | lnav_no_vert
python3 sheet.py . <a .ttf font>
```

The map's vertical scale in `pfd_lpv_flagged.png` (right edge of the map)
shows the same GS flag as the HSI.

## The chip: `vnav3_chip_sheet.png`, `vnav3_chip_sheet_2x.png`

The `nav_status` widget's own paint at 900 x 40 px in B612, one row per
moment (the 2x is nearest-neighbour). The chip is on the flight-plan screen,
not on the bench's served PFD.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src CHIP_FIX_PORT=<a fix-gateway port> \
    python3 docs/images/vnav3/render_chip.py docs/images/vnav3
```
