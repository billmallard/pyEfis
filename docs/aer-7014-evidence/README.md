# AER-7014 (ADF3): tuning X-Plane's ADF from pyEfis

The item's bench check: tuning from the map moves X-Plane's ADF to the same
station. This directory is the harness that checks it, and its output.

## What runs

Two processes on the Beelink, beside (not instead of) the bench's own stack:

- `gateway.py`: fix-gateway branch `aer-7014/adf3-mode-request` (its database,
  its `xplane` plugin with the ADF adapter on `udp_in` 49032, and a netfix
  server on `127.0.0.1:3491`). The bench's fixgw, config and checkouts are not
  touched, and nothing restarts.
- `drive.py`: this pyEfis branch, offscreen, on that bus. It reads X-Plane's
  own ADF (`adf1_frequency_hz`, `adf1_power`, `adf1_nav_id[0..3]`) over RREF on
  its own socket: that is the truth. Then, as a pilot would:
  1. **mode**: clicks the RADIO screen's mode button (`buttons/adf1-mode.yaml`)
     until the bus reads ADF, then BFO, ANT and ADF. X-Plane's `adf1_power`
     must follow each press.
  2. **detune**: enters `0400.0` on the RADIO screen's frequency digit by digit
     (`includes/radio/adf1.yaml`). No NDB is on 400 kHz, so X-Plane's ident
     must go empty.
  3. **map**: the moving map at the aircraft's position on the bench's navaid
     pack (NASR 2613). It taps Hunter Liggett NDB (HGT, 209 kHz), then the
     banner's **TUNE ADF**. X-Plane must read 209 kHz and identify **HGT**.
  4. holds 60 s, then puts the sim's ADF back.

`session.sh` is the `sim_follow.py` start/stop hook; `profile.yaml` is the
sim-bench flight (ADF1's route: PRB, HGT, SNS from 15 nm before HGT at
7,500 ft, so HGT is in range). `fake_xplane.py` is a stand-in sim for dry
runs only: it identifies HGT on 209 kHz and applies DREFs, and is not evidence
of X-Plane's behaviour.

## Dry run (fake sim, on the Beelink): `dry/`

2026-11-30 16:06 UTC, on the Beelink's own `~/pyefis-venv`, its 2613 navaid
pack and `fake_xplane.py`: fix-gateway c0f268e, pyEfis 80b7bb89. Every step
passed (`dry/drive.log`). The frames are the real widgets on the bench:

- `dry/map_banner.png`: the banner on HGT, with TUNE ADF.
- `dry/map_toast.png`: after TUNE ADF, the toast `ADF HGT 209.0 KHZ`.
- `dry/radio_head.png`: the control head (mode button, then the frequency)
  composited on a bare widget, not on the RADIO screen's background.

## The sim run: `run/`

Sim-bench session `09f2e6299494` flew 2026-12-01 05:38-05:49 UTC (outcome
`timeout` at the profile's `max_s` 600, as planned). It ran fix-gateway
c0f268e (#348's head; merged as 1f2154f) and pyEfis 80b7bb89 (this branch's
code) against live X-Plane. Every step passed (`run/drive.log`). The table
comes from `run/xplane.csv`, where X-Plane's own datarefs are logged at 5 Hz:

| UTC | Step | X-Plane `adf1_frequency_hz` | `adf1_power` | ident (`adf1_nav_id`) |
|---|---|---|---|---|
| 05:39:04.7 | probe | 210 | 2 (ADF) | empty: nothing on 210 kHz |
| 05:39:05.5 | button: BFO | 210 | 3 | empty |
| 05:39:06.5 | button: ANT | 210 | 1 | empty |
| 05:39:07.7 | button: ADF | 210 | 2 | empty |
| 05:39:09.3 | digit entry 0400.0 | 400 | 2 | empty |
| 05:39:10.3 | map: TUNE ADF on HGT | **209** | 2 | empty |
| 05:39:11.5 | | 209 | 2 | **HGT** |
| 05:40:13 | after a 60 s hold | 209 | 2 | HGT |

The sim's ADF started on 210 kHz, one kHz off HGT, and did not identify it.
After the map's TUNE ADF it read 209 kHz within 0.2 s of the bus write and
identified HGT 1.2 s later. The aircraft was 14.9 NM east-south-east of HGT
(the banner reads 303 deg, 14.9 NM). At the end the harness put the sim's ADF
back on 210 kHz, ADF.

`run/map_banner.png` and `run/map_toast.png` are the map in that run, at the
aircraft's real position. `run/session.json` is the driver's session record.

## Reproduce

```sh
# on the QNAP: the two trees, the hooks and the follower onto the Beelink
B=bench-scratch/aer7014
ssh pyefis@10.110.10.241 "mkdir -p $B/fgw $B/pyefis"
git -C <fix-gateway> archive <sha> src | ssh pyefis@10.110.10.241 "tar xf - -C $B/fgw"
echo <sha> | ssh pyefis@10.110.10.241 "cat > $B/fgw/HEAD_SHA"
git archive <sha> src | ssh pyefis@10.110.10.241 "tar xf - -C $B/pyefis"
echo <sha> | ssh pyefis@10.110.10.241 "cat > $B/pyefis/HEAD_SHA"
scp docs/aer-7014-evidence/{gateway.py,drive.py,session.sh,fake_xplane.py} \
    <maos-workspace>/makerplane/processes/paperclip/scripts/sim_follow.py pyefis@10.110.10.241:$B/
sh sim-session.sh submit docs/aer-7014-evidence/profile.yaml AER-7014     # -> <sid>
ssh pyefis@10.110.10.241 "cd $B && setsid nohup python3 sim_follow.py --sid <sid> --dir . \
    --on-start 'sh session.sh start' --on-end 'sh session.sh stop' > follow.out 2>&1 < /dev/null &"

# a dry run instead, against the stand-in sim on the bench's loopback
ssh pyefis@10.110.10.241 "cd $B && (~/pyefis-venv/bin/python fake_xplane.py --port 49100 &) && \
    XP=127.0.0.1 XP_PORT=49100 sh session.sh start"   # then: sh session.sh stop
```
