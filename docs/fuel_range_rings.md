# Fuel range rings and fuel over destination (design spike)

Status: **RATIFIED 2026-12-24**: Bill approved D1-D10 (section 11) on the
AER-8789 card. Written 2026-12-23 as a proposal. Backlog item FUELRING1
(pyEfis#977, board AER-8789), capability CAP-304, under the fuel epic
(pyEfis#900). Owner AVIONICS; reviewed by Product and by Safety and
Compliance. This document builds no layer, adds no key to fix-gateway's
`database/*.yaml`, and chooses no alert threshold or colour. Every look in the
sample frames is a placeholder. The key block in section 7 goes to roadmap
section 9.1 through Architecture's review; no key is minted until its build
row.

Revised 2026-12-24 for Safety and Compliance's review of PR #979 (S1-S10):
sections 1.1, 1.4, 2.1-2.3, 3.3, 4, 5, 7, 8 and 11, each change naming the
item it answers. Revised again the same day for Product's review (P1-P6:
the state words in section 6, the alternate's position in section 7, and the
build rows as Product published them in section 10).

Sources read on 2026-12-23: pyEfis `dev` 775b7e84, fix-gateway `dev` 96165ed
(`plugins/fuel/computer.py`, `database/fuel.yaml`, `doc/fuel_computer.md`),
maos-workspace 55dd77d (`reference/faa_text/`), the eCFR as issued 2026-12-21,
and the Garmin G1000 Pilot's Guide for the Cessna Nav III, 190-00498-08 Rev. A
(fetched from static.garmin.com; not in the local corpus).

Nothing in the avionics stack is certified. Every figure here is supplemental
information on an experimental installation. The tank gauges stay the primary
fuel indication.

## What the pilot gets

A 150 nm trip in an SR22-class airplane, 80 gal on board, a 20 kt headwind,
8,500 ft cruise. One minute after takeoff the airplane is climbing at 100 KIAS
and 81 kt over the ground, burning 26 gph. It will land with 61 gal.

| Figure on the glass | Today (`FUELDEST` as shipped) | This proposal |
|---|---|---|
| Fuel over destination, 1 min after takeoff | **32 gal**: 149 nm at 81 kt and 26 gph is 48 gal to go | **63 gal, PLAN**: the pilot's planned 16 gph and 165 KTAS, at today's wind; or `---- SETTLING` if no plan numbers are set |
| Same, 2 min after levelling off | 60 gal | 60 gal |
| Total range ring, 1 min after takeoff | a 250 nm circle (79.6 gal at 25.8 gph and 81 kt) | an 820 nm circle (4.97 h at 165 KTAS), its centre 100 nm downwind |
| Same, in a 20 kt tailwind, back toward the departure airport | overstated by 40 nm per hour of endurance | right in every direction |

(Model arithmetic: section 1.2. On a real climb in X-Plane, section 1.3, run 2:
on a 72 nm leg that burned 7.5 gal, today's figure read 9.8 gal low.)

The fuel-over-destination figure today would read half the fuel the pilot will
land with, on every departure, for the length of the climb. A caution built on
it (FUELMM2, fix-gateway#584) would fire on most departures. The proposal
replaces the instantaneous projection with one taken from the last steady
stretch of flight, and says on the glass which kind of figure it is showing.

What competitors ship. Garmin's G1000 computes fuel over destination and the
range ring from the present flow and groundspeed, as we do today: "Fuel
required for trip ... is calculated by multiplying the time to go by the fuel
flow", and "Total range ... by multiplying the time of fuel endurance by the
ground speed" (190-00498-08 Rev. A, Trip Planning, PDF p. 267). Its ring is "a
dashed green circle [for] the selected range to reserve fuel" and "a solid
green circle [for] the total endurance range", with a pilot-set reserve
"00:00 to 23:59 ... The default setting is 00:45" (PDF p. 179). So the
industry precedent has the climb problem, and a circle at the present
groundspeed.

## What exists today

| Piece | Where | State |
|---|---|---|
| Fuel on board by flow | `FUELREM` (fix-gateway `fuel` plugin, FUELC3) | Load minus the integral of `FUELFT`. Checked against X-Plane: 3.584 gal used against 3.569 gal burned (`doc/evidence/aer-8045-fuelc3-xplane/`). |
| Fuel over destination | `FUELDEST` = `FUELREM - FUELFT * FPLDESTETE / 3600` (`plugins/fuel/computer.py`, `outputs()`) | This instant's flow. `fail` with no plan or in VECTORS. No consumer on the glass yet (pyEfis `dev` reads it nowhere). |
| Range | `FUELRNG` = `ENDUR / 3600 * GS` | This instant's flow and groundspeed. A distance, not a ring. No consumer yet. |
| Time and distance to the destination | `FPLDESTDIS`, `FPLDESTETE` (flight plan engine, FUELC5) | ETE at this instant's GS; excludes a loaded missed approach. |
| Reserve | PERF1 `meta.performance.reserve_min` (makerplane-data#332, closed) | One number, stored, not delivered. |
| Flight rules, alternate | none | The flight plan carries neither. No FIX key, no FPL page field. |
| Wind | `WINDSPD`, `WINDDIR` (magnetic, from), compute stage `windTriangle` | Needs `TAS` and `HEAD`. |
| Day or night | none in the gateway | pyEfis has a solar position module for SVS lighting (`instruments/ai/sun_position.py`, Meeus ch. 25). `TIMEZ` is on the bus. |
| A ring on the map | none | BRF1 (pyEfis#782) is drafted: total and reserve rings from `FUELRNG`. |
| A fuel caution | none | FUELMM2 (fix-gateway#584) is drafted: `FUELDESTRES`, reserve margin at the current flow. |

## 1. Climb: which figure is honest from takeoff to cruise

### 1.1 The estimators compared

Every estimator projects the fuel still to be burned as "fuel per nautical
mile" times the distance to go, and subtracts it from the fuel on board. They
differ only in where the fuel per mile comes from.

| Name | Fuel per nm from | Shown |
|---|---|---|
| `live` | this instant's `FUELFT / GS` (`FUELDEST` as shipped) | always |
| `avg5`, `avg10` | `FUELFT` and `GS`, each averaged over the last 5 or 10 minutes | always |
| `planned` | before the flight first settles: the pilot's planned cruise flow over (planned TAS + this instant's wind component, `GS - TAS`); after it: `live` | always, if plan numbers are set |
| `blank` | nothing until the flight first settles; `live` after | from the first settle |
| `settled` | the last settled stretch: `FUELFT` and `GS` averaged over 2 minutes while settled, **held** through a climb, a descent or a manoeuvre; before the first settle, `planned` if set | from takeoff with plan numbers, else from the first settle |

"Settled" means: over the last 120 s every `|VS|` stayed under 300 fpm, the
flow stayed within 10 % of its mean, and the track stayed within 30 deg of its
mean (S9 of the Safety and Compliance review: without the track test a level
turn back upwind out of a tailwind stays "settled", and for 2 minutes charges
the new leg at the old leg's groundspeed, reading high just as a diversion is
decided; a track change of more than 30 deg restarts the window). The replay
tool tests VS and flow only, which on the bench's straight legs is the same
test. Every threshold is a tuning value for the build row (FUELRING2), not a
decision. In a racetrack hold the track test restarts the window at every turn,
so the basis is held at the cruise rate for the whole hold, which is the
intended answer; FUELRING2 measures it on a hold trace and a wind-reversing
turn (Product, P6).

Replay tool: `tools/fuelring_replay.py`. The fuel on board in the replay is the
recording's own (X-Plane's tank total, or the model's), not the integrator, so
the error measured is the projection's alone; the integrator is checked on its
own (FUELC3). Error = the estimate minus the fuel actually on board at the
destination. **Negative reads low** (cries wolf). **Positive reads high**: the
unsafe direction.

### 1.2 A model trip (150 nm)

A model, not a measurement: an SR22-class trip with rounded POH-class figures
(full-rich climb at 100 KIAS and 26 gph, a leaned 16 gph cruise at 145 KIAS,
a 500 fpm descent at 11 gph, 20 kt headwind). It shows how each error scales
with trip length; the bench flight in 1.3 is short. Plan numbers 16 gph and
165 KTAS. Fuel at the destination: 61.4 gal.

| Moment | Alt (ft) | FF (gph) | GS (kt) | To go (nm) | live | avg5 | avg10 | planned | blank | settled |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 min after takeoff | 927 | 25.8 | 81 | 148.7 | **-29.0** | -29.5 | -29.5 | +1.8 | - | +1.8 |
| mid-climb | 4,890 | 25.1 | 88 | 141.3 | -24.6 | -26.5 | -27.0 | +0.4 | - | +0.4 |
| top of climb | 8,500 | 16.0 | 145 | 131.9 | -1.2 | -22.2 | -23.7 | -1.1 | - | -1.1 |
| TOC + 2 min | 8,500 | 16.0 | 145 | 127.1 | -1.2 | -10.8 | -16.2 | -1.2 | -1.2 | -1.2 |
| TOC + 5 min | 8,500 | 16.0 | 145 | 119.8 | -1.2 | -1.2 | -8.6 | -1.2 | -1.2 | -1.2 |
| mid-cruise | 8,500 | 16.0 | 145 | 85.3 | -1.2 | -1.2 | -1.2 | -1.2 | -1.2 | -1.2 |
| top of descent | 8,500 | 11.0 | 151 | 38.7 | **+0.3** | -1.1 | -1.2 | +0.3 | +0.3 | -1.2 |
| mid-descent | 4,192 | 11.0 | 140 | 17.9 | +0.1 | +0.2 | +0.1 | +0.1 | +0.1 | -0.4 |

![Model trip: each estimator's error against time](images/fuelring1/model_errors.png)

What the model shows:

- **`live` reads half the trip fuel low through the whole climb**, -29 gal one
  minute after takeoff. The climb's fuel per mile (26 gph at 81 kt, 0.32
  gal/nm) is 2.9 times the cruise's (16 gph at 145 kt, 0.11 gal/nm), and
  `live` charges it to every remaining mile. The error is proportional to the
  distance to go, so on a 300 nm trip it doubles.
- **`live` reads high in the descent**, the unsafe direction: the descent's low
  flow and high groundspeed are charged to the miles left. The amount is small
  (+0.3 gal) because little distance is left, but it is high exactly where the
  pilot makes the last fuel decision.
- **Averaging only moves the problem.** `avg5` still reads 22 gal low at the
  top of climb and 11 gal low two minutes later; `avg10` is still 9 gal low
  five minutes into cruise. An average also delays every real change by its
  window: a wind change or a power change shows up 5 or 10 minutes late.
- **`planned` is good in the climb, and inherits the plan's error.** With a
  plan flow 15 % low (13.6 gph instead of 16), it reads **+4.6 gal high**; 15 %
  high (18.4 gph), 3.3 gal low (`fuelring_replay.py --plan-ff`). A planned
  figure is honest only if the glass says it is the plan.
- **`blank` is honest and silent for 14 minutes**, from takeoff to two minutes
  after levelling off.
- **`settled` is never worse than the best of the others**, and errs low in the
  descent (-1.2 gal at the top of descent, -0.4 mid-descent) because it keeps
  charging the cruise rate. That is the safe direction, and the error shrinks
  to zero at arrival.

### 1.3 X-Plane: a real climb, replayed

Run 1 is xplane-bench session `7bfdd15e413d` (X-Plane 12, SR22), flown
2026-12-24 05:00Z. The driver air-starts the airplane 1,500 ft MSL over the
Central Valley 25 nm before MOD and couples the autopilot to GPS on LIN MOD
HYP COR. A bench hook (`docs/images/fuelring1/kit/fuelclimb.py`) then flies
the power and the vertical: full throttle to 8,500 ft, a 140 KIAS cruise on
the plugin's throttle hold, a 500 fpm descent to 2,500 ft arriving 18 nm past
HYP. It logs X-Plane's fuel flow and fuel on board at 5 Hz from its own RREF
socket. Every phase ran; arrival was logged with 105.67 kg (38.8 gal) aboard.
Raw recording, hook log and session timeline: `docs/images/fuelring1/run1/`.

What the flight was, measured from the recording (it was not the climb the
hook was written for):

- **The climb was a cruise climb.** The hook caps the commanded rate at 1,000
  fpm, and at full power the X-Plane SR22 reached that cap with speed to spare,
  so it climbed at about 150 KIAS (163 KTAS, no wind) instead of the 100 KIAS
  target. Climb flow 20.6 gph against 16.7 gph in cruise: the climb's fuel per
  mile was only 1.2 times the cruise's, not the 2.9 of the model.
- **The mixture was not the hook's.** The SR22's mixture read back 0.62 in the
  climb and 1.0 in cruise whatever the hook wrote, so the planned leaning did
  not happen; the cruise flow is X-Plane's own.

Plan numbers for `planned` are the flight's own measured cruise (16.7 gph, 159
KTAS), so it shows the method with a perfect plan; section 1.2 gives the
sensitivity to a wrong one. Fuel at the destination: 38.8 gal.

| Moment | Alt (ft) | FF (gph) | GS (kt) | To go (nm) | live | avg5 | avg10 | planned | blank | settled |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 min after the start | 3,730 | 21.6 | 167 | 69.2 | -2.4 | -2.4 | -2.4 | -0.7 | - | -0.7 |
| mid-climb | 5,673 | 21.3 | 165 | 64.6 | -2.4 | -2.4 | -2.4 | -0.9 | - | -0.9 |
| top of climb | 8,487 | 17.1 | 153 | 58.1 | -1.6 | -2.4 | -2.5 | -1.2 | - | -1.2 |
| TOC + 5 min | 8,501 | 16.8 | 159 | 46.2 | -1.4 | -1.4 | -1.9 | -1.3 | - | -1.3 |
| top of descent | 8,488 | 16.3 | 160 | 33.5 | -1.2 | -1.3 | -1.3 | -1.2 | -1.2 | -1.3 |
| mid-descent | 5,156 | 9.5 | 151 | 16.4 | +0.1 | +0.1 | -0.2 | +0.1 | +0.1 | -0.6 |

| Estimator | Worst low in climb | Worst high anywhere | Mean abs error, cruise | Shown from |
|---|---|---|---|---|
| live | -3.6 | **+1.0** | 1.36 | takeoff |
| avg5 | -2.6 | +0.1 | 1.63 | takeoff |
| avg10 | -2.6 | +0.1 | 1.89 | takeoff |
| planned | -1.2 | +0.7 | 1.31 | takeoff |
| blank | - | +0.7 | 1.33 | 11 min (TOC + 5 min) |
| settled | -1.2 | **+0.0** | 1.31 | takeoff (with plan numbers) |

![Run 1: each estimator's error against time](images/fuelring1/xplane_run1_errors.png)

What run 1 shows, and does not:

- **It confirms the direction of every error the model predicts, on a real
  engine model.** `live` reads low through the climb in proportion to the
  climb's extra fuel per mile, and reads **high** (+1.0 gal) at the top of
  descent, where the power comes off with 33 nm to go. `settled` never reads
  high; its steady -1.3 gal in cruise is the descent costing less than the
  cruise rate it charges, and it closes to zero at arrival.
- **It does not test the hard climb case.** With the climb only 1.2 times the
  cruise fuel per mile, the climb error is 2-4 gal, not 29. The size of that
  error scales with the climb-to-cruise ratio and the distance to go, which is
  why the model trip in 1.2 is the one that shows it.
- **"Settled" took 5 minutes to arrive after levelling off, not 2**, because
  the throttle hold was still settling the speed. The build row should tune the
  flow band on recordings, not on the model.

**Run 2**, session `e5d1276a0355`, flown 2026-12-24 10:37Z, is the same
flight with the rate cap raised from 1,000 to 2,500 fpm, so that the speed
trim can hold the climb nearer 100 KIAS, and with no leaning. Raw files:
`docs/images/fuelring1/run2/`. The climb averaged 115 KIAS at 1,580 fpm, 21.1
gph and 124 kt over the ground; the cruise 16.7 gph at 159 kt. The climb's fuel
per mile was **1.6 times** the cruise's. The trip burned 7.5 gal from the start
of the climb to arrival, which was logged with 38.6 gal aboard.

| Moment | Alt (ft) | FF (gph) | GS (kt) | To go (nm) | live | avg5 | avg10 | planned | blank | settled |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 min after the start | 3,274 | 20.8 | 112 | 72.4 | **-6.3** | -5.4 | -5.4 | -0.4 | - | -0.4 |
| mid-climb | 5,155 | 21.4 | 149 | 70.0 | -3.4 | -5.6 | -5.6 | -0.7 | - | -0.7 |
| top of climb | 8,488 | 16.2 | 136 | 65.7 | -2.0 | -5.0 | -5.0 | -1.0 | - | -1.0 |
| TOC + 2 min | 8,502 | 17.2 | 159 | 61.5 | -1.3 | -3.1 | -3.7 | -1.3 | -1.3 | -1.6 |
| TOC + 5 min | 8,501 | 16.6 | 159 | 55.3 | -1.3 | -1.5 | -2.8 | -1.3 | -1.3 | -1.3 |
| top of descent | 8,489 | 16.3 | 160 | 33.5 | -1.2 | -1.3 | -1.3 | -1.2 | -1.2 | -1.3 |
| mid-descent | 5,157 | 9.5 | 151 | 16.4 | +0.1 | +0.0 | -0.2 | +0.1 | +0.1 | -0.6 |

| Estimator | Worst low in climb | Worst high anywhere | Mean abs error, cruise | Shown from |
|---|---|---|---|---|
| live | **-9.8** | +0.7 | 1.34 | takeoff |
| avg5 | -6.5 | +0.1 | 1.95 | takeoff |
| avg10 | -6.5 | +0.1 | 2.47 | takeoff |
| planned | -1.0 | +0.7 | 1.27 | takeoff |
| blank | - | +0.7 | 1.31 | 7 min (TOC + 2 min) |
| settled | -1.0 | **+0.0** | 1.33 | takeoff (with plan numbers) |

![Run 2: each estimator's error against time](images/fuelring1/xplane_run2_errors.png)

- **`live` read 9.8 gal low on a trip that burned 7.5 gal.** At 81 s, with the
  speed trim momentarily at 95 kt over the ground and 21.6 gph, it projected
  16.7 gal to go over 72 nm: the figure on the glass would have been 29.5 gal
  against the 38.6 the airplane landed with. That is the cry-wolf case, on a
  real engine model, on a 72 nm leg.
- **Averaging is worse than `live` by the top of climb** (-5.0 against -2.0)
  and still 3 gal low two minutes later, as the model predicts.
- **`settled` stays inside -1.6 to +0.0 gal for the whole flight**, and is the
  only estimator that is never high.
- With a plan flow 15 % low (14.2 gph; `--plan-ff 14.2`), `planned` and
  `settled` read up to +0.9 gal high before the first settle: the plan's error,
  as in the model.

### 1.4 Recommendation

**Recommendation: `settled`. The fuel plugin projects fuel over destination,
range and the rings from the last settled stretch of flight, holds that rate
through climbs, descents and manoeuvres, and before the first settle uses the
pilot's planned cruise numbers if set, or shows no figure.** It publishes which
of those it is doing (`FUELEST`, section 7), and the glass says so in words:
no tag when settled, `PLAN` before the first settle with plan numbers,
`SETTLING` with no figure before it without them, and `CRZ RATE` while the
rate is held (section 6; the words are Bill's).

Reasons:

- It is the closest estimator across the model and both X-Plane runs, and once
  the flight has settled it never read high in any of them. Before the first
  settle it can read high even with a perfect plan: +1.8 gal one minute after
  takeoff in the model (section 1.2), +0.0 in run 2. That mechanism is listed
  below.
- It matches what the handbooks ask a pilot to do: the IPH says pilots "may
  record the time and fuel remaining at the top of climb (TOC)" for fuel state
  awareness (FAA-H-8083-16B, PDF p. 112), and the PHAK reminds that fuel
  planning must allow for the "higher fuel burn during climb. Remember that
  ground speed during climb is less than during cruise flight at the same
  airspeed" (FAA-H-8083-25C, PDF p. 399). The first honest in-flight check is
  at the top of climb; before it, the plan is the best figure there is.
- It keeps the engine's state on the bus (roadmap section 9, governing rule):
  the plugin decides "settled", "held" and "planned", and the display shows the
  word. No display reconstructs a phase from `VS`.

What it gets wrong, stated for the FHA row:

- **A real change while held is late.** A headwind that rises during a long
  cruise descent is not seen until the next settle. The fuel on board stays
  live (it is the integral), only the projection is held.
- **A long climb with no plan numbers shows nothing** for its length. Bill may
  prefer `planned` to be required for the feature (section 11, D2).
- **Step climbs** re-settle at the new level within two minutes; during the
  step the old level's rate is held.
- **The planned figure reads high before the first settle, even with a
  perfect plan.** The unflown rest of the climb is charged at cruise fuel per
  mile, not at the climb's: +1.8 gal one minute after takeoff in the model,
  with the plan equal to the model's own cruise. The size is the remaining
  climb distance times the difference in fuel per mile, so it grows with a
  heavier airplane, a hotter day or a higher cruise. (S1 of the Safety and
  Compliance review.)
- **The planned figure is the pilot's**, and adds the plan's own error on top:
  +4.6 gal high for a plan flow 15 % low, in the model.
- **The present leg's wind is applied to every remaining leg.** A dogleg whose
  later legs are into wind reads high. `live` has the same limit.

Considered and not recommended:

- `live`: fails the purpose. A caution on it cries wolf on most departures.
- `avg5`, `avg10`: wrong for 5 to 10 minutes after every change, and hides
  real ones.
- `blank` alone: honest, but drops the figure for the whole climb when the
  pilot has plan numbers to offer.

## 2. Reserves: day VFR, night VFR, IFR, IFR with an alternate

### 2.1 The rules, as currently written

Read in the eCFR as issued 2026-12-21; the 1-1-25 print edition (local corpus:
91.151, 91.167 and 91.169 in vol. 2, PDF pp. 723 and 726-727; 1.1 in vol. 1)
has the same text. The eCFR's version history
shows no substantive change to 91.151, 91.167 or 91.169 since 2016-12-30.

- **14 CFR 91.151(a):** "No person may begin a flight in an airplane under VFR
  conditions unless (considering wind and forecast weather conditions) there is
  enough fuel to fly to the first point of intended landing and, assuming
  normal cruising speed-- (1) During the day, to fly after that for at least 30
  minutes; or (2) At night, to fly after that for at least 45 minutes."
- **14 CFR 91.167(a):** "No person may operate a civil aircraft in IFR
  conditions unless it carries enough fuel (considering weather reports and
  forecasts and weather conditions) to-- (1) Complete the flight to the first
  airport of intended landing; (2) Except as provided in paragraph (b) of this
  section, fly from that airport to the alternate airport; and (3) Fly after
  that for 45 minutes at normal cruising speed". Paragraph (b) waives (a)(2)
  with an instrument approach at the destination and, for 1 hour either side of
  the ETA, a ceiling of at least 2,000 ft and visibility of at least 3 sm.
- **14 CFR 91.169(a)(2), (b):** the alternate on the IFR flight plan, with the
  same 1-2-3 exception.
- **14 CFR 1.1:** "Night means the time between the end of evening civil
  twilight and the beginning of morning civil twilight, as published in the Air
  Almanac, converted to local time."

Two things in the text shape the design:

- **"Normal cruising speed."** Both rules state the reserve as time at normal
  cruise. Converting the reserve minutes to gallons at this instant's flow
  would make it 60 % larger in the climb (26 gph against 16). The reserve in
  gallons is the minutes times the **cruise** flow. Before the first settle
  that is the pilot's planned cruise flow. Once the flight has settled it is
  **the larger of the planned flow and the settled flow** (S6 of the Safety and
  Compliance review): a pilot who types a leaned book figure of 13 gph and flies
  at 16.7 gph would otherwise get a 45-minute reserve of 9.8 gal against the
  12.5 gal those 45 minutes really burn, and a reserve ring 2.8 gal too large.
  Run 1 shows the case is real: the SR22 held full rich in cruise whatever was
  written to its mixture.
- **91.151 is a rule about beginning a flight; 91.167 is an operating rule in
  IFR conditions.** Neither is something a display can check: the glass does not
  know the forecast, whether the 1-2-3 exception applies, or whether the
  conditions are IFR.

### 2.2 The rings

**Recommendation: two rings at most, never four.**

| Ring | Meaning | Fuel it spends |
|---|---|---|
| Total range | where the airplane could be when the tanks run dry | all of `FUELREM` |
| Reserve | where the airplane could be and still have the reserve left | `FUELREM - FUELRSVQ` |

The reserve ring uses the **one reserve that applies to this flight** (section
3): day VFR, night VFR or IFR, each the pilot's own minutes. IFR with an
alternate keeps the IFR reserve ring and adds a figure, not a third ring
(section 4). Both rings are wind-shaped (section 5). When only reserve fuel is
left, the reserve ring has no radius and is not drawn; what the glass does then
is an alert question, out of scope here (FUELMM2).

Whether to draw the total ring at all is Bill's (D3). It is the Garmin
convention and BRF1 asks for it. Against it: it is the ring that means "the
engine stops here", and a pilot under pressure may read it as reachable.

**A safety constraint either way (Safety and Compliance, D3 input): the total
ring is never drawn alone.** When there is no reserve ring (the reserve that
applies is UNSET, or only reserve fuel is left), there is no total ring either.
Otherwise the "tanks dry" line is the only ring on the glass at exactly the
moment it is most likely to be read as reachable.

### 2.3 Not implying legality

- **Words.** The reserve ring is labelled with its minutes and the reason they
  apply, for example `RSV 45 NIGHT`. Never "legal", "required", "VFR OK",
  "91.151", or a check mark. A rule number appears only in the configurator's
  help text, as PERF1 already does, as the source of the default the pilot may
  type.
- **No pass or fail.** The ring is a distance. Nothing on the glass compares the
  plan with a rule. FUELMM2's caution compares the destination fuel with the
  pilot's own reserve, and says so.
- **The pilot's number.** The reserve minutes are the pilot's settings, and may
  be larger than the rule's. The glass shows the minutes in use, not the rule.
- **Planning stays the pilot's.** 91.151 asks for the check before the flight
  begins, considering forecast wind and weather. The ring answers a different
  question, in flight, with today's wind at today's altitude.
- **The same rule off the glass.** The configurator's help text names
  91.151(a) and 91.167(a)(3) as the source of the suggested minutes, says the
  device does not check them, and never calls them a "legal minimum".
  FUELMM2's caution text, once amended, follows the same rule.
- **The tank gauges stay primary**, said in the pilot-facing text as well as in
  this document: the figures here derive from fuel flow and the pilot's load,
  and are not a measurement of the fuel in the tanks.

## 3. Where each setting lives

### 3.1 The pilot's reserves and cruise numbers: the aircraft profile

**Recommendation: as proposed, with two more numbers.** PERF1's single
`reserve_min` becomes three, and the profile gains the planned cruise flow and
true airspeed that sections 1 and 2.1 need:

| Field | Units | Used for |
|---|---|---|
| `reserve_day_vfr_min` | minutes | the reserve ring and FUELMM2, VFR by day |
| `reserve_night_vfr_min` | minutes | VFR at night |
| `reserve_ifr_min` | minutes | IFR, day or night |
| `cruise_ff_gph` | gal/hr | the reserve in gallons; the planned figure before the first settle |
| `cruise_tas_kt` | kt | the planned figure before the first settle |

- Every field optional, no default (PERF1's guardrail). The help text names
  91.151(a) and 91.167(a)(3) and the minutes they give (30, 45, 45), enforcing
  none of them.
- Two numbers are not a performance table, so PERF1's "no tables" guardrail
  holds. They are the numbers a pilot writes on a nav log.
- **Delivery:** the `fixgw:` block into the `fuel` plugin's config, as GLIDE1
  delivers the glide ratio (`docs/glide_guidance.md` section 3). Nothing on the
  bus changes them in flight, so they are not keys.
- **Migration:** `reserve_min` is stored but has never been delivered
  (makerplane-data#332), so no device reads it. The configurator copies an
  existing value into all three on the first edit and says so.

### 3.2 VFR or IFR, and the alternate: the flight plan

**Recommendation: as proposed.** They belong to the flight, so they live on
the flight plan, set on the FPL page and published by the flight plan engine
(`FPLRULES`, `FPLALTN`, `FPLALTNDIS`, section 7). Today the plan carries
neither (pyEfis `flightplan/`, fix-gateway `database/flightplan.yaml`).

- **No rules entered:** the `fuel` plugin uses the largest reserve the pilot has
  set, and says `RULES?` beside the ring. Recommended over assuming VFR,
  because the error then reads short, not long.
- **Cancelling IFR in flight** is an FPL page change to VFR; the ring follows
  at once.

### 3.3 Day or night, and when it changes

**Recommendation: automatic, from the sun, in the `fuel` plugin, with a pilot
override.** 14 CFR 1.1 defines night by civil twilight, which is the sun 6 deg
below the horizon. The plugin reads `TIMEZ` and calls the reserve a night one
if the sun is below -6 deg at **any of three moments: now, at the airplane;
and at the ETA (`FPLDESTETE`) and 30 minutes after it, at the destination**
(`FPLDESTIDX`, section 7). With no destination, all three are taken at the
airplane.

- **Why three moments.** The rule's text does not say at which moment day or
  night is decided. The plugin takes the cautious reading: a night reserve if
  any of now, the ETA, or the half hour after the ETA is in the dark. (Wording
  from S3 of the Safety and Compliance review: the document does not interpret
  the rule.)
- **Why the destination's position** (S2 of the review). At US latitudes a 300
  nm east-west leg moves civil twilight by 24 to 30 minutes (24.4 min at 35
  deg N, 29.9 at 48 deg N). Taken at the airplane, an eastbound evening flight
  45 deg N with 300 nm to go, twilight at the destination 10 minutes after the
  ETA, reads the sun at -4.8 deg at ETA + 30 (day) when at the destination it
  is -9.2 deg (night): a day reserve ring 15 minutes of cruise flow too large,
  worst early in the leg, where the continue-or-divert decision is made. The
  plan already carries the destination's position, so the error costs nothing
  to remove.
- **When it changes in flight.** The reserve becomes a night one when the ETA
  plus 30 minutes crosses evening twilight, so on an evening flight the reserve
  ring shrinks about 30 minutes plus the time to go before dusk, once, and the
  label changes from `RSV 30 DAY` to `RSV 45 NIGHT`. A morning flight changes
  the other way. The change is a fact about the flight and is shown, not hidden.
- **Hysteresis, one way** (S4): the switch to NIGHT is immediate; the switch
  back to DAY waits until the day condition has held for 5 minutes. A
  groundspeed wobble at the threshold then errs short, never long.
- **No time or no position on the bus** (`TIMEZ`, or `LAT`/`LONG`, old or
  failed): night, labelled `TIME?`. The error reads short.
- **Override:** `FUELCMD` gains `RSV AUTO`, `RSV DAY`, `RSV NIGHT`, answered
  like every fuel command (`FUELCMDACK`, `FUELMSG`). It shows on the glass in
  the ring's label, for example `RSV 30 DAY PILOT` (the words are Bill's), so a
  pilot-set day reserve at dusk never looks like the automatic one (S5). It is
  **not persisted**: it clears at the next fuel load, on a RESTORED load, on a
  gateway restart, and when the destination changes (Product: a quick turn
  with no fuel added would otherwise carry it into the next leg).
- **IFR** uses the IFR reserve by day and night.

The solar arithmetic is the Meeus algorithm pyEfis already carries for SVS
lighting (`instruments/ai/sun_position.py`). The gateway needs its own copy (it
cannot import pyEfis); the build row pins the two against each other with a
shared table of times, places and elevations.

## 4. The alternate

**Recommendation: the rings stay "from the airplane, to reserve"; the
alternate gets its own figure, fuel at the alternate, beside fuel over
destination.**

What a ring can show honestly: where the airplane can go **from here**, in a
straight line, and still land with the reserve. That is the diversion question,
and it is the same whether the flight is VFR or IFR.

What a ring cannot show: destination **then** alternate. The alternate fuel of
91.167(a)(2) is spent on a path through the destination, not in any direction
from the airplane. Two ways to force it into a ring both mislead:

- **Shrink the reserve ring by the destination-to-alternate fuel.** The ring
  then claims that every airport inside it can be reached with the alternate's
  fuel still aboard. If the pilot diverts to one of them, that fuel is not
  needed, so the ring reads short for every diversion. And it still does not
  say whether the alternate itself can be reached via the destination.
- **A ring centred on the destination.** It answers a question nobody asks in
  flight, and moves as the destination is changed.

The figure: **`FUELALTN`, fuel at the alternate via the destination** =
`FUELDEST - FPLALTNDIS * basis`, where the basis is section 1's fuel per mile.
On the glass, under fuel over destination: `KSBP VIA KSMX 9.6 GAL` (section 6).
The map can also mark the alternate with that figure. Shown only when the plan
names an alternate, and it carries the same `FUELEST` tags as fuel over
destination (`PLAN`, `CRZ RATE`, `SETTLING`).

**It reads high, systematically** (S7 of the Safety and Compliance review).
Every item it leaves out costs fuel and none refunds any: the missed approach
at the destination (FUELC5's `FPLDESTETE` excludes it), the climb out of the
destination (section 1's climb defect again, cruise fuel per mile charged to a
leg that begins at full power), routing longer than the great circle, and a
lower cruise altitude on a short leg. The wind on the destination-to-alternate
leg is taken as today's. An option for Bill, not a recommendation: an optional
profile allowance in gallons for the missed approach and the climb, with no
default, subtracted from `FUELALTN` (D8).

## 5. Wind

**Recommendation: a wind-shaped ring, computed in the `fuel` plugin from the
settled true airspeed and the current wind. No ring without a wind source.**

The geometry is exact, and simple. In a steady wind `W`, flying at true
airspeed `V` for an endurance `E`, the airplane can reach any point of a
**circle of radius `V*E` whose centre has drifted `W*E` downwind** of it. No
radial march is needed: the shape is a shifted circle, described by three
numbers (section 7). This differs from the glide ring, which needs radials
because terrain cuts it; fuel range is not cut by terrain.

A circle at the present groundspeed (`FUELRNG`'s radius, centred on the
airplane) is right only along the present track:

| 2.5 h endurance, 150 KTAS, 20 kt wind | Along track | Back the other way | Abeam |
|---|---|---|---|
| Truth, tailwind (shifted circle) | 425 nm | 325 nm | 372 nm |
| Present-GS circle, tailwind (170 kt) | 425 nm | **425 nm, 100 nm long** | 425 nm, 53 nm long |
| Truth, headwind | 325 nm | 425 nm | 372 nm |
| Present-GS circle, headwind (130 kt) | 325 nm | 325 nm, 100 nm short | 325 nm, 47 nm short |

With a tailwind the present-GS circle overstates the range back upwind by
`2*W*E`, and turning back toward the departure airport is the commonest
diversion there is. That is the unsafe direction, at its largest exactly where
it matters. Frame 2 (section 9) shows both outlines on the same map.

What the wind-shaped ring still gets wrong, named for the FHA row: the wind at
the present altitude now is assumed for the whole endurance. Over hours the
wind changes with time, place and altitude, so the ring's error grows with its
size. The turn onto a new heading and the descent at the end are left out
(minutes against hours). It is a planning aid in the Garmin sense, not a
boundary.

**The wind is held with the basis** (S8 of the review). A wind error of `e`
moves the ring's centre by `e*E`: 10 kt over a 4 h endurance is 40 nm. So the
ring takes the wind averaged over the same settled window as the basis, and
holds it while the basis is held, so a turn or a gust does not swing a 4-hour
ring. `WINDDIR` is magnetic and the ring's centre is true: the variation is
`MAGVAR`, and with `MAGVAR` not fresh there is no ring. **A `bad` wind** (the
compute stage holds the last good wind and flags it `bad` while its turn and
slip gate is closed, WIND2): the ring is kept, and carries `bad` to the glass;
it is never published clean.

**No wind source** (no `TAS` or `HEAD`, so `WINDSPD` is never computed): no
ring, as GLIDE1's ruling D4 decided for the glide ring. The range along the
present track (`FUELRNG`) is still a number, because along the track the
groundspeed is the truth. This is Bill's call again for fuel (D5); the case for
consistency with the glide ring is strong.

## 6. The number: fuel over destination on the glass

**Placement.** Recommended in two places, both reading the same keys:

1. **The moving map**, a fixed box in a corner beside the rings, so the figure
   and the picture are read together: `FUEL OVER KSMX` over the value, and when
   an alternate is set, `KSBP VIA KSMX` under it. This is the prominent place.
2. **The EMS2 fuel strip**, beside REM and END: FUELMM8 (pyEfis#906) already
   drafts a DEST readout there. It should take this label and these states.

The FPL page destination row is a third candidate (Garmin puts FOD on the nav
data bar and the trip planning page). It is left to Bill (D6), because the FPL
page is already dense.

**Label.** `FUEL OVER` and the destination's identifier, for example
`FUEL OVER KSMX` (Bill's term, "fuel over destination", with the ident in place
of the word so it is clear which airport the figure is for). Gallons, one
decimal, signed: a negative figure is shown as negative, never clamped to 0.

**States.** Each comes from a key the plugin writes (section 7); the display
maps it to words.

| Condition | Key state | The box shows |
|---|---|---|
| Settled, all inputs fresh | `FUELDEST` valid, `FUELEST` SETTLED | `FUEL OVER KSMX` `18.4 GAL` |
| Before the first settle, plan numbers set | valid, PLANNED | `18.4 GAL` and `PLAN` |
| Before the first settle, none set | `fail`, NO BASIS | `----` and `SETTLING` |
| Climbing, descending or manoeuvring after a settle | valid, HELD | `18.4 GAL` and `CRZ RATE` |
| No active plan | `fail` (FUELC6) | `----` and `NO PLAN` |
| VECTORS | `fail` (FUELC6), `FPLPHASE` VECTORS | `----` and `VECTORS` |
| No fuel load set | `fail` (`FUELSTAT` without SET) | `----` and `NO FUEL LOAD` |
| Load restored and not confirmed, or a flow gap | `bad` (RESTORED or GAP) | the value, in the numeric gauge's existing bad look, and `UNCONFIRMED` |
| The `fuel` plugin stopped, or any input old | `old` | the value in the existing stale look |
| Below zero | valid | `-3.2 GAL` |

`----`, the tags and the stale and bad looks are the numeric gauge's existing
conventions (pyEfis `docs/fuel_computer.md`, "The strip"). How each looks is
Bill's (no colour is chosen here). Frame 4 shows every state.

Why these words (Product's review, P1-P3; the words themselves are Bill's):

- **`SETTLING`, not `CLIMB`.** NO BASIS means "not settled yet, no plan
  numbers"; it does not mean climbing. In run 1 the airplane was level for 5
  minutes before it settled. A phase word would also be the display naming a
  phase the plugin never decided.
- **`CRZ RATE`, not `HELD`.** The figure is not frozen: `FUELREM` stays live and
  the figure keeps falling; only the rate is held. "HELD" also collides with a
  holding pattern, on exactly the IFR flights where the figure matters.
- **`VECTORS`, not `NO PLAN`.** A pilot being vectored has an active plan.

**The alternate's line** (P4) names the via: `KSBP VIA KSMX 9.6 GAL`, so it is
not read as the fuel for a straight diversion to KSBP (which would be more).

**Precision** (P5, a look, D10). One decimal claims a tenth of a gallon the
projection does not have (settled -1.6 to +0.0 gal in run 2; +4.6 with a plan
flow 15 % low in the model). Whole gallons for the projections, with `FUELREM`
as it is, would read honestly. Recommended; Bill's call.

## 7. Proposed keys (a roadmap section 9.1 block)

The block below is written to be pasted into MAOS-DESIGN
`docs/AVIONICS_STACK_ROADMAP.md` section 9.1, amending "Fuel computer (flow
totalizer)", once it is ratified. No key in it exists yet, and this item mints
none.

---

**Fuel range and fuel over destination (amends "Fuel computer (flow
totalizer)")**: *proposed* 2026-12-23, design ratified by Bill 2026-12-24 (FUELRING1, AER-8789, pyEfis
`docs/fuel_range_rings.md`; CAP-304). Fuel over destination, range and the
range rings are projected from the last settled stretch of flight, not this
instant's flow, and the reserve in use is chosen from the flight's rules and
the sun. Every output comes from the `fuel` plugin, except the flight plan's
rules and alternate (the flight plan engine) and the map toggle (the panel).

| Key | Meaning | Writer / derivation |
|---|---|---|
| `FUELDEST` (changed) | Fuel over destination, gal: `FUELREM - basis * FPLDESTDIS`, where the basis is the fuel per nm `FUELEST` names. `fail` with NO BASIS, as well as FUELC6's cases | `fuel` plugin |
| `FUELRNG` (changed) | Range along the present track, nm: `FUELREM / basis` | `fuel` plugin |
| `FUELEST` | Basis status, `int` bitfield: `0x01` SETTLED (from the last 2 min of settled flight), `0x02` HELD (a settled basis, held while not settled), `0x04` PLANNED (the profile's cruise numbers, before the first settle), `0x08` NO BASIS. Exactly one of the four is set | `fuel` plugin, 1 s, `tol` 2000 |
| `FUELRSV` | Reserve in use, minutes, `int` | `fuel` plugin, from the profile's three reserves |
| `FUELRSVSTAT` | Why, `int` bitfield: `0x01` DAY VFR, `0x02` NIGHT VFR, `0x04` IFR, `0x08` PILOT (an `RSV DAY`/`RSV NIGHT` override), `0x10` RULES? (no rules on the plan: the largest reserve set), `0x20` TIME? (no fresh `TIMEZ` or position: night), `0x40` UNSET (the reserve that applies is not set: no reserve ring) | `fuel` plugin |
| `FUELRSVQ` | Reserve in gallons: `FUELRSV / 60 *` the cruise flow: the profile's before the first settle, the larger of the profile's and the settled basis's after it | `fuel` plugin |
| `FUELALTN` | Fuel at the alternate via the destination, gal: `FUELDEST - basis * FPLALTNDIS`. `fail` with no alternate; carries `FUELEST`'s state | `fuel` plugin (FUELRING8) |
| `FUELRNGR<r>` | Ring radius, nm: the still-air range, the basis TAS times the endurance (`FUELREM`, or for r = 2 `FUELREM - FUELRSVQ`, over the basis flow). `r` = 1 (total) or 2 (reserve), a literal | `fuel` plugin |
| `FUELRNGB<r>` | Ring centre, bearing from the airplane, **true**, deg | `fuel` plugin |
| `FUELRNGD<r>` | Ring centre, distance from the airplane, nm (the drift over the endurance of the wind held with the basis) | `fuel` plugin. All three `fail` with no wind, no `MAGVAR`, no basis, or (r = 2) a reserve UNSET or no fuel above it; r = 1 also fails whenever r = 2 does (the total ring is never drawn alone); `bad` while the wind is `bad` |
| `FPLRULES` | Flight rules, `int`: 0 unset, 1 VFR, 2 IFR | flight plan engine, set by `FPLCMD RULES VFR\|IFR` |
| `FPLALTN` | Alternate airport ident, `str`, empty for none | flight plan engine, set by `FPLCMD ALTN <ident> <lat> <lon>`: the engine has no navdata, so the panel resolves the ident and sends the position, as a direct-to does (`DTOID`/`DTOLAT`/`DTOLON`) |
| `FPLALTNLAT`, `FPLALTNLON` | The alternate's position, deg, as sent | flight plan engine; persisted with the plan |
| `FPLALTNDIS` | Distance destination to alternate, nm, great circle, from the destination slot to `FPLALTNLAT/LON` | flight plan engine; `fail` with no alternate |
| `FPLDESTIDX` | Slot index of the destination in the active plan (the slot `FPLDESTDIS` measures to), so its position and ident are `FPLfLAT/LON/ID` of that slot | flight plan engine, beside `FPLDESTDIS` (FUELC5); `fail` with no plan or in VECTORS |
| `MAPFUEL` | Map layer toggle for the fuel rings | the panel, under the map-layer-toggle block |

**Proposed frozen decisions:** (a) One writer per key, as listed. The display
never re-derives a basis, a reserve or a ring (section 9, governing rule).
(b) Reserves are converted to gallons at a cruise flow, never this instant's
(91.151, 91.167: "normal cruising speed"). (c) Ring centres are **true**
bearings, because the map draws in true. (d) A ring is published only when
every input is fresh and a wind is known: no still-air ring, no ring at this
instant's groundspeed. (e) No alert, threshold, colour or default value belongs
to this block; the profile's reserves and cruise numbers have no default.
(f) `FUELCMD` gains `RSV AUTO|DAY|NIGHT`; the override is never persisted and
clears at the next load, on a RESTORED load, on a restart and on a new
destination. (g) The total ring
is never published while the reserve ring is not.

---

Why `FUELDEST` and `FUELRNG` change meaning instead of new keys being added:
no consumer reads either yet (pyEfis `dev` 775b7e84; FUELMM2 and FUELMM8 are
drafts). A second, honest key beside a dishonest one would leave the
dishonest one for the next consumer to pick.

## 8. Hazard: draft FHA rows

For Safety and Compliance, in the form of the glide brief's section 8; revised
for its review (S10). Severities are **TBD, with candidates**, as GLD-1 and
GLD-2 were. The anchors: AC 23.1309-1E Appendix 1 grades the display of fuel
level Minor, on the ground that the "pilot is required to calculate fuel range
and endurance during normal flight planning operations" (p. A1-9), and the
misleading display of fuel flow Major (p. A1-10). These figures derive from
fuel flow and are built for in-flight decisions, beyond that planning
assumption, so a misleading-high figure is a candidate Major, rising toward
Hazardous if the glass or a caution ever invites the pilot to use it in place
of the tank gauges and their own plan.

| Failure | Effect on the pilot | Mechanism and mitigation | Candidate |
|---|---|---|---|
| Every figure and ring reads high by a fixed amount | Continues on fuel that is not there | **Inherited from the totalizer:** a wrong load entered, fuel lost upstream of the flow transducer (a leak, a cap) or never metered. The rings make a wrong load look authoritative: the stack's straightest path to exhaustion. Mitigated by the fuel computer's load confirmation and RESTORED flag (FUELC1), and the tank gauges as primary, not here | Maj |
| Fuel over destination reads high | Continues to a destination the fuel will not reach with the reserve | The basis never takes a descent's low flow (settled, held); RESTORED and GAP carry through as `bad` | Maj |
| PLAN figure reads high before the first settle | As above | The unflown climb charged at cruise fuel per mile (S1, section 1.4); tagged `PLAN`, replaced at the first settle | Maj |
| Plan numbers wrong | Planned figure off by the plan error | Shown only before the first settle, tagged `PLAN` | Maj (high) / Min (low) |
| Basis wrong after a course change | Figure high on a diversion upwind | Track test in the settle window (S9); later legs into wind are not charged (named, not mitigated) | Maj |
| Reads low | Unneeded diversion; a caution that cries wolf trains the pilot to ignore it | The climb's flow is never projected; the defect FUELRING1 fixes | Min, re-graded with FUELMM2 |
| Reserve in gallons understated | Reserve ring too large; FUELMM2's caution late | Planned flow below the flow flown; the larger of planned and settled after the first settle (S6) | Maj |
| Night recognised late | Day reserve near dusk | Twilight at the destination for the ETA moments (S2); one-way hysteresis (S4); no time or position = night | Maj |
| Reserve override stale or unseen | Day reserve at night | Override shown in the label, never persisted (S5) | Maj |
| Rules not entered | A VFR reserve on an IFR flight | No rules = the largest reserve set, labelled `RULES?` | Maj |
| Fuel at the alternate reads high | Continues toward an alternate that cannot be reached with reserve | Missed approach, climb out, routing and altitude not charged (S7); same `FUELEST` tags; optional allowance (D8) | Maj |
| Ring offset | Turns toward an airport outside the true reach | Wind-shaped; wind held with the basis; `bad` wind carried as `bad`; no ring without wind or `MAGVAR` (S8) | Maj |
| Only the total ring left on the glass | Reads the "tanks dry" line as reachable | The total ring is never drawn alone (frozen decision (g)) | Maj |
| Loss: no figure, no ring | Falls back on the gauges and the plan | Every state says why (section 6) | Min |

## 9. Sample frames

Rendered on the real pyEfis moving map, with the rings and the box painted over
it by `tools/render_fuelring_frames.py` from the formulas in sections 1 and 5.
**Every line style, colour and word size in them is a placeholder**: the look
is Bill's, and building the layer is out of scope. Commands to regenerate are in
`docs/images/fuelring1/README.md`.

**Frame 1, climb.** One minute after takeoff, 40 gal aboard, 20 kt headwind.
Left, today's projection from this instant's flow and groundspeed: a 126 nm
total ring and 2.8 gal over KBFL. Right, the proposal: the planned cruise
numbers, tagged `PLAN`, and rings shifted downwind.

![Frame 1: climb, today against proposed](images/fuelring1/fuelring_climb.png)

**Frame 2, wind.** Cruise with a 20 kt tailwind and 1.75 h to reserve. The
dashed circle at the present groundspeed reaches 70 nm too far back upwind
(`2*W*E`); the solid wind-shaped ring is right in every direction.

![Frame 2: present-GS circle against the wind-shaped ring](images/fuelring1/fuelring_wind.png)

**Frame 3, IFR with an alternate.** The reserve ring stays from the airplane.
Fuel over KBFL and fuel at KSBP via KBFL are figures in the box, and the
alternate is marked with its figure.

![Frame 3: IFR with an alternate](images/fuelring1/fuelring_alternate.png)

**Frame 4, the box in every state of section 6.** The figures are
illustrative.

![Frame 4: fuel over destination in each state](images/fuelring1/fuelring_states.png)

## 10. The build, as rows

Drafted `needs-Bill`. AVIONICS cannot push `makerplane/BACKLOG.md`, so Product
lands and publishes them (the handoff is on the board issue). Each is one repo
and one PR unless it says otherwise.

As landed and published by Product (AER-8826, maos-workspace 0ad3ecb9), all
`needs-Bill`, sub-issues of pyEfis#900:

| Id | Issue | What | Size | Depends on |
|---|---|---|---|---|
| FUELRING2 | [fix-gateway#680](https://github.com/billmallard/fix-gateway/issues/680) | The settled basis with the track test: `FUELEST`, and `FUELDEST`/`FUELRNG` on it (section 1.4). A replay test that fails on `dev` (run 2's one-minute point, 6.3 gal low), a hold trace and a wind-reversing turn | M | none |
| FUELRING3 | [makerplane-data#454](https://github.com/billmallard/makerplane-data/issues/454) | Profile: three reserves and the cruise flow and TAS in place of `reserve_min`; delivery through the `fixgw:` block (section 3.1). Owner AVIONICS-DATA | S | none |
| FUELRING4 | [fix-gateway#681](https://github.com/billmallard/fix-gateway/issues/681) | Flight plan engine: `FPLRULES`, `FPLALTN` with its position, `FPLALTNDIS`, `FPLDESTIDX`, and the `FPLCMD` verbs; persisted across a restart with inputs live (sections 3.2, 3.3, 7) | S | none |
| FUELRING5 | [pyEfis#982](https://github.com/billmallard/pyEfis/issues/982) | FPL page: rules and alternate fields; the panel resolves the alternate's ident and sends its position | S | FUELRING4 |
| FUELRING6 | [fix-gateway#682](https://github.com/billmallard/fix-gateway/issues/682) | Reserve selection (rules; the sun now at the airplane and the ETA moments at the destination; one-way hysteresis; an unpersisted override), `FUELRSV`, `FUELRSVSTAT`, `FUELRSVQ` at the larger of planned and settled flow; solar position pinned against pyEfis's table | M | FUELRING2, 4; FUELRING3 soft (the config can be set by hand) |
| FUELRING7 | [fix-gateway#683](https://github.com/billmallard/fix-gateway/issues/683) | Wind-shaped ring keys `FUELRNGR/B/D<r>`: wind held with the basis, `MAGVAR` required, a `bad` wind carried, the total ring never alone (section 5) | S | FUELRING2, 6 |
| FUELRING8 | [fix-gateway#684](https://github.com/billmallard/fix-gateway/issues/684) | `FUELALTN`, split out of FUELRING6 so D7's figure needs only the basis and `FPLALTNDIS` | S | FUELRING2, 4 |
| BRF1 | [pyEfis#782](https://github.com/billmallard/pyEfis/issues/782) (amended) | The map layer: rings from FUELRING7's keys, `MAPFUEL`, and the fuel-over-destination box with section 6's states | M | FUELRING7 |
| FUELMM8 | [pyEfis#906](https://github.com/billmallard/pyEfis/issues/906) (amended) | The EMS2 DEST readout takes section 6's label and states | S | FUELRING2 |
| FUELMM2 | [fix-gateway#584](https://github.com/billmallard/fix-gateway/issues/584) (amended) | `FUELDESTRES` from the new `FUELDEST` and `FUELRSVQ` | S | FUELRING2, 6 |

The FHA rows of section 8 land in `docs/safety/fha_avionics_stack.md` once
Safety and Compliance passes them, before FUELRING2 merges (Product).

Sequencing: FUELRING2 first. It alone removes the climb defect, and every other
row builds on its basis.

## 11. Decisions for Bill

**Ruled 2026-12-24 by Bill: all ten approved** (card `1b32c61e` on AER-8789).
D8, offered as an option, was approved: the alternate allowance is in.

**The look items are approved to build, not settled** (Bill, 2026-12-24,
relayed on AER-8789: he expects to judge the range ring by flying it on the
bench and to change it then). D3, D6 and D10 are therefore built as below,
with the alternative one setting away, and revisited after his bench flight:

| Item | Built first | Kept cheap to change |
|---|---|---|
| D3, the total ring | **D3-A, total and reserve rings**: the Garmin/BRF1 default, and the total ring never drawn alone | **D3-B, reserve ring only** is one map-layer option (`fuel_ring_total: true/false` on the layer); the gateway publishes both rings either way, so switching needs no gateway change |
| D6, placement | **The map box and the EMS2 strip** (BRF1, FUELMM8) | The FPL page destination row is not built; it reads the same keys, so adding it later is a screen-config change |
| D10, words and precision | `SETTLING`, `CRZ RATE`, `VECTORS`; whole gallons | Every state word comes from one table in the layer, and the precision is a widget option, so a wording change touches one place |

- **D1. The basis (section 1):** settled, holding through climbs and descents,
  planned before the first settle. *Recommended.*
- **D2. With no plan numbers:** show nothing until the first settle (`SETTLING`).
  *Recommended.* The alternative is to require plan numbers for the feature.
- **D3. The total ring:** draw it, as Garmin and BRF1 do, or the reserve ring
  only. *No recommendation on the look.* Safety and Compliance leans to the
  reserve ring only, and either way the total ring is never drawn alone
  (section 2.2): that part is a safety cue, not a look.
- **D4. Day or night:** automatic from the sun, now at the airplane and the
  ETA and half an hour after it at the destination; night when the time or
  position is unknown; a pilot override shown in the label and never
  persisted. *Recommended.*
- **D5. No wind source:** no ring, as GLIDE1 D4. *Recommended.*
- **D6. Placement of fuel over destination:** the map box and the EMS2 strip;
  the FPL page as well or not. *Recommended: map and EMS2; the FPL page is
  yours.*
- **D7. The alternate:** a figure, not a ring. *Recommended.*
- **D8. An allowance for the missed approach and the climb at the alternate:**
  an optional profile figure in gallons, no default, subtracted from fuel at
  the alternate. *Offered as an option; approved*, so it joins FUELRING3 (the
  profile field) and FUELRING8 (the subtraction) (section 4).
- **D9. Does FUELMM2's caution act on a PLANNED basis?** A plan flow 15 % low
  reads +4.6 gal high, which would suppress the caution exactly when the plan
  is optimistic. An alert question, Bill's; it sits in fix-gateway#584.
  *Recommended: no caution on a PLANNED basis; it acts from the first settle.*
- **D10. The looks Product raised:** the state words (`SETTLING`, `CRZ RATE`,
  `VECTORS`) and whole gallons for the projections (section 6). *Recommended
  as written; the words are yours.*

## 12. Sources, and what was searched

- 14 CFR 1.1, 91.151, 91.167, 91.169: eCFR as issued 2026-12-21 (versioner
  API), and the 1-1-25 edition in maos-workspace
  `reference/faa_text/CFR-2025-title14-vol2.txt` (91.151, 91.167, 91.169; PDF
  pp. 723, 726-727) and `CFR-2025-title14-vol1.txt` (1.1).
- AC 23.1309-1E, Appendix 1, pp. A1-9 and A1-10 (fuel level and fuel flow
  display severities), as cited in the Safety and Compliance review.
- FAA-H-8083-25C, Pilot's Handbook of Aeronautical Knowledge, ch. 16, PDF p.
  399 (climb burn and groundspeed in fuel planning); p. 61 of the PDF (operating
  without adequate fuel reserves).
- FAA-H-8083-16B, Instrument Procedures Handbook, "Fuel State Awareness", PDF
  p. 112 (fuel at the top of climb).
- AIM (2026-07-09), 5-5-15, Minimum Fuel Advisory, PDF p. 469: read; it governs
  phraseology with ATC and says nothing about a reserve figure on a display.
- AC 23.1311-1C: section 9.4 on digital readouts, as cited in fix-gateway
  `doc/fuel_computer.md` section 8; no new text read.
- Searched and silent on how a display should project fuel to a destination:
  FAA-H-8083-15B, FAA-H-8083-3C, AC 90-105A, AC 20-138D, the AIM. No FAA source
  found defines a fuel range ring.
- Garmin G1000 Pilot's Guide for the Cessna Nav III, 190-00498-08 Rev. A:
  Fuel Range Ring, PDF p. 179; Trip Planning, PDF pp. 265-267. Fetched from
  static.garmin.com; **not in the local corpus**, worth adding.
- Earlier work this builds on: fix-gateway `doc/fuel_computer.md` (FUELC1,
  sections 6 and 8), pyEfis `docs/fuel_mismanagement_spike.md` (FUELMM1),
  pyEfis `docs/glide_guidance.md` (GLIDE1, the ring rulings D4).
