# NAVCRS1 on the Beelink bench (X11), 2026-12-26

pyEfis `aer-8978/navcrs1-radio-course` @ 7ceab78e, staged with
`bench-deploy.sh --ref aer-8978/navcrs1-radio-course --owner AVIONICS --issue AER-8978`,
fix-gateway `dev`. The live panel (`screens/managed.yaml`): the PFD's HSI, and
the Radio tab with `nav_radio` NAV1 and NAV2. X-Plane was off, so frequencies
and heading show their fail looks; the course keys are pilot settings and
work without it.

`sequence.png`: each step's HSI readout (left) and the two radios (right),
cropped from 1920x1080 SIGUSR1 grabs at 1:1. `C_nav1_push_077.png` and
`F_hsi_vloc2.png` are two of the full frames.

| Step | Input | Bus after (netfix `@r`) |
|---|---|---|
| 1 | `NAVSRC` 0 (HSI on VLOC1), `NAV1CRS` = `NAV2CRS` = 0 | `COURSE` 0, both radios and the HSI read 360 |
| 2 | tap NAV1 CRS, 5 inner detents (wheel), 4 outer (horizontal wheel, +10 each) | `NAV1CRS` 45, `COURSE` 45 |
| 3 | `VOR1BRG` 77.4 written, push (middle button) | `NAV1CRS` 77, `COURSE` 77 |
| 4 | tap NAV2 CRS, 20 outer | `NAV2CRS` 200, `COURSE` still 77 |
| 5 | `NAVSRC` 2 (GPS) | `COURSE` failed (no GPS course with X-Plane off), HSI CRS dashed; radios keep 077 / 200 |
| 6 | `NAVSRC` 1 (VLOC2) | `COURSE` 200, HSI CRS 200 |

Afterwards `NAVSRC`, `NAV1CRS` and `NAV2CRS` were written back to the values
read before the run (2, 0, 0).

Driven by `bench_drive.py` (netfix read/write, `xdotool` tap and wheel, and the
SIGUSR1 grab sent to the pyEfis python process, not the unit's MainPID, which
is xinit), copied to the bench and run under `flock /tmp/pyefis-bench.lock`:

    python3 aer8978_b.py tap=1488,12 w='NAVSRC;0,NAV1CRS;0,NAV2CRS;0,NAV1TYPE;1' grab=A_baseline_vloc1 \
      tap=1440,580 up=5 hleft=4 grab=B_nav1_045 w='VOR1BRG;77.4' push grab=C_nav1_push_077 \
      tap=1786,580 hleft=20 grab=D_nav2_200_hsi_vloc1 w='NAVSRC;2' grab=E_hsi_gps \
      w='NAVSRC;1' grab=F_hsi_vloc2 w='NAVSRC;2,NAV1CRS;0,NAV2CRS;0'

The whole sequence runs in one call: the course lets go of the knob at the
edit timeout, so a push sent in a later call lands on nothing.
