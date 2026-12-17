# Fuel-mismanagement accidents, and what the cockpit could do about them (spike)

Backlog item FUELMM1 (pyEfis#901), under the fuel epic (pyEfis#900),
capability CAP-304. Written 2026-12-16 by Safety and Compliance. This is a
research spike: it builds nothing, adds no key and sets no threshold. Its
output is this document and a set of drafted backlog items, each of which
waits for Bill.

Nothing in the avionics stack is certified, approved or compliant. Every cue
proposed here is supplemental information on an experimental installation.
The tank gauges required by 14 CFR 91.205(b)(9) stay the primary fuel
indication, and no proposal here removes or replaces one.

## Summary

- **The problem is real, and it is mostly not hardware.** In the US, fuel
  management caused more than 50 accidents a year in 2011-2015 and about 100
  a year in non-commercial fixed-wing flying in 2022-2023. Exhaustion and
  starvation are now about equal in number. Fewer than 5% of NTSB investigations cited a
  fuel system failure; 95% cited people: planning, equipment use, experience
  in type (section 1).
- **The cockpit already holds most of the facts that break these chains.**
  The fuel computer (FUELC1-FUELC7) publishes fuel used, remaining by flow,
  endurance, range, fuel at the destination and the disagreement with the
  tanks. The tank gauges annunciate their own low limits. Crew alerting (CAS)
  can carry a line for any of them. What is missing is the step from "the
  number is on the bus" to "the pilot is told when it matters": the fuel
  computer brief deliberately chose no alert (its section 8, the named
  follow-on FUELC-ALRT), and none has been drafted since.
- **Seven items are drafted** (section 5), all `needs-Bill`, all
  annunciate-never-restrict. In order of the accident share they address:
  fuel at the destination below reserve (FUELMM2) and on the EMS strip
  (FUELMM8), a tank low while fuel remains in another (FUELMM3), the
  totalizer disagreeing with the tanks or loaded above them (FUELMM4), tank
  imbalance (FUELMM5), a pilot-set tank-switch reminder (FUELMM6), and the
  fuel load unset or unconfirmed at engine start (FUELMM7). The six alert
  items are the split of the fuel computer brief's FUELC-ALRT follow-on.
- **Selected-tank awareness needs hardware the stack does not have.** The
  cue that would break the selector chains most directly, "the selected
  tank is low or empty", needs the selector position on the bus. That is a
  field question for Bill (section 6), not a design.

## 1. What the accident record says

Every figure below was read in the primary document named beside it, unless
it says otherwise. Page numbers are those printed on the page, unless marked
"PDF p.". The source list, with URLs, is section 7.

### 1.1 How often, and how bad

- **It is a top-four cause of fatal GA accidents.** The FAA's Risk
  Management Handbook lists "Fuel-Related" fourth among "the top four causes
  of general aviation fatal accidents", after loss of control, CFIT and
  powerplant failure, and gives the causes: "Misunderstanding or mishandling
  the aircraft's fuel system, a lack of adequate planning, trying to stretch
  aircraft fuel range, or an unwillingness to take the time or make the
  effort to stop for fuel" (FAA-H-8083-2A, 2022, p. 3-4).
- **US, 2011-2015: more than 50 accidents a year.** "From 2011 to 2015, an
  average of more than 50 accidents per year occurred due to fuel management
  issues" (NTSB Safety Alert SA-067, August 2017, p. 1).
- **US non-commercial fixed-wing, recent years.** The AOPA Air Safety
  Institute counts fuel-management accidents at 76 (13 fatal) of 1,173 in
  2015 (27th Nall Report, 2018, pp. 8 and 14), 100 of 965 in 2022 (34th
  McSpadden Report), 108 of 929 in 2023 (35th), and 106 (10 fatal) in 2024
  (36th, preliminary). That is about 6.5% of the 2015 total and about 10-12%
  of 2022-2023, computed here from those counts. ASI's web report updates
  its data on a rolling cycle, so the recent counts can still move.
- **In 2015 the commonest fuel cause was planning.** "Flight planning was
  once again the largest cause of fuel management accidents" (27th Nall
  Report, section 1.1.1, p. 14); its Figure 15 (p. 16) splits the 76 as
  flight planning 46 (5 fatal), systems operation 20 (5 fatal),
  contamination 10 (3 fatal), read from the chart.

### 1.2 Exhaustion against starvation

- **SA-067 (US, 2011-2015):** "Fuel exhaustion accounted for 56% of
  fuel-related accidents while fuel starvation was responsible for 35% of
  these accidents" (p. 1).
- **ASI, later years:** starvation 35 and exhaustion 34 of the 100 in 2022
  (34th report, figures 1.4.1-1.4.2), 43 and 41 of the 108 in 2023 (35th),
  and in 2024 "Fuel starvation represented the largest subset of these
  events, followed by fuel exhaustion and fuel contamination" (36th). ASI's
  categories differ between editions (flight planning / systems operation /
  contamination in 2015, starvation / exhaustion from 2022), so the 2015 and
  2022 splits do not compare directly.
- **Australia (ATSB, 2001-2010 occurrences, not only accidents):** "fuel
  mismanagement is three times more likely to involve fuel starvation than
  exhaustion" (ATSB AR-2011-112, reprinted 2013, p. 2).

The consequence for the cockpit: the two halves are of similar size in the
recent US data, and they are broken by different cues. Exhaustion is a
quantity and planning problem; starvation is fuel aboard that does not reach
the engine.

### 1.3 Why: people, not parts

- "An overwhelming majority of [NTSB] investigations of fuel management
  accidents -- 95% -- cited personnel issues (such as use of equipment,
  planning, or experience in the type of aircraft being flown) as causal or
  contributing ... Less than 5% of investigations cited a failure or
  malfunction of the fuel system" (SA-067, p. 2).
- **The gauges are part of the problem.** "Complete reliance on electronic
  fuel quantity systems/gauges, which indicate fuel quantity indirectly and
  often inaccurately, is a contributing factor to accidents involving fuel
  mismanagement" (NTSB A-86-48 to -50, 1986, about Part 135 operators). The
  PHAK: certification rules require "accuracy in fuel gauges only when they
  read 'empty.' Any reading other than 'empty' should be verified"
  (FAA-H-8083-25C, p. 7-26). The FAA's own pamphlet: "Fuel gauges are
  subject to malfunctions and errors" (P-8740-03, "Time in Your Tanks").
- **A glass cockpit does not fix this on its own.** Two of SA-067's three
  case examples (p. 2-3) had electronic fuel indication. In ERA13LA408 a
  PA-24 pilot used "the airplane's digital cockpit fuel gauges as his only
  indication of the fuel level", which showed about 5 gallons a side; the
  tanks were empty. In CEN12FA037 (one fatality) an SR22T pilot "departed
  with his flight displays indicating low fuel alerts". The third,
  WPR16CA145, was a selector left OFF after an annual inspection, with no
  checklist used.
- **The warning was asked for long ago.** The NTSB's 1978 letter A-78-50
  quotes the FAA Special Certification Review Team's recommendations that
  "A means of low-fuel warning should be required on general aviation
  aircraft" and that the fuel-quantity indicator "read accurately throughout
  the entire range of the indicator" (p. 4).

### 1.4 When and where

- **Conditions:** "About 80% of all fuel management accidents occurred
  during the day in visual meteorological conditions; only 15% occurred at
  night" (SA-067, p. 2). In 2015, 57 of 76 were day VMC (27th Nall Report,
  Figure 53, p. 37).
- **Cross-country, not local:** "More than 66% of fuel management accidents
  occurred on flights when the intended destination airport was different
  than the departure airport" (SA-067, p. 2).
- **Experienced pilots too:** half the pilots held a private or sport
  certificate and 48% a commercial or ATP; "Only 2% of accidents involved
  student pilots" (SA-067, p. 2).
- **Phase of flight.** No US source read here gives a phase breakdown;
  SA-067 does not. The ATSB's (Australian) does: "Most reported occurrences
  have been in the cruise or in the descent, approach and landing phases",
  and "a quarter of fuel starvation occurrences involved the taxi, takeoff
  and climb phases" (AR-2011-112, p. 2).
- **Severity by type (Australia).** Of exhaustion occurrences, "most (82 per
  cent) led to a forced or precautionary landing off an aerodrome or
  ditching (but no fatalities or serious injuries)"; starvation occurrences
  led to "10 fatalities and 18 serious injuries in the 10 years" (ATSB
  AR-2011-112, p. 2). A quarter of starvation occurrences came on taxi,
  takeoff or climb, low and with little time to find the cause.

### 1.5 Experimental amateur-built aircraft

- **Fuel-related share is about the same as for other GA.** In 2001-2010,
  "Fuel Related" was 9.8% of E-AB accidents against 10.9% for non-E-AB, and
  6.0% against 5.9% of fatal accidents (NTSB/SS-12/01, 2012, Figures 9 and
  10, pp. 15-16, read from the charts).
- **But the fuel system itself fails more often in a newly built airplane,
  and it is counted as powerplant.** Powerplant system/component failure was
  23.2% of E-AB accidents against 14.0% (Figure 9). The study calls
  powerplant malfunctions "the most common E-AB aircraft accident
  occurrence ... and the most common accident occurrence during Phase I
  flight testing", and among the fuel-system faults it cites "incorrectly
  installed fuel lines, crimped vent lines, system leaks, and a fuel system
  that did not provide adequate fuel pressure" (section 5.2.2, pp. 67-68).
  Its Finding 3 and Recommendation A-12-28 (p. 88) call for a fuel system
  functional test before first flight. AC 90-89C section 2.19.5 describes
  one (PDF pp. 51-52).
- So for this panel's builders the starvation mechanism S4 (section 2)
  carries an extra, build-quality cause the certificated fleet mostly does
  not: a fuel system as built by its owner. The fuel-flow and fuel-pressure
  readings on the EMS are the first in-flight evidence of it.

## 2. The accident chains

A chain is a sequence of events, each of which a cue could interrupt. The
chains below are built from the causes the sources in section 1 name. Each
one is a mechanism, not a statistic: the share each represents is given only
where a source in section 1 gives it.

| Id | Chain | Ends in | Source for the chain |
|---|---|---|---|
| X1 | The plan does not carry enough fuel for the trip as flown: book burn rather than measured burn, a headwind, a weather or ATC deviation, a missed approach, or a reserve already spent at departure. The pilot presses on rather than stopping. | Exhaustion | SA-067 p. 2 (planning; "Don't stretch"); 27th Nall Report p. 14 (planning the largest cause); FAA-H-8083-2A p. 3-4 |
| X2 | The pilot believes the tanks hold more than they do: a gauge that reads high, a partial fill assumed full, fuel not visually checked, or unusable fuel counted as usable. | Exhaustion | SA-067 pp. 2-3 (ERA13LA408, CEN12FA037); NTSB A-86-48; FAA-H-8083-25C p. 7-26 |
| X3 | A fuel computer is loaded with the wrong starting quantity (FULL pressed after a partial fill), and the pilot trusts its "remaining" over the gauges. | Exhaustion | Mechanism, not yet in the record: fix-gateway `doc/fuel_computer.md` section 3 (a plain load pressed late reads high) |
| S1 | The selector feeds a tank that runs dry, or is set to a near-empty tank, while usable fuel remains in another. | Starvation | FAA-H-8083-25C p. 7-26 (running a tank dry); FAA-H-8083-3C PDF p. 283; ASI 2022-2024 (starvation the largest or equal subset) |
| S2 | The selector is in a wrong position (OFF, between detents, cross-feed) or the pilot misunderstands an unfamiliar fuel system. | Starvation | SA-067 p. 2 (WPR16CA145, selector OFF); FAA-H-8083-2A p. 3-4 ("mishandling the aircraft's fuel system"); FAA-H-8083-25C PDF p. 51 (a cross-feed left selected, there an imbalance) |
| S3 | Low fuel in one tank unports the pickup in a slip, a turn or a steep attitude. | Starvation | FAA-H-8083-3C, PDF pp. 184 and 271 (slip limits "to preclude fuel starvation") |
| S4 | Fuel cannot reach the engine for a reason other than selection: water or debris, a blocked vent, vapour, a failed pump. | Starvation | 27th Nall Report p. 16 (contamination 10 of 76); NTSB/SS-12/01 pp. 67-68 (E-AB build faults); FAA-H-8083-3C PDF p. 47 (vents) |

X3 is a chain this program creates, not one it inherits. A totalizer
removes the gauge-reading error of X2 and replaces it with a load-entry
error, which reads high in the unsafe direction when FULL is pressed after a
partial fill. The fuel computer brief already guards the restart and the
in-flight load (`RESTORED`, `GAP`, `@START`); nothing yet checks the load
against the tanks when it is entered.

## 3. What a glass cockpit with a fuel computer could do about each chain

The standing rule is **annunciate, never restrict**: every cue below tells
the pilot, and nothing below refuses a control input, blocks a page or
withholds a number. The pilot decides.

**An alert is not a barrier on its own.** In CEN12FA037 the pilot "departed
with his flight displays indicating low fuel alerts" (SA-067, p. 3). A line
acknowledged on the ramp and then carried silently into the takeoff did
nothing. So the drafted alerts are aimed at decision points (the takeoff,
the cruise check, the point where a diversion is still possible), and
FUELMM3 asks Bill whether an acknowledged low-fuel line should flash again
when takeoff power is set. That is still annunciation: it repeats the cue at
the moment it matters and restricts nothing.

| Chain | Cue that would interrupt it | Built on (exists today) | Missing | Drafted as |
|---|---|---|---|---|
| X1 | Fuel at the destination below the reserve, as a caution before it becomes a problem, while there is still an airport to divert to | `FUELDEST`, `FUELFT`, `FPLDESTETE` (fix-gateway `fuel` plugin, FUELC6; FUELC5); CAS | A reserve setting and the comparison; the CAS line | FUELMM2 |
| X1 | Range on the map, total and to reserve, so the diversion options are visible | `FUELRNG` (FUELC6) | The map layer | BRF1 (pyEfis#782), already drafted |
| X1 | Endurance and fuel at the destination on the EMS page, read at every cruise check | `ENDUR`, `FUELREM` on EMS2 (FUELC4) | `FUELDEST` is not on the strip | FUELMM8 |
| X2 | The totalizer disagrees with the tanks by more than a set amount, in a condition where the gauges can be believed | `FUELDIFF` (FUELC3) | A threshold, a condition, the CAS line | FUELMM4 |
| X2 | Tank gauges that read usable fuel, zero at the unusable quantity | FUELT2 (fix-gateway#579), in progress | - | FUELT2 |
| X2 | A low-quantity alarm independent of the totalizer | `annunciate` on `FUELQt`/`FUELQT` with `lowWarn`/`lowAlarm` (shipped) | It colours the gauge; it does not reach the CAS window | Within FUELMM3 |
| X3 | The load entered is more than the tanks show, at the moment of entry | `FUELDIFF` right after a load; `FUELSTAT` | The check at entry | FUELMM4 |
| X3 | No load set, or a restored load not confirmed, when the engine starts | `FUELSTAT` SET and RESTORED; the engine run from `TACHe` (FUELC3) | The CAS line | FUELMM7 |
| S1 | One tank below its low limit while another still holds usable fuel: the starvation-with-fuel-aboard signature | `FUELQt`, its `lowWarn`, `annunciate`; CAS `annunciate:` conditions | The CAS line, and the "fuel elsewhere" detail | FUELMM3 |
| S1 | A tank-switch reminder the pilot starts and sets | CAS; the panel's command channel precedent | A timer and its CAS line | FUELMM6 |
| S1 | "Selected tank low" | - | **The selector position on the bus** | Field question F1 |
| S1, S3 | Tank imbalance beyond the airplane's limit | `FUELQt` | A per-airplane limit and the CAS line | FUELMM5 |
| S2 | Fuel selector position shown and checked on the before-takeoff and before-landing checklists | The checklist widget (no FIX keys today) | Selector position, as for S1 | Field question F1 |
| S2, S4 | Fuel pressure below its limit: the first symptom of starvation on a pumped system | `FUELPe` with `lowWarn`/`lowAlarm` aux; `annunciate` | The stock `default.ini` sets no low limit for `FUELP1` (only `highWarn`/`highAlarm`); the configurator lets the builder set one | Within FUELMM3 |
| S4 | Contamination, a blocked vent, vapour | - | Not reachable from the cockpit before the engine falters; preflight sumping and the vent check stay the barrier (FAA-H-8083-3C, PDF p. 47) | Not drafted |

### Cues considered and not drafted

- **A low-fuel cue during a sustained slip (S3).** The slip ball's key and a
  tank level would make it computable, but the limit is the airplane's
  placard, the trigger would be noisy in turbulence, and the accident record
  in section 1 does not single it out. Left as a note for FUELMM5's limit
  work.
- **Inferring the feeding tank from which gauge is falling.** Senders read
  differently in pitch and turbulence, and many are placarded for level
  flight (FAA-H-8083-25C, p. 7-26). A tank-dropping inference would be slow
  and would flip on noise. A sensor is the honest answer (F1).
- **Misfuelling (jet fuel in an avgas engine).** A ground event; nothing on
  the panel sees the fuel grade.

## 4. What already exists, so the items build on it

| Piece | Where | What it gives the items |
|---|---|---|
| Tank quantity | `FUELQt`, `FUELQT`, fix-gateway `database/misc.yaml`; aux `Min, Max, lowWarn, lowAlarm` | The per-tank and total levels and their low limits |
| Gauge low limits annunciated | fix-gateway `connections/annunciate.yaml`, `FUELQt` (with `skip_unwritten`), `FUELQT`, `FUELP1` | A per-key annunciate flag that CAS can read with `annunciate: KEY` |
| Fuel computer | fix-gateway `doc/fuel_computer.md` (FUELC1, ratified 2026-12-10), `doc/plugins/fuel.md`, keys in `database/fuel.yaml` | `FUELFT`, `FUELUSED`, `FUELREM`, `ENDUR`, `FUELDIFF`, `FUELSTAT`, `FUELRNG`, `FUELDEST` |
| Destination time | `FPLDESTETE`, fix-gateway `database/flightplan.yaml` (FUELC5) | The time to the destination, excluding a loaded missed approach |
| Panel readouts | pyEfis `docs/fuel_computer.md` (FUELC4): USED, REM, END and the fuel-load control on EMS2 | Where a fuel-at-destination readout would sit |
| Crew alerting | fix-gateway `doc/plugins/cas.md`, `connections/cas.yaml`; pyEfis `docs/cas_widget_spec.md` | A catalogue entry per alert, conditions `invalid`, `annunciate`, `value`, `never_written`; one shipped fuel entry, `FUEL QTY <n> NO DATA` |
| CAS rule for limits | maos-workspace `makerplane/briefs/crew_alerting.md`, section 5.1 change 2 | A limit message is raised only on a valid key; an invalid key raises its own source message. Every item below inherits this |
| Range rings | BRF1 (pyEfis#782), `needs-Bill` | Total and reserve range on the map |
| Checklists | pyEfis `docs/checklist_widget.md` | Inline challenge-response lists; reads no FIX keys |

**A limit on the CAS condition grammar.** `value: KEY op LIT` compares a key
with a literal. "Fuel at the destination below the reserve" compares a key
with a configured reserve converted at the current flow, and "a tank low
while another holds fuel" compares keys with each other. Neither fits the
grammar as it stands. Each of those items therefore names where its
comparison lives (a derived key written by its one owner, the `fuel` plugin,
under the governing rule that the display computes nothing) in its
Architecture line.

## 5. The drafted items

All seven are published as `needs-Bill` GitHub issues, sub-issues of the
fuel epic (pyEfis#900). Every alert
level, threshold, default and colour below is a proposal for Bill's ruling:
alerts and thresholds are his call, and none of these ships on by default
without it.

| Id | What | Chains | Repo | Issue |
|---|---|---|---|---|
| FUELMM2 | Fuel at the destination below the reserve: a CAS caution and a reserve setting in minutes | X1 | fix-gateway | [fix-gateway#584](https://github.com/billmallard/fix-gateway/issues/584) |
| FUELMM8 | `FUELDEST` on the EMS fuel strip | X1 | pyEfis | [pyEfis#906](https://github.com/billmallard/pyEfis/issues/906) |
| FUELMM3 | A tank below its low limit while another holds fuel, and fuel pressure low, as CAS cautions from the existing annunciate flags | S1, S2, S4, X2 | fix-gateway | [fix-gateway#585](https://github.com/billmallard/fix-gateway/issues/585) |
| FUELMM4 | The totalizer disagreeing with the tanks, and a load entered above the tanks, as CAS lines | X2, X3 | fix-gateway | [fix-gateway#586](https://github.com/billmallard/fix-gateway/issues/586) |
| FUELMM5 | Tank imbalance beyond a per-airplane limit, as a CAS caution | S1, S3 | fix-gateway | [fix-gateway#587](https://github.com/billmallard/fix-gateway/issues/587) |
| FUELMM6 | A tank-switch reminder the pilot starts, as a CAS advisory | S1 | fix-gateway | [fix-gateway#588](https://github.com/billmallard/fix-gateway/issues/588) |
| FUELMM7 | No fuel load set, or a restored load not confirmed, once the engine runs, as a CAS advisory | X3 | fix-gateway | [fix-gateway#589](https://github.com/billmallard/fix-gateway/issues/589) |

The rows carry each item's accident evidence, definition of done and
Architecture line. The order above is the recommended order, by the share
of the record each addresses and by cost (FUELMM8 rides with FUELMM2).
FUELMM2 and FUELMM3 meet the two largest chains (exhaustion by planning, and
starvation with fuel aboard). FUELMM3 is mostly catalogue configuration over
flags that already exist. FUELMM6 is the only one that adds a pilot
control.

## 6. Field questions for Bill

- **F1: tank selector position on the bus.** The cue that would break S1 and
  S2 most directly is "the selected tank is low", plus the selector position
  on the before-takeoff and before-landing checklists. It needs a selector
  position sensor (a switch per detent, or a sensed valve) and a key for it.
  Nothing in the stack carries one, and the fuel system is the builder's
  design. The question for Bill: is a selector position sender something a
  builder of this panel would fit? If yes, the next step is a design item
  (key, sender, and how the tank-to-engine feed graph of FUEL1 section 4
  reaches the device); if no, FUELMM3 and FUELMM6 are the software-only
  substitutes and S1 stays partly open.

## 7. Sources, and what was searched

### Accident data and studies (read in the primary text)

| Source | Publisher, date | URL | Used for |
|---|---|---|---|
| Safety Alert SA-067, "Flying on Empty: Prevent the Preventable with Careful Fuel Management" | NTSB, August 2017 | https://www.ntsb.gov/Advocacy/safety-alerts/Documents/SA-067.pdf | 1.1-1.4; cases WPR16CA145, ERA13LA408, CEN12FA037 |
| NTSB/SS-12/01, "The Safety of Experimental Amateur-Built Aircraft" | NTSB, adopted 2012-05-22 | https://www.ntsb.gov/safety/safety-studies/Documents/SS1201.pdf | 1.5 |
| 27th Joseph T. Nall Report (2015 data) | AOPA Air Safety Institute, 2018 | https://aopa.org/-/media/Files/AOPA/Home/Training-and-Safety/Nall-Report/27thNallReport2018.pdf | 1.1, 1.4 |
| 34th-36th Richard G. McSpadden Report (2022-2024 data; web report, no page numbers) | AOPA Air Safety Institute | https://www.aopa.org/training-and-safety/air-safety-institute/accident-analysis/richard-g-mcspadden-report | 1.1, 1.2 |
| AR-2011-112, Avoidable Accidents No. 5, "Starved and exhausted: Fuel management aviation accidents" (Australian) | ATSB, reprinted March 2013 | https://www.atsb.gov.au/sites/default/files/media/4115276/ar-2011-112_no5.pdf (read via https://web.archive.org/web/2023id_/https://www.atsb.gov.au/sites/default/files/media/4115276/ar-2011-112_no5.pdf) | 1.2, 1.4 |
| Recommendation letter A-78-50 | NTSB, 1978-07-24 | https://www.ntsb.gov/safety/safety-recs/recletters/A78_50.pdf | 1.3 |
| Recommendation letter A-86-48 to -50 | NTSB, 1986-07-07 | https://www.ntsb.gov/safety/safety-recs/recletters/A86_48_50.pdf | 1.3 |
| P-8740-03, "Time in Your Tanks" | FAA, 1995 | https://www.faa.gov/sites/faa.gov/files/2024-12/time_in_your_tanks.pdf | 1.3 |

Read and not cited for figures: the AOPA Air Safety Foundation Safety
Advisor "Fuel Awareness" (2006) and the FAA Safety Briefing "Fuel
Monitoring" (October 2013), because their figures are older or are quoted
from the Nall Report second-hand.

### FAA material in the local corpus (maos-workspace `reference/faa_text/`)

| Source (edition) | Where | Used for |
|---|---|---|
| FAA-H-8083-2A, Risk Management Handbook (2022) | p. 3-4 (PDF p. 22) | 1.1 |
| FAA-H-8083-25C, Pilot's Handbook of Aeronautical Knowledge | p. 7-26 (PDF p. 186): fuel gauges, selectors, running a tank dry, placards | 1.3, 2, 3, FUELMM5 |
| FAA-H-8083-3C, Airplane Flying Handbook | PDF pp. 47 (tank vent), 184 and 271 (slip limits and starvation), 283 (power loss and tank selection), 345 (p. 17-11, fuel systems in light-sport aircraft) | 2, 3 |
| AC 90-89C, Amateur-Built Aircraft and Ultralight Flight Testing Handbook | section 2.19.5, PDF pp. 51-52 (fuel flow and unusable fuel test) | 1.5 |
| 14 CFR 91.151, 91.167, 91.205(b)(9) (2025 edition) | via fix-gateway `doc/fuel_computer.md` sections 5-6 | Reserve rules; the tank gauges stay required |

Searched in the corpus for "fuel exhaustion", "fuel starvation", "fuel
selector", "fuel management", "fuel mismanagement", "fuel contamination" and
"unusable fuel", across every file the corpus holds (the AIM of 2026-07-09;
ACs 00-6B, 20-115D, 20-138D Chg 2, 20-175, 20-27G, 23.1309-1E, 23.1311-1C,
25-11B, 90-105A and 90-89C; 14 CFR vols. 1 and 2, 2025; FAA-H-8083-2A, -3C,
-15B, -16B and -25C; Orders 7130.3A and 8260.3G; the Chart User's Guide; the
MOSAIC final rule). Hits outside the files cited above are passing
mentions (fuel management as a pilot task, selectors in checklists, unusable
fuel in weight and balance) and carry no accident data. No FAA source in the corpus sets a
criterion for a fuel alert, a reserve alert or a tank-imbalance alert on a
display; the presentation rules for any alert drafted here are AC 23.1311-1C
sections 18 and 22, as the fuel computer brief already noted.

Not found: an NTSB safety alert on fuel management later than SA-067; a US
phase-of-flight breakdown for fuel accidents; an E-AB breakdown of fuel
accidents by exhaustion and starvation.
