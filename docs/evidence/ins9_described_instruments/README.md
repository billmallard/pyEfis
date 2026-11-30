# INS9: the worked example on the Beelink (AER-6958)

The study's worked example (`conformance/instrument_description/valid/oil_pressure_dial.yaml`)
and the fuel bar (`valid/horizontal_bar.yaml`) loaded from a config directory's
`instruments/` folder by pyEfis itself, next to the shipped `horizontal_bar_gauge` on the same
key, captured live and with the key bad, failed and old.

## Where and how

- **Box:** the Beelink bench (Intel N100, Ubuntu), 2026-11-29 22:17-22:20 UTC, its own
  `~/pyefis-venv` (PyQt6, pyavtools, fix-gateway).
- **Code:** this branch at `9ef3ed5d`. The frames are unchanged by the later commits on the
  branch (the FHA wording and these files).
- **A private stack, not the kiosk.** The bench glass was staged for another review
  (AER-6954), so these ran beside it: `setup.sh` clones the branch into
  `~/bench-scratch/aer6958`, copies the live pyEfis and fix-gateway configs, moves netfix to
  `127.0.0.1:3493` with every source plugin off, and adds `instruments/` plus a screen
  (`screens/ins9.yaml`). `stack.sh up` starts Xvfb `:93`, that gateway and pyEfis's real
  `main()`; `feed.py` writes the keys every 0.2 s; `stack.sh grab` takes the frame with
  ffmpeg `x11grab`. The kiosk, `fixgw.service` and the staged checkout were not touched:
  afterwards both units still showed `NRestarts=0` and their 22:10 start times.
- **What this does not show:** the frames are the Beelink's software stack on a private X
  display, not its HDMI scanout. The widget is QPainter only (no GL), so the X image is the
  drawing.

The pyEfis log of the run had:

```
pyefis.screens.instrument_table - loading instrument descriptions from .../pcfg/instruments
pyefis.instruments.described.loader - ... horizontal_bar.yaml: registered user.fuel_bar
pyefis.instruments.described.loader - ... oil_pressure_dial.yaml: registered user.oil_press_dial
```

and no traceback or `cannot draw` line.

## The frames

Client flags on netfix are `abfs` (annunciate, bad, fail, secondary fail). A client cannot
write `old`: it comes from the key's time-to-live, so the old frame stops the feed and waits.

| File | `OILP1` written | Described dial | Shipped bar, same key |
|---|---|---|---|
| `beelink_1_live.png` | 62, `0000` | white pointer and `062` in the green | white indicator, `62.0` |
| `beelink_2_bad.png` | 62, `0100` | pointer and `062` amber, last value kept | everything grey |
| `beelink_4_highwarn.png` | 95, `0000` | `095` amber (past the bench's `highWarn`) | `95.0` yellow |
| `beelink_5_fail.png` | 62, `0010` | pointer gone, red `XXX`, `OFF` flag, bands dimmed | grey, `XXX` dark red |
| `beelink_6_old.png` | feed stopped 8 s | as fail; the fuel bar (also stopped) shows red `XXX` | grey, last value |

An annunciate frame was taken and is left out: the gateway's annunciate plugin owns that flag,
and it cleared the client's write (read back `00000`), so the frame showed the live look.
Annunciate is covered by the corpus cases and the parity test instead.

`offscreen_oil_live_fail_bad_invalid.png` is `tools/render_description.py` on the same file
(live, fail, bad) and on `invalid/b6_literal_orange.yaml`, which draws the
`INVALID INSTRUMENT` placeholder with its type and rule.

## Reproduce

```bash
scp setup.sh stack.sh feed.py pyefis@<beelink>:bench-scratch/aer6958/
ssh pyefis@<beelink> 'S=~/bench-scratch/aer6958; sh $S/setup.sh; sh $S/stack.sh up; sleep 25
  P=~/pyefis-venv/bin/python
  $P $S/feed.py 6 OILP1=62:0000 FUELQ1=18.5:0000 & sleep 4; sh $S/stack.sh grab 1_live; wait
  $P $S/feed.py 6 OILP1=62:0010 FUELQ1=18.5:0000 & sleep 4; sh $S/stack.sh grab 5_fail; wait
  sh $S/stack.sh down'

QT_QPA_PLATFORM=offscreen PYTHONPATH=src python tools/render_description.py \
    conformance/instrument_description/valid/oil_pressure_dial.yaml --value 62 --flags fail -o fail.png
```
