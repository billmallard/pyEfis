# NANDISP1 on the bench (AER-8619, pyEfis#943)

Frames from the Beelink bench, 2026-12-21: the served PFD screen
(`screens/managed.yaml`, from a copy of the bench's own config, with its fonts and
Python environment), built by pyEfis on the Qt **offscreen** platform at 1920x1080 and grabbed with
SIGUSR1. They are not photographs of the kiosk, which a sibling run held at the time. The
attitude panel is blank because the offscreen grab has no GL context (expected; it is not a
fault). Only the left 1248 px, the PFD, are kept.

The bench's own fix-gateway now refuses a NaN (NANKEY1, fix-gateway#645), so these frames use
a **private gateway** from the commit before it (`904f5b1a`, netfix only, port 3591), as the
item's definition of done allows. `feed.py` keeps the PFD keys live and writes `nan` through
netfix `@w` to the keys named in `override`, flags clean.

| Frame | What was on the bus |
|---|---|
| `pye-1-finite.png` | IAS 110, ALT 4500, HEAD 90, the rest finite |
| `pye-2-nan.png` | IAS, ALT and HEAD `nan`, flags clean, 5 s after the write |
| `pye-3-restart-on-nan.png` | pyEfis killed and started again while the NaN was held, 45 s after start |
| `pye-4-finite-again.png` | the override removed: the numbers back |

`bench_sheet.png` puts the four side by side at half size.

**This branch, at `1dbc1228`:** the process stayed up in every frame and its log has no
conversion error. On NaN the airspeed and altimeter tapes show the failed-tape X with the
readout's XXX, the TAS box dashes, and the HSI raises its HDG flag with a red XXX in the MAG
readout. The restart comes up the same way, and the numbers return with the override removed.

**`dev`, at `7bab7ab2`, the same procedure:** the finite frame was grabbed; after the NaN the
process produced no further frame; started again on the held NaN it exited at build with
`ValueError: cannot convert float NaN to integer` in
`NumericalDisplay/__init__.py:201` (`redraw`), from the altimeter tape's `resizeEvent`.

## Reproduce

On the bench, in `~/bench-scratch/aer8619` holding `fgw` (fix-gateway at `904f5b1a`), `pye`
(this branch) and `pye-dev` (a `dev` worktree), with the four scripts here copied in:

    sh gw.sh                      # private gateway on 3591
    setsid ~/pyefis-venv/bin/python feed.py > feed.log 2>&1 &
    sh cap.sh pye                 # or: sh cap.sh pye-dev

`cap.sh` writes `<tree>-<n>-<state>.png` and prints whether the process was alive at each
step. Stop the feeder and the gateway (`kill $(cat feed.pid gw.pid)`) when done.
