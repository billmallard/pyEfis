# FOCUS1 (AER-8360): VS SEL / IAS SEL bring up the autopilot tab

Beelink bench (X11, 1920x1080), live config `screens/managed.yaml`: the PFD's
right pane is a tab_section (Map, Flight Plan, Engine, Radio, Autopilot, CAS,
WX) and the autopilot panel is the only value on the screen that edits VSSEL
and IASSEL. X-Plane was off, so the PFD shows its failed-data flags.

The Tessera keys were driven the way the Tessera writes them: `TSBTN142`
(VS SEL) and `TSBTN143` (IAS SEL) pulsed 1 then 0 on fix-gateway's netfix
port, and one knob detent written to `ENC3` (the screen's encoder). Frames are
`ffmpeg -f x11grab` grabs of the live display; the PNGs here are the right
pane, cropped 1:1 (x 1248-1920, y 0-540).

| file | what it shows |
|------|---------------|
| `before_start_full.png` | full frame before the run: PFD up, Map tab showing |
| `before_vs_sel.png` | dev e8a98f28, after VS SEL + 1 detent: still Map, VSSEL stayed 0 |
| `after_vs_sel.png` | branch 9d18a669, after VS SEL + 1 detent: Autopilot tab, VS box focused, +100 |
| `after_ias_sel.png` | then IAS SEL + 1 detent: IAS box focused, IASSEL 0 -> 2 |
| `before_after.png` | the three crops side by side, left to right |

Read back over netfix in the same runs: dev VSSEL 0 -> 0, IASSEL 0.0 -> 0.0;
branch VSSEL 0 -> 100, IASSEL 0.0 -> 2.0. Control on dev: ALT SEL
(`TSBTN141`) + 1 detent moved ALTSEL 3000 -> 3100, so the pulses and the
knob reached pyEfis. Every value was written back afterwards.

Regenerate (on the bench, pyEfis running on the PFD, Map tab showing):

```sh
scp nf.py pyefis@<beelink>:bench-scratch/aer8360_nf.py
scp run.sh pyefis@<beelink>:bench-scratch/aer8360_run.sh
ssh pyefis@<beelink> 'flock -w 900 /tmp/pyefis-bench.lock ~/bench-scratch/aer8360_run.sh <tag>'
# frames: ~/bench-scratch/aer8360/<tag>-*.png
```
