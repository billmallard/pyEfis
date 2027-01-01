# MAPFPLREQ1: the flight-plan layer's frame requests, looked for and not found

Backlog item MAPFPLREQ1, [pyEfis#1135](https://github.com/billmallard/pyEfis/issues/1135), board AER-9471, epic
[pyEfis#1076](https://github.com/billmallard/pyEfis/issues/1076). MAPPAINT2 (AER-9374) found the map's flight-plan layer
asking for 707 frames in 135 s (5.2 a second) on the Beelink on 2026-12-29, with a flight plan active on the bench
gateway. This item was to find which of its drawn keys (`_DRAW_KEYS`) changed on each request, and to quantize any key
that changes without moving a pixel.

## Result: no request to remove on today's bench

**On 2026-12-30 the same run asks for no frames from the flight-plan layer.** The same FRAME1 config and feed, the same
bench, a flight plan active on the gateway (`FPLSTATE` 3, suspended at the MAP, `FPLAPR` 2, 8 slots). Measured with
`key_patch.py`, which is MAPPAINT2's `why_patch.py` plus a diff of the layer's draw signature on every change:

| Run | Secs | Flight-plan frame requests | Signature changes | Layer-worker requests | Layer redraws | Reuses |
|---|---|---|---|---|---|---|
| MAPPAINT2 `why-final`, 2026-12-29 19:57 | 135 | **707** (5.2/s) | not logged | 24 | 761 | 543 |
| MAPPAINT2 `why-base`, 2026-12-29 19:54 | 135 | **708** (5.2/s) | not logged | 26 | 1302 | 0 |
| this item `why-base` (`dev` `d8668f03` + the patch), 2026-12-30 16:24 | 130 | **0** | **0** | 27 | 286 | 963 |

The layer still ran its 1 s recheck (129 collects in 130 s); none of them found a changed signature. Every one of the
286 redraws was a position step or a layer worker publishing (`beelink-why-base/why.json`). The 2026-12-29 rows are
MAPPAINT2's (`../mappaint2/raw-beelink.tgz`).

So there is no before to measure an after against. The definition of done (requests and paint ms before and after, and a
pixel test for each remaining signature change) cannot be met on this bench as it is now. Nothing in the layer is
changed.

## Why it is gone, as far as the evidence goes

- **The layer's code is the same.** No commit touches `layers/flight_plan.py` or `flightplan/fixbridge.py` between
  MAPPAINT2's tree (`c198e084`) and today's `dev`.
- **The engine's code is the same.** The Beelink's fix-gateway ran `e344a909` on 2026-12-29 (from 18:50) and runs
  `fb148697` today; no commit between them touches `plugins/flightplan` or `plugins/compute`.
- **The engine's drawn outputs do not change at 5 Hz on this plan and feed.** `engine_sim.py` restores the bench's saved
  plan (`flightplan_state.json`, read from the Beelink today) into fix-gateway's `Engine` and runs it on FRAME1's feed
  positions for 135 s at 5 Hz, once as saved (suspended at the MAP) and once on every leg. On both engine revisions:

  | State | Drawn outputs that changed in 675 cycles |
  |---|---|
  | suspended at the MAP (as saved) | none (`FPLCRS` moves every cycle, but by 0.0 to the 0.1 deg the signature keeps) |
  | active, legs 2, 3, 4, 8 (TF) | none, or `FPLCRS` to 0.1 deg once (leg 3); `FPLCRS` is not drawn when active |
  | active, leg 5 (CA, missed) | `FPLCRS` to 0.1 deg 23 times; not drawn when active |
  | active, leg 6 (DF) | the FROM point once |
  | active, leg 7 (HM) | none |

  The value and flag changes the signature keeps (`FPLSTATE` to `FPLHOLDCOMMIT`, the fail and bad flags) are all
  covered. None changes at the engine's rate.

- **What is left is the bus around the engine,** which this cannot replay: the fail and bad flags the engine sets from
  the position's quality, a second writer of a drawn or route key (the gateway's journal shows a netfix client writing
  the route slots, `FPL1ID` and the rest, at 17:03 on 2026-12-29 and twice on the morning of 2026-12-30), the staged direct-to, or the plan itself. The
  plan's state file was rewritten today at 14:58, so what the gateway held at 19:55 yesterday is not on record.
  MAPPAINT2's runner logged only the map control keys.

## A fact about the bench that matters for any rerun

**The bench plan is about 1,900 NM from where the feed flies.** The plan is ALDOH to KSVH (Statesville, North Carolina);
FRAME1's feed holds the aircraft near Santa Barbara. On the 10 NM map nothing of the plan is on screen, so no change to
it, whatever the key, could move a pixel there. Yesterday's 707 requests redrew the layers for a picture that had not
changed. A rerun that wants the flight-plan layer measured has to load a plan around the feed's position.

## Not proven

- **What changed 5 times a second on 2026-12-29.** Every candidate in the engine is ruled out above; the bus state of
  that hour is not.
- **Whether a plan off the map can still cost frames in flight.** If something on the bus changes a drawn key every
  cycle, an off-screen plan asks for a redraw each time. Skipping a request when the plan's drawn extent misses the view
  is a different change from quantizing a key, and it is not made here without a baseline that shows the cost.

## Files

- `key_patch.py`: a `DDB_PATCH` for `tools/dual_display_bench.py`. Runs `../mappaint2/why_patch.py` and logs, for each
  signature change in `FlightPlanLayer._on_bridge_change`, which part changed (the route key, loaded, the turn key, each
  `_DRAW_KEYS` value or its flags, the staged direct-to) and the size of each float step. Output in `$MP2_KEYS_OUT`.
- `bl.sh`: MAPPAINT2's Beelink runner with this patch on `why*` runs, and the plan state (`FPLSTATE`, `FPLAPR`,
  `FPLACTLEG`, `FPLCOUNT`) logged before and after each run beside the map keys.
- `beelink-why-base/`: the run above (`why.json`, `keys.json`, its log and metadata).
- `engine_sim.py`, `flightplan_state.json`: the offline engine run.

To rerun:

```sh
# On the Beelink, the branch cloned to ~/bench-scratch/aer9471/base:
cd ~/bench-scratch/aer9471
LOCK_WAIT=5400 setsid nohup sh base/docs/perf/mapfplreq1/bl.sh "why-base=base" > bl.log 2>&1 < /dev/null &
# Anywhere with a fix-gateway checkout:
python3 docs/perf/mapfplreq1/engine_sim.py <fix-gateway>/src docs/perf/mapfplreq1/flightplan_state.json
```
