# Going missed: making the missed approach easier on the pilot (spike)

Backlog item GOMISS1 (pyEfis#1091), under the autopilot epic (pyEfis#651),
capability CAP-503. Written 2026-12-29 by AVIONICS. This is a study and a
design record. It builds nothing, mints no key and adds no mode. Anything new
it proposes is a proposal, for Bill to choose between, and each build item it
drafts waits for him.

Nothing in the avionics stack is certified, approved or compliant. The
guidance computer is an experimental autopilot. Its documented limitation
stands whatever is chosen here: disengage it below 200 ft AGL on an approach
and below 500 ft AGL in all other operations, and nothing enforces that
(fix-gateway `doc/flight_guidance.md` 9.12, APMUH1).

## Summary

- **Bill's straight-ahead is reproduced, and its cause found.** Flown in
  X-Plane on the bench with his presses (section 3): when NAV is pressed
  9 s after Fly the missed it flies the missed (m1); pressed 54 s after, it
  arms and never captures, and the airplane flies straight on, 8 nm past
  the MAP in 3 minutes, with nothing said (n1). Fly the missed starts the
  missed's first turn where the airplane is at the press; a NAV press made after the airplane has
  flown away from that turn waits for a path it is not closing on.
- **Today a go-around takes 7 to 9 actions** (m1, t1, e1): power, LVL, ALT
  SEL, Fly the missed, VS rate, VS, NAV, and often ALT SEL again or NAV
  again. Going missed early (e1) needs NAV twice. The MAP's suspend drops
  NAV to wings level before the pilot does anything, and nothing on the PFD
  says what the next leg does or what ends it.
- **The systems with the fewest actions tie the go-around press to the
  navigator** (section 4): GRT's MISSED key (2 actions) and Garmin's G3X
  with a GTN (2 to 3). Garmin's certified installations take 4 to 5, and
  their manuals name the traps Bill met: the suspend, and a lateral mode
  left wings level until NAV is pressed.
- **Three options** (section 5), each with pictures and a count: (1) plain
  words, a leg line on the PFD, and NAV kept on through the MAP's suspend:
  5 actions, no new mode; (2) the same, and Fly the missed also fills ALT
  SEL with the missed approach altitude and can be pressed early, the
  missed then starting at the MAP: 4 actions, two new rules; (3) one GO
  AROUND key, a new climb mode: 2 actions, about seven rules.
- **Recommendation: option 2 now, option 3 after IAS mode** (section 9).
  `SUSP AT MAP` becomes `MAP: STRAIGHT AHEAD 096°`.
- **A defect to fix whatever is chosen:** NAV armed on a path it is not
  closing should say so (GOMISS8, hazard GM-0).
- **Nothing is built.** Eight build items are drafted for Bill (section 7),
  the smallest first; the hazards each option adds are in section 6 for
  Safety and Compliance.

## 1. How a missed approach is flown today

The facts in this section were read in pyEfis `dev` at cc9c658a and
fix-gateway `dev` at 947485c5 (both 2026-12-29). The baseline flight in
section 3 is the same code flying X-Plane.

### 1.1 The navigator

- **At the missed approach point (MAP) the plan suspends.** The MAP slot
  never sequences by itself. On the first cycle past it the engine sets
  `FPLSTATE` 3 (SUSP) and `FPLSUSPMAP` 1 (fix-gateway
  `plugins/flightplan/engine.py` 2705-2714). Guidance goes on FROM the MAP
  along the final course, at the 0.3 nm approach scale.
- **The pilot then presses Fly the missed.** That is `FPLCMD RESUME`. The
  engine makes the first missed leg active, from the MAP, and `FPLAPR` reads
  3 (MISSED) (engine.py 1688-1735).
- **There is no way to start the missed before the MAP.** No verb does it.
  The pilot can activate a missed leg by hand (Activate Leg, `FPLCMD ACT n`),
  but that clears the engine's "flying the missed" state, so `FPLAPR` reads 0,
  not MISSED (engine.py 1515-1521, 2874-2909; read from the code, not flown).
- **The missed is flown leg by leg as coded.** At KTRI RNAV (GPS) RWY 9 the
  coded missed is three legs (the bench's 2613 procedures pack):
  `CA 096 +2000` (course 096 until 2,000 ft), `DF BOYVA +4600, turn R`
  (direct BOYVA, turning right), `HM BOYVA` (the hold, until the pilot ends
  it). The chart says the same in words: "Climb to 2000 then climbing right
  turn to 4600 direct BOYVA and hold" (FAA d-TPP 2613, AL-426, Amdt 1).
- **A CA leg ends only on altitude.** It ends when the indicated altitude
  (`ALT`) is at or above its altitude (engine.py 318-323, 2654-2668), never
  on distance. Its course is held through a stand-in point 2 nm along it.
  At KTRI the LNAV MDA (2,120 ft) is above the climb leg's 2,000, so from
  the MDA the climb leg ends the moment it starts and the turn for BOYVA is
  the first thing flown (m1). The climb leg is flown only from below 2,000:
  a balked landing, or an approach with a lower minimum.
- **A DF leg's coded turn starts where the leg starts.** Direct BOYVA,
  turning right, is flown as a turn circle (standard rate, or 25 deg of bank
  if that is wider) from where the leg begins, then the line to BOYVA (the
  guidance table's DF row, fix-gateway#171). After Fly the missed it begins
  where the airplane is at the press, on the final course (engine.py
  1688-1735).

### 1.2 The autopilot

- **There is no go-around mode.** The guidance computer flies AP, FD, LVL,
  HDG, NAV, VS, ALT and DISC (fix-gateway `plugins/guidance/computer.py`
  171). APR, IAS (ILOOP5, fix-gateway#761) and VNAV are not built. Nothing
  names a GA or TOGA request.
- **The MAP's suspend uncouples NAV.** NAV is refused, or dropped to ROL
  wings level, whenever the plan is suspended: "NAV lost: SUSP"
  (computer.py 561-572). So at the MAP the autopilot stops tracking the
  final course and holds wings level, and NAV has to be pressed again after
  Fly the missed.
- **A press toggles.** NAV pressed while NAV is active cancels it to ROL;
  pressed while armed, it disarms (computer.py 925-935). VS pressed engages
  at the rate on `VSSEL`, which after a descent is still the descent rate;
  pressed while already in VS (or ALT), it re-syncs to the rate the airplane
  has now (computer.py 905-912). The bench kit fell into that one itself
  (m1's `manual.log`).
- **NAV captures only when closing on its path.** Pressed away from the
  path it arms and waits until the airplane is "within reach of the path,
  closing" (computer.py, NAV). Armed and moving away, it waits without a
  word (n1).
- **ALT SEL is the pilot's alone.** Nothing loads a published altitude into
  it. A VS climb with ALT SEL below the airplane does not stop: the capture
  is armed only when ALT SEL lies ahead (computer.py 1228-1243).

### 1.3 The glass

- **The FPL page's strip** reads `SUSP AT MAP`, amber, with an orange
  **Fly the missed** button (pyEfis `instruments/flight_plan/__init__.py`
  4888-4908). Bill finds "suspend" not descriptive in that moment.
- **Nothing on the PFD says what the leg does or what ends it.** The mode
  strip shows the modes (green active, white armed). The `nav_status` chip,
  where a screen has one, shows FROM > TO > NEXT idents: a CA leg has no
  ident, so it reads as underscores. "096 until 2,000, then right turn direct
  BOYVA" appears only in the FPL page's list.

## 2. What the FAA says

Every quotation below was read in the text copy named beside it, in
maos-workspace `reference/faa_text/`. AC 23-17C, the Advanced Avionics
Handbook (FAA-H-8083-6), the 2013 flight path management report and AC
120-71B were fetched for this study and are added there by
maos-workspace#241.

### 2.1 What the pilot does, in what order

- **Power, attitude, configuration, then the rest.** "three cardinal
  principles: 1. Power 2. Attitude 3. Configuration ... Power is the pilot's
  first concern" (Airplane Flying Handbook, FAA-H-8083-3C, 2021, pp. 9-10 to
  9-11). For the instrument missed: "a climb pitch attitude should be
  established while setting climb power. Configure the aircraft for climb,
  turn to the appropriate heading, advise ATC that a missed approach is being
  executed, and request further clearances" (Instrument Flying Handbook,
  FAA-H-8083-15B, p. 10-21).
- **No turn before the MAP.** "when an early missed approach is executed,
  pilots should, unless otherwise cleared by ATC, fly the IAP as specified on
  the approach plate to the missed approach point at or above the MDA or DH
  before executing a turning maneuver" (AIM, 2026-07-09 edition, 5-4-21b).
  An early climb may itself be limited: "If such a climb is initiated at a
  higher altitude prior to the MAP, pilots must be aware of any published
  climb altitude limitations" (Instrument Procedures Handbook, FAA-H-8083-16B,
  p. 4-41).
- **ATC may give something else.** "conform to radar vectors when provided
  by ATC in lieu of the published missed approach procedure" (AIM 5-4-21d).
  "Abandoning the missed approach prior to reaching the published altitude
  may not provide adequate terrain clearance" (5-4-21g).

### 2.2 What the GPS does

- **It stops at the MAP and waits.** "A GPS missed approach requires pilot
  action to sequence the receiver past the MAWP ... Activating the missed
  approach prior to the MAWP will cause CDI sensitivity to immediately change
  to terminal (±1NM) sensitivity and the receiver will continue to navigate
  to the MAWP. The receiver will not sequence past the MAWP. Turns should not
  begin prior to the MAWP. If the missed approach is not activated, the GPS
  receiver will display an extension of the inbound final approach course"
  (AIM 1-1-17b5(f)(1)).
- **Forgetting is the common error.** "By far the most common error made
  with the nonsequencing mode is forgetting to re-engage the sequencing mode"
  (Advanced Avionics Handbook, FAA-H-8083-6, 2009, p. 3-26). At the MAP the
  only clue may be the TO/FROM flag: "In the rush of a missed approach, this
  small clue ... can be difficult to read and very easy to misinterpret"
  (p. 3-41).
- **Fly it as published.** The navigator's guidance may "tempt you to follow
  its directions rather than fly a missed approach procedure exactly as
  published" (p. 3-42).

### 2.3 What a go-around mode is

The guidance for flight guidance systems is written for transport airplanes
(AC 25.1329-1C, Change 2, 2026-02-13). Part 23 since Amendment 64 has no
autopilot rule, only the general ones: the design "must minimize flightcrew
errors" (14 CFR 23.2600(b)). AC 23-17C (2011) has no go-around guidance.
So AC 25.1329-1C is read here for its reasons, not as a rule.

- **It arrests the descent and climbs at a safe speed.** "The vertical
  element of the FGS Go-Around mode should initially rotate the airplane or
  provide guidance to rotate the airplane to arrest the rate of descent"; it
  should "acquire and maintain a safe speed during climbout" (65.b(1), (2)).
- **It is consistent with a hand-flown go-around** (65.b).
- **It climbs whatever ALT SEL says.** "The Go-Around mode should engage when
  go-around is selected by the pilot, even if the MSP selected altitude is at
  or below the go-around initiation point. The airplane should climb until
  another vertical mode is selected or the MSP altitude is adjusted" (65.b(4)).
- **The missed altitude can be set before final.** The design should "allow
  the pilot to set the target altitude to a missed approach value prior to
  capturing the final approach segment" (67.a).
- **The lateral mode is the designer's.** 65.b names none. Takeoff mode, the
  nearest, holds "runway heading/track or wings level" with its own
  annunciation (65.a(2)).
- **On an RNP missed it stays on the path.** "Upon initiating a go-around or
  missed approach (through activation of TOGA or other means), the flight
  guidance mode should remain in LNAV"; failing that, the crew "must be able
  to couple the autopilot or FD to the RNAV system (engage LNAV) by 400 feet
  AGL" (AC 20-138D Change 2, A2-5.d; RNP AR criteria, the strongest FAA
  statement found that a go-around should keep the lateral path).
- **Annunciate it, and a failure to engage.** Annunciations "must
  effectively and unambiguously indicate the active and armed modes"
  (44.c(1)); "The failure of a mode to engage or arm when selected by the
  pilot should be apparent" (44.e).
- **No power control means the pitch mode must expect a pilot who forgets
  power.** "most autopilots are not capable of manipulating power settings
  ... Leveling off from a descent, without restoring a cruise power setting
  results in a stall" (FAA-H-8083-6, p. 4-13).

### 2.4 Heights

- **No FAA source searched sets a height for a go-around.** AC 25.1329-1C
  sets a minimum use height for the approach (88.b, 101.b(4)(d)) and a
  minimum engage height after takeoff ("typically 100 feet or greater",
  101.b(3)(d)1). AC 23-17C sets the approach height from the altitude lost
  in a malfunction (23.1329 section, 3b(3) and its note). None names a
  go-around. Searched: AC 25.1329-1C Chg 2, AC 23-17C, 14 CFR parts 23, 25
  and 91 (2025-01-01), AC 20-138D Chg 2, AC 90-105A, AC 120-71B, AIM
  2026-07-09, FAA-H-8083-3C, -6, -15B, -16B. AC 23.1329-2 could not be
  fetched (faa.gov returns 404).
- **Ours.** Bill's limitation (APMUH1) reads the climb after takeoff as
  "all other operations": not engaged below 500 ft AGL. A go-around from an
  LNAV MDA (KTRI RNAV 09: 601 ft above the touchdown zone) is above both
  heights. A go-around from an LPV DA (200 ft) is below both: the autopilot
  is off by then, and the go-around is hand-flown until 500 ft AGL. The
  IPH describes the same habit for transports: "The initial missed approach
  is normally hand flown with FD guidance" (FAA-H-8083-16B, PDF p. 176).

## 3. The baseline: the missed flown as the stack flies it today

Flown on the X-Plane bench on 2026-12-29 by the Beelink's own gateway: the
guidance computer flying X-Plane's SR22, commanded only as the panel
commands it (`APCMD`, `ALTSEL`, `VSSEL`, `HEADBUG` over the bus), the
throttle written to X-Plane as the pilot's hand, and the FPL page (this
repository's FlightPlan widget, offscreen, on the live bus) loading the
approach and taking the page presses. Every pilot action is timed from the
decision. The kit, the runs and how to fly them again are in
[`evidence/gomiss1/`](evidence/gomiss1/README.md).

The presses are Bill's from 2026-12-28, in his order: power, LVL, the first
climb altitude on ALT SEL, Fly the missed, VS, NAV. A pilot's pace is taken
as 3 s between presses. Two things in Bill's account are not known and were
chosen: the climb rate (700 fpm) and the altitude he entered (2,000 ft, "the
first climb altitude").

### 3.1 m1: at the MAP, Bill's presses at a pilot's pace

KTRI RNAV (GPS) RWY 9, descended in VS to the LNAV MDA (2,120 ft), level at
the MAP at approach power. Full table: `evidence/gomiss1/m1/timeline.md`.

| t from the decision (s) | Pilot | What the box did |
|---|---|---|
| 0.0 | (the MAP: the plan suspends) | `SUSP AT MAP`; NAV dropped to ROL, wings level, "NAV lost: SUSP" (0.2 s) |
| 2.0 | power: throttle full | the speed protection: "Speed low: add power" (3.8 s; IAS 85 kt at approach power) |
| 5.0 | LVL | LVL on both axes |
| 8.0 | ALT SEL 2,000 (the first climb altitude) | none: ALT SEL is below the airplane |
| 11.3 | Fly the missed | the climb leg ended at once (2,127 ft is above 2,000); direct BOYVA, right turn, active (13.9 s) |
| 14.3, 17.3 | VS rate +700, VS | VS +700 |
| 20.3 | NAV | NAV captured at once (20.6 s); the right turn began (28 s, 1.0 nm past the MAP) |
| 23.5 | ALT SEL 4,600 (the missed's altitude) | ALT armed; 4,600 captured at 233 s |
| | | the hold at BOYVA entered at 402 s, coupled |

**8 actions in 23.5 s.** The climb began 20 s after the decision: until VS
was pressed the airplane was held level (LVL). It worked, because NAV was
pressed 9 s after Fly the missed.

![m1: altitude, IAS and heading for 300 s from the decision, the presses marked](evidence/gomiss1/m1/timeline.png)

### 3.2 n1: the same, with NAV pressed 45 s later (Bill's straight ahead)

The same flight, with 45 s between VS and NAV, the time of a call to ATC
(the Instrument Flying Handbook puts that call after the turn). Full table:
`evidence/gomiss1/n1/timeline.md`.

- **NAV armed and never captured.** Pressed at 65.5 s, NAV went to armed
  (`GPS` in white) and stayed there. LVL held the wings level, and the
  airplane flew straight ahead on 096 and climbed: 2.6 nm past the MAP at
  the press, 8.4 nm past it at 189 s, still on track 089.
- **Why.** Fly the missed starts the direct-BOYVA leg's coded right turn
  where the airplane is when it is pressed (here 0.3 nm past the MAP). The needle and NAV measure from that
  turn's circle, then the line to BOYVA (the guidance table's DF row). After
  54 s straight ahead the airplane was 1.7 nm off that path and moving away
  from it, and NAV captures only "within reach of the path, closing"
  (fix-gateway `plugins/guidance/computer.py`, NAV). So it waited. Nothing
  said so: no `APMSG`, no flag. The FPL page read `MISSED`, `LEG`, DTK 182
  against TRK 097 ([frame](evidence/gomiss1/n1/shots/163704_no_nav.png)).
- **The recovery**, Bill's: HDG toward BOYVA, the hold leg activated by
  hand, NAV. That NAV press **disarmed** the armed NAV (a press toggles), and
  the run ended in HDG. A pilot pressing NAV again "to make it work" does
  the same.
- **12 actions in 201 s**, and the airplane 8 nm off the missed approach's
  path before the recovery began.

This is Bill's flight of 2026-12-28 as far as the bench can show it: the same
presses, NAV not taken, straight ahead. It does not prove that his NAV press
came late; his times were not recorded. It shows one sufficient cause, and
the code gives no other for an armed NAV on this leg.

![n1: altitude, IAS and heading for 300 s from the decision: straight ahead on 096 until the recovery](evidence/gomiss1/n1/timeline.png)

### 3.3 t1: KTRI RNAV 05, the climb leg already behind

KTRI RNAV (GPS) RWY 5 flown to its LNAV MDA (1,998 ft; level at 2,000). Its
missed is "Climb to 5200 direct BUYBA and hold", coded `CA 049 +1698`, then
`DF BUYBA`, then the hold. Full table: `evidence/gomiss1/t1/timeline.md`.

- Fly the missed at 2,016 ft ended the climb leg at once, as at KTRI 09,
  and made direct BUYBA active. BUYBA lies ahead on the runway's course, so
  there was no turn: NAV, pressed 9 s later, captured at once and flew
  straight to the hold, entered coupled at 366 s.
- **7 actions in 20.4 s** (one ALT SEL: the chart's first altitude is its
  last).

Between them, m1 and t1 are the two shapes of "the climb leg is already
behind you": at KTRI 09 the first thing flown is a 180 deg right turn
(heading 096 to 305 by 100 s, starting 8 s after NAV), at KTRI 05 a straight
line. Neither waits for a climb, because both MDAs are above the climb
leg's altitude. A missed that climbs before it turns is flown only from
below that altitude (a balked landing, an LPV DA); none was flown here.

![t1: altitude, IAS and heading for 300 s from the decision: straight ahead on 050 to the hold](evidence/gomiss1/t1/timeline.png)

### 3.4 e1: decided 2.0 nm before the MAP

KTRI RNAV 09 again, the decision taken 2.0 nm before the MAP while still
descending (2,165 ft, VS). The same presses, as far as today's controls
allow: Fly the missed is not offered before the MAP. Full table:
`evidence/gomiss1/e1/timeline.md`.

- **LVL took NAV away.** LVL takes both axes, so the final course was lost
  at the LVL press (5 s) and NAV had to be pressed again to keep it (17 s).
  It captured at once: the airplane was still on the course.
- **Nothing turned before the MAP**, as the AIM asks: NAV flew the final
  course, climbing, to the MAP (45 s, 2,438 ft).
- **At the MAP the suspend dropped NAV again** ("NAV lost: SUSP"), so the
  pilot pressed Fly the missed (48 s) and NAV a second time (51 s); it
  captured the turn at once, because it was pressed 3 s after Fly the
  missed. The hold at BOYVA was entered at 428 s, coupled.
- **9 actions, the last at 54 s**, two of them NAV.
- An unrelated "Monitor lost: ROLL,PITCH" stood for 10 s at 191 s (an input
  gap on the bench); the autopilot stayed on, as designed.

![e1: altitude, IAS and heading for 300 s from the decision: climbing on 096 to the MAP, then the right turn](evidence/gomiss1/e1/timeline.png)

### 3.5 What the four flights say

| Run | Decision | Pilot actions | NAV presses | NAV took the missed | The pilot's last action |
|---|---|---|---|---|---|
| m1 | at the MAP | 8 | 1 | 0.3 s after its press | 23.5 s |
| n1 | at the MAP, NAV 45 s late | 12 | 2 (the second disarmed it) | never; 8 nm straight ahead | 201 s |
| t1 | at the MAP, KTRI 05 | 7 | 1 | at its press | 20.4 s |
| e1 | 2 nm early | 9 | 2 | 0.3 s after its second press | 54 s |

- Every run lost NAV at the MAP before the pilot had done anything.
- Each NAV press after Fly the missed is a race: soon after it, NAV flies
  the missed; late, it waits forever.
- The climb began only when the pilot pressed VS, 14 to 17 s after the
  decision; LVL held the airplane level until then.
- From either MDA at KTRI, the coded climb leg ended at once; "until 2,000"
  never applied.
## 4. How other systems do it

Read in each maker's published pilot's guide or flight manual supplement.
Page numbers are the printed ones. The count is the pilot's actions from the
decision to go around to established on the missed approach, for an RNAV
approach flown coupled to the MAP, with the autopilot re-coupled where the
system needs it. Flying the pitch by hand and the call to ATC are not
counted. Garmin is a reference here, not the target (Bill, 2026-12-28).

| System | What the go-around press does | What the pilot still does | Actions |
|---|---|---|---|
| Garmin G1000 NXi, GFC 700 (190-02177-00 Rev. A) | GA on the throttle: "Disengages the autopilot and selects flight director Go Around Mode. If an approach procedure is loaded this switch also activates the missed approach" (p. 339). 7 deg nose up, wings level (p. 354); arms the ALT SEL capture (p. 365) | power; engage the autopilot again; NAV; ALT SEL if not set before | 5 |
| G1000 NXi with ESP (AFMS 190-02128-02 Rev. 3) | the same, and the autopilot stays on (p. 46) | power; NAV or HDG; check ALT SEL. "The pilot is responsible for initial missed approach guidance" (p. 46) | 3 to 4 |
| GFC 500 with G5 or GI 275, a GTN (AFMS 190-02291-02 Rev. 9) | GA: pitch up to the bars, the autopilot stays on (p. 4-4); "Pressing the GA button will not disconnect the autopilot. Select NAV or HDG mode to fly the missed approach procedure" (p. 4-9) | power; NAV; "Set missed approach altitude in the altitude preselect" (p. 4-9); on the GTN, Activate GPS Missed Approach unless GA is wired to it | 4 to 5 |
| GTN 650Xi/750Xi (190-02327-03 Rev. H) | at the MAP: "SUSP" and a pop-up, "Remain Suspended" or "Activate GPS Missed Approach" (p. 3-153); before the MAP, Activate Missed Approach: "Guidance continues along an extension of the final approach course" and the unit then sequences into the missed (p. 3-153) | everything on the autopilot side | (navigator only) |
| Garmin G3X Touch with a GTN (190-01754-00 Rev. AB) | TO/GA activates the missed (p. 315), and "the lateral flight director mode will transition from GA to GPS to track the missed approach course, once the aircraft has established a positive climb rate away from the ground" (p. 336). ALT SEL armed automatically (p. 326) | power; ALT SEL if not set before | 2 to 3 |
| Dynon SkyView HDX (102949-020 Rev. T) | GA, only from a coupled vertical path: VS at a default climb rate or IAS, lateral TRK on the current track, ALT armed at the bug (p. 8-40). "It does not follow the published go around procedure. SkyView ... has no awareness of approaches" (p. 8-40) | power; adjust the climb; activate the missed on the navigator; NAV; ALT bug | 5 to 6 |
| GRT HXr (Instrument Approach Option supplement, 2018-07-20) | MISSED soft key, shown once the FAF is sequenced: "Clicking it immediately commands a 500 fpm climb to the MAP altitude. The MAP altitude is set automatically ... Lateral navigation will continue to the MAP waypoint before sequencing to the next waypoint" (p. 20; "MAP altitude" there is the missed approach altitude) | power | 2 |
| Avidyne IFD540 (600-00300-000 Rev. 00) | no suspend: "There is no need for 'suspend' functionality in the IFD paradigm" (p. 5-7). "Enable Missed" inside the FAF, "Activate Missed" past the MAP (p. 5-18) | the autopilot side | (navigator only) |
| S-TEC 3100 (doc 87325, 4th ed., 2024-08) | GA: "the 3100 disconnects, clears any previous engaged or armed modes, and engages flight director guidance in go-around mode" (p. 3-22). Re-engaged "once established in a stabilized climb and above the minimum height as stated in the AFMS" | power; engage again; NAV; on some navigators, un-suspend first (the p. 3-22 note) | 4 to 5 |

What the survey says:

- **The fewest actions come from tying the go-around press to the
  navigator.** GRT (2) and G3X with a GTN (2 to 3) need no NAV press and no
  separate "activate the missed". Every system that keeps them separate needs
  4 or more.
- **Only GRT loads the missed approach altitude by itself.** Every other
  system captures whatever the pilot set in ALT SEL, and its manuals tell the
  pilot to set it before the approach (GFC 500 AFMS p. 4-7, for the ILS).
- **The climb is a fixed pitch (Garmin, 7 deg in the NXi table), a fixed
  500 fpm (GRT, TruTrak), or VS or IAS (Dynon).** None of the fixed-pitch
  designs adds power, so each relies on a speed protection or on the pilot.
- **Before the MAP, the navigators agree with the AIM.** The GTN and AXIS
  continue along the final course to the MAP and then sequence into the
  missed; GRT the same.
- **The documented traps** are the ones Bill met: the suspend, and the
  lateral mode left wings level until NAV is pressed. The GFC 500 and NXi
  supplements both say the pilot must select the lateral mode after GA.
  Touching the pitch wheel in GA drops Garmin's modes to PIT and ROL (G5
  guide 190-01112-12 Rev. L, p. 57).
- **Not verified:** the current Avidyne guide (Rev. 09; the PDF returns 403)
  and its "Auto Enable Missed" option, which a later revision describes as
  sequencing into the missed at the MAP by itself; any TruTrak Vizion manual;
  any Garmin "auto-activate missed approach" option (none in the GTN Xi Rev.
  H, G3X Rev. AB, G1000 NXi Rev. A, G5 Rev. L or GFC 500 AFMS Rev. 9 text).

What it means for us: our **Fly the missed** button is the navigator half
of GRT's MISSED key and of Garmin's GA switch. What we lack is the other
half: nothing ties it to the autopilot, and nothing on the PFD says what
the next leg will do.

## 5. Three options

Each option is a picture of what the pilot sees and a count of what the
pilot does, from the decision at the MAP to established on the missed
approach, at KTRI RNAV 09. Power is in every count: the throttle is always
the pilot's. Each option includes the ones before it, so the build items in
section 7 come in the same order. The pictures are mock-ups drawn in the
widgets' colours and font (`evidence/gomiss1/mockups.py`), not the widgets.

![Today, as flown in m1: at the MAP the mode strip shows ROL and ALT with "NAV lost: SUSP", the FPL strip reads SUSP AT MAP with Fly the missed; 8 actions later GPS and VS +700, and the chip shows underscores for the climb leg](evidence/gomiss1/mock/today.png)

### Option 1: say it plainly, and keep NAV on (no new mode)

![Option 1: at the MAP the mode strip keeps GPS, a leg line reads STRAIGHT AHEAD 096 degrees with the missed in words, the FPL strip reads MAP: STRAIGHT AHEAD 096 degrees, Nothing turns until you choose, Fly the missed; then 096 TO 2000 FT, then R turn direct BOYVA; then R TURN DIRECT BOYVA, then hold](evidence/gomiss1/mock/option1.png)

- **The strip at the MAP says what the airplane is doing.** `SUSP AT MAP`
  becomes **`MAP: STRAIGHT AHEAD 096°`**, with "Nothing turns until you
  choose" under it, and the same **Fly the missed** button. "Suspend" goes
  from the pilot's view. The course is the final course the engine already
  flies past the MAP (the guidance table's MAP row).
- **A leg line under the mode strip** says the leg being flown, what ends
  it, and what comes next, in words: `096° TO 2000 FT` / `then R turn direct
  BOYVA, 4600`; `R TURN DIRECT BOYVA` / `then hold at BOYVA, R turns`. Before
  the MAP it carries the missed in one line, so it is read on final, not
  found at the MAP. It is built from the active slot's own coding (path
  terminator, course, altitude, fix, turn), which the plan already puts on
  the bus: plan data in the display's words, not engine state worked out
  again (roadmap section 9's rule).
- **NAV stays on through the MAP's suspend.** Today the suspend drops NAV to
  ROL, wings level, before the pilot has done anything (m1, 0.2 s). Instead
  NAV flies the final course's extension, which is what the needle already
  measures from, and it is still on when Fly the missed sequences, so it
  flies the missed's first turn from where that turn starts. That removes
  n1's trap: no NAV press left to make late. The other suspends (the
  pilot's SUSP, vectors) stay refused.
- **Pilot actions: 5.** Power; VS rate; VS; ALT SEL to the missed's
  altitude; Fly the missed. LVL and NAV are no longer needed.
- **Rules it costs: 1 changed, 0 added.** NAV's refusal on SUSP gains one
  exception, the MAP's suspend. The words and the leg line are a wording
  table, not behaviour.

### Option 2: Fly the missed also sets the altitude, and can be pressed early

![Option 2: at the MAP as option 1, the strip says Fly the missed sets ALT SEL 4600; after the press the mode strip shows VS +700 with ALT 4600 armed and a line says ALT SEL 4600: the missed approach altitude](evidence/gomiss1/mock/option2.png)

Option 1, and:

- **Fly the missed fills ALT SEL with the missed approach altitude** (the
  highest altitude coded in the missed segment, 4,600 at KTRI), when ALT SEL
  is not already above the airplane, and says so in one line. Above the
  airplane means the pilot has set something for the climb (ATC's
  altitude), and it is left alone. On a VS-flown LNAV approach ALT SEL holds
  the MDA until the MAP, so the go-around is the first moment it can take
  the missed altitude. The first climb altitude (2,000 at KTRI) is not
  loaded: the climb leg ends on it by itself, and loading it would level the
  airplane there and need another press for 4,600 (m1 needed that press).
- **Fly the missed is offered from the FAF on.** Pressed early, it changes
  nothing lateral: guidance stays on the final course to the MAP, and the
  missed starts at the MAP by itself (AIM 1-1-17: "the receiver will
  continue to navigate to the MAWP ... Turns should not begin prior to the
  MAWP"). Until then the strip reads `MISSED: STARTS AT RW09`, with a
  Cancel for a pilot who decides to land after all. This is the GTN's
  "Activate Missed Approach" and Avidyne's "Enable Missed".
- **Pilot actions: 4.** Power; VS rate; VS; Fly the missed.
- **Rules it costs: 2 added.** The ALT SEL fill and its one condition; the
  early press, its one effect (the missed starts at the MAP) and its
  Cancel.

### Option 3: one GO AROUND key (a new mode)

![Option 3: a GO AROUND key on the control head; pressed at the MAP the mode strip shows AP, GPS and a boxed CLIMB +700 with ALT 4600 armed, the leg line 096 TO 2000 FT, and GOING MISSED: ADD POWER; pressed 2 nm early it reads TO RW09 (MAP), NO TURN; with the autopilot off the strip reads FD](evidence/gomiss1/mock/option3.png)

Option 2, and a **GO AROUND** key on the control head (a throttle switch may
be wired to the same request):

- **One press stops the descent, starts the climb and flies the missed.**
  The vertical mode becomes `CLIMB`: before IAS mode exists, a VS at the
  aircraft profile's go-around rate, under the existing speed protection;
  once ILOOP5 is built, IAS at the profile's best-rate speed. The lateral
  mode stays NAV, so it flies the final course and then the missed; with NAV
  off it holds the current track. The press does what Fly the missed does
  (option 2): at or past the MAP it sequences, before it the missed starts at
  the MAP. It fills ALT SEL as option 2 does, and climbs whatever ALT SEL
  says, as AC 25.1329-1C 65.b(4) asks.
- **It never engages the autopilot.** With the autopilot on, the autopilot
  flies it. With the flight director alone, the bars show it. With neither,
  the flight director comes on in it, and the autopilot stays off: the
  500 ft limitation (APMUH1) stays the pilot's.
- **It ends** when ALT SEL is captured (ALT), another vertical mode is
  pressed, or the pilot moves the pitch.
- **Pilot actions: 2.** Power; GO AROUND.
- **Rules it costs: about 7, and a new mode.** The three engage states; the
  lateral choice; the climb law, and its change when IAS mode arrives; the
  end conditions; the annunciation and `GOING MISSED: ADD POWER`. Each needs
  its own hazard rows and tests (section 6).

### The counts

| | Today (m1) | Option 1 | Option 2 | Option 3 |
|---|---|---|---|---|
| Pilot actions, decision to established | 7 to 9 (n1: 12, and 8 nm off the path) | 5 | 4 | 2 |
| LVL needed | yes | no | no | no |
| NAV pressed again | yes | no | no | no |
| ALT SEL set by hand | twice (2,000, then 4,600) | once | no | no |
| What says where the airplane goes next | the FPL page only | the PFD's leg line | the same | the same |
| New behaviour rules | | 1 changed | +2 | about +7, a new mode |
| New keys or requests | | none | none | a GO AROUND request; an engine "missed" command (proposed, not minted) |
| Climb starts (m1: 20 s after the decision) | 20 s | when the pilot sets VS | the same | at the press |

## 6. Hazards each option adds

For Safety and Compliance, in the form of `docs/safety/fha_avionics_stack.md`
(L = loss, M = misleading without warning). Severities are provisional,
pending Safety and Compliance's own reading against AC 23.1309-1E Appendix
1. None is credited: nothing here is built, and a mitigation is not credited
until it has a test.

| ID | Option | Function | Mode | Sev. (provisional) | Mechanism | Proposed mitigation, and its test |
|---|---|---|---|---|---|---|
| GM-0 | today | NAV armed on the missed | M | Haz (provisional: leaves the missed approach's protected area near terrain) | NAV armed on a path it is not closing (n1: the direct leg's turn started at the MAP, NAV pressed 54 s later) waits forever and says nothing; the airplane flies straight on in LVL or ROL. A second NAV press disarms it | Not today's hazard log: it is a found defect. GOMISS8 below says it on `APMSG`, as AC 25.1329-1C 44.e asks ("The failure of a mode to engage or arm when selected by the pilot should be apparent"); GOMISS3 removes the window on the missed. Test: n1's geometry, armed and moving away, says so within a stated time |
| GM-1 | 1 | The leg line | M | Maj | It shows a leg or an end altitude the engine is not flying: a stale slot, a slot table changed under it, a leg type it words wrongly | Built only from the active slot the engine names (`FPLACTLEG`) and that slot's own keys, greyed or removed on any old or bad flag; a test per path terminator, and a test that a changed slot table changes the line |
| GM-2 | 1 | NAV through the MAP's suspend | M | Maj | The pilot reads "NAV" as "the missed is being flown" while the plan is still suspended, and waits for a turn that never comes | The strip's words: `STRAIGHT AHEAD 096°` and "Nothing turns until you choose"; the leg line says the same. Test: the words and the leg line while `FPLSUSPMAP` is 1 |
| GM-3 | 1 | NAV through the MAP's suspend | M | Min | NAV keeps tracking the final course's extension when the pilot meant to fly something else | Unchanged from today: HDG, or any lateral mode, takes over at a press |
| GM-4 | 2 | ALT SEL fill | M | Maj | The fill sets the published altitude when ATC gave another, and the pilot does not notice: a climb through the assigned altitude | It fills only when ALT SEL is not above the airplane, and says `ALT SEL 4600: the missed approach altitude`; the ALT SEL box shows the value as now. Test: a pilot-set ALT SEL above the airplane is never changed |
| GM-5 | 2 | ALT SEL fill | M | Haz | A wrong altitude from the nav data (a coding error, the wrong procedure): a climb that stops short of terrain | The chart is the authority, as for every coded altitude; the value is shown and said at the press. The nav-data checks that already guard the plan's altitudes (guardrails of the flight plan brief) |
| GM-6 | 2 | Early Fly the missed | M | Haz | A turn before the MAP | The engine keeps the MAP as the active fix until it is reached, and sequences only there. Test: pressed 2 nm early, no leg change and no course change before the MAP; flown in X-Plane (e1) |
| GM-7 | 3 | GO AROUND climb | M | Haz | The pilot does not add power; a VS climb with no power slows toward a stall | `GOING MISSED: ADD POWER` at the press; the speed protection (FGCSPD) lowers the climb at its floor, as it did in m1 ("Speed low: add power"). After ILOOP5 the climb is on airspeed. Test: GO AROUND at idle power flies at the floor, never below it |
| GM-8 | 3 | GO AROUND | M | Haz | Pressed by mistake on short final or in the flare: an unexpected pitch-up near the ground | A deliberate key away from the others, never on a soft key; DISC or any pitch input ends it. Whether a throttle switch is fitted is an installation choice (Bill) |
| GM-9 | 3 | GO AROUND | L | Min | Pressed and refused (no attitude, no air data) | Said on `APMSG`, as every refused request is (AC 25.1329-1C 44.e). Test |
| GM-10 | 3 | GO AROUND | M | Maj | Mode confusion: the pilot does not know which climb, or when it ends | Annunciated `CLIMB`, boxed and flashing 10 s (44.d); the end is ALT capture, shown as ALT armed, as today |

## 7. Build items, smallest useful one first

Each is drafted `needs-Bill`, for the workspace backlog, after his choice.
None is built before it.

| Item | Size | Repo | What | Option |
|---|---|---|---|---|
| GOMISS8 | S | fix-gateway | A defect, whatever is chosen: NAV armed on a path it is not closing says so on `APMSG` ("NAV armed: not closing on the path") after a stated time, and the mode strip shows it as it shows a refusal. Found in n1 (GM-0) | all |
| GOMISS2 | S | pyEfis | The MAP strip's words: `MAP: STRAIGHT AHEAD <final course>`, "Nothing turns until you choose", Fly the missed unchanged. Wiki and widget doc with it | 1 |
| GOMISS3 | S | fix-gateway | NAV flies the final course's extension through the MAP's suspend, and stays on through Fly the missed; the pilot's SUSP and vectors stay refused. The guidance table's MAP row gains "NAV stays coupled" | 1 |
| GOMISS4 | M | pyEfis | The leg line: the active leg, what ends it and what comes next, under the mode strip (a new instrument or `nav_status`'s second line), from the plan's slot keys. Bill's look | 1 |
| GOMISS5 | S | pyEfis | Fly the missed fills ALT SEL with the missed approach altitude when ALT SEL is not above the airplane, and says so. The FPL page joins the altimeter as an ALTSEL writer in fix-gateway's `writers.yaml` | 2 |
| GOMISS6 | M | fix-gateway, pyEfis | Fly the missed from the FAF on: pressed early, the missed starts at the MAP by itself. A new engine command, proposed here and not minted (a 9.1 record first); the MAP row of the guidance table changes | 2 |
| GOMISS7 | L | fix-gateway, pyEfis | GO AROUND: a request and a `CLIMB` vertical mode, its lateral rule, its engage states and its end; the control head key and the mode strip. Waits on ILOOP5 (fix-gateway#761) for the climb on airspeed, and on a 9.1 record | 3 |

## 8. The questions, answered

- **The least a pilot should do, in order.** Power and pitch first, always
  (FAA-H-8083-3C pp. 9-10 to 9-11). Then one press that tells the box "we
  are going missed". Everything after it is the box's: the missed's
  sequencing, the lateral guidance, the altitude to stop at. Today that last
  part is six presses (m1).
- **One press: stop the descent, climb, arm the missed.** Possible, and it
  is option 3. With the autopilot on it flies it; with the flight director
  alone it shows it; with neither it turns the flight director on and leaves
  the autopilot off. It needs a new mode and about seven rules, and its climb
  is only on airspeed once IAS mode exists.
- **Load the missed altitudes by themselves?** The missed approach altitude,
  yes, at the go-around, and only when ALT SEL is not already above the
  airplane (option 2). Not before: on a VS-flown approach ALT SEL holds the
  MDA until the end. Once a coupled glidepath exists ALT SEL is free on final,
  and it can be offered then (AC 25.1329-1C 67.a). The first climb altitude
  is not loaded: the climb leg ends on it by itself. If ATC gives another
  altitude, the pilot sets it, before or after the press, and the fill
  leaves a higher setting alone. If ATC gives a heading, HDG takes it, as
  today; the plan stays in the missed until the pilot activates something
  else.
- **Going missed before the MAP.** The climb may start at once, within any
  published climb limit (FAA-H-8083-16B p. 4-41). Nothing may turn before
  the MAP (AIM 5-4-21b, 1-1-17). Option 2's early press does exactly that:
  the missed starts at the MAP by itself. Today there is no early press; the
  pilot climbs and presses Fly the missed at the MAP.
- **What the pilot sees, at a glance.** The leg line under the mode strip:
  the leg, what ends it, what is next (option 1). Today none of that is on
  the PFD.
- **Which climb mode, at what speed.** Before IAS mode: VS, at a rate the
  airplane holds at full power near its best-rate speed, which the aircraft
  profile states (a go-around rate, beside `ap_max_climb_fpm`), under the
  speed protection's floor. After ILOOP5: IAS at the best-rate speed, which
  needs no rate at all and cannot slow the airplane down. Bill prefers the
  airspeed climb; that is a reason to wait for ILOOP5 before option 3.
- **The minimum heights.** An LNAV go-around (KTRI: 601 ft above the
  touchdown zone) is above both of APMUH1's heights, so the autopilot may
  fly it. From an LPV DA of 200 ft the autopilot is already off by the
  limitation, and nothing here engages it: option 3 turns on the flight
  director only, and the pilot engages the autopilot at or above 500 ft AGL.
  No FAA source searched sets a go-around height (section 2.4).

## 9. Recommendation

**Option 2.** It brings the go-around from 8 actions to 4 with no new mode:
the pilot's part is power, the climb, and the button Bill already likes.
It costs one changed rule and two new ones, against about seven and a new
mode for option 3. It fixes what went wrong for Bill, as n1 reproduced it:
NAV falls off at the MAP, a NAV press made late then waits without a word
while the airplane flies straight on, and nothing says "straight ahead
until 2,000, then right to BOYVA" where he is looking. GOMISS8, the silent
armed NAV, is a defect to fix whichever option he picks.

Option 3 is the right end state, and the vendor survey says why: the
systems with the fewest actions (GRT, G3X with a GTN) tie the go-around
press to the navigator. Build it after ILOOP5, so its climb is on airspeed
and never relies on the pilot remembering power for its speed.

The words, for Bill's eye: `SUSP AT MAP` becomes `MAP: STRAIGHT AHEAD 096°`.

![The strip at the missed approach point, today: SUSP AT MAP; proposed: MAP: STRAIGHT AHEAD 096 degrees, Nothing turns until you choose; both with Fly the missed](evidence/gomiss1/mock/map_words.png)
