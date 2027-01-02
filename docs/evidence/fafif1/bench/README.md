# FAFIF1 on the bench: KABQ RNAV `H03-Z` via TNTOE, arm then active

Flown 2027-01-02, 16:42-16:52Z, on the Beelink (the simulator bench), under the bench lock,
with `~/.bench-session` set for the run. The bench as it was: pyEfis kiosk `dev` `de31e0a5`,
fix-gateway `dev` `fda4d67e`, procedures pack cycle 2613. X-Plane was not running and
nothing else wrote a position (`fly.py` checks both first).

![The kiosk's Flight Plan page: APR ARM on the RF to BILDE, then LNAV on the leg to GERNL, the FAF](kiosk_arm_then_active.png)

*The live kiosk's Flight Plan pane (crop of `kiosk_f22_armed.png` and `kiosk_f23_active.png`, 1:1).
Left: `APR ARM`, on the RF to BILDE, 1.8 nm from GERNL. Right: `LNAV`, GERNL FAF the active leg, 1.2 nm out.*

On `dev` this transition loads with no FAF (`../census_dev.txt`, and `../engine_flight_dev.txt`
for this approach), so the page would never leave TERM.

## How

```
# on the Beelink, in ~/bench-scratch/AER-9720, with this branch cloned as ./pyefis
setsid timeout 2400 flock -o -w 300 /tmp/pyefis-bench.lock sh kit/run.sh r2 pyefis
```

- `run.sh` keeps the gateway's `flightplan_state.json` aside, marks the bench held, and at the
  end stops fixgw, puts the file back and starts it. `fpl.before.md5` and `fpl.restored.md5`
  match.
- `load.py`: an offscreen Flight Plan page **from this branch** (`loaded.json` names the tree it
  ran from) on the live bus loads the approach through its own PROC page and goes Direct-To
  TNTOE. The plan it loaded: `TNTOE IF`, `PLNET TF`, `BILDE RF`, `GERNL RF` (FAF), `RW03 TF`
  (MAP), then the missed (`loaded.json`, `page_loaded.png`).
- `fly.py` (PTURN2's bench flyer): fixgw's point-mass airplane at 120 kt, steered by the guidance
  computer's NAV law on the live engine's `FPLCRS` and `FPLXTK`, from 3 nm before TNTOE to 0.5 nm
  from RW03. `track.jsonl` is the bus once a second.
- `shots.sh` photographed the kiosk's Map and Flight Plan tabs every ~20 s; each kept frame has
  the bus row taken with it (`kiosk_f*.json`).

## What the bus says (`track.jsonl`)

| | |
|---|---|
| Armed (`FPLAPR` 1, `TERM`, 1.0 nm) | from the first second, at TNTOE, 8.5 nm from GERNL |
| Active (`FPLAPR` 2, `LNAV`) | 1.57 nm before GERNL, on the RF to it, at 0.85 nm full scale, ramping |
| Past GERNL | 0.3 nm to the end (`kiosk_f25_past_faf.png`) |
| Cross-track while active | at most 0.018 nm |
| End | 0.5 nm from RW03, `done at RW03` |

The same approach flown offline through the engine (`../engine_flight_branch.txt`) goes active
1.57 nm before GERNL at 0.85 nm full scale, too.

The first attempt (r1) was stopped after 2 min: the flyer stepped the airplane a fixed 0.2 s
per loop while the bus round trips took longer, so it flew slower than real time. `fly.py` now
steps it by the wall time each loop took.

Not shown: the autopilot flying it. The airplane here is the NAV law on a point mass, not the
SR22 in X-Plane coupled through the guidance computer.
