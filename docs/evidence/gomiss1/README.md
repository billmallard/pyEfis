# GOMISS1: a missed approach flown as the stack flies one today

Backlog item GOMISS1 (pyEfis#1091, board AER-9376), the baseline flights of
its design record, [`docs/going_missed_spike.md`](../../going_missed_spike.md)
section 3, and the mock-ups of its section 5. Flown on the Beelink on
2026-12-29 with the autopilot epic's any-time pass.

## The runs

| Run | Session | Approach | Decision | Pilot actions | Result |
|---|---|---|---|---|---|
| `m1/` | xplane-bench `e581eda5dd6a`, 16:04Z | KTRI RNAV (GPS) RWY 9, LNAV MDA 2,120 | at the MAP's suspend | 8, the last at 23.5 s | NAV took the missed at once; the right turn, the climb to 4,600 and the hold at BOYVA flown coupled |
| `n1/` | `04c3324ab7f6`, 16:27Z | the same | at the MAP; NAV 45 s after VS | 12 | NAV armed and never captured: straight ahead on 096, 8.4 nm past the MAP at 189 s; the recovery's NAV press disarmed it |
| `t1/` | `4276c912c119`, 16:48Z | KTRI RNAV (GPS) RWY 5, LNAV MDA 1,998 | at the MAP's suspend | 7, the last at 20.4 s | the climb leg (to 1,698) ended at once; straight ahead to BUYBA and its hold, coupled |
| `e1/` | `db3edcd05f67`, 17:02Z | KTRI RNAV 09 | 2.0 nm before the MAP | 9, the last at 54 s | NAV pressed twice (after LVL, after the suspend); no turn before the MAP; the hold flown coupled |

Every session ends `cancelled`: the orchestrator ends it once the flight
writes DONE. m1's `manual.log`: its descent rate was written by hand once,
after the kit's own VS press re-synced VS to -100 fpm (fixed in the kit
before n1).

Each run directory holds `actions.jsonl` (every pilot action, timed from the
decision), `legs.jsonl` (the engine's leg and the autopilot's modes at each
change), `fix.jsonl.gz` (the bus at 5 Hz), `truth.jsonl.gz` (X-Plane's own
state at 20 Hz), `shots/` (the FPL page at each event), and `timeline.md` /
`timeline.png` (`analyze.py`'s reading of them). `manual.log` lists anything
done by hand during a run.

## How it was flown

- `orchestrate.sh` (in the agent container): an xplane-bench
  external-controller session, X-Plane 12, SR22, air start 6 nm before the
  FAF at 3,400 ft on the inbound course (`profile_r09.yaml`, or
  `profile_r05.yaml` for KTRI RNAV 05). Adapted from NOPT1's kit
  (`../nopt1/`, AER-9190).
- `bench_hold.sh` (on the Beelink): the bench lock for the whole flight; the
  bench gateway's flight plan state kept aside and put back after.
- `gomiss1_flight.py` (on the Beelink): the FPL page (the FlightPlan widget,
  offscreen, on the live bus) loads the approach through its own PROC page,
  goes Direct-To the FAF (so no course reversal question is asked; the kit
  would answer Cleared Straight In), and presses Fly the missed and Activate Leg when the flight
  asks. The flight flies the bench's guidance computer through fix-gateway's
  attx1/attexit1 kit, commanded only by `APCMD`, `ALTSEL`, `VSSEL` and
  `HEADBUG`; the throttle is written to X-Plane. On final it descends in VS
  at 700 fpm to the LNAV MDA at approach power (throttle 0.45), then flies
  the decision's presses at 3 s intervals.
- The presses are Bill's of 2026-12-28, in his order: power, LVL, the first
  climb altitude on ALT SEL, Fly the missed, VS rate and VS, NAV; once the
  first climb altitude is reached, the missed's top altitude on ALT SEL. If
  NAV has not taken the missed 120 s after its press, the flight recovers as
  Bill did: HDG toward the hold fix, the hold leg activated by hand, NAV.

Every run had one "Air data lost" disconnect in LVL's recovery from the air
start (`steps.jsonl`, `disconnected`), re-engaged by the script, as NOPT1's
runs did. It is before the approach and outside what GOMISS1 studies.

## The mock-ups

`mockups.py` draws `mock/*.png`: the mode strip, a leg line and the FPL
page's strip at the MAP, in the widgets' colours and the bundled B612 font,
for today (from m1's bus) and each option. They are pictures of proposals,
not the widgets.

```sh
QT_QPA_PLATFORM=offscreen python mockups.py mock
```

`strip_real.py` (from the Design review, AER-9397) draws only the FPL page's
MAP strip, at the page's real geometry (649 px, 72 px banner, a 316 px text
box), in DejaVu Sans, which is wider than the page's DejaVu Sans Condensed:
a line that fits here fits on the page. It prints each line's width.
`mock/strip_real_2x.png` is the same picture enlarged 2x, nearest-neighbour.

```sh
QT_QPA_PLATFORM=offscreen python strip_real.py <path to DejaVuSans.ttf> mock
```

## Regenerate

```sh
# from the agent container, with XPBENCH_TOKEN (any time: the autopilot epic's pass)
KEY=<beelink key> sh push.sh
KEY=<beelink key> OUTD=$PWD/m2 sh orchestrate.sh m2 map     # or early, turn, late
python analyze.py m2
# on the Beelink, no bus writes and no X-Plane: the page half's imports and the approach
~/pyefis-venv/bin/python pyefis/docs/evidence/gomiss1/gomiss1_flight.py --dry --mode map --out dry \
  --pyefis pyefis --fgw ~/src/fix-gateway
```
