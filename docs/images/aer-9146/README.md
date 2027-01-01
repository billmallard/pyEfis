# AER-9146 (TRIMIND1): the trim indicator, evidence

## `states.png`: every state, rendered

Each state of `bar_style: trim`, rendered in the sandbox with this branch's
widgets on black at the bench layout's sizes (pitch 96x353 px, roll and yaw
250x98 px). Fonts are DejaVu Sans, not the bench's DejaVu Sans Condensed.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/images/aer-9146/states.py states.png
```

## `held.png` and `released.png`: live X-Plane on the Beelink

xplane-bench session `8fc7ddcba7b2`, 2026-12-27 16:08-16:10 UTC, an
external-controller session (X-Plane's autopilot off) with the any-time pass
for the autopilot epic, pyEfis#651. `bench/profile.yaml` is the request.

The frames come from a scratch pyEfis on the Beelink: this branch's `src`
(`bench/setup.sh` writes nothing of the bench's and restarts nothing), on a
copy of the bench's live config with three trim gauges added to the PFD (pitch
at row 70 column 1, 36x10 cells; roll and yaw at rows 78 and 93, column 13,
10x26 cells), run offscreen at 1920x1080 against the bench's own fix-gateway
(staged then at fix-gateway `aer-9149/tessera-nav-crs`, which carries
TRIMSRC1's trim adapter). Each frame is a SIGUSR1 grab, and `bench/grab.sh`
read `TRIMP`, `TRIMR` and `TRIMY` from netfix at the same moment
(`bench/grab_log.txt`). The strips crop x 0-360, y 680-1060 of each frame at
1:1.

**The white is the offscreen SVS, not the panel.** Offscreen, the SVS (GL)
paints nothing, so the frame behind the gauges is white and the white names,
end labels and pointer fill vanish against it; the pointer shows as its black
outline. On the glass they sit over the terrain. `states.png` shows the
labels.

- **Held** (`bench/held.sh`): each trim dataref written by DREF. 0.6 on
  `elevator_trim` read `TRIMP` 60, pointer toward UP; -0.6 read -60, toward
  DN; 0.5 on `aileron_trim` read `TRIMR` 50, pointer right; -0.5 on
  `rudder_trim` read `TRIMY` -50, pointer left. Each was put back to 0, where
  it started.
- **Released** (`bench/released.sh`): X-Plane's own trim commands, sent every
  50 ms. 8 s of `pitch_trim_up` took `TRIMP` from 0 to 23.1 and the pointer
  up; 8 s of `pitch_trim_down` brought it back to 0.8; 5 s of
  `aileron_trim_right` took `TRIMR` to 13.3. With nobody flying, the session
  ended on the bench's pitch guard (-27 deg) during `rudder_trim_left`, and
  X-Plane stopped answering: the last frame has all three keys old, drawn as a
  red X with no pointer.

```sh
python3 docs/images/aer-9146/strip.py <shots> held.png "<frame>=<caption>,..."
```
