# Autopilot and trim: requirements traced from FAA sources to design and test

**Nothing in this stack is certified, approved, TSO'd or compliant with any standard named
here.** No authority has reviewed this record. It is an engineering trace for Experimental
Amateur-Built use: each requirement the FAA's published material states for an autopilot or a
trim system, what in this design answers it, and what test or bench evidence shows it. A row
marked shown describes a software or simulator result. Nothing here has flown in control of an
aircraft.

**Maintained by:** Safety and Compliance. **Edition:** 1, 2026-12-28. **Read against:** pyEfis
`dev` at 82eec384 and fix-gateway `dev` at d0400e93 (both 2026-12-28). The functional hazard
assessment, `fha_avionics_stack.md`, links its autopilot rows (AP-1 to AP-13) and its trim rows
(TRIM-1, TRIM-2) to the rows here (section 6).

---

## 1. How to read this record

- **One row per requirement.** A row names its source and paragraph, says the requirement in
  plain words, says whether it applies to this system and why, names the design feature that
  answers it, names the evidence, and gives a state. Rows RA-n are the autopilot's; rows RT-n are
  the trim's.
- **Kind: a source requirement, or a margin of the project's own.** **Source** means the
  requirement is stated in the cited paragraph. **Margin** means the project chose it beyond what
  any cited source requires, and the row gives the reason. A margin is never written as if a
  source required it. Where two sources disagree, the row says which one the design follows.
- **State.** **Shown:** the design feature exists and a named test on `dev` demonstrates the whole
  requirement, as far as software can. **Partly shown:** part of the requirement is shown and the
  rest is not, and the row says which part. **Not shown:** no evidence yet; the row names the
  backlog item that will produce it. **Not applicable:** the requirement does not reach this
  system, and the row says why. A test is cited by its name and file. Every test named under
  shown or partly shown was run and passed for this edition (section 7).
- **Why these sources.** An Experimental Amateur-Built airplane carries no design standard, so
  none of this is required of it. The FAA material is used because it is the clearest public
  statement of what an autopilot and a trim system are expected to do, and the record of the
  hazards that produced it.
  - The Part 23 rules written for autopilots and trim, 14 CFR 23.1329 and 23.677, were replaced
    on 2017-08-30 by Amendment 23-64, whose rules are performance-based (14 CFR 23.2300,
    23.2500, 23.2510, 23.2600, 23.2605, 23.2615). The FAA guidance written for the old rules, AC
    23-17C and AC 23-8C, is still listed Active on faa.gov (checked 2026-12-28). For a small
    airplane's autopilot and trim it is the most specific FAA statement there is: its recognition
    delays, overpower forces, malfunction limits and runaway-trim limits appear nowhere in the
    current rules. The old rule text is cited with it, from the 2016 edition of 14 CFR.
  - Today the FAA reaches those current rules through ASTM consensus standards (FR Doc 2026-23525,
    2026-11-18: ASTM F3264-25, and through it F3061/F3061M-25 and F3232/F3232M-25a for flight
    controls). Those standards are paid publications and have not been read; they are cited, not
    characterised (section 2.2).
  - AC 25.1329-1C is transport-category guidance. It is used where AC 23-17C is silent, and where
    the two differ the row says so. A transport number is never adopted as if it were a
    small-airplane requirement.
- **What the system is today.** fix-gateway's `guidance` plugin (the guidance computer: modes,
  flight director, monitors, speed protection, `AP TRIM`) commands an inner loop (ArduPlane, or
  the project's own C core) on pitch and roll. The pilot holds the throttle. There is no yaw
  servo and no pitch trim servo; automatic trim is out of scope (CAP-506). pyEfis shows the
  state: the mode annunciator (FMA), the flight director bars, the crew alerts and their tones,
  and the trim position. The servos, the clutch driver, the stick disconnect switch and the
  master switch are designed and not built (fix-gateway `doc/flight_guidance.md` section 9;
  `doc/servo_requirement.md`). Until the bench gate FGCDISC is done, the guidance computer drives
  simulators and SITL only (`config/connections/guidance.yaml`).
- **The legacy `mavlink` plugin is a powered trim path and a second autopilot.** Without
  `inner_loop`, fix-gateway's `mavlink` plugin drives a hobby flight controller in three ways that
  sit outside the guidance computer (read from `plugins/mavlink/Mav.py`, `sendTrims`, `checkMode`
  and `setMode`, at d0400e93, and from ArduPilot's source, not from a run):
  - **The trim keys as stick input.** At the plugin's loop rate it sends `TRIMP`, `TRIMR` and
    `TRIMY`, times 10, as `MANUAL_CONTROL`, so full key travel is full stick. It does so while the
    controller is in MANUAL (the plugin's TRIM, its default) and, in any mode, while `MAVREQADJ`
    asks for an adjust. pyEfis's stock trim buttons write the keys, and its stock adjust button
    writes `MAVREQADJ`. The controller moves whatever is wired, armed or not: trim tabs, as the
    plugin's header names, or the primary surfaces if a controller wired as the guidance
    computer's inner loop is loaded with `inner_loop` left off. The same message carries a
    throttle of zero, which holds the throttle closed in MANUAL on a controller that drives one.
  - **The controller's own autopilot modes.** CRUISE (heading hold), GUIDED (to a waypoint) and
    AUTOTUNE, from the `MAVREQ*` keys pyEfis's stock autopilot buttons write. That path has none of
    brief 9's monitors, no engagement annunciation and no disconnect warning, and it is not held to
    simulators as the guidance computer is.
  - **The trim keys written back.** Outside MANUAL, and from start until the controller reports a
    mode, it writes the trim keys from its servo outputs 1, 2 and 4, and 0 before those arrive, so
    a trim indicator reads a valid neutral at start.

  The plugin ships off (`MAVLINK: false` in `config/preferences.yaml`) and no shipped configuration
  loads it, but loading it for its attitude and GPS data turns all three on. The trim rows apply to
  the drive in full (FHA TRIM-2), the autopilot rows to the mode path (FHA AP-13), and the indicator
  rows to the write-back (FHA TRIM-1).

## 2. Source register

Copies are in `sources/` beside this file (its README gives each file's SHA-256 and the command
that made it). The FAA documents are United States government works. A document too large to keep
whole is kept as an excerpt of the cited pages, with the full file's SHA-256 so a reader can check
it against faa.gov.

### 2.1 Public FAA documents

| ID | Document | Edition and status | Fetched from (2026-12-28) | Copy |
|---|---|---|---|---|
| S1 | 14 CFR 23.1329, Automatic pilot system | 14 CFR, 1-1-16 edition (last amended by Amdt. 23-49, 1996). Removed by Amdt. 23-64 | govinfo.gov, `CFR-2016-title14-vol1-sec23-1329.pdf` | `sources/14CFR_2016_23.1329.pdf` |
| S2 | 14 CFR 23.677, Trim systems | 1-1-16 edition. Removed by Amdt. 23-64 | govinfo.gov, `...-sec23-677.pdf` | `sources/14CFR_2016_23.677.pdf` |
| S3 | 14 CFR 23.672, Stability augmentation and automatic and power-operated systems | 1-1-16 edition. Removed by Amdt. 23-64 | govinfo.gov, `...-sec23-672.pdf` | `sources/14CFR_2016_23.672.pdf` |
| S4 | 14 CFR 23.1322, Warning, caution, and advisory lights | 1-1-16 edition. Removed by Amdt. 23-64 | govinfo.gov, `...-sec23-1322.pdf` | `sources/14CFR_2016_23.1322.pdf` |
| S5 | 14 CFR 23.2300, 23.2500, 23.2510, 23.2540, 23.2600, 23.2605, 23.2615 (current Part 23), and 25.1329 | eCFR as of 2026-12-01; Part 23 last amended 2022-12-09 (Amdt. 23-65) | ecfr.gov versioner API | `sources/14CFR_current_sections.txt` |
| S6 | AC 23-17C, the systems and equipment guide for Part 23 airplanes | 2011-11-17; Active | faa.gov, `AC_23-17C.pdf` | `sources/AC_23-17C.pdf` (whole) |
| S7 | AC 23-8C, the flight test guide for Part 23 airplanes | 2011-11-16; Active | faa.gov, `AC_23-8C.pdf` (16 MB) | `sources/AC_23-8C_excerpt.pdf`: PDF pages 1 and 124-126 (printed pages 111-113, section 23.677) |
| S8 | AC 23.1309-1E, System Safety Analysis and Assessment for Part 23 Airplanes | 2011-11-17; Active | faa.gov, `AC 23.1309-1E.pdf` | `sources/AC_23.1309-1E.pdf` (whole) |
| S9 | AC 25.1329-1C, Approval of Flight Guidance Systems, with Change 2 | 2014-10-27; Change 1 2016-05-24; Change 2 2026-02-13; Active | faa.gov, `AC_25.1329-1C_CHG2.pdf` (6.6 MB) | `sources/AC_25.1329-1C_Chg2_excerpt.pdf`: PDF pages 1, 34-37, 41-42, 44-45, 47-49, 61, 82-83, 96-98, 104 and 108 (paragraphs 27, 30, 44, 45, 57, 88, 100, 101 and 110) |
| S10 | Accepted means of compliance, normal category airplanes (ASTM F3264-25) | FR Doc 2026-23525, 91 FR 74070, 2026-11-18 | federalregister.gov API, `raw_text_url` | `sources/FR_2026-23525_part23_moc.txt` |
| S11 | AC 23.1311-1C, para 8.3.2 (a single AHRS driving the PFD and the autopilot) | 1C; Active | the project's FAA text corpus | not copied; cited |
| S12 | FAA-H-8083-3C, Airplane Flying Handbook, pp. 5-2 (runaway trim among the causes of an upset) and 17-14 (trim runaway: the trim disconnect, or the trim breaker) | 3C (2021) | the project's FAA text corpus | not copied (whole handbook) |
| S13 | AC 90-89C, the amateur-built flight testing handbook: chapter 2, p. 2-5 (runaway electric pitch trim, if fitted, among the test points), and para 2.13.3.2 | 89C | the project's FAA text corpus | not copied; cited |

### 2.2 Named and not read

These are cited by number only. Nothing in this record describes their content.

- **ASTM F3264-25, F3061/F3061M-25, F3232/F3232M-25a, F3117/F3117M-25a, F3454-25, F3230-25 and
  F3309/F3309M-24a.** S10 lists them as the FAA-accepted route to 14 CFR 23.2300 (flight
  controls, F3232 among them), 23.2510 (F3230 and F3309, safety assessment) and 23.2615 (F3454,
  alerting). Paid ASTM publications.
- **TSO-C9c** (automatic pilots, 1960-09-15, named by S6, 23.1329 para 1c) and **TSO-C198**
  (automatic flight guidance and control system equipment). Both are public, but the FAA's
  document system serves them through a script-driven viewer, and they were not fetched for this
  edition.
- **RTCA DO-160F and DO-178B,** named by S6, 23.1329 para 1d. Paid; not read.
- **SAE ARP4754B and ARP4761A.** Paid; not read.

### 2.3 Searched and silent

Searched for autopilot or trim design criteria and found none beyond what section 2.1 cites: the
AIM (2026-07-09); FAA-H-8083-15B and FAA-H-8083-16B (autopilot use, not design);
FAA-H-8083-25C; AC 20-27G; AC 23.1311-1C beyond para 8.3.2; AC 90-89C beyond the two places
cited; 14 CFR 23.2500 to 23.2550 beyond 23.2540(b), which applies only to an airplane offered for
flight in icing conditions.

## 3. The autopilot: rows RA-1 to RA-32

fix-gateway's tests are under `tests/plugins/guidance/` unless another path is given; pyEfis's
are under `tests/instruments/`. "Brief" is fix-gateway `doc/flight_guidance.md`; "servo req." is
fix-gateway `doc/servo_requirement.md`.

### 3.1 Disconnect, override and warning

| ID | Source and paragraph | Requirement | Kind | Applies, and why | Design feature | Evidence | State | Item |
|---|---|---|---|---|---|---|---|---|
| RA-1 | S1 23.1329(a)(1), (b); S6 23.1329 para 3a(4); S9 27b(3) | The pilot can disengage the autopilot quickly and positively with a control on the stick, worked without moving the hand from it. AC 23-17C: on the side away from the throttle, red, and stopping all autopilot movement. AC 25.1329-1C: found by feel, and causing no control input when pressed | Source | Yes. The design's first layer is this switch (D5: "a direct disconnect of some form is a must-have") | Brief 9.2: a stick switch that opens clutch power through a relay, in hardware, failing toward release; servo req. E1, E2 | Software path only: a `DISC` request reaches the inner loop as a disengage (`test_guidance.py::test_disc_and_ap_while_engaged_are_the_pilots_disconnect`). That is the on-screen convenience brief 9.1 says is not the disconnect | Not shown | FGCDISC (fix-gateway#624); APINST1 for the switch's colour and place |
| RA-2 | S6 23.1329 para 2a(1), (2) | Forces to overpower an engaged autopilot, at the controls: no more than 30 lb in roll (at the rim of the wheel), 50 lb in pitch and 150 lb in yaw to overpower it at first, and no more than 5, 10 and 20 lb held for a prolonged time. Less may be needed, for example while overpowering a nose-up runaway and reducing power at once | Source | Yes. The design's third layer is servos the pilot overpowers by hand. servo req. section 1.6 says the sources give no number for this class; this paragraph is that number | Brief 9.4; servo req. T1, T2, T2a, J1 | None. No servo is built | Not shown | FGCDISC; SERVOFORCE1 |
| RA-3 | S9 27b(4) and its Note; S8 Appendix 1, p. A1-7; S7 23.677 para d(1) | A second means of disengagement, independent of the first, within reach, and with its latent failure covered. AC 25.1329-1C: a circuit breaker is not acceptable. AC 23.1309-1E credits a breaker "readily available in flight". AC 23-8C (for trim): a circuit breaker is not a disconnect switch | Source; the two disagree, and the design follows the stricter (brief 9.3) | Yes | Brief 9.3: a labelled master switch that removes servo and relay power, with a preflight test of both disconnects | None. Not built | Not shown | FGCDISC; APINST1 for the preflight procedure |
| RA-4 | S6 23.1329 para 3a(5); S9 27b(2)(a)-(c) | Every disengagement gives a warning, visual and aural. AC 23-17C: an automatic disconnect is announced by an aural warning, and a visual one alone is not acceptable. AC 25.1329-1C: the visual warning is distinct and in the primary field of view; the aural one is distinct, sounds at least one cycle, and continues until silenced by the quick disengagement control, a re-engagement, or another acceptable means | Source | Yes | The disconnect latch `APDISC` and its cause `APDISCSRC` (roadmap 9.1); the FMA's flashing red `AP`; the disconnect tone, its own beside the alert tones | pyEfis `autopilot/test_fma.py::test_disconnect_flashes_red_ap_until_the_source_clears_it`, `::test_automatic_or_unknown_disconnect_is_todays_red_latch`, `::test_pilot_disconnect_is_a_caution_that_needs_no_acknowledge`, `::test_tap_acknowledges_with_disc`; pyEfis `cas/test_aural.py::test_the_tone_is_one_rule_whatever_the_cause`, `::test_disconnect_alone_holds_the_channel`, `::test_a_pilot_disconnect_tone_stops_with_the_latch`; fix-gateway `test_guidance.py::test_the_inner_loop_going_old_is_an_auto_disconnect` | Partly shown. Shown in software for every release the software sees. Not shown: a release in hardware the software does not see (the master switch, the clutch driver, a relay, a wire; brief 9.8) gives no warning until the clutch-power sense exists; the warning is silenced today by a tap on the FMA, not by the stick switch | FGCDISC |
| RA-5 | S1 23.1329(h); 14 CFR 23.1335 (1-1-16 edition, S1's page); S9 27a(2), 44c | The current mode is shown to the pilot, coupled to navigation or not, and so is the flight director's. A selector switch's position is not acceptable as the indication. The engagement status is shown positively | Source | Yes | The FMA shows only what the source reports, never the request; a stale state blanks to `NO DATA` | pyEfis `autopilot/test_fma.py::test_a_request_alone_shows_nothing`, `::test_refused_request_never_lights_the_mode`, `::test_any_stale_key_blanks_to_no_data`, `::test_capture_is_annunciated`; fix-gateway `test_guidance.py::test_ap_is_not_shown_engaged_before_the_inner_loop_takes_it`, `::test_a_heading_the_inner_loop_never_takes_is_refused_and_not_shown` | Shown | |
| RA-6 | S9 27a(2) and 27b(2)(a) together | The engaged state shown is the airplane's: the servos actually coupled, not a computer's belief | Source | Yes. Four hardware releases free the servos with the software still reporting engaged (brief 9.8) | Proposed in brief 9.8 and not ratified: a sense on the clutch supply reported to the bus, with `APENG` true only while it and `ILENG` agree. No roadmap 9.1 block mints the sense key; FGCDISC proposes it through one, a FIX-contract change and the project owner's ruling. It only makes `APENG` stricter, so no reader changes | Software half: engaged is the inner loop's report (`test_guidance.py::test_ap_is_not_shown_engaged_before_the_inner_loop_takes_it`) | Partly shown | FGCDISC |
| RA-7 | S9 30b(1)(b)-(c), 30b(2)(a)-(b); 14 CFR 25.1329(l) (S5); S6 23.1329 para 3c | An override leaves no hazard when the force is released; a sustained override below any disconnect threshold builds nothing up against the pilot; the pilot can recover control by overpowering or by the quick disconnect | Source | Yes | Brief 9.4: no integrator wind-up against a pilot holding the controls; servo req. T2 | None. ArduPlane's and the project's own inner loop's behaviour under a sustained override is not measured | Not shown | FGCDISC |
| RA-8 | S8 Appendix 1, p. A1-7, "Autopilot, inability to disengage with A/P disconnect switch" | The pilot is assumed to overcome the servo slip clutches in both pitch and roll; Major, or Minor if a means to remove autopilot power is readily available in flight | Source | Yes. The FHA grades AP-3 on it | Brief 9.3 and 9.4 | None | Not shown | FGCDISC |

### 3.2 Malfunction, recognition and altitude loss

| ID | Source and paragraph | Requirement | Kind | Applies, and why | Design feature | Evidence | State | Item |
|---|---|---|---|---|---|---|---|---|
| RA-9 | S1 23.1329(f); S6 23.1329 opening policy, conditions a-d; S6 para 3b(2)(b) | A single malfunction does not produce a hardover in more than one axis. AC 23-17C accepts effects on several axes only when no single malfunction is a hardover, and then only if (a) the drive is rate-limited, (b) a monitor or limiter is independent of the autopilot element, (c) that limiter keeps the signal below a hardover, and (d) a fault analysis shows a monitor failure combined with an autopilot malfunction is not catastrophic, with a mandatory pre-engagement check of the monitor, a lockout until it passes, and no more authority than the airplane needs | Source | Yes, and the design does not meet the first sentence as written: one guidance computer computes both axes and one inner loop drives both servos, so a fault in either (a wrong law, a wrong attitude estimate, a halted CPU) reaches pitch and roll together. FHA AP-2 is graded on the multi-axis cell for that reason | The provider's limits that trust no command (brief 9.11 item 2: pitch -10 to +15 deg, 0.2 g of pitch rate, bank clipped at the limit plus 3 deg and slewed at 10 deg/s); the envelope monitor (9.6 item 3); the clutch driver's heartbeat (9.5) as the hardware path | The limits: fix-gateway `tests/test_inner_loop_bounds.py::test_the_pitch_limits`, `::test_the_normal_band_is_0_2_g_of_pitch_rate`, `::test_a_bank_command_is_clipped_to_the_limit_plus_3`, `::test_a_growing_bank_is_slewed_a_falling_one_is_not`. Condition (b) is not met: the gateway-hosted limits and the monitors run in the same process as the guidance computer (FHA assumption A6). Conditions (a) and (d) are not shown | Not shown | APFAULT1; APPRECHK1; ILMON1 (fix-gateway#820), the monitoring each provider declares; FGCDISC |
| RA-10 | S1 23.1329(e); S6 23.1329 para 3b(1)(a)-(e) | Within the pilot's range of adjustment, the autopilot cannot produce hazardous loads or flight path deviations in normal operation or after a malfunction, with corrective action after a reasonable delay. AC 23-17C's limits for a malfunction test: loads within the design limit loads; 0 to 2 g; no more than Vne; bank no more than 60 deg; pitch no more than 30 deg from the attitude where the malfunction began; no hazardous dynamic condition. Tested at the most critical weight and CG, with the servo torque at its upper tolerance | Source | Yes | Limited authority per axis (servo req. T5); the provider's limits (9.11 item 2); the envelope monitor (9.6 item 3) | A malfunction that starts in software is held inside tested limits (RA-9's tests; `test_monitors.py::test_a_hardover_past_the_limit_for_2_s_is_ap_limit`, `::test_a_pitch_outside_20_deg_for_2_s_is_ap_limit`). A wrong pitch law on a fitted SR22 model loses 420 to 691 ft (fix-gateway `doc/evidence/attbound1/residual.md`), and 740 ft in LVL on the provider's bounds alone (brief 9.11). Counted from APMON1's caution, said 3.2 to 4.0 s into the same wrong laws in calm air, it loses 51 to 197 ft out of ALT and VS and 368 ft in LVL; in modelled turbulence the caution comes later where a gust hides the law, and the loss from it is larger (brief 9.11; fix-gateway#847, `doc/evidence/apmon1/`). A servo or inner-loop hardware hardover is bounded only by authority, which is not measured, and none of AC 23-17C's limits has been measured on an airplane | Partly shown | FGCDISC; APFT1; VSLIM1 (fix-gateway#813), a maximum climb and descent rate |
| RA-11 | S6 23.1329 para 2b(1)-(2), 3b(2) Note, 3b(3); S9 100b(3)(b)-(c), 100b(4)(a)-(c) | Recovery begins a set time after the pilot recognises the malfunction: 3 s in climb, cruise and descent, 1 s in manoeuvring and approach. Recognition is by a deviation from the intended path, abnormal control movement, or a reliable failure warning. AC 25.1329-1C adds that recognition is not normally less than 1 s, that control movement alone is not a cue, and that a vertical deviation in cruise is recognised through the altitude alert only | Source | Yes. It sets the delay every residual analysis assumes | Brief 9.11's residual takes the automatic release, with its aural and visual warning, as the recognition point, then flies the last command for 1 s or 3 s before a 0.25 g pull-out (`doc/evidence/attbound1/residual.py`) | The model analysis exists. It states both delays for every case without saying which phase each belongs to. As flown (ALT hold and VS at 8,000 ft), the cases are cruise and descent, so AC 23-17C's 3 s applies: about 520 ft from ALT and 620 to 690 ft below the path in VS (`residual.md`). ALT at a minimum descent altitude is approach, so 1 s: about 420 ft, still past any figure in RA-12 or RA-13. LVL is taken at 3 s as the conservative reading, since a dive recovery is not para 3b(3)'s manoeuvring test (turns at the maximum normal bank): 740 ft on the provider's bounds (brief 9.11). APMEAS1 recounted every case from the pilot's recognition by AC 23-17C's method (fix-gateway#817): nothing was said before the release out of ALT and in LVL. APMON1 (fix-gateway#847) adds a caution that is the system's own recognition point: the existing `AP MISTRACK`, said within 3.2 to 4.0 s of a -10 deg wrong law on the fitted SR22 model in calm air, at or before the VSI 500 fpm point; from it, 141 ft in cruise ALT, 177 to 197 ft in descent, 51 to 75 ft on the approach stand-ins and 368 ft in LVL (brief 7.2, 9.11). In modelled light to low-moderate turbulence it came at 2.0 to 11.8 s out of ALT, and twice the loss from it passed 500 ft (cruise) or 200 ft (approach) in 10 of 36 seeds (fix-gateway `doc/evidence/apmon1/turbulence_loss.md`). Flown on X-Plane's SR22, a -10 deg law out of ALT was cautioned at 3.5 and 3.6 s, 9 to 10 ft below (fix-gateway `doc/evidence/apmon1/`, runs m2 and m3). Not yet credited as a reliable failure warning: its own failure is not covered (RA-14), a law sinking under 300 fpm is not caught, and it does not carry the loss in turbulence (brief 9.12) | Partly shown | APMEAS1 (fix-gateway#816, done); APMON1 (fix-gateway#815, PR #847); APPRECHK1, the monitor's own check; APMON2, its continuous self-check and a new cause sounding again; APMON3, X-Plane turbulence |
| RA-12 | S6 23.1329 para 3b(3) and Note, Figure 1 and its continuation, 3f(3)(a)-(b); S9 88b(2)(a), (b)4 | The altitude lost to a malfunction is measured, for each phase, and published in the flight manual. For a coupled approach, the lowest height for using the autopilot is set by test: on a 3 deg glideslope, a malfunction with a 1 s recovery delay must keep the wheels above a line rising at 29:1 from 15 ft over the threshold. AC 25.1329-1C: the minimum use height goes in the flight manual | Source | Partly. No coupled approach mode exists (`APR` is a later stage, CAP-503), so Figure 1's glideslope test does not apply yet. The altitude-loss statement does: ALT, VS and LVL can be flown down to a minimum descent altitude by the pilot's choice | Brief 9.11 condition C2: no attitude-level vertical coupling where the residual exceeds the segment's obstacle clearance | None measured on an airplane; the model losses of RA-11, counted from the release and, with APMON1's caution, from the system's own recognition (brief 9.11, 9.12) | Not shown | APMEAS1 (fix-gateway#816); APMUH1 (fix-gateway#814, RA-32); ILMON1 (fix-gateway#820), a height per installation tier; APINST1; APFT1 |
| RA-13 | FAA Order 8260.3G para 3-2-1.c, as used by brief 9.11 condition C2 | A 250 ft vertical margin as the pass line for the autopilot's residual altitude loss at a minimum descent altitude | Margin. 250 ft is the required obstacle clearance of a non-precision final segment in the procedure-design order; no autopilot source requires it. The reason it was used: an airplane that loses more than that after a release passes below the surface the procedure protects. The autopilot sources' own measure is RA-12's minimum use height | Yes, as long as C2 cites it | Brief 9.11 C2 | The model's losses exceed it from ALT hold at every bound tried (brief 9.11) | Not shown | ATTUSE1 (fix-gateway#818), which restates C2 as a minimum use height per use |
| RA-14 | S6 23.1329 para 3b(4), Alternate Means 1 to 3 | A monitor or limiter may be credited for keeping a malfunction inside the limits only with: flight tests with it inhibited inside wider limits (Means 1 and 2: roll 80 deg, pitch +45 / -35 deg, 0 to 2.5 g or -0.2 to 2.5 g), a fault analysis of a monitor failure combined with an autopilot malfunction, a mandatory pre-engagement check of the monitor, and a lockout that inhibits engagement until the check passes. No credit for a check the pilot starts without a lockout | Source | Yes. The FHA credits three monitors (brief 9.6) and the provider's bounds (9.11) | At engage the guidance computer refuses `AP` when the monitor is not independent, when an input is lost, and before a value has been seen twice. These check the monitor's inputs, not the monitor itself | `test_guidance.py::test_ap_is_refused_when_the_monitor_is_not_independent`, `::test_a_lost_input_while_engaged_is_said_and_the_autopilot_stays_on`; each FGCMON test fails with its monitor removed (fix-gateway#650), which is a check at build time, not before each engagement | Not shown | APPRECHK1; ILMON2 (fix-gateway#821), a conformance suite for what a provider declares; APFAULT1; APFT1 |
| RA-15 | S6 23.1329 para 3b(2) | The malfunction evaluated is the most critical single failure the pilot can detect, combined with hidden or latent failures, including manual-electric or automatic trim if installed | Source | Yes | The FHA's AP rows and their mechanisms | No fault analysis that combines latent and detected failures | Not shown | APFAULT1 |
| RA-16 | S8 Appendix 1, p. A1-6, "Autopilot"; 14 CFR 23.2510 (S5) | Severity: loss Minor with warning, Major without; malfunction without warning Major for a single axis with limited authority, Hazardous for several axes with limited authority, Catastrophic if authority is unlimited; hardovers or slowovers not past the structural limits. 23.2510: the probability of each failure condition is in inverse relation to its severity | Source | Yes | FHA rows AP-1 to AP-12, graded on this row; limited authority per axis (servo req. T5) | The severities are assessed (FHA section 3.2.4); no probability has been assessed, and limited authority is not measured | Partly shown | APFAULT1; FGCDISC |
| RA-32 | APMUH1 (fix-gateway#814; the project owner's ruling, 2026-12-28), as RA-12's answer; S6 23.1329 paras 3b(3), 3f(1) and 3f(3); S9 101b(4)(d)4 and 110a-b | The autopilot is disengaged below 200 ft AGL on approach and below 500 ft AGL in all other operations, the climb after takeoff included: a documented limitation for the pilot, not enforced by code | Margin. The figures are the project owner's, set beside a published GA precedent (a GFC 500 supplement). The source requirement is RA-12: a height derived from the measured loss and published in the limitations (AC 23-17C 3b(3), 3f; AC 25.1329-1C 110a-b). AC 25.1329-1C 101b(4)(d)4 takes, for a system that is not fail-passive (this one), the greater of 50 ft and twice the loss: a transport rule, used for scale | Yes | Brief 9.12, the limitation and its measured basis, and the pilot's autopilot page (fix-gateway#822 and pyEfis#1066) | Brief 9.12's basis table. Before APMON1, no use was supported on what the system annunciated; descent and the approach cases only by a pilot who sees the VSI 500 fpm off within about 3 to 4 s, not credited to a single pilot on approach. With APMON1's caution (fix-gateway#847), twice the loss from it is 282 ft in cruise ALT, 354 to 394 ft in descent and 102 to 150 ft on the approach stand-ins, under both heights in calm air on the model but not in modelled turbulence (to 584 ft cruise, 318 ft approach); LVL is 736 ft | Not shown. The limitation is published and not demonstrated: the caution is measured on the model and once on X-Plane, and is not yet credited. Brief 9.12 lists what demonstrates the 200 ft figure: the approach loss on the provider that will fly; a recognition that is the system's (APMON1), with its monitor-failure analysis and pre-engagement check; and twice the loss at or under 200 ft. The climb after takeoff is not measured | APMUH1; APMEAS1; APMON1; APMEAS2 (drafted), the climb as stall margin |

### 3.3 Engagement, interlocks and annunciation

| ID | Source and paragraph | Requirement | Kind | Applies, and why | Design feature | Evidence | State | Item |
|---|---|---|---|---|---|---|---|---|
| RA-17 | S9 27a(1), (5), (6) | One switch action engages both axes; without a flight director the engagement modes disturb the flight path least; with one, the autopilot engages into the flight director's modes | Source | Yes | Brief 4.2: `AP` engages ROL and VS at the current rate, synced to `VSSEL`, or the flight director's modes | `test_guidance.py::test_ap_engages_in_rol_and_vs_at_the_current_rate_synced_to_vssel`, `::test_lvl_engages_from_a_bank_and_levels_on_both_axes`; `test_flight_director.py::test_ap_engages_into_the_fds_hdg_and_vs_with_their_targets`, `::test_ap_engages_into_the_fds_capture_without_dropping_it` | Shown | |
| RA-18 | S1 23.1329(c); S9 27a(4) | Unless there is automatic synchronisation, the pilot can see how the actuator lines up with the control it drives. Engagement is free of perceptible transients | Source | Yes | Synchronisation: servo req. E7 (the servo takes up the control where it is) and brief 9.11 item 2 (an attitude command starts at the attitude) | The command half is tested with the limits (RA-9); the servo half is not built | Partly shown | AFC6b (fix-gateway#372); FGCDISC |
| RA-19 | S1 23.1329(f) second sentence, (g) | Where the autopilot takes signals from other equipment or drives it, interlocks and sequencing prevent improper operation, and integrated components are protected against an adverse interaction after a malfunction | Source | Yes | One autopilot source claims the state keys (`fixgw.autopilot.claim`); only the quorum leader commands, and a change of leader disengages; a simulator's exemption from the independence refusal is per key and checked at build time (brief 9.11) | `test_guidance.py::test_a_change_of_leader_disengages_as_a_lane_change`, `::test_an_inner_loop_engaged_at_start_is_disengaged`; fix-gateway `tests/arch/test_simulator_exemption.py` | Partly shown. A network partition gives two leaders today (FHA AP-6, proposed GW-6) | CERT13d |
| RA-20 | S9 27a(2) and 44c; no Part 23 paragraph found | The autopilot does not engage without the pilot's command, including after a restart | Margin. No paragraph found that states it in these words; it follows from FHA AP-9 and from AC 25.1329-1C's positive engagement indication | Yes | AFC9: a request left on `APCMD` or `ILCMD` at start is never acted on; brief 9.2: no software path re-closes the clutch relay while the stick switch is held | fix-gateway `tests/test_autopilot_adapters.py::test_what_is_on_apcmd_at_start_is_never_replayed`, `tests/test_inner_loop.py::test_what_is_on_ilcmd_at_start_is_not_acted_on` | Partly shown. The relay half is not built | FGCDISC |
| RA-21 | S6 23.1329 para 3a(2); S4 23.1322 | Annunciators use the colours of 23.1322: red for a warning (a hazard that may need immediate action), amber for a caution (a possible need for later action), green for normal operation, and any other colour, distinct from those, for the rest | Source | Yes | The FMA's red `AUTO` disconnect latch and caution-coloured pilot disconnect; the alert levels of fix-gateway `config/connections/cas.yaml` | pyEfis `autopilot/test_fma.py::test_pilot_disconnect_paints_in_the_caution_colour`, `::test_automatic_or_unknown_disconnect_is_todays_red_latch`, `::test_no_data_is_amber_after_engaged_grey_otherwise` | Shown | |
| RA-22 | S1 23.1329(d); S6 23.1329 para 3a(1), 3a(3), 3a(6) | The autopilot's controls are within the pilot's reach, move in the same plane and sense as the cockpit controls they act like, have their direction of motion marked on or near them, and can be used in bright sunlight and at night | Source | Yes | pyEfis's `autopilot_panel` and the Tessera autopilot page; the head's knobs | Not assessed in this edition | Not shown | APFT1 |
| RA-23 | S6 23.1329 para 3d, and the opening policy on an engine power increase above 10 percent | Performance flights at the most adverse CG and weight with the servo torque at its lowest tolerance, in every mode offered; the autopilot re-evaluated after a power increase of more than 10 percent | Source | Yes, per airframe: each builder's airplane is its own installation | Servo req. T1 (torque set per axis at installation) | None | Not shown | APFT1; APINST1 |
| RA-24 | S6 23.1329 para 3f(1)-(3) | The flight manual (or the pilot's operating handbook, or placards) carries the autopilot's airspeed limits, maximum altitude, minimum approach height, its normal procedures, the pre-engagement procedure for a monitor, and the altitude lost to a malfunction in each phase | Source | Yes | None yet | None | Not shown | APINST1 |
| RA-25 | S11 para 8.3.2 | When one AHRS drives both the PFD and the autopilot, the installation mitigates the hazardous and catastrophic failures, for example with a standby attitude instrument and an AHRS comparator or monitor | Source | Yes | Brief 9.6 item 2: the inner loop's own attitude compared with the EFIS's, and `AP` refused when the flight controller is also the EFIS's AHRS | `test_monitors.py::test_the_inner_loops_bank_5_deg_off_the_efis_for_2_s_is_ap_miscompare`, `::test_the_inner_loops_pitch_off_the_efis_is_ap_miscompare`; `test_guidance.py::test_ap_is_refused_when_the_monitor_is_not_independent` | Shown, in software. The refusal checks the writing plugin, not the physical sensor (FHA AP-2) | |
| RA-26 | S3 23.672(a), with S6 23.672 | A distinct warning for any failure of an automatic system that could be unsafe if the pilot did not know of it | Source | No. AC 23-17C limits 23.672 to a system needed to meet the flight-characteristics requirements; the autopilot here is not one. The warnings it would ask for are RA-4 and RA-27 | | | Not applicable | |

### 3.4 Speed, command loss and the project's own margins

| ID | Source and paragraph | Requirement | Kind | Applies, and why | Design feature | Evidence | State | Item |
|---|---|---|---|---|---|---|---|---|
| RA-27 | 14 CFR 25.1329(h) (S5); S9 57a(1)-(2), 45b(2)(a)-(b); S6 23.1329 para 3f(1) | A means to keep the speed within a margin of the normal flight envelope while the autopilot flies, because the pilot's watch on the airspeed alone is not enough. A low-speed protection alert is aural and visual; a high-speed one at least visual. The airspeed limits are in the flight manual | Source (transport guidance; AC 23-17C asks only for the limits in the manual) | Yes. With the pilot on the throttle, VS, ALT and LVL can fly the airplane slow or fast (brief 9.7) | FGCSPD (brief 9.7): the vertical target bounded to hold the limit speed, with cautions `AP MIN SPEED`, `AP MAX SPEED` and `AP SPD MISCOMPARE`; a caution carries a tone | `test_speed.py::test_vs_climb_at_too_little_power_holds_the_minimum_speed`, `::test_alt_and_lvl_at_idle_give_up_altitude_to_hold_the_minimum_speed`, `::test_a_descent_at_cruise_power_is_held_off_the_maximum_speed`, `::test_a_blocked_pitot_in_a_descent_is_caught_not_acted_on`, `::test_with_no_second_source_it_does_nothing_and_says_so`; pyEfis `cas/test_aural.py::test_tone_per_level_and_none_for_an_advisory`; X-Plane strips on the SR22 (fix-gateway `doc/evidence/aer-8909-stallprof1/`) | Partly shown. One airframe model, wings level only (FHA AP-7) | APFT1 |
| RA-28 | Brief 9.7 (Bill's numbers, 2026-12-23) | The protection's numbers: the minimum k x Vs x sqrt(n) with k = 1.3; the maximum Vne less 10 kt; the cautions within 5 kt; a miscompare at 15 kt (15 percent for AOA) for 2 s | Margin. AC 25.1329-1C asks for "an acceptable margin" and gives no small-airplane number. Each number was chosen against the airframe's limits and accepted by the project owner | Yes | Brief 9.7 | As RA-27 | Partly shown | APFT1 |
| RA-29 | Brief 9.5; decision D5 (accepted 2026-12-22, the timeout placed in the clutch driver) | The servos release when the guidance computer's heartbeat or the inner loop's command stream stops for longer than 1 s | Margin. No source sets it; the number is the project's, ruled under D5. The reason: ArduPlane in GUIDED holds its last target with no timeout, and a hung computer must not hold the controls | Yes | Brief 9.5: the clutch driver watches both streams. The guidance computer's half is `APHBEAT`, bumped only by a cycle that ran all three monitors, and stopped on `AP LIMIT` (roadmap 9.1) | The ratified software half, `APHBEAT`: `test_monitors.py::test_ap_limit_stops_the_heartbeat_until_the_disconnect_is_acknowledged`. An interim measure, not half of this requirement: the inner loop's own command-loss release (2 s on `ILCMD`, 1.0 s on the attitude keys), `test_guidance.py::test_commands_stopping_disengages_the_inner_loop`. The clutch driver is not built | Partly shown | FGCDISC |
| RA-30 | Brief 9.6 item 3 | The envelope monitor: a bank past `bank_max_deg` plus 10 deg (35 deg at the shipped 25 deg), or a pitch outside +/-20 deg, for 2 s while engaged, disengages, stops the heartbeat and raises the `AP LIMIT` warning | Margin. The numbers are the project's (decision D5), set inside AC 23-17C's 60 deg bank and 30 deg pitch-change limits (RA-10). The reason for the monitor: it trusts no command, so it catches a guidance computer that is itself wrong | Yes | Brief 9.6 | `test_monitors.py::test_a_hardover_past_the_limit_for_2_s_is_ap_limit`, `::test_a_pitch_outside_20_deg_for_2_s_is_ap_limit`, `::test_ap_limit_stops_the_heartbeat_until_the_disconnect_is_acknowledged`, `::test_planted_faults_reach_the_cas_window_at_their_levels` | Shown, in software | |
| RA-31 | Brief 9.11 item 1 (D5 proposals) | The provider's bounds at attitude level: released 100 ft past a VS limit or 200 ft from an ALT target still moving away; a rate 1,000 fpm off for 10 s; banked 5 deg away from the target for 5 s with the error grown by 10 deg | Margin. No source sets them. The reason: at attitude level no provider law stands between a wrong flight-path law and the surfaces | Yes, on an axis flown at attitude level | Brief 9.11; `fixgw.inner_loop.Bounds` | fix-gateway `tests/test_inner_loop_bounds.py::test_100_ft_past_a_vs_limit_still_going_releases`, `::test_200_ft_from_an_alt_target_moving_away_releases`, `::test_a_rate_1000_fpm_off_for_10_s_releases`, `::test_banked_away_with_the_error_growing_releases`, `::test_a_frozen_static_port_is_air_data_lost`; `test_bounds.py` end to end | Partly shown. The project's own core does not run item 1's bounds yet | ILBOUND1 |

## 4. Trim: rows RT-1 to RT-12

| ID | Source and paragraph | Requirement | Kind | Applies, and why | Design feature | Evidence | State | Item |
|---|---|---|---|---|---|---|---|---|
| RT-1 | S2 23.677(a) first sentence; 14 CFR 23.2300(b)(1) (S5); S6 23.677 | The trim system protects against inadvertent, incorrect or abrupt trim operation | Source | Yes, to the legacy `mavlink` plugin's drive (section 1): a touch on a trim button moves whatever surface is wired, armed or not; any writer of `TRIMP` drives it; the centre button steps it to neutral in one cycle; the adjust request sends it in any mode. Not to the guidance design, which has no trim actuator | None for the legacy drive. TRIMSW1 moves the buttons to a request key, which separates the request from the position but adds no protection | None | Not shown | TRIMDRV1; TRIMSW1 (fix-gateway#763) |
| RT-2 | S2 23.677(a); 14 CFR 23.2300(b)(2)(i)-(iv) (S5); S8 Appendix 1, p. A1-8, "Display of trim indications" | A means to show the direction of trim movement relative to the airplane's motion, the trim position within its range, the neutral position for roll and yaw trim, and the takeoff range (in 23.677, the range demonstrated for takeoff at every CG and flap setting). Severity of the display reviewed case by case, worst before takeoff | Source | Yes | TRIMIND1: the trim style on the bar gauges, with a neutral mark, the ends named, an optional takeoff band from the aircraft profile, and a red X with no pointer when the position is failed or old (FHA TRIM-1) | pyEfis `gauges/test_trim_style.py`; fix-gateway `tests/test_measured_keys.py`; direction checked against X-Plane's trim on the sim bench (pyEfis #1048) | Partly shown. The display is shown. Not shown: that the band matches the airplane's takeoff range, and an end-to-end check of each axis against the airplane (FHA O21) | APINST1 |
| RT-3 | S2 23.677(b); S6 23.677 | Trimming devices give enough control for continued flight and landing after a failure of a connecting or transmitting element of the primary controls | Source | No. A property of the airframe's trim and control runs, not of this stack | | | Not applicable | |
| RT-4 | S2 23.677(d); S6 23.677, Amdt. 23-34 and Table 1; S7 23.677 paras b, c(1)-(4), e(1)-(6) and Table 8 | After any probable powered-trim runaway, with a delay after recognition, the airplane is controllable and can be landed. AC 23-17C: demonstrated for every airplane so equipped, in every axis, even when a runaway is unlikely; limits in pitch: recognition plus 3 s, no more than 3.5 g and the structural limits, 45 deg of attitude change hands off, 60 lb, and 20 lb/s hands on; in roll 90 deg, 30 lb, 10 lb/s; in yaw 30 deg and 150 lb, hands off only. AC 23-8C: a fault analysis of each trim system; flight tests where one failure causes a runaway; a preflight test for any dormant failure; delays of 1 s in takeoff, approach and landing and 3 s in climb, cruise and descent; doubled for a disconnect on the panel; loads 0 to 2 g; runaways at Vne | Source | Yes, to the legacy trim-tab drive. For the guidance design, no: it has no trim actuator. Any automatic trim (CAP-506) meets this row before it moves a surface | None | None | Not shown | TRIMDRV1 |
| RT-5 | S8 Appendix 1, p. A1-8, "Trim control"; S12 p. 17-14 | Severity of a trim malfunction: Major for manual trim; for electric trim Hazardous or Catastrophic. A runaway is Major if there is a trim-in-motion aural alert, and Hazardous or Catastrophic without a failure indication, by the trim's authority and the phase of flight. The handbook's procedure needs a trim disconnect or a trim breaker the pilot can find | Source | Yes, to the legacy trim-tab drive; and to CAP-506 | None: no trim-in-motion alert exists | None | Not shown | TRIMDRV1 |
| RT-6 | S7 23.677 para d(1)-(2), e(1)-(2); S9 27b(4)(b)3 | A trim disconnect switch within immediate reach stops all electric trim movement (a circuit breaker is not one), or a quick-disconnect or interrupt switch on the stick does. AC 25.1329-1C lists the yoke trim switch among acceptable alternative means of disengaging the autopilot | Source | Yes, to the legacy trim-tab drive | None | None | Not shown | TRIMDRV1 |
| RT-7 | S9 27b(1)(c), 45d(1)-(4) | The pilot is told of a continued out-of-trim condition that could give a significant transient at a disengagement ("bark before bite"), normally by a caution or warning, with thresholds that are not a nuisance. The autopilot preferably stays engaged out of trim; an automatic disengagement for out-of-trim is preceded by the alert | Source | Yes. The design has no trim servo and the pilot holds the throttle, so every power change while coupled is a standing force on the pitch servo (brief 9.9) | APTRIM1 (brief 9.9, D8 ruled (b)): the pitch effort `ILPEFF` drives `APTRIM` and the `AP TRIM` caution with `TRIM NOSE UP` or `TRIM NOSE DOWN`; it refuses nothing and holds no disconnect | `test_trim.py::test_out_of_trim_raises_ap_trim_and_the_autopilot_stays_on`, `::test_a_steady_effort_past_the_limit_raises_it_after_the_hold_and_says_which_way`, `::test_a_disconnect_is_never_held_by_it`, `::test_it_refuses_nothing`, `::test_an_effort_that_goes_old_while_ap_trim_shows_keeps_it_up`, `::test_with_no_effort_sensed_there_is_no_ap_trim_and_the_rest_flies` | Partly shown. Shown in simulators, with the effort taken from the elevator command; on an aircraft the effort is servo current or link strain, not built. Residual windows per brief 9.9 | FGCDISC |
| RT-8 | Brief 9.9: the 5 percent raise limit is the project owner's choice (2026-12-27); the 3 s filter, the 10 s hold and the clear (1 s inside 2.5 percent) are the build's design choices, recorded and not decided (roadmap 9.1) | `AP TRIM`'s thresholds: the effort filtered over 3 s and past 5 percent for 10 s of near-level flight; cleared after 1 s inside 2.5 percent | Margin. No source gives a number. The line it was set against was the project's own, set before the flights: 4 s hands off, at most 5 deg and 0.25 g. On X-Plane's SR22, 4 percent gave 4.2 deg in 4 s | Yes | Brief 9.9 | `test_trim.py::test_an_effort_below_the_limit_never_raises_it`, `::test_a_gust_never_raises_it`, `::test_a_brisk_trim_run_clears_near_zero_and_does_not_hunt` | Partly shown. One airframe model; set again on the real servo (FGCDISC) | FGCDISC |
| RT-9 | S9 27b(1)(a)-(b); S6 23.1329 para 3c | A disengagement in normal conditions gives no more than a minor transient; in rare or non-normal conditions no more than a significant one, handled without exceptional skill or strength | Source | Yes. Every automatic release (the clutch driver, the envelope monitor, the provider's bounds) lets go of whatever force the servo held | `AP TRIM` (RT-7), so the pilot trims before a release can bite; FGCDISC measures the stick-force step at a release after a held power change | X-Plane SR22, hands off after a release: 4.2 deg in 4 s at 4 percent effort, 7.5 at 8 and 24.0 at 20 (brief 9.9); `test_trim.py::test_trimming_clears_it_and_a_disconnect_after_is_not_out_of_trim` | Partly shown. No stick force measured | FGCDISC |
| RT-10 | S9 27b(5) | If the autopilot disengages when the pilot trims, it does so with no more than a minor transient; or trim changes are inhibited while it is engaged | Source | Yes, in the form it takes here: the pilot trims by hand while the autopilot stays engaged, which is what `AP TRIM` asks. Nothing disengages on a trim input | Brief 9.9 | `test_trim.py::test_trimming_clears_it_and_a_disconnect_after_is_not_out_of_trim` (the stand-in inner loop) | Partly shown. How the inner loop's integrators answer a trim change on an airframe is RA-7's open question | FGCDISC |
| RT-11 | S9 30b(1)(c), 30b(2)(a) | Automatic trim does not run against a pilot's sustained override in a way that leaves unacceptable motion when the autopilot lets go | Source | No today: there is no automatic trim. A requirement on CAP-506 | | | Not applicable | |
| RT-12 | S6 23.677 Table 1, maximum force; S7 23.677 para e(6), with 23.689 | The forces met after a runaway or a release: within Table 1's maximum forces and rates of change. AC 23-8C notes that the prolonged forces of 23.143 are meant for normal operation and are too low for a failure | Source | Yes, to the legacy trim-tab drive and to the release forces of RT-9 | None | None | Not shown | TRIMDRV1; FGCDISC |

## 5. What this trace found

1. **AC 23-17C was not cited by the design, and it carries the numbers this class of airplane
   would be held to.** The recognition delays (RA-11), the overpower forces (RA-2), the malfunction
   limits (RA-10), the monitor-credit conditions (RA-14) and the runaway-trim limits (RT-4) are
   all in it. fix-gateway `doc/servo_requirement.md` section 1.6 says the sources give no override
   force for this class; AC 23-17C 23.1329 para 2a does.
2. **The 250 ft line is a margin, not a requirement** (RA-13). Brief 9.11's condition C2 measures
   the residual against Order 8260.3G's required obstacle clearance. That is a procedure-design
   figure. The autopilot sources' measure is the altitude lost per phase and the minimum use height
   it sets (RA-12). ATTUSE1 (fix-gateway#818) restates C2 that way; until it lands, the brief's text
   still carries the old line.
3. **Which delay belongs to which phase** (RA-11). The residual's cases as flown (cruise ALT, VS)
   take AC 23-17C's 3 s, not 1 s, and LVL is taken at 3 s as the conservative reading; ALT at a
   minimum descent altitude is approach and takes 1 s (about 420 ft). APMEAS1 (fix-gateway#816)
   recounted them from the pilot's recognition, and APMON1 (fix-gateway#815, PR #847) adds the early
   caution that moves that point to 3.2 to 4.0 s on the model in calm air; crediting it is still owed
   (RA-14), and in turbulence it does not carry the loss.
4. **A single fault reaches both axes** (RA-9). 23.1329(f) as written is not met by a design in
   which one computer computes both axes. AC 23-17C's alternative needs a limiter independent of
   the autopilot element, a pre-engagement check of the monitor with a lockout, and a fault
   analysis, none of which exists yet.
5. **No monitor is checked before engagement** (RA-14). The refusals at engage check that the
   monitors have inputs; nothing checks, before each engagement, that a monitor trips.
6. **The legacy `mavlink` plugin is a powered trim path and a second autopilot, with none of the
   protections** (RT-1, RT-4, RT-5, RT-6, RT-12; FHA TRIM-2 and AP-13). It sends the trim keys to the
   flight controller as stick input in MANUAL and on any adjust request, moving whatever is wired,
   armed or not, with the throttle held at zero in the same message; it commands the controller's
   own autopilot modes with no monitor, no annunciation and no disconnect warning; and it writes
   the trim keys back from its servo outputs, so the trim indicator reads a valid neutral at start.

The items named in the tables are on the project's backlog. These existed: FGCDISC
(fix-gateway#624), AFC6b (fix-gateway#372), TRIMSW1 (fix-gateway#763), CERT13d, ILBOUND1, and the
autopilot items opened the same day as this edition, APMEAS1 (#816), APMON1 (#815), APMUH1 (#814),
ATTUSE1 (#818), ILMON1 (#820), ILMON2 (#821) and VSLIM1 (#813), all fix-gateway, and APMEAS2. These were drafted
with this edition: APFAULT1, APPRECHK1, APINST1, APFT1, SERVOFORCE1 and TRIMDRV1.

## 6. The FHA rows this record serves

| FHA row | Matrix rows |
|---|---|
| AP-1, loss annunciated | RA-4, RA-29 |
| AP-1u, loss not annunciated | RA-4, RA-6 |
| AP-2, uncommanded or wrong control | RA-9, RA-10, RA-11, RA-14, RA-15, RA-16, RA-25, RA-30, RA-31 |
| AP-3, unable to disengage | RA-1, RA-2, RA-3, RA-8 |
| AP-4, FMA shows a mode not flown | RA-5 |
| AP-5, flight director cue misleading | RA-5, RA-16 |
| AP-6, two guidance computers | RA-19 |
| AP-7, speed excursion | RA-27, RA-28 |
| AP-8, altitude bust | RA-11, RA-12, RA-13, RA-31, RA-32 |
| AP-9, uncommanded engage | RA-18, RA-20 |
| AP-10, transient at an automatic release | RA-7, RT-7, RT-8, RT-9, RT-10 |
| AP-12, engaged with its monitor lost | RA-14, RA-25 |
| AP-13, the legacy `mavlink` plugin's autopilot modes | RA-1, RA-4, RA-5, RA-9, RA-10, RA-14 |
| TRIM-1, trim position indicator (and the legacy plugin's write-back) | RT-2 |
| TRIM-2, powered trim through the legacy `mavlink` plugin | RT-1, RT-4, RT-5, RT-6, RT-12 |

## 7. Keeping it current

- **An autopilot or trim item's definition of done names the rows here that it moves**, and the
  state it moves each one to. Its PR updates those rows. A design change that adds a requirement
  adds a row. This is the same rule the FHA's section 6 states for its own rows.
- A row moves to shown only with a named test that exists on `dev` and passes there. A bench or
  flight result is cited by its evidence folder.
- **Run for this edition:** every test named under shown or partly shown, on 2026-12-28, at the
  commits in the heading: pyEfis `tests/instruments/autopilot`, `tests/instruments/cas/test_aural.py`
  and `tests/instruments/gauges/test_trim_style.py` (273 passed, 6 skipped: the skips need a
  fix-gateway checkout and run in CI); fix-gateway `tests/plugins/guidance`,
  `tests/test_inner_loop.py`, `tests/test_inner_loop_bounds.py`, `tests/test_autopilot_adapters.py`,
  `tests/test_measured_keys.py` and `tests/test_autopilot_keys.py` (702 passed, 2 failed, run in
  parallel), and `tests/arch/test_simulator_exemption.py` (6 passed). Neither failure is cited here.
  `test_attitude.py::test_five_minutes_of_flight_take_under_five_seconds` is a run-time limit
  (5.34 s against 5 s on the machine used; fix-gateway's CI passed it at 3d0da282 the same day).
  `test_speed.py::test_a_blocked_pitot_in_a_climb_is_caught_too[target]` failed in the parallel run
  and passed when run alone, which makes it a candidate flake for fix-gateway's maintainers.
- A new edition re-reads every source's status on faa.gov, since an AC can be cancelled or
  replaced.
