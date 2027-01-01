# APTGT2 bench evidence: the trend tape's VSSEL box on the Beelink PFD

The Beelink (X11, 1920 x 1080), its live PFD (`screens/managed.yaml`, whose VS tape is
`altimeter_trend_tape`, options untouched so `vs_box` and `touch_edit` are at their
defaults), pyEfis staged on `aer-8362/vsi-vssel-box` @ a53d4993 with
`bench-deploy.sh --ref`, 2026-12-18 about 02:35 UTC. No sim was running, so VS and the
other air-data keys are failed (the red X): that is also why the push below writes nothing.

- `touch_and_tessera.png`: 3x nearest neighbour crops of the box, x 1110-1200,
  y 125-215, one per step. The labels give each step and the VSSEL the gateway read back
  after it (`fixgwc read VSSEL`).
- `pfd_tessera_focus.png`: the whole screen after the TSBTN142 pulse. The focus ring is
  on the trend tape's box, and the right panel still shows the Map tab, so the
  `focus: VSSEL` action went to the box, not to the autopilot panel on its tab.

The steps (`drive.sh`, run on the bench under `flock /tmp/pyefis-bench.lock`):

| step | input | VSSEL read back |
|---|---|---|
| start | `write VSSEL 500` | 500 |
| touch | `xdotool mousemove 1153 153 click 1` | 500, focus ring |
| inner +2 | `write ENC3 2`, then 0 | 700 |
| outer -1 | `write ENC4 -1`, then 0 | 200 |
| push | `write BTN3 true`, then false | 200 (VS failed: no sync, as designed) |
| touch away | click at 600,700, wait 11 s | 200, ring gone |
| inner +1 (control) | `write ENC3 1`, then 0 | 200: the knob edits nothing once focus is gone |
| Tessera VS SEL | `write TSBTN142 true`, then false | 200, focus ring |
| inner -3 | `write ENC3 -3`, then 0 | -100 |
| outer +1 | `write ENC4 1`, then 0 | 400 |

`TSBTN142` is what the Tessera's VS SEL key writes; the pulse stands in for a finger on
the key. VSSEL was written back to 0 at the end.
