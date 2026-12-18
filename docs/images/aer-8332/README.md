# AER-8332 (BRF16): the disconnect alert by cause

pyEfis#797. The autopilot source now says why it disconnected (`APDISCSRC`,
fix-gateway APDISC1, #593). The mode strip draws a pilot disconnect as an amber
boxed `AP` that the source clears after about 5 s, and any other disconnect as
the red boxed `AP` held until acknowledged. The tone stays keyed off `APDISC`.

## `pi5/`: the two cells on the Pi 5's own glass

Grabbed with kmsgrab from the live eglfs scanout (V3D, 1920x1200), 2026-12-17
16:10 UTC, pyEfis `45e1b922` (this branch), fix-gateway `b8ad5ba4` (dev, with
APDISC1). The Pi is the hardware bench and runs no autopilot source and no
air-data sensor today, so `pi_capture.sh` wrote the autopilot keys over netfix
twice a second (they are not a recording of an autopilot), and the tapes show
their red X and the SVS its UNAVAIL message: that is the bench, not this
change.

- `pilot_full.png`, `auto_full.png`, `engaged_full.png`: whole frames.
- `*_strip.png`: the strip at 1:1.
- `ap_cells_4x.png`: the `AP` cell, 4x nearest-neighbour. Left `APDISCSRC`
  `PILOT`, right `AUTO`.

How it was taken:

1. Back up the live default screen and add the strip to it
   (`~/makerplane/pyefis/config/screens/managed.yaml`, the `MAP_CTL_TEST`
   screen): an `ap_annunciator` at row 0.5, column 30, 5 rows by 70 columns,
   right after the `virtual_vfr`.
2. `bench-deploy.sh --ref aer-8332/brf16-disc-by-cause --owner AVIONICS
   --issue AER-8332 --bench pi5` (it also pulled fix-gateway to dev and
   refreshed `database/autopilot.yaml`).
3. After 60 s, `sh pi_capture.sh` (eight frames per state, 0.25 s apart).
4. Put the screen file back (`cmp` against the backup), then
   `bench-deploy.sh --restore --owner AVIONICS --issue AER-8332 --bench pi5`.

## The sim-bench run: live X-Plane

`session.sh`, `gateway.py`, `drive.py`, `fake_xplane.py` and `profile.yaml`
are fix-gateway's APDISC1 harness (`doc/evidence/aer-8181-apdisc/` at
`0e4ca7e5`), copied, with two changes:

- `watch.py` (new) runs this branch's real `ap_annunciator` strip and the
  real CAS tone player, offscreen, on the private gateway through pyavtools.
  The tone player writes to a file sink paced like a sound card, so
  `tone.wav` is what the speaker would have played. It saves strip frames and
  logs, every 100 ms, what pyEfis read and drew (`strip.csv`) and each audio
  chunk (`tone.csv`).
- `drive.py` adds step D: the autopilot is failed again and, 10 s later,
  cleared by a tap on the pyEfis strip (`watch.py` calls
  `ModeAnnunciator.acknowledge()`, the tap's method).

`analyze.py <out> <pyefis-tree>` prints a row per alert: the cause and colour
pyEfis showed, how long it held, the disconnect tones heard whole, and how
soon after `APDISC` dropped the tone audio stopped.

```sh
# on the QNAP
B=bench-scratch/aer8332
git -C <fix-gateway> archive origin/dev src | ssh pyefis@10.110.10.241 "tar xf - -C $B/fgw"
git archive HEAD src | ssh pyefis@10.110.10.241 "tar xf - -C $B/pyefis"
scp docs/images/aer-8332/{gateway.py,drive.py,watch.py,analyze.py,session.sh} \
    <maos-workspace>/makerplane/processes/paperclip/scripts/sim_follow.py pyefis@10.110.10.241:$B/
sh sim-session.sh submit docs/images/aer-8332/profile.yaml AER-8332        # -> <sid>
ssh pyefis@10.110.10.241 "cd $B; setsid nohup python3 sim_follow.py --sid <sid> --dir . \
    --on-start 'sh session.sh start' --on-end 'sh session.sh stop' > follow.out 2>&1 < /dev/null &"
# afterwards, on the Beelink
~/pyefis-venv/bin/python analyze.py out pyefis

# a dry run instead, against the stand-in sim on the bench's loopback
(~/pyefis-venv/bin/python fake_xplane.py --port 49100 &); XP=127.0.0.1 XP_PORT=49100 sh session.sh start
```

The rehearsal against the stand-in sim on the Beelink (2026-12-17 16:05 UTC)
passed all 17 driver steps. It is not evidence of X-Plane's behaviour. Its
alerts, from `analyze.py`:

| # | APDISCSRC | cause read | cell | colour | held (s) | whole tones | last tone audio after the drop (s) | flush after the drop |
|---|---|---|---|---|---|---|---|---|
| 1 | PILOT | PILOT | caution | #ffaa00 | 5.0 | 4 | -0.01 | 0.00 |
| 2 | PILOT | PILOT | caution | #ffaa00 | 5.0 | 4 | 0.00 | 0.01 |
| 3 | AUTO | AUTO | warning | #ff0000 | 20.1 | 18 | 0.00 | 0.01 |
| 4 | AUTO | AUTO | warning | #ff0000 | 10.3 | 9 | -0.00 | 0.01 |

## `xplane/`: the live X-Plane run

Sim-bench session `c22b167675ef`, flown 2026-12-18 05:21:57 to 05:38:22 UTC,
with `sim_follow.py` on the Beelink starting `session.sh` at take-off. Private
gateway fix-gateway `b8ad5ba4` (dev, with APDISC1) on X-Plane at
10.110.10.167; pyEfis `ce3dae78` (this branch, before the AFC9 merge from
dev; the disconnect-by-cause code is unchanged by that merge). All 17 driver
steps passed (`drive.log`, `steps.jsonl`). Alerts, from `analyze.py`
(`alerts.md`):

| # | APDISCSRC | cause read | cell | colour | held (s) | whole tones | last tone audio after the drop (s) | flush after the drop |
|---|---|---|---|---|---|---|---|---|
| 1 | PILOT | PILOT | caution | #ffaa00 | 5.1 | 5 | 0.00 | 0.01 |
| 2 | PILOT | PILOT | caution | #ffaa00 | 5.1 | 5 | -0.00 | 0.01 |
| 3 | AUTO | AUTO | warning | #ff0000 | 20.2 | 18 | -0.00 | 0.01 |
| 4 | AUTO | AUTO | warning | #ff0000 | 10.1 | 9 | -0.00 | 0.01 |

1. `APCMD DISC` from the head while engaged: amber, cleared by the source.
2. The stick-switch stand-in (`BTN30`) while engaged: amber, cleared by the
   source.
3. X-Plane's autopilot failed (`rel_otto` 6): red, still latched 20 s later
   with nothing pressed, cleared by one `BTN30` press.
4. Failed again: red, held 10 s, cleared by a tap on the pyEfis strip.

- `frames/`: every strip frame `watch.py` saved (640x48, named
  `HHMMSS_<cell role>.png`, UTC). A frame where the strip draws nothing is
  light grey, the offscreen window background.
- `sequence_2x.png`: seven of them, 2x nearest-neighbour, captioned.
- `gateway.log`, `watch.log`, `session.log`: the bus every 10 s, what pyEfis
  drew, and the follower's start and stop. `watch.log`'s `tone:` field is the
  player's state at the moment of the log line and lags the bus by up to one
  100 ms poll; `tone.csv` (not committed, 150 kB) and `analyze.py` are the
  tone record.

`tone.wav` (13 MB) and the per-poll CSVs stay on the Beelink in
`~/bench-scratch/aer8332/out/`.
