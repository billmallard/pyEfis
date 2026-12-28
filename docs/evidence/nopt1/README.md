# NOPT1: the course reversal question, flown in X-Plane

Backlog item NOPT1 (pyEfis#1055, board AER-9190), the bench half of its definition of done: Direct-To
GOODL, answer Cleared Straight In and see the plan sequence to RKYTP; fly it again, answer Fly the Course
Reversal, and fly the circuit out to RKYTP. Flown on the Beelink on 2026-12-28, 10:27Z to 11:31Z, in the sim
bench window.

## Result

| | `s4/`: Cleared Straight In | `f3/`: Fly the Course Reversal |
|---|---|---|
| Session | xplane-bench `bf50f0fc6434`, 11:10Z | `c6ed61f5f771`, 11:18Z |
| The plan | KTYS RNAV (GPS) RWY 23L via GOODL, loaded through the page's own PROC page from the bench's 2613 procedures pack: `GOODL HF` (IAF), `RKYTP`, `XEKEF`, `RW23L`, then the missed approach | the same |
| Direct-To GOODL | through the page's own Direct-To page, FPL tab, 9.8 nm out | the same, 9.8 nm out |
| The banner | `COURSE REVERSAL AT GOODL` from the Direct-To on (FPLSTATE 2, FPLACTLEG 1) | the same |
| NAV | captured 8.9 nm out (GPS) and coupled to the end | captured 8.9 nm out and coupled to the end |
| The answer | Cleared Straight In at 6.0 nm. Slot 1 went `HF` to `TF`; the Direct-To was kept (FPLSTATE 2, leg 1, no FPLMSG); the banner did not come back | Fly the Course Reversal at 6.0 nm. Slot 1 stayed `HF`; nothing was written to the bus; the banner went |
| At GOODL | passed 0.006 nm from the fix; `SEQ GOODL -> RKYTP`; no `HOLD` phase at any point | the circuit began 0.02 nm from the fix (FPLPHASE `HOLD`, direct entry); flown coupled for 377 s, worst cross-track 0.283 nm; then `SEQ GOODL -> RKYTP` at the fix (0.00 nm) |
| End | RKYTP active, `GOODL IAF (from)`; DISC. The session ends `cancelled`: the orchestrator ends it on DONE | the same |

| s4: asked, 6 nm before GOODL | s4: after Cleared Straight In, at the fix | f3: the circuit begun |
|---|---|---|
| ![s4 banner](s4/shots/111311_before_answer.png) | ![s4 sequenced](s4/shots/111551_sequenced.png) | ![f3 circuit](f3/shots/112413_circuit.png) |

The page is pyEfis#1058's FlightPlan widget, run offscreen from a scratch tree beside the kiosk, on the live
bus (a second display). These are its own `grab()` frames, 649 x 993. The kiosk was staged for another review
at the time (AER-9186) and was not touched.

## How it was flown

- `orchestrate.sh` (in the agent container): an xplane-bench external-controller session, X-Plane 12, SR22,
  air start 10 nm before GOODL at 4,000 ft on the TAMPI-GOODL course, which is the course reversal's inbound
  course (233 M) (`profile.yaml`). Adapted from fix-gateway `doc/evidence/attexit1/` (AER-9185). No any-time
  pass: flown inside the 23:00-06:00 Central window.
- `bench_hold.sh` (on the Beelink): the bench lock for the whole flight; the bench gateway's flight plan state
  kept aside and put back after (`RESTORED`). The flight loads its own plan over the bus.
- `nopt1_flight.py` (on the Beelink): the page half (Qt, offscreen) loads the approach, goes Direct-To,
  answers at 6 nm and grabs a frame every 10 s and at each event (`page.jsonl`); the flight half flies the
  bench's guidance computer through fix-gateway's attx1/attexit1 kit, commanded only by `APCMD` (LVL, ALT,
  HDG intercept, NAV), and logs the bus at 5 Hz (`fix.jsonl.gz`) and X-Plane's own state at 20 Hz
  (`truth.jsonl.gz`).
- The answer is given by calling the banner's own handlers (`_cleared_straight_in_active`,
  `_fly_course_reversal`), not by a finger on the glass. The touch and encoder paths to them are pinned by
  `tests/instruments/flight_plan/test_hold_editor.py`.

## The runs that did not count

| Run | What happened |
|---|---|
| `s1/` | The script waited for the page before engaging LVL; the released airplane rolled past the driver's 60 deg guard. The page's Direct-To also never went out: it waited on route keys read through the engine-output cache |
| `s2/` | The page loaded the plan, went Direct-To and showed the banner. The guidance computer disconnected "Air data lost" in LVL's recovery from the air start's descent (-1,600 fpm), and the script stopped |
| `s3/` | The script now re-engages after an automatic disconnect, but pressed NAV from LVL, which never captured. The page answered and the engine sequenced to RKYTP without a hold, but the airplane passed GOODL 3.3 nm abeam, not on a coupled path |
| `f1-driver-timeout/` | The session errored on the X-Plane side before the hold (`TimeoutError: timed out`) |
| `f2/` | The first HDG intercept armed NAV only after the course was crossed, and a second HDG press toggled HDG to ROL. The circuit was entered on an abeam pass, uncoupled |

Every counted run had one "Air data lost" disconnect in LVL's recovery from the air start, recorded in
`steps.jsonl` (`disconnected`) and re-engaged by the script. It is the guidance computer's air-data check on
the air start's transient, before the plan is flown; nothing NOPT1 changed is in that path.

## Regenerate

```sh
# from the agent container, with XPBENCH_TOKEN, in the sim bench window:
KEY=<beelink key> sh push.sh
KEY=<beelink key> sh orchestrate.sh s5 straight
KEY=<beelink key> sh orchestrate.sh f4 fly
# on the Beelink, no bus writes and no X-Plane: the page half's imports and the approach
~/pyefis-venv/bin/python pyefis/docs/evidence/nopt1/nopt1_flight.py --dry --mode straight --out dry \
  --pyefis pyefis --fgw ~/src/fix-gateway
```
