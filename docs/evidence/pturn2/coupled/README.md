# PTURN2: KHKY ILS RWY 24 via BZM, flown coupled in X-Plane (AER-9686)

This is the flight owed by the definition of done for pyEfis#1214 (PTURN2, PR #1216).
**AVIONICS flew it, not Bill.** It was an unattended xplane-bench session,
2027-01-02 05:02-05:17Z (23:02-23:17 CT on 2027-01-01).

- **Who flew it.** The bench gateway's own guidance computer flew X-Plane's SR22
  through the X-Plane inner loop (sitlbench `attitude`), with NAV on GPS.
  Bus evidence: `APENG` True and `APLAT` `GPS` from BZM to the end, and `NAVSRC` 2 (GPS).
- **Software.** The bench as staged: pyEfis `bench/dev-plus-pturn2` `8686e801` (dev plus
  #1216), and fix-gateway `dev` `d73f142d` (with PTURN1).
- **The plan.** An offscreen FPL page on the live bus loaded it through its PROC page:
  `BZM IF`, `TAWBA TF +4200`, `PI TAWBA 106.4 L +3400`, `CF TAWBA 241 +2700`, `CF RW24`,
  then the missed (`f1/page.jsonl`). There is no `IF MIRTY`. The page then went
  Direct-To BZM.
- **The procedure turn.** It was flown as coded. When the PI went active the page had
  no course reversal question to answer: Fly the Course Reversal returned `None`
  (`f1/actions.jsonl`).
- **The kiosk.** The live pyEfis kiosk drew the Map and Flight Plan pages from the same
  bus. `hold.sh` tapped between its tabs every ~16 s and took a screenshot each time.

![ground track](f1/track.png)
![bank and cross-track](f1/turns.png)

## Result

| | |
|---|---|
| BZM -> TAWBA | TF 220.5, max cross-track 0.03 nm, 4,200 ft |
| TAWBA | flown over, closest 0.00 nm; PI active (`FPLPHASE` `PTURN`) |
| Farthest from TAWBA in the turn | **6.25 nm** (coded limit 10) |
| CF TAWBA 241 active | 5.54 nm from TAWBA |
| Joined 241 (`|FPLXTK|` < 0.1 nm, track within 5 deg) | **4.80 nm from TAWBA**, 3,270 ft descending to 2,700 |
| Leg back out to MIRTY | none (`WPNAME` never MIRTY; slots 1 to 5 in order, `f1/legs.jsonl`) |
| End | 2.0 nm from RW24 on 241, max cross-track 0.15 nm after TAWBA; DISC |
| Groundspeed | median 128 kt in and after the turn, 107-142 (throttle trimmed every 15 s) |

The turns, taken from the bus at 5 Hz (`analyze.py`). The turns are found where the bank
passes 3 deg. Track is magnetic (`TRACK + MAGVAR`; on this bench `MAGVAR` is
west-positive, +7.8). Past the course is how far the track carried beyond the course
the turn was heading for, in the turn's direction, before the next turn began.

| # | Turn | Track from -> to (M) | Turned | Start / end (s) | Max bank | Max FPLXTK | Past the course |
|---|---|---|---|---|---|---|---|
| 1 | at TAWBA, onto the outbound 061 | 220 -> 019 | 201 deg left | 357 / 444 | -19.0 deg | 1.629 nm | 44.4 deg |
| 2 | rejoining the outbound 061 | 018 -> 054 | 36 deg right | 471 / 510 | 6.3 deg | 0.549 nm | 0.0 deg |
| 3 | first 45 deg corner, onto 106 | 060 -> 107 | 47 deg right | 525 / 549 | 16.0 deg | 0.187 nm | 3.0 deg |
| 4 | the 180, onto 286 | 107 -> 265 | 202 deg left | 591 / 673 | -17.9 deg | 0.446 nm | 21.7 deg |
| 5 | second 45 deg corner, onto 241 | 265 -> 236 | 28 deg left | 678 / 696 | -19.0 deg | 0.114 nm | 5.4 deg |

What the table shows. These are observations, not rulings.

- **The turn at TAWBA was flown as a fly-over, about 160 deg left.** It rolled out
  about 1.6 nm right of the outbound 061 and came back onto it at about 45 deg (turns 1
  and 2). The autopilot annunciated `GPS mistrack: 84 deg off` once during that turn,
  at 05:08:38Z (`f1/legs.jsonl`). NAV stayed engaged.
- **The 180 ran straight into the second corner.** The bank did not return under 3 deg
  between them, so turn 4 includes about 20 deg of the corner.
- **Cross-track grew in the 180.** It rose steadily to 0.45 nm at a steady -18 deg bank,
  while groundspeed rose from 107 to about 135 kt. That is consistent with an arc sized
  for the speed at which the turn began. It is not proven.

## Screens (the live kiosk, 1920x1080)

| | Map | Flight Plan |
|---|---|---|
| Turn at TAWBA (406 s, track 097, bank -19) | ![](f1/map_turn_at_tawba.png) | |
| Outbound (521 s, track 059) | ![](f1/map_outbound.png) | ![](f1/fpl_outbound.png) |
| In the 180 (635 s, track 356) | ![](f1/map_in_the_180.png) | ![](f1/fpl_in_the_180.png) |
| Inbound on 241 (750 s) | ![](f1/map_inbound.png) | ![](f1/fpl_inbound.png) |

Each `*.json` beside a screenshot is the bus row logged at that moment.

## The bench, before and after

- **Bill's plan.** `flightplan_state.json` (Bill's BZM-BZM plan, suspended at the
  missed's HDG 340) was copied aside under the bench lock before the flight. It was put
  back after it, with a fixgw stop and start. md5 `06b9955c...` before and after, and
  the file's mtime is unchanged (`f1/fpl.*.md5`, `f1/hold.txt`).
- **The kiosk** was left on its Flight Plan tab, where it was.
- **Panel settings.** ALT SEL 2700, VS SEL 0 and HDG 240 were written back.
- **`~/.bench-session`** was set for the flight and removed after it.
- **sitlbench** went to `xplane` by itself at session end, then back to `attitude`
  (05:17-05:19Z). Neither restart touched the state file.
- **A fixgw restart I did not make,** from a `makerplane-data` process at 04:17Z, came
  before the flight. The plan file was unchanged by it.

## Files and commands

`f1/`: `fix.jsonl.gz` (the bus at 5 Hz: position, GS, TRACK, ROLL, FPLACTLEG,
FPLPHASE, FPLCRS, FPLXTK, NAVSRC, APENG, APLAT, and the rest of the autopilot's and
engine's keys), `legs.jsonl`, `steps.jsonl`, `page.jsonl`, `actions.jsonl`,
`flight.txt`, `orch.txt`, `hold.txt`, xplane-bench's `session.json`, `timeline.jsonl`
and `xpbench_truth.jsonl.gz`, and `summary.json` / `table.md` from `analyze.py`. The
script's own 20 Hz X-Plane truth (13 MB) and every kiosk frame (48 of each page) stay on
the Beelink in `~/bench-scratch/AER-9686/f1`.

```sh
cd docs/evidence/pturn2/coupled
KEY=<beelink key> sh push.sh                  # kit + pinned trees to ~/bench-scratch/AER-9686
KEY=<beelink key> sh orchestrate.sh f1        # XPBENCH_TOKEN in the environment; 23:00-06:00 CT
python3 analyze.py f1                         # track.png, turns.png, table.md, summary.json (from f1/fix.jsonl)
```

`analyze.py` reads `f1/fix.jsonl`, so `gunzip -k f1/fix.jsonl.gz` first.

The kit is fix-gateway `doc/evidence/misshdg1` (MISSHDG1), adapted. Its pieces:

- `profile.yaml`: the air start, 6 nm before BZM at 4,200 ft on HAPRI-BZM.
- `pturn2_flight.py`: the page and the flight.
- `hold.sh`: the bench lock, the plan backup, the kiosk screenshots and the restore.
- `orchestrate.sh`: the session, the release, and collecting the files.
