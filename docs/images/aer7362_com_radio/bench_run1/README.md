# com_radio on the X-Plane sim bench (pyEfis #750)

Sim-bench session `4761a5c7bce7`, 2026-12-06 05:00-05:17 UTC, Beelink bench
(X11, 1920x1080), pyEfis at `2481eb1f` staged with `bench-deploy.sh --ref`,
X-Plane as COM1 and COM2 through fix-gateway's X-Plane COM adapter. The
RADIO screen was replaced for the session by `radio.yaml` (two `com_radio`
instruments) and put back afterwards; `bench-deploy.sh --restore` returned
the bench to `dev`.

Every check is judged on X-Plane's reported frequencies (`COMACTFREQn`,
`COMSTDFREQn`) on the bus, never on what the glass shows.

| Case | Input | Result | |
|---|---|---|---|
| A | click on COM1 standby (429,326) | the knob goes to COM1 standby (frame `A.png`, focus ring) | |
| B1 | 1 inner detent (ENC3) | 125.950 -> 125.975 | pass |
| B2 | 1 outer detent (ENC4) | 125.975 -> 126.975 | pass |
| C | 30 inner detents in 0.307 s | 126.725, 30 channels on, wrapped inside the MHz; 4 requests, the last 126725 | pass |
| D | click on COM1's flip-flop (853,236) | `1 SWAP`; X-Plane swapped 53 ms after the command; the knob stays on standby | pass |
| E | knob push (BTN3) | `2 SWAP`; swapped back | pass |
| F | click on COM2's flip-flop (853,804) | `COMCMD2` `1 SWAP`; COM2 swapped 60 ms later, COM1 unchanged | pass |
| G | `sim/radios/actv_com1_coarse_up` sent straight to X-Plane (CMND) | COM1 active 118.850 -> 119.850 on the bus 27 ms later, and on the glass (`G.png`) | pass |

The TX and RX lamps are dashed (stale) in every frame: X-Plane has no COM
transmit or receive state, so the adapter never writes those keys. The
volume reads `XX` for the same reason (`COMRXVOL1` is never written);
squelch is a `tol 0` key at its initial 0. The names are blank: X-Plane
names nothing, and the adapter writes an empty name for an unnamed tune.

In `steps.jsonl` a click's own timestamp comes after the swap it caused:
`xdotool` returns only after the click is delivered, by which time the
radio has already answered. `bus.jsonl.gz` holds every value of the keys
in `tess6c.py`'s `KEYS`, with times, for the order of events.

Files: `tess6c.py` (the sequencer, on the bench during the session),
`session.sh` (start and stop hooks run by the sim-bench follower),
`radio.yaml` (the session's screen), `profile.yaml` (the sim-bench
profile), `steps.jsonl` and `session.log` (the run's own record),
`frames/` (x11grab of the full screen at each check).

To repeat: submit `profile.yaml` to the sim bench, copy `session.sh`,
`tess6c.py`, `radio.yaml` and `bench-deploy.sh` (maos-workspace
`makerplane/processes/paperclip/scripts/`) to a directory on the Beelink, and
run the sim-bench follower there with `--on-start "sh session.sh start"`
and `--on-end "sh session.sh stop"`. `DRY=1 sh session.sh start` rehearses
the hooks without the sim.
