# APTGT2 sim evidence: X-Plane's autopilot follows VSSEL set on the trend tape's box

xplane-bench session `4b389655db28`, 2026-12-18 10:27-10:44 UTC, SR22, `profile.yaml`
(V27 from HENER at 7000 ft, 900 s cap; it ended on the cap, no guard tripped). The
Beelink ran pyEfis `aer-8362/vsi-vssel-box` @ b3563f58 (staged by the hook's
`bench-deploy.sh --ref`, restored to `dev` at the end) and fix-gateway `dev` @ 638ac769
(AFC9). Its live PFD's VS tape is `altimeter_trend_tape`.

`vsfollow.py` (run by `session.sh start` under `sim_follow.py`) waited for the driver to
couple its autopilot, raised ALT SEL 3000 ft out of the way, and pressed VS on the live
bus (one `APCMD` line, `"<seq> VS"`). It then drove the box as a pilot would: the Tessera
VS SEL key (`TSBTN142`) for the knob, a push (`BTN3`) to sync, inner +5 (+500 fpm),
outer -2 (-500 fpm), inner +5 (0). Then it put ALT SEL back and pressed ALT. Bus values
at 2 Hz are in `bus.jsonl`, the steps in `steps.jsonl`.

X-Plane's own truth log (`vs_fpm`, fetched with `sim-session.sh fetch`), aligned to the
bench clock by matching it to the gateway's VS (offset 22.75 s after session start, mean
difference 77 fpm over 170 samples), averaged over the settled part of each phase
(`truth_summary.txt`):

| phase | VSSEL | X-Plane VS mean (min / max) | altitude | `alt_status` |
|---|---|---|---|---|
| ALT hold before | - | -7 (-44 / 27) | 6965 -> 6961 | 2 |
| VS | +500 | +496 (492 / 509) | 7024 -> 7470 | 1 |
| VS | -500 | -504 (-554 / -404) | 7438 -> 6994 | 1 |
| VS | 0 | +21 (-43 / 77) | 6962 -> 6970 | 1 |
| ALT hold after | - | +2 (-29 / 36) | 6971 -> 6972 | 2 |

- `vs_follow_strip.png`: the box and the VSI readout (3x nearest neighbour,
  x 1110-1200, y 125-315) and the FMA (x 380-980, y 8-58) at each step, labelled with
  the bus VSSEL, VS and APVERT at that moment.
- `pfd_vs_plus500.png`: the whole screen 15 s into the +500 phase.

An earlier session the same night (`1c116d89a31f`) did not test this: its hook pressed
VS before the driver had coupled, and as a bare verb, which the AFC9 gateway refuses.
X-Plane stayed in ALT hold throughout, so that run says nothing either way.
