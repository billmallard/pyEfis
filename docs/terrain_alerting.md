# Terrain and obstacle alerting with aural callouts (design brief)

Status: **PROPOSAL**, written 2026-12-22. Backlog item TAWS1 (pyEfis#951, board
AER-8686), capability CAP-405 (aural terrain and obstacle callouts); it touches
CAP-403 (aural alerting) and CAP-404 (terrain colouring). This brief has no code,
mints no key in fix-gateway's `database/*.yaml`, and sets no threshold, phrase or
colour. It proposes them. Section 3's key block waits on Architecture and Bill,
and the decisions in section 7 are Bill's.

Sources read on 2026-12-22: pyEfis `dev` 8bc1df49, fix-gateway `dev` 78aa38ff,
maos-workspace ae63b0f4, MAOS-DESIGN 8987e75e, the FAA corpus in maos-workspace
`reference/faa_text/`, and three documents fetched from outside the corpus
(section 8.2).

**Scope of the word "TAWS".** AC 23-18 para. 1 (p. 3) says equipment that does
not meet the TSO's minimum performance standards "shall not be identified as
TAWS equipment". Nothing here meets a TSO, so this brief calls the function
**terrain alerting**. The TSO's terms (FLTA, PDA, Mode 1) name the alert
functions, because they are the only public names for them. Decision D3 asks
Bill to confirm the name.

## What the pilot gets

Two cases. The numbers come from the FAA's public test conditions for the
small-airplane class (TSO-C151c Appendix 3; section 1.2), adopted only if Bill
answers D2 as recommended. They are not invented here.

| Case | Today | With this brief |
|---|---|---|
| Level at 150 kt GS, 5,240 ft GSL, toward a ridge whose top is 5,000 ft | The map tints the ridge red (less than 500 ft below). There is no sound and no CAS line | An amber `TERRAIN` line on CAS, and the voice "Caution, terrain; caution, terrain". If the aircraft keeps on, a red `TERRAIN` line and "Terrain; terrain". At 5,340 ft over the same ridge, nothing sounds (TSO-C151c App. 3, Table B) |
| Descending at 1,000 fpm, in cruise, toward terrain | The map's bands change as the aircraft descends. No alert | A warning before the aircraft is 254 ft above the terrain, and no caution while it is still more than 600 ft above (App. 3, Table A). A normal level-off 500 ft above the terrain, led by 10 % of the vertical speed, raises nothing (App. 3, para. 4.2) |
| Descending on a straight-in approach, below 500 ft above the runway threshold | Nothing | One spoken "Five hundred", once, on the way down only (TSO-C151c App. 1 para. 3.3.c; App. 3 para. 3.3.c lets the pilot select the height or inhibit it) |

The exact moment the caution becomes a warning is not in any public source
(section 1.3). It is decision D6.

## What exists today

| Piece | Where | State |
|---|---|---|
| Geometric height | `TALT`, ft MSL (fix-gateway `database/ahrs.yaml:101`) | The receiver's MSL height: `gpsd`, `mavlink` (`GPS_RAW_INT.alt` since fix-gateway#652, `bad` in a 2-D fix) and the navigator adapter, plus the simulators (`database/writers.yaml`, the `TALT` row). The map's caution bands and the SVS camera read it, never `ALT` (pyEfis FHA TER-3). |
| Vertical speed | `VS`, ft/min (`ahrs.yaml:156`) | Four writers: `canfix`, `dynon`, `mavlink`, `stratux`. It is on the multi-writer baseline (fix-gateway `tests/arch/key_writers_baseline.yaml`). |
| Position, track, ground speed | `LAT`, `LONG`, `TRACK`, `GS` | On the bus; `TRACK` is true. |
| Terrain reader in the gateway | `glide` plugin, `TerrainSampler` (`plugins/glide/packs.py:166`) | GLO-30 tiles as read-only `>i2` memmaps, 16 tiles cached (`:50`). Bilinear sample in ft MSL (`:236`). A void post or a missing tile gives `nan`, and an ocean tile gives 0 (`:248-251`). `ring()` raises `NoTerrain` on unknown terrain (`reach.py:165`, `:177-179`). There is no stand-alone "sample along a path" function. |
| Airports in the gateway | `glide` plugin, `AirportReader` (`packs.py:71`) | Reads the navdata `airports.sqlite`. `within()` (`:149`) gives field elevation and the longest runway. It reads no runway ends, but the same pack carries a `runway_ends` table with threshold `lat`, `lon` and `elev_ft` (pyEfis `tools/build_airport_db.py:79-90`, read by `instruments/ai/airport_db.py:114`). |
| Obstacles | pyEfis `instruments/ai/obstacle_db.py` | `obstacles_in_range()` (`:72`) gives tip MSL and AGL from the FAA DOF pack. Only the SVS reads it. The gateway has no obstacle reader (grep `obstacle|DOF` over fix-gateway `src`). |
| Relative terrain colouring (CAP-404) | pyEfis `instruments/ai/terrain_shading.py` | `band()` (`:174`): caution below 1,000 ft of clearance, warning below 500, conflict above the aircraft (`:30-31`), and a collapse near airports (`:32`). The map and the SVS share it. **It is awareness, not alerting**: there is no look-ahead, no time base and no sound. |
| Alert list | fix-gateway `cas` plugin | Advisory, caution and warning levels (`plugins/cas.py:58`). A catalogue entry is `when:` an annunciate flag or `value: KEY op LIT`. The operators are comparisons only, with no bit test (`:88-95`). Text is at most 20 characters, detail at most 32 (`:81-82`). |
| Alert sound | pyEfis `instruments/cas/tones.py`, `aural.py` | Synthesized tones only: a warning beep, a caution chime, a disconnect sweep and the power-up chime (`tones.py:108`). The tone follows `CASTOP` (`aural.py:62`). **There is no speech and no sample playback anywhere in pyEfis** (grep `voice|wav|speech|callout|tts`). One display per aircraft is the aural host (DSP1, pyEfis FHA CAS-1). |
| Terrain alerting | nowhere | pyEfis FHA assumption A3: "pyEfis has no TAWS alerting, and nothing in this document assumes it does." |

## 1. Requirements basis (instrument verification, stage 1)

### 1.1 How to read the table

Each line carries a stable ID, `TERR-<CLASS>-NNN`. Sources are cited by document,
edition, paragraph and page. In TSO-C151c, AC 23-18 and TSO-C151d the PDF page
and the printed page are the same. Corpus documents are cited by printed page,
with the corpus's sequential `PAGE` marker in brackets.

**Which class applies.** The fleet this stack serves is small piston airplanes,
most of them experimental. 14 CFR 91.223 requires Class B equipment only on
turbine airplanes with six or more passenger seats, so it does not apply here
(91.223(a), (b); 14 CFR vol. 2, 2025, pp. 736-737 [746-747]). The FAA's class for
voluntary installations on small GA airplanes is **Class C**: "Class B
requirements that are not modified" plus Appendix 3's modifications (TSO-C151c
App. 3 paras. 1.1, 1.2 and 2.0, p. 39). The table therefore lists the Class B
requirement and the Class C change where there is one.

**Which edition.** The current TSO is TSO-C151d (8/31/17). Its whole performance
standard is "RTCA/DO-367 ... Section 2" (para. 3, p. 1), and DO-367 is not
public. The last public statement of the standard is **TSO-C151c (6/27/12)**,
Appendices 1 to 3, which C151d replaced. Every C151c line below is marked
**(C151c, superseded)**. DO-367 may differ from it in any line, and this brief
cannot tell where (section 1.3).

### 1.2 Requirements table

| ID | Requirement (what the source says) | Source | Note for this design |
|---|---|---|---|
| TERR-GEN-001 | Equipment that does not meet the TSO standard "shall not be identified as TAWS equipment". An installer not required to fit TAWS "may deviate from the guidelines ... provided the level of safety for the airplane's existing certification basis is not degraded" | AC 23-18 (6/14/00) para. 1, p. 3 | Name the function "terrain alerting" (D3) |
| TERR-GEN-002 | Supplemental, never restrictive: "Navigation must not be predicated upon the use of the TAWS"; the terrain display is "a situational awareness tool only" | AC 23-18 para. 7.p(1)(a) and Note, p. 29 | Pilot material and the FHA say so. The engine commands nothing |
| TERR-GEN-003 | Failure classes: for Class A and B, false terrain warnings, unannunciated loss, or misleading information from a computer malfunction are **major**. For Class C they are **minor**. Loss of the function is **minor** | TSO-C151d para. 3.b(1)-(3), pp. 1-2 | Feeds the FHA rows (section 5) |
| TERR-GEN-004 | Installed-system targets: loss of all functions at most 1e-3 per flight hour; a false caution or warning, an unannunciated failure, or HMI at most 1e-4 per flight hour from undetected or latent failures | AC 23-18 para. 7.d(2)(a)-(d), pp. 16-17 | Not claimed. Recorded for the FHA |
| TERR-GEN-005 | TAWS row: loss Minor, misleading Major. Class B software at least Level D "providing the required alerts and visual annunciations are independent of the terrain display(s)", otherwise Level C | AC 23.1309-1E (11/17/2011) App. 1, p. A1-4 [42]; also AC 23-18 para. 7.h(1)(b), p. 19 | No level is claimed. Keeping the alert engine apart from the map keeps the independent option open (section 2.1) |
| TERR-GEN-006 | "Generation of aural and visual alerts should not be dependent upon display of terrain data" | AC 23-18 para. 7.i(3), p. 22 | The engine runs in the gateway, not in a map or SVS widget |
| TERR-FLTA-001 | Forward-looking terrain avoidance: look ahead "along and below the airplane's lateral and vertical flight path" and alert if a CFIT threat exists. It should be available in all airborne phases, turning flight included. The search volume is a look-ahead distance, a lateral distance on each side and a look-down distance; it varies with phase, distance from the runway and required clearance, should consider navigation accuracy, and stays inside the TERPS protected area | TSO-C151c App. 1 paras. 1.3.a, 3.1, pp. 7, 10 (C151c, superseded); AC 23-18 para. 3.j, p. 8 | The look-ahead distance and the lateral width are given by no public number (D6) |
| TERR-FLTA-002 | Reduced required terrain clearance: alert when the projected clearance is unsafe for the phase. Class C RTC: cruise 250 ft level, 200 ft descending; takeoff 100 ft, with no alert if projected more than 250 ft above terrain; landing 150 ft level, 100 ft descending | TSO-C151c App. 3 para. 3.1.1 and Alternate Table 3.1.1, p. 40 (C151c, superseded). Class A/B values: App. 1 Table 3.1.1, p. 11 | D2 |
| TERR-FLTA-003 | Imminent terrain impact: alert when the aircraft is below a terrain cell on its lateral path and the vertical projection predicts clearance below the RTC | TSO-C151c App. 1 para. 3.1.2, pp. 11-12; App. 3 para. 2.0, p. 45 (C151c, superseded) | Same search as FLTA-002 |
| TERR-FLTA-004 | Turning flight: FLTA-002 and FLTA-003 alerts also in a turn; the lateral search "should expand as necessary to accommodate turning flight" | TSO-C151c App. 1 paras. 3.1, 3.1.3, pp. 10, 12 (C151c, superseded) | Uses the turn rate from `TRACK` |
| TERR-FLTA-005 | Class C acceptance: cruise descent at 500, 1,000 and 2,000 fpm, with a 3 s pilot delay and a 1.0 g pull, must keep 200 ft. Warning no lower than 226, 254, 317 ft above terrain; caution no higher than 550, 600, 800 ft | TSO-C151c App. 3 para. 1.2 and Table A, pp. 41-43 (C151c, superseded) | Unit and sim tests (TERR4) |
| TERR-FLTA-006 | Class C acceptance, cruise level: 100-200 kt over a 5,000 ft cell, no alert at 5,340 ft (+0/-50), must alert at 5,240 ft (+0/-50) | TSO-C151c App. 3 para. 1.3 and Table B, p. 43 (C151c, superseded) | Unit and sim tests |
| TERR-FLTA-007 | Class C acceptance, final approach descent at 500, 750, 1,000 fpm, 1 s delay, 1.0 g pull, keeps 100 ft. Warning no lower than 109, 114, 121 ft; caution no higher than 300, 325, 350 ft | TSO-C151c App. 3 para. 1.6 and Table E, pp. 44-45 (C151c, superseded) | Unit and sim tests |
| TERR-FLTA-008 | Final approach level flight at the MDA: alert within 150 ft. Over a 400 ft cell 2 NM from the runway: no alert at 650 ft, may alert at 600, must alert at 550 (100-160 kt) | TSO-C151c App. 2 para. 1.7 and Table F, p. 31; applies to Class C as written (App. 3 para. 1.7, p. 45) (C151c, superseded) | Unit and sim tests |
| TERR-FLTA-009 | Imminent impact cases of Table G for 100-250 kt, with a 1 s delay and a 1.0 g pull to a 6 deg climb. A positive clearance of the cell is required, also with a -200 ft altitude error | TSO-C151c App. 2 paras. 2.0-2.2 and Table G, pp. 31-32; App. 3 para. 2.0, p. 45 (C151c, superseded) | Unit and sim tests |
| TERR-FLTA-010 | Nuisance limits, Class C: a 2,000 fpm descent levelled 500 ft above terrain, led by 10 % of the vertical speed, raises no caution or warning; likewise 1,000 fpm levelled at 250 ft on a final approach segment | TSO-C151c App. 3 paras. 4.2, 4.3, p. 45 (C151c, superseded) | Unit and sim tests |
| TERR-FLTA-011 | Nuisance tests with flight technical error (0.3 NM lateral; -100 ft vertical to the FAF, -50 ft from the FAF to the MAP). Class C cases: Windsor Locks VOR Rwy 15; Eagle LOC DME-C; Monterey LOC DME Rwy 28L; Juneau LDA-1 Rwy 8 | TSO-C151c App. 2 para. 5.1 and Table I, pp. 34-35; App. 3 para. 5.1, p. 45 (C151c, superseded) | Sim tests where the bench has the procedure (TERR4) |
| TERR-FLTA-012 | Near the runway: below a certain height or distance FLTA may be inhibited; operations below MDA, DA, DH or VDP "should not generate nuisance alerts" | TSO-C151c App. 1 Table 3.1.1 Note 3, p. 11 (C151c, superseded) | The cut-off is a number no public source gives (D6) |
| TERR-OBS-001 | Obstacles may be added "as long as they do not adversely alter the terrain functions". A terrain cell may include obstacle height | TSO-C151c App. 1 paras. 1.4, 2.17, pp. 8, 10 (C151c, superseded) | D9 |
| TERR-OBS-002 | Where obstacles alert, caution and warning visual and aural alerts are given, with the same priorities as terrain | AC 23-18 para. 3.o, p. 8; para. 7.h(3)(c), p. 22 | No obstacle threshold or phrase is in any public source (D9) |
| TERR-PDA-001 | Premature descent alert: alert when "significantly below the normal approach flight path to a runway", for all instrument approaches, straight-in and circling. "This TSO will not define the surfaces for which alerting is required" | TSO-C151c App. 1 paras. 1.3.b, 3.2, 3.2.a, p. 12 (C151c, superseded); AC 23-18 para. 3.p, p. 8 | The alert surface is a decision (D7) |
| TERR-PDA-002 | No PDA alert in normal VFR operations: at 800 ft above the field within 5 NM; at 1,000 ft AGL within 10-15 NM; in a circling approach's visual segment within 2 NM with 300 ft of clearance (no PDA or FLTA) | TSO-C151c App. 1 para. 3.2.b-d, p. 12 (C151c, superseded) | Negative tests (TERR5) |
| TERR-PDA-003 | PDA test runs: Table H descents of 750-3,000 fpm from 2-15 NM; the applicant proposes the pass/fail criteria | TSO-C151c App. 2 para. 3.0 and Table H, pp. 32-33 (C151c, superseded) | Pass/fail is D7 |
| TERR-MODE1-001 | Excessive descent rate. Class B/C: height above terrain from the terrain database subtracted from QNH-corrected baro altitude or GNSS altitude. Envelope per App. 2 Figure 1 down to 100 ft, or per DO-161A Mode 1. Caution "Sink Rate", warning "Pull-Up" | TSO-C151c App. 1 para. 3.4.a, p. 14; App. 2 para. 7.0 and Figure 1, pp. 36-37; App. 3 para. 7.0, p. 46; Table 4-1 (App. 3), pp. 40-41 (C151c, superseded) | Figure 1 is printed as a graph with no numbers, so the breakpoints are read by eye (section 1.3; D5) |
| TERR-MODE3-001 | Negative climb rate or altitude loss after takeoff, "as specified in RTCA/DO-161A"; height above runway from baro or GNSS altitude and runway elevation. Caution "Don't Sink" | TSO-C151c App. 1 para. 3.4.b, p. 14; App. 2 para. 8.0, p. 37; App. 3 para. 8.0 and Table 4-1, pp. 41, 46 (C151c, superseded) | The envelope is in DO-161A only, which is not public (D8) |
| TERR-CALL-001 | "Five hundred": a voice callout when descending through 500 ft above the runway threshold elevation for landing, and 500 ft above terrain when not landing. Not made on the climb | TSO-C151c App. 1 paras. 1.3.f, 3.3.c, 3.4.c, pp. 8, 13, 14 (C151c, superseded); AC 23-18 para. 3.e, p. 7 | — |
| TERR-CALL-002 | Class C: the callout height and its inhibit are pilot selectable ("Five Hundred" or selected altitude) | TSO-C151c App. 3 paras. 1.3(f)(3), 3.3.c and Table 4-1, pp. 39-41 (C151c, superseded) | A pilot setting (section 2.5) |
| TERR-CALL-003 | Test: one single callout when height above the runway first reaches 500 ft. The Class A test asks for it within 1 s of crossing | TSO-C151c App. 2 paras. 9.1, 9.2, pp. 37-38 (C151c, superseded) | Sets the latency target (section 2.4) |
| TERR-CALL-004 | The altitude callout is advisory | TSO-C151c Table 4-1 Note 1, p. 18; App. 3 Table 4-1 Note 1, p. 41 (C151c, superseded) | — |
| TERR-AUR-001 | Every function gives an aural and a visual alert, presented as one event. The aural may be suppressed to prevent nuisance while the visual stays | TSO-C151c App. 1 paras. 4.1, 4.2, p. 15 (C151c, superseded) | — |
| TERR-AUR-002 | "Each aural alert must identify the reason for the alert". A tone alone does not | TSO-C151c App. 1 para. 4.3, p. 15 (C151c, superseded) | Needs speech: no pyEfis tone can (section 2.4) |
| TERR-AUR-003 | Class C phrases. FLTA caution "Caution, Terrain; Caution, Terrain"; FLTA warning "Terrain; Terrain"; PDA caution "Too Low; Too Low"; descent rate caution "Sink Rate", warning "Pull-Up"; after takeoff caution "Don't Sink"; callout "Five Hundred" or the selected altitude. Other voice alerts may be added | TSO-C151c App. 3 Table 4-1, pp. 40-41 (C151c, superseded); App. 1 para. 4.9, p. 15 | D4 |
| TERR-AUR-004 | Only one aural alert at a time; the more urgent has priority | AC 23-18 para. 7.j(1), pp. 22-23 | — |
| TERR-AUR-005 | An active aural alert finishes before another of equal or lower urgency starts; a higher one may interrupt | AC 23.1311-1C para. 18.5, p. 44 [46] | Matches the CAS scheduler's R9 (section 2.4) |
| TERR-PRI-001 | Class B internal priority: Sink Rate Pull-Up warning; terrain Pull-Up warning; terrain caution; PDA caution; "500"; Sink Rate; Don't Sink | TSO-C151c App. 1 para. 4.10.b(2) and Table 4-3, pp. 18-20 (C151c, superseded); AC 23-18 Table 3, p. 24 | D10 for the order against CAS tones |
| TERR-VIS-001 | Visual alert: amber text for a caution, red for a warning, "obvious, concise" and consistent with the aural message. Shown at once and continuously until resolved | TSO-C151c App. 3 Table 4-1, pp. 40-41; App. 1 para. 4.8, p. 15 (C151c, superseded); AC 23-18 para. 7.h(2)(l), pp. 20-21; AC 23.1311-1C para. 22.7, pp. 47-48 [49-50] | The CAS colours already are (CASW-WIN-002) |
| TERR-VIS-002 | Alerts in the primary field of view, consistent with the flight deck's alerting philosophy | AC 23-18 para. 7.i(1)-(2), p. 22; AC 23.1311-1C para. 18.4, p. 43 [45] | The CAS window and marker placement (FHA O11) |
| TERR-VIS-003 | If terrain is shown, terrain that generates an alert is shown distinct from other terrain, consistent with the alert level, and its colours match the discrete alerts | AC 23-18 para. 7.h(2)(e), (n), pp. 20-21; TSO-C151c App. 1 para. 3.5.e, p. 15 (C151c, superseded) | Bears on CAP-404's bands (D11) |
| TERR-GEN-007 | Remove the visual and aural alert once resolved; update alerts at least once per second | TSO-C151c App. 1 paras. 4.4, 4.5, p. 15 (C151c, superseded) | Engine tick (section 2.1) |
| TERR-POS-001 | Stop using a faulted or invalid position source, annunciate the loss of function, and inhibit FLTA and PDA while the source is invalid | TSO-C151c App. 1 para. 5.6, p. 21 (C151c, superseded) | Section 2.3 |
| TERR-POS-002 | When the horizontal source degrades below what the functions need, disable them automatically and annunciate the loss | AC 23-18 para. 7.f(1)(c), p. 18 | The accuracy limit is a number (D6) |
| TERR-POS-003 | Class C altitude: an MSL value "immune to temperature errors and manual correction mis-sets", derived primarily from geometric sources such as GPS. If there is a terrain display, show that altitude labelled per AC 20-163 ("GSL") | TSO-C151c App. 3 para. 1.2, p. 39 (C151c, superseded) | `TALT`, never `ALT` (section 2.1) |
| TERR-POS-004 | GNSS vertical accuracy at least per DO-229D 2.2.3.3.4; cross-checking baro and geometric altitude is recommended | TSO-C151c App. 1 para. 5.5, p. 21 (C151c, superseded); AC 23-18 para. 7.f(2)(d), pp. 18-19 | DO-229D is not public |
| TERR-POS-005 | Without temperature compensation, the manual notes that extreme cold "will result in a significant reduction in terrain clearance" | AC 23-18 para. 7.p(3)(c), p. 31 | Not needed with `TALT`, which is geometric. Say so in the pilot material |
| TERR-DB-001 | Terrain and airport data for the areas of operation, airports and routes flown; DO-200A as a guideline; updatable | TSO-C151c App. 1 paras. 6.1, 6.2, 6.4, p. 21 (C151c, superseded); AC 23-18 para. 7.g, p. 19 | The signed packs (FHA TER-2) |
| TERR-DB-002 | Resolution: 30 arc-seconds within 30 NM of airports with runways of 3,500 ft or more; 15 (or 6) arc-seconds within 6 NM of the runway where needed | TSO-C151c App. 1 para. 6.3, p. 21 (C151c, superseded) | GLO-30 is 1 arc-second, finer than either |
| TERR-DB-003 | The manual states the area of operation and the areas where data resolution or accuracy cause nuisance alerts | AC 23-18 para. 7.p(1)(f), (2), pp. 30-31 | Installed regions (`.regions.json`) |
| TERR-INH-001 | A manual inhibit of the FLTA and PDA alerts that "can not be operated instinctively, inadvertently, or by habitual reflexive action" (a guarded switch is one means). The inhibit does not touch the basic GPWS functions, and its status is annunciated | AC 23-18 para. 7.k(1), p. 24; TSO-C151c App. 1 para. 9.1, p. 22, written for Class A (C151c, superseded) | Section 2.5 |
| TERR-INH-002 | Inhibit when landing at an airport not in the database, to avoid unwanted alerts | AC 23-18 para. 7.p(1)(b), p. 29 | Pilot material |
| TERR-FAIL-001 | A failure monitor over the equipment, input power, input signals and the aural and visual outputs, telling the crew when the system "has failed or can no longer perform the intended function" | TSO-C151c App. 1 para. 7.0, p. 22 (C151c, superseded); AC 23-18 para. 7.h(2)(h), p. 20 | Section 2.6 |
| TERR-TEST-001 | A self-test that verifies operation; failing it is annunciated. Crew verification of aural and visual outputs is acceptable. Self-test inhibited in flight unless it cannot interfere | TSO-C151c App. 1 para. 8.0, p. 22 (C151c, superseded); AC 23-18 para. 7.k(2), p. 24 | Section 2.6 |
| TERR-PHASE-001 | Class C phases: takeoff (inside the traffic area, distance to the nearest threshold increasing, below 1,000 ft); cruise (outside the airport traffic control area); landing (inside the traffic area, distance decreasing, below 1,000 ft) | TSO-C151c App. 3 para. 1.1, p. 39 (C151c, superseded) | "Traffic area" has no public radius (D6). Class A/B gives 15 NM and 5 NM / 1,900 ft (App. 1 para. 10, pp. 22-23) |
| TERR-PHASE-002 | Phase may use the intended landing airport if known, and may skip airports unsuitable for the aircraft | TSO-C151c App. 1 para. 10.5, p. 23 (C151c, superseded) | The flight plan's destination (section 2.2) |
| TERR-OPS-001 | Manual material: the effect of losing GPS on the function, and how the terrain database is updated | TSO-C151d para. 5.a(1), p. 3 | Pilot material (TERR9) |
| TERR-OPS-002 | Caution: stop descending, climb or turn as needed. Warning: climb at once for maximum terrain clearance until all alerts cease | AC 23-18 para. 7.p(3)(a)-(b), pp. 30-31 | Pilot material |
| TERR-OPS-003 | GPS jamming or spoofing can cause "unreliable triggering" of TAWS | AIM (2026-07-09) para. 1-2-4.c.4 [119]; also para. 1-1-13 [88] | FHA row TRA-3 |

### 1.3 What the public text leaves to DO-367, DO-161A and DO-229D

TSO-C151d's whole performance standard is DO-367 section 2 (para. 3, p. 1), with
its tests in DO-367 section 2.4 (para. 3.c, p. 2). DO-367 is sold by RTCA and was
not read. The following are **not in a public source**. Each is a decision for
Bill (section 7), never a number taken from memory or from a vendor's manual:

1. **Any DO-367 change against C151c.** Every "(C151c, superseded)" line may have
   moved: RTC values, test tables, phrases, phases. Unknown without DO-367.
2. **FLTA look-ahead distance or time, lateral width and look-down.** C151c says
   what they depend on (FLTA-001) and gives acceptance tests, never the values.
   FAA-H-8083-15B says TAWS is "time based" (p. 5-34 [129]) and gives no time.
3. **The caution-to-warning split in time.** The tables give only the lowest
   warning and the highest caution height (FLTA-005, -007).
4. **The near-runway FLTA cut-off** (FLTA-012) and **the "traffic area"** that
   bounds the Class C takeoff and landing phases (PHASE-001).
5. **The PDA alert surface** (PDA-001: "This TSO will not define the surfaces").
6. **The Mode 1 envelope's numbers.** App. 2 Figure 1 (p. 37) is a graph with no
   printed values. Read by eye from the raster (about plus or minus 250 fpm and
   100 ft): the "Sink Rate" boundary runs from about 1,200 fpm at 200 ft to
   6,000 fpm at 3,100 ft and 10,500 fpm at 5,000 ft. The "Pull Up" boundary runs
   from about 1,600 fpm at 100 ft to 6,000 fpm at 2,500 ft and 10,500 fpm at
   4,000 ft. These readings are evidence of the shape only, not values to build.
7. **The Mode 3 envelopes**, which are DO-161A's (MODE3-001). DO-161A is not public.
8. **The GNSS vertical accuracy** DO-229D section 2.2.3.3.4 sets (POS-004).
9. **Obstacle thresholds and obstacle phrases** (OBS-002). No public FAA text
   gives either.
10. **Any accuracy limit** at which the position is too poor for the functions
    (POS-002).

### 1.4 Citation self-check (stage 1 verify)

Three citations were re-found by text search in the fetched copies on
2026-12-22: "This TSO will not define the surfaces for which alerting is
required" (TSO-C151c p. 12); "Caution, Terrain; Caution, Terrain" beside
"Terrain; Terrain" in Appendix 3's Table 4-1 (p. 40); "Generation of aural and
visual alerts should not be dependent upon display of terrain data" (AC 23-18
p. 22). One more from the corpus: AC 23.1309-1E's TAWS row text "providing the
required alerts and visual annunciations are independent of the terrain
display(s)" (`AC_23_1309-1E.txt`, PAGE 42). All four reproduced.

## 2. The design

### 2.1 Where it runs

**One new fix-gateway plugin, `terrain_alert`,** computes every alert and
publishes it as keys with one writer (roadmap section 9, governing rule). CAS and
the aural host read the keys; no display computes an alert. Reasons:

- **Independence from the terrain display** (GEN-005, GEN-006). The engine needs
  no map, no SVS and no GL. A display that is dark or showing another page does
  not stop an alert being computed or listed. Today CAS's visual alert is drawn
  by pyEfis, often on the same screen as the map, so this brief does not claim
  the "independent of the terrain display" case of AC 23.1309-1E. It keeps that
  option open.
- **The data is already in the gateway.** The `glide` plugin reads the terrain
  tiles and the airport pack through `fixgw/data_root.py`. Architecture accepted
  that reader for GLIDE3 (AER-7990). This plugin is the second user of the same
  readers, not a new kind of reader.
- **Leader only, like `glide`.** It publishes from the quorum leader
  (`plugins/glide/__init__.py:157-173`), so two gateways do not both write.

**Inputs:** `LAT`, `LONG`, `TRACK`, `GS`, `TALT`, `VS`, and the pilot settings of
section 2.5. **Height is `TALT`, never `ALT`** (POS-003): it is geometric, so cold
air and a misset `BARO` do not move it, and it is the height the map's bands and
the SVS camera already use (FHA TER-3). **The descent rate is `VS`** (D5), checked
against the rate of change of `TALT`; if the two disagree by more than a set
amount, Mode 1 is unavailable rather than computed from one of them. The amount
is D6's.

**Tick:** 4 Hz. C151c asks for at least 1 Hz (GEN-007), and the Class A callout
test asks for the callout within 1 s of crossing (CALL-003). A 1 s tick could use
most of that second before the aural host's 100 ms poll (`aural.py:54`). The rate
is measured on the Pi 5 in TERR4 before it is fixed.

### 2.2 The functions

| Function | Computes | Reuse |
|---|---|---|
| FLTA (reduced clearance and imminent impact) | Projects the path from `TRACK`, `GS`, the turn rate and `VS` over a look-ahead time, with a lateral half-width that widens in a turn. Samples the terrain (and, by D9, obstacle tops) in that swept area. Alerts when the projected clearance is below the phase's RTC | `glide`'s `TerrainSampler` (`packs.py:166`) and `geo.destination_points` (`geo.py:152`). `ring()` mixes the march with glide performance, so TERR3 extracts a plain "sample along a path" function that both call |
| Mode 1, excessive descent rate | Height above terrain (`TALT` minus the terrain under the aircraft) against `VS`, on the envelope of D5 | The same sampler, at one point |
| Mode 3, altitude loss after takeoff | Height lost since the climb began, in the takeoff phase | None. It waits on an envelope (D8) |
| PDA | Height above the nearest (or destination) runway threshold against distance to it, on the surface of D7 | The airport pack's `runway_ends` table (`lat`, `lon`, `elev_ft`), read through `glide`'s `AirportReader` extended by one query |
| "Five hundred" callout | Height above the landing threshold (landing phase) or above terrain (otherwise), crossing the selected height downward. Fires once per descent and re-arms only after a climb back above it plus a margin | Same readers |
| Phase of flight | Class C takeoff, cruise, landing (PHASE-001), from the nearest runway threshold, or the flight plan's destination when one is active (PHASE-002) | The engine reads `FPLAPR` and the active plan's destination slot if present; it never needs them |

**On the ground** the plugin is silent. No alert is raised until the aircraft has
been airborne once in this run, judged by `GS` and height above the runway, as
C151c App. 1 para. 10.4 suggests (on the ground below 35 kt and within 75 ft of
field elevation; airborne above 50 kt and 100 ft above the field; p. 23). The
numbers are the TSO's example, so they are D6's to confirm.

**Relation to CAP-404's band rule.** `terrain_shading.band()` answers "how far
below me is this terrain?" at each point now. It is the right comparison for a
single sample but the wrong thresholds: its 1,000 and 500 ft are awareness
bands, and the alert thresholds are the RTC values of FLTA-002. The engine does
not import it; pyEfis code cannot be imported by the gateway. What carries over
is the rule that the two must agree in meaning: a red band and a red alert should
mean the same thing (VIS-003), which is D11.

### 2.3 Stale input and missing terrain

The rule: **an alert that cannot be computed is not "clear"; it is unavailable,
and the pilot is told.** Each condition sets a bit of `TERRSTAT` (section 3), and
a CAS advisory reads it.

| Condition | Effect |
|---|---|
| `LAT`, `LONG`, `TRACK` or `GS` old, bad or failed, or never written | FLTA, PDA, Mode 1 and the callout unavailable (POS-001) |
| `TALT` old, bad or failed (gpsd and `mavlink` flag it `bad` below a 3-D fix) | The same |
| `GPS_ACCURACY_HORIZ` above the limit of D6 | The same (POS-002) |
| `VS` stale, or disagreeing with the `TALT` rate | Mode 1 unavailable; FLTA continues on the `TALT` rate |
| A terrain tile in the search area is missing, or a sample is void (`nan`) | FLTA and Mode 1 unavailable while the area holds unknown terrain. An ocean tile is 0 ft, as `glide` reads it |
| Airport pack missing or failing its table check | PDA, the threshold callout and phase-from-runway unavailable; FLTA uses cruise RTC everywhere (the conservative direction), and says so in `TERRSTAT` |
| Obstacle pack missing (if D9 adds obstacles) | Obstacle part unavailable, terrain continues |
| The plugin stopped or hung | Its keys go `old` within 3 s (`tol` 3000). A CAS entry on `TERRSTAT` being invalid raises `TERR FAIL` |

No last good alert is held over a gap, and no alert is computed from a stale
input.

### 2.4 How alerts reach CAS and the aural host

**Visual: CAS catalogue entries.** CAS compares values; it has no bit test
(`cas.py:88-95`). So each function publishes its own level key (0 none, 1
caution, 2 warning), and the stock catalogue gets one entry per level, for
example `when: {value: "TERRFLTA >= 2"}` as a warning `TERRAIN`. The text comes
from the phrase table (D4); `PULL UP`, `SINK RATE`, `TOO LOW`, `DON'T SINK` and
`CAUTION TERRAIN` all fit CAS's 20 characters and its character set
(`cas.py:81-86`). The unavailable and inhibited states are advisories. CAS's
existing machinery then gives the window, the marker, the acknowledge and the
CAS FAIL path, with no new display code. Acknowledging a CAS line silences the
CAS tone only; it never silences or removes a terrain alert's visual while the
condition stands (VIS-001).

**Aural: speech, which pyEfis cannot play today.** AUR-002 needs the reason in
the sound, so a tone is not enough. The design:

- The engine publishes **`TERRVOICE`**, the phrase id that should be sounding now,
  already resolved by the internal priority (PRI-001), and **`TERRCALL`** plus
  **`TERRCALLSEQ`** for the one-shot callout. A sequence counter makes the
  callout play once per event, even if the aural host polls twice or reconnects.
- The pyEfis aural host gets a **phrase player** beside the tone scheduler. It
  plays pre-rendered speech clips (S16LE, 48 kHz, the scheduler's format,
  `tones.py:36`) through the same ALSA sink. The clips ship as files in pyEfis.
  Where they come from (a recorded voice under a licence the project can ship,
  or a text-to-speech engine run at build time) is D4.
- **One sound at a time** (AUR-004, AUR-005). A terrain warning phrase outranks
  every CAS tone, and a terrain caution phrase outranks the CAS caution chime.
  An equal-level CAS tone waits for the phrase to finish, as the scheduler's R9
  rule already does for tones (`tones.py:199-235`). The order is D10.
- The CAS tone for a terrain entry is suppressed while its phrase plays, so the
  pilot hears one event, not a chime and a voice (AUR-001).
- **The one-aural-host rule stands** (DSP1). The voice comes from the same
  display that plays CAS tones. If that display is down, the terrain alerts
  still show on every CAS window, silently (FHA rows, section 5).

### 2.5 The pilot's controls

- **Inhibit** (INH-001): one key, `TERRINH`, written by pyEfis. It inhibits the
  FLTA and PDA alerts (and obstacle alerts, if any). It does not inhibit Mode 1,
  Mode 3 or the callout. In pyEfis it sits behind a two-step action (select,
  then confirm), never a single tap. While it is set, a standing CAS advisory
  `TERR INHIBIT` shows. **It clears at every gateway start**, so it never
  survives a restart in flight unnoticed. Whether it should also clear at
  landing is D12.
- **Callout** (CALL-002): `TERRCALLSET`, the callout height (500 by default) or
  0 for off, a pilot setting written by pyEfis and persisted, since the Class C
  text makes it the pilot's selection.
- **Supplemental, never restrictive** (GEN-002): nothing here changes the
  autopilot, the flight plan or any other function. The alert annunciates and
  nothing else.

### 2.6 Self-test and failure monitor

- **Self-test** (TEST-001): at every gateway start, while on the ground, the
  plugin publishes a test state that CAS shows as `TERR TEST`, and the aural host
  plays one phrase. Like `CAS TEST` it is held until a display acknowledges it,
  because a power-up cue timed from the gateway's start is never seen by a slower
  display (the CAS2b lesson, FHA CAS-1u). It never runs in flight.
- **Failure monitor** (FAIL-001): input validity (section 2.3), the plugin's own
  liveness (`tol` 3000 on every key), the readers' readiness, and the aural host's
  device state, which pyEfis already logs and retries (CASW-AUR-006). An aural
  output that has failed is shown on the display, since the gateway cannot hear
  it.

## 3. Proposed keys (a roadmap section 9.1 block)

To be pasted into MAOS-DESIGN `docs/AVIONICS_STACK_ROADMAP.md` section 9.1 once
ratified. None exists, and this item mints none. A grep for `TERR`, `TAWS`,
`GPWS`, `FLTA`, `PDA` and `OBST` as key names in fix-gateway's `database/*.yaml`
on 78aa38ff found none; the nearest is `MAPTERRAIN` (`database/map.yaml:62`), a
map toggle.

---

**Terrain alerting**: *proposed* 2026-12-22 (TAWS1, AER-8686, pyEfis
`docs/terrain_alerting.md`; CAP-405). Forward-looking terrain alerts, descent-rate
alerts, premature-descent alerts and the altitude callout, computed by one
fix-gateway plugin, `terrain_alert`, from `TALT`, `VS`, position and the terrain
and airport packs. The displays draw and sound them; they compute nothing.

| Key | Meaning | Writer |
|---|---|---|
| `TERRSTAT` | Status bitfield, `int`. `0x01` NO POSITION, `0x02` NO HEIGHT, `0x04` POOR ACCURACY, `0x08` NO VS (Mode 1 only), `0x10` NO TERRAIN (unknown terrain in the search area), `0x20` NO AIRPORTS, `0x40` NO OBSTACLES, `0x80` INHIBITED (`TERRINH` set), `0x100` ON GROUND (not yet airborne this run), `0x200` TEST. Rewritten every tick, `tol` 3000 | `terrain_alert` only |
| `TERRFLTA` | Forward-looking terrain (and obstacle, by D9) alert: 0 none, 1 caution, 2 warning | `terrain_alert` only |
| `TERRSINK` | Excessive descent rate: 0, 1 ("Sink Rate"), 2 ("Pull-Up") | `terrain_alert` only |
| `TERRDSNK` | Altitude loss after takeoff: 0, 1 ("Don't Sink") | `terrain_alert` only |
| `TERRPDA` | Premature descent: 0, 1 ("Too Low") | `terrain_alert` only |
| `TERRVOICE` | The phrase id that should be sounding now, 0 none; resolved by the internal priority | `terrain_alert` only |
| `TERRCALL` | The last callout's phrase id (for example 500) | `terrain_alert` only |
| `TERRCALLSEQ` | Bumped once per callout, written after `TERRCALL`; starts above any value on the bus | `terrain_alert` only |
| `TERRPHASE` | 0 unknown, 1 takeoff, 2 cruise, 3 landing | `terrain_alert` only |
| `TERRBRG`, `TERRDIS` | True bearing and distance, nm, to the cell behind the highest `TERRFLTA` alert, for the display to mark it (D11); `fail` when there is none | `terrain_alert` only |
| `TERRINH` | Pilot inhibit of FLTA and PDA, `bool`. Cleared by the plugin at start | pyEfis (a pilot setting, several displays), and `terrain_alert` at start |
| `TERRCALLSET` | Callout height above the threshold or terrain, ft; 0 = off | pyEfis (a pilot setting) |

**Proposed frozen decisions:** (a) Every computed key has exactly one writer,
the `terrain_alert` plugin. The two pilot settings are written by displays, as
`CASACK` is. (b) Height is `TALT`, never `ALT`. (c) An alert is never computed
from a stale input; an unavailable function sets its `TERRSTAT` bit and its level
key reads 0 with `TERRSTAT` saying why. (d) Level keys, not a bitfield, because
CAS compares values and has no bit test. (e) The callout is an event with a
sequence, like `CASSEQ`: the aural host plays each `TERRCALLSEQ` once. (f) No
threshold, phrase text or colour belongs to this block; they are configuration
and decisions.

---

## 4. Checked against the architecture audit, section 1

maos-workspace `makerplane/briefs/architecture_audit.md` section 1 (ARCH0) and its
2026-12-03 recount:

| Audit finding | This design |
|---|---|
| Table B: keys with more than one live writer and no source contract | Every computed `TERR*` key has one writer. `TERRINH` and `TERRCALLSET` are pilot settings with display writers, the `CASACK` pattern; `TERRINH` also has the plugin's start-up clear. That is two writer classes on one key, so it needs a register entry (fix-gateway `writers.yaml`) and, if the ratchet counts it, a baseline exception named in TERR2, as the `APCMD` command channel needed one |
| Table B: `ALT` and `GPS_ELLIPSOID_ALT` carry different datums from different writers | The engine reads neither. It reads `TALT`, whose writers all declare `msl` and which is the receiver's height since fix-gateway#652 (FHA O15, closed) |
| Table B: `VS` has four writers (`canfix`, `dynon`, `mavlink`, `stratux`) | Used only for Mode 1, cross-checked against the `TALT` rate (section 2.1), so one disagreeing writer makes Mode 1 unavailable, not wrong. Which `VS` writer is live stays the installer's, as for every multi-writer key until source selection (roadmap 9, item 3) |
| Table A: record shapes per concept; the concept-name guard (CONCEPT1) | No new record class. The readers return arrays (latitudes, longitudes, elevations), as `TerrainSampler` already does. The runway-end query returns tuples inside the reader. An obstacle reader (D9) would return arrays too, not a third `ObstacleRecord` beside pyEfis's |
| Section 1: a second pack-content reader in the gateway is a counted cost (section 2.2 of the audit; accepted for GLIDE3) | No new reader kind. TERR3 extracts `glide`'s terrain and airport readers into a shared module that both plugins use. Obstacles (D9) would be the one new pack kind read by the gateway |
| Dynamic lists as fixed indexed blocks (`TFC<k>`, `GLDRNG<i>`) | No list: one level key per function. If several simultaneous threats are ever drawn, that is a later block |

## 5. Hazard: draft FHA rows

Drafted for pyEfis `docs/safety/fha_avionics_stack.md`, section 3.2, in its
format. They land with the first build row that sounds an alert (TERR8).
Severity is **TBD** for Safety and Compliance. The candidate in brackets is this
brief's, not a grading.

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| TRA-1 | Terrain alerting (planned: TERR2 to TERR9, not built) | L | TBD (candidate Min: TSO-C151d para. 3.b(3) grades loss of the function minor) | Plugin stopped; position, height or terrain unavailable; aural host down | `TERRSTAT` reasons shown on CAS; `TERR FAIL` when the keys go old; every TAWS-like cue is supplementary (A3, revised below) | Not built |
| TRA-2 | Terrain alerting | M (missed alert: the condition exists, no alert) | TBD (candidate Haz while a pilot relies on it; the TSO's Class C grading is minor) | (a) `TALT` reads high with valid flags: GPS vertical error, ellipsoid height sent as MSL (FHA TER-3); (b) jamming or spoofing (AIM 1-2-4.c.4); (c) a terrain void or a DEM error (GLO-30 is a surface model, so it reads trees and roofs, the safe direction, but also has voids); (d) an obstacle not in the DOF, or obstacles left out (D9); (e) a look-ahead too short for the speed, or too narrow in a turn; (f) inhibit left on; (g) a stale `VS` that still reads valid; (h) the aural host down, so the alert is silent | Unavailable-not-clear (section 2.3); `TERRINH` cleared at start and shown while set; the C151c Class C test tables as acceptance tests (TERR4); sim-bench runs | Pilot material must say the function can miss terrain the data lacks |
| TRA-3 | Terrain alerting | M (false alert: an alert with the threshold not exceeded) | TBD (candidate Maj: TSO-C151d para. 3.b(1) grades false warnings major for Class A/B, minor for C) | (a) `TALT` reads low; (b) a DEM spike or surface-model clutter (trees, buildings) near a runway; (c) position error putting the aircraft over higher ground; (d) GPS spoofing (AIM 1-2-4.c.4); (e) an airport missing from the pack, so the landing phase is never entered | Position and accuracy gates (section 2.3); the near-runway logic (FLTA-012); inhibit for an airport not in the database (INH-002) | — |
| TRA-4 | Terrain alerting | M (nuisance alert: a design limitation during normal safe operation) | TBD (candidate Maj when systematic: frequent nuisance alerts teach a pilot to ignore the real one) | Normal VFR pattern work, circling, a low approach to a short strip, mountain valley flying under the RTC; descents levelled late but safely | The C151c negative tests (PDA-002, FLTA-010, FLTA-011) as unit and sim tests; the airport collapse; the guarded inhibit | Where the RTC is too high for valley flying is D2's question |
| TRA-5 | Terrain alerting | M (misleading: the wrong reason or level) | TBD | A phrase that names the wrong function, or a CAS entry bound to the wrong key | One test per catalogue entry for its text and level (the CAS2 pattern); one test per phrase id for its clip | — |
| TRA-6 | Terrain alerting | L, not annunciated | TBD (candidate Maj: TSO-C151d grades unannunciated loss major for Class A/B) | The plugin is not enabled on an install the pilot believes has it; the aural host has no device and nothing shows it | `TERR TEST` at each start, held until acknowledged (TEST-001); the aural device state shown on the display | The pilot material says how to tell the function is on |

**A3 changes.** A3 says "pyEfis has no TAWS alerting". When TERR8 lands it
becomes: "Terrain alerting is supplementary. It is computed in fix-gateway, never
in a display, and no protection depends on it." The rows above replace TER-2's
"A3 (no TAWS)" mitigation.

## 6. The build, as rows

Each row is one repo and one PR, in dependency order. None starts before
Architecture and Bill ratify section 3 and answer D1 to D4.

| Row | Size | Repo | What | Depends on |
|---|---|---|---|---|
| TERR2 | S | fix-gateway | Mint the section 3 keys in a new `database/terrain_alert.yaml`, with `writers.yaml` rows naming TERR4 and TERR8 as their writers (`no_writer` until then), and `doc/terrain_alert_keys.md`. Test: the keys load and the writer check passes | Ratification |
| TERR3 | M | fix-gateway | Extract `glide`'s `TerrainSampler` and `AirportReader` into a shared `fixgw` module; add a "sample along a path" function and a runway-end query; move `glide` onto them with its tests unchanged | Ratification |
| TERR4 | M | fix-gateway | The `terrain_alert` plugin: status, phase, FLTA and imminent impact, Mode 1, the 4 Hz tick, leader only, off by default. Tests: every C151c Appendix 3 table line (FLTA-005 to -010, Mode 1 at D5's envelope) as a unit test; each section 2.3 row; the plugin stopped, the keys go old in 3 s. Sim-bench: a level run toward a ridge and a 1,000 fpm descent, against the tables | TERR2, TERR3, D2, D5, D6 |
| TERR5 | M | fix-gateway | PDA, the altitude callout and Mode 3 (if D8 gives an envelope). Tests: PDA-002's three negative cases; one callout per descent, none on the climb | TERR4, D7, D8 |
| TERR6 | S | fix-gateway | Obstacles, as D9 decides; the obstacle pack reader returns arrays | TERR4, D9 |
| TERR7 | S | fix-gateway | The stock CAS catalogue entries for `TERR*`, off with the plugin; one test per entry for its text and level | TERR4, D4 |
| TERR8 | M | pyEfis | The phrase player in the aural host: clips, priority against CAS tones (D10), `TERRCALLSEQ` played once, the CAS tone suppressed while a phrase plays. Tests with a paced file sink for timing. Lands the FHA rows and the A3 change. Bench evidence for Bill's ear | TERR4, D4, D10 |
| TERR9 | S | pyEfis | The guarded inhibit and the callout setting (two-step), the pilot material (OPS-001, OPS-002, the GPS-loss effect) | TERR8, D12 |
| TERR10 | S | pyEfis | Mark the alerting terrain on the map from `TERRBRG`/`TERRDIS`, per D11. Bench screenshots for Bill's look | TERR4, D11 |

Architecture lines:

- TERR2. `Architecture:` one new database file, one plugin's keys, and two pilot
  settings on the `CASACK` pattern. No bus format.
- TERR3. `Architecture:` no new reader kind; it turns two private readers into
  one shared module, which lowers the audit's reader count.
- TERR4, TERR5. `Architecture:` a leader-only gateway plugin, `glide`'s
  pattern. It writes only `TERR*`.
- TERR6. `Architecture:` the first obstacle-pack reader in the gateway.
- TERR7. `Architecture:` catalogue entries only; no CAS change.
- TERR8. `Architecture:` a display reads engine keys and sounds them. The first
  speech output in the stack.
- TERR9, TERR10. `Architecture:` presentation of engine state, per the governing
  rule.

## 7. Decisions for Bill

Each with a recommendation. Thresholds, phrases and colours are all here.

- **D1: where alerts are computed.** Recommended: a fix-gateway `terrain_alert`
  plugin (section 2.1). It is independent of the terrain display and reuses
  `glide`'s readers. Not recommended: computing in pyEfis, which ties the alert to
  a display process and breaks the governing rule.
- **D2: the envelope.** Recommended: adopt TSO-C151c Appendix 3 (Class C) as the
  design envelope: its RTC table (FLTA-002) as the thresholds, and its test tables
  as acceptance tests, labelled "from the superseded public TSO; DO-367 may
  differ". The alternative is buying DO-367 and building to it.
- **D3: the name.** Recommended: "terrain alerting" on the glass and in the
  pilot material, never "TAWS" (GEN-001), and no TSO claim.
- **D4: the phrases and the voice.** Recommended: Class C Table 4-1's phrases
  word for word (AUR-003), with CAS texts `CAUTION TERRAIN`, `TERRAIN`,
  `TOO LOW`, `SINK RATE`, `PULL UP`, `DON'T SINK`. The voice source is a separate
  call: recorded speech under a licence the project can ship, or a text-to-speech
  engine run at build time. Recommended: recorded, because it is clearer in
  cockpit noise. That needs a voice and a licence.
- **D5: the descent-rate input and the Mode 1 envelope.** Recommended: `VS`,
  cross-checked against the `TALT` rate. Figure 1 has no printed numbers
  (section 1.3, item 6), so recommended: digitise Figure 1 from a better copy of
  C151c, or buy DO-161A, before TERR4. Do not build from the by-eye reading.
- **D6: the numbers no public source gives** (section 1.3, items 2-4 and 10, plus
  the `VS` cross-check tolerance and the on-ground thresholds). Recommended: the
  look-ahead and its caution-to-warning split are set by test, as the smallest
  values that pass every C151c Class C table line, and are recorded in the
  plugin's config with that derivation. The others are proposed in TERR4 with
  their reasons, for your yes or no.
- **D7: the PDA surface.** Recommended: defer PDA to TERR5 with its own proposal
  and sim runs. The TSO leaves the surface to the designer (PDA-001), and an
  invented surface raises nuisance alerts in the pattern.
- **D8: Mode 3.** Recommended: leave it out until an envelope exists. Its only
  definition is DO-161A's.
- **D9: obstacles.** Recommended: fold DOF obstacle tops into the FLTA terrain
  cells (OBS-001 allows it), with the "Terrain" phrases. No obstacle threshold or
  phrase is in a public source; separate obstacle alerts would need both from you.
- **D10: the aural order against CAS.** Recommended: a terrain warning phrase
  above every CAS tone, the autopilot disconnect included; a terrain caution
  above the CAS caution chime; the callout below both (CALL-004, advisory).
  Reason: AC 23-18 Table 3 puts the terrain pull-up warnings above every other
  voice except windshear.
- **D11: colour of alerting terrain on the map.** Recommended: keep CAP-404's
  relative bands as they are, and mark only the cell behind an active alert, in
  the alert's colour. The bands' red (under 500 ft below) is not an alert, and
  VIS-003 asks that a red on the map mean what a red alert means. The look is
  yours at TERR10.
- **D12: the inhibit.** Recommended: two-step in pyEfis, cleared at every gateway
  start, shown as a standing advisory while set. Whether it also clears after
  landing is your call.
- **D13: default.** Recommended: off in the stock config until TERR4's sim
  evidence is in, then the builder turns it on.

## 8. FAA material this brief touches, and what was searched

### 8.1 Corpus documents (maos-workspace `reference/faa_text/`)

| Source (edition) | Where | Used for |
|---|---|---|
| 14 CFR 91.223 (vol. 2, revised 2025-01-01) | pp. 736-737 [746-747] | Who must carry TAWS: turbine, six or more seats, Class B (section 1.1) |
| AC 23.1309-1E (11/17/2011) | App. 1, TAWS row, p. A1-4 [42] | GEN-005 |
| AC 23.1311-1C (11/17/2011) | para. 13.6.1, p. 30 [32]; 18.4, p. 43 [45]; 18.5, p. 44 [46]; 22.7, pp. 47-48 [49-50] | Alert priority, aural sequencing, alert colours; an intended function must be specific, not "supplemental" |
| AIM (2026-07-09) | 1-1-13 [88]; 1-2-4.c.4 [119]; 7-6-2 [618] | GPS interference and radio altimeter anomalies make TAWS unreliable (OPS-003) |
| FAA-H-8083-15B, Instrument Flying Handbook | p. 5-34 [129] | TAWS is time based; GPWS's history |
| FAA-H-8083-25C, Pilot's Handbook of Aeronautical Knowledge (2023) | p. 2-30 [69] | Flight manuals prohibit terrain awareness displays as a primary source (GEN-002) |
| AC 20-138D Change 2 | para. 5-8 [50]; Q&A on Mode 5 [14] | GNSS equipment is an acceptable TAWS position input; Mode 5 is not required for Class B |

### 8.2 Fetched from outside the corpus (to add to it)

| Document | Fetched from | Check |
|---|---|---|
| AC 23-18, Installation of TAWS Approved for Part 23 Airplanes (6/14/00), 31 pp. | `https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_23-18.pdf` | faa.gov |
| TSO-C151d, TAWS (8/31/17), 7 pp. | The FAA RGL URL in the certification standards survey, through the Wayback Machine; also SKYbrary `bookshelf/32933.pdf` | The two copies are byte-identical (SHA-256 `6afb0761...25df`) |
| TSO-C151c, TAWS (6/27/12), 46 pp., superseded | SKYbrary `https://skybrary.aero/sites/default/files/bookshelf/4189.pdf` | The PDF's metadata names the FAA author (`air130rj`) and a creation date of the effective date. No FAA-hosted copy was reachable on 2026-12-22: the Wayback Machine was offline and the FAA RGL is retired |

**Not read:** RTCA DO-367, DO-161A and DO-229D (sold by RTCA, not public);
AC 25-23 (the Part 25 TAWS installation AC; AC 23-18 is the Part 23 one);
AC 20-163 (the "GSL" label, named by TSO-C151c App. 3 para. 1.2); TSO-C92c.

**What was searched.** All of `reference/faa_text/` on maos-workspace ae63b0f4
for `TAWS`, `terrain awareness`, `ground proximity`, `GPWS`, `controlled flight
into terrain` and `CFIT`. Hits: 14 CFR vol. 2 (91.223, the cross-references in 91.1047, and a
Part 60 simulator line), the AIM (three GPS and radio-altimeter notes, one CFIT note on
stabilized descents), AC 23.1309-1E, AC 23.1311-1C, AC 25-11B (references to
AC 25-23, a HUD note and a weather-display width note), AC 20-138D, AC 25.1329-1C, FAA-H-8083-2A, -3C, -15B, -16B and
-25C, and the MOSAIC final rule. FAA-H-8083-16B suggests that a pilot flying at
night in remote areas "consider whether a GPS-based terrain awareness unit would
improve your safety of flight" [155]. None of the handbooks, the risk-management
handbook or the MOSAIC rule sets a requirement on an alerting function. The
corpus gives no alert threshold, phrase, envelope or search volume: every one
in section 1.2 comes from AC 23-18 or a TSO.

This brief makes no certification claim and implies none. Terrain alerting here
is supplemental information on an experimental installation.
