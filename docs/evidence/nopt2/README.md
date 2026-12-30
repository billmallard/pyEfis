# NOPT2: the course reversal answer changed before the fix, flown in X-Plane

Backlog item NOPT2 (pyEfis#1092, board AER-9423), the bench half of its definition of done: Direct-To GOODL,
answer Cleared Straight In, change to Fly the Course Reversal before the fix, and fly the hold; then the other
way round. Flown on the Beelink on 2026-12-30, 10:19Z to 10:40Z (04:19 to 04:40 Central), in the sim bench
window, with pyEfis at b109efae (the 1 s hold-off included).

## Result

| | `sf1/`: straight in, then Fly | `fs1/`: Fly, then straight in |
|---|---|---|
| Session | xplane-bench `786cd155ffb0`, finished | `451e35eeb260`, finished |
| The plan | KTYS RNAV (GPS) RWY 23L via GOODL, loaded through the page's own PROC page from the bench's 2613 procedures pack: `GOODL HF` (IAF), `RKYTP`, `XEKEF`, `RW23L`, then the missed approach | the same |
| Direct-To GOODL | through the page's own Direct-To page, FPL tab, 9.8 nm out | the same, 9.8 nm out |
| NAV | captured at once (GPS), coupled to the end, no disconnects | the same |
| First answer, 6.0 nm | Cleared Straight In: slot 1 `HF` to `TF` (no course, leg length or turn). The strip read `STRAIGHT IN AT GOODL` with Fly the Course Reversal. Direct-To kept (FPLSTATE 2, leg 1) | Fly the Course Reversal: slot 1 stayed `HF 233 4.0 L`, nothing written to the bus. The strip read `HOLD AT GOODL` with Cleared Straight In |
| Changed, 4.0 nm | Fly the Course Reversal: slot 1 back to `HF 233 4.0 L`, as loaded. The strip read `HOLD AT GOODL`. Direct-To kept | Cleared Straight In: slot 1 `HF` to `TF`. The strip read `STRAIGHT IN AT GOODL`. Direct-To kept |
| At GOODL | passed 0.005 nm from the fix; the circuit began (FPLPHASE `HOLD`) and the strip went; flown coupled for 375 s, worst cross-track 0.288 nm; then `SEQ GOODL -> RKYTP` | passed 0.010 nm from the fix; no `HOLD` phase at any point; `SEQ GOODL -> RKYTP` |
| End | RKYTP active; DISC; the orchestrator ends the session on DONE | the same |

The numbers at GOODL are from `summarize.py` over each run's 5 Hz bus log (`fix.jsonl.gz`), from the page's
Direct-To on. Before that the bench's own plan, kept aside and put back by `bench_hold.sh`, is on the bus.

| sf1: after Cleared Straight In, 6 nm | sf1: changed to Fly, 4 nm | sf1: the circuit begun |
|---|---|---|
| ![sf1 answered](sf1/shots/102317_answered.png) | ![sf1 changed](sf1/shots/102412_after_change.png) | ![sf1 circuit](sf1/shots/102557_circuit.png) |

| fs1: after Fly, 6 nm | fs1: changed to straight in, 4 nm | fs1: sequenced, no hold |
|---|---|---|
| ![fs1 answered](fs1/shots/103735_answered.png) | ![fs1 changed](fs1/shots/103820_after_change.png) | ![fs1 sequenced](fs1/shots/103947_sequenced.png) |

The page is this branch's FlightPlan widget, run offscreen from a scratch tree beside the kiosk, on the live bus
(a second display). These are its own `grab()` frames, 649 x 993. Each run keeps only its event frames; the
10 s periodic frames were dropped.

## How it was flown

As NOPT1 (`docs/evidence/nopt1/README.md`), with `nopt2_flight.py` answering 6 nm before GOODL and changing the
answer 4 nm before it, through the strip's own handlers (`_cleared_straight_in_active`, `_fly_course_reversal`).
The touch and encoder paths to them, and the 1 s hold-off after each change, are pinned by
`tests/instruments/flight_plan/test_hold_editor.py`. Both runs counted; none was discarded.

## Regenerate

```sh
# from the agent container, with XPBENCH_TOKEN, in the sim bench window:
KEY=<beelink key> sh push.sh
KEY=<beelink key> sh orchestrate.sh sf2 straight-fly
KEY=<beelink key> sh orchestrate.sh fs2 fly-straight
python3 summarize.py sf2
```
