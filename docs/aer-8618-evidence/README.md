# RND1a evidence: round 480x480 gauges as a second pyEfis process

Every file here is produced by a script in this directory.

## Offscreen renders (layout and fit)

`offscreen_{att,hsi,eng}_masked.png`, `offscreen_sheet.png`: each round config
loaded the way `pyefis.main` loads it, built at 480x480 on the test mock bus
(every key auto-defined by `tools/render_instrument.py`), then masked to the
inscribed circle. Rendered on the Beelink for its real fonts:

```sh
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_att.yaml
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_hsi.yaml
QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT round_eng.yaml
```

One config per process: a second `gui.initialize` in one process leaves the
first window's widgets behind. The attitude is a GL widget, which an offscreen
grab cannot draw, so the ATT render is blank there; the bench frames show it.
The RPM value reads 100 because the mock bus gives every key a 0-100 range.

## Bench run (Beelink, X11)

`measure.sh` runs as the `sim_follow.py` start hook (`session.sh start`)
during an X-Plane session, from a scratch copy of this branch
(`~/bench-scratch/aer8618/repo`) and a copy of the bench's live config tree
with the round files added (`~/bench-scratch/aer8618/cfg`). It never restarts
or touches the live pyEfis. In order:

1. Waits 120 s for X-Plane data, then samples the main pyEfis and Xorg alone
   for 60 s (`sample.py`: CPU from `/proc/<pid>/stat`, GPU render-engine busy
   time from the i915 DRM fdinfo).
2. Starts the three round gauges through `paint_probe.py` (the `pyefis` entry
   point plus a paint-event counter, one JSON line every 10 s) at
   `-geometry 480x480+1440+0` (ATT), `+1440+600` (HSI) and `+960+600` (ENG).
3. Grabs the X screen with `ffmpeg -f x11grab` 6 s after the start (`boot.png`),
   waits 60 s, samples all five processes for 120 s, then grabs `live_1..3.png`
   10 s apart, reading the bus beside each grab (`bus.log`).
4. Stops the gauges, samples the main display alone for 60 s again, and grabs
   `after.png`.

The round windows sit on top of part of the main display, because the bench
has one monitor. The main pyEfis process itself is not restarted or
reconfigured.
