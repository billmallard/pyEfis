# FAFIF1 (pyEfis#1217): the FAF kept where the transition ends on it

Made 2027-01-02 from FAA CIFP cycle 2613, as the `procedures-conus` pack holds it
(`pack_meta` cycle 2613, effective 2026-12-24). `DEV` is a tree at `dev` `de31e0a5`,
`BRANCH` this branch, `FGW` fix-gateway `dev` `fda4d67e`, `PACK` the pack's
`procedures.sqlite`.

## Every en route transition of every approach

```
PYTHONPATH=$DEV/src    python census.py $PACK dev.json    > census_dev.txt
PYTHONPATH=$BRANCH/src python census.py $PACK branch.json > census_branch.txt
python compare.py dev.json branch.json > census_compare.txt
```

- `census_dev.txt`: 1,064 of the 22,149 en route transitions whose final codes a FAF
  before its MAP load with none: 368 approaches at 220 airports.
- `census_branch.txt`: none.
- `census_compare.txt`: 31,250 plans (vectors included) that had a FAF keep the same
  one, by ident and leg type. The 1,064 gain it: 403 on a `TF`, 460 on an `RF`, 201 on a
  `CF`; 85 of those `CF`s are the slot kept after a course reversal. Besides that,
  4 slots take the IAF role their final's `IF` codes (KBDE ILS/LOC 30 via INL, KCLW RNAV-A
  via BAYPO and DARBS), and 2 take the altitude only the `IF` codes (KGGG ILS/LOC 13 via
  GODHO, +2500 at GORDE). The 3 loads that fail do so on both (`NO POSITION FOR` a fix),
  and the 2 transitions whose final codes no FAF (KOQU V34) have none on both.

```
PYTHONPATH=$DEV/src    python sidstar.py $PACK ss_dev.json
PYTHONPATH=$BRANCH/src python sidstar.py $PACK ss_branch.json
```

Every SID and STAR selection (27,963): 110 change, each only by gaining the speed (107)
or altitude (3) the common route's `IF` codes at the fix the transition ends on, where the
slot coded none (KCLE ROLLN2 via JANYS, 280 kt at ROLLN).

## Flown through the engine

```
python engine_flight.py --pyefis $DEV    --fgw $FGW --pack $PACK --tag _dev > engine_flight_dev.txt
python engine_flight.py --pyefis $BRANCH --fgw $FGW --pack $PACK            > engine_flight_branch.txt
python plot_tracks.py . engine_tracks.png
```

The loader's plan, flown by fixgw.sim's point mass at 120 kt, no wind, steered only by the
engine's course and cross-track. On dev none of the five arms or goes active, and each
reaches the MAP at 2.0 nm (en route) full scale. On this branch:

| Approach | Transition ends | FAF slot | Armed | s in the reversal, active | Active from |
|---|---|---|---|---|---|
| KALB `H01-Z` via MUJIK | `TF` | `TF ZANEG` | from the start | - | 1.99 nm before ZANEG, ramping |
| KABQ `H03-Z` via TNTOE | `RF` | `RF GERNL` | from the start | - | 1.57 nm before GERNL (on the arc), ramping |
| C29 `S28` via MSN | `PI` | `CF MSN` 253.9 | from the start | 285 s, 0 active | 2.0 nm before MSN inbound, ramping |
| 0B8 `VOR-A` via FLIBB | `HF` | `CF GON` 182.9 | from the start | 220 s, 0 active | at GON, 0.3 nm at once |
| KAVX `VOR-A` via SXC | `HF` | `CF SXC` 015 | from the start | 253 s, 0 active | at SXC, 0.31 nm at once |

![tracks](engine_tracks.png)

The variation each flight uses is estimated from the final's last course against the
geodesic bearing (`magvar` in the summaries); legs with no course do not use it.
