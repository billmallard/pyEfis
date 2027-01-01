# Functional hazard assessment: pyEfis and its supporting systems

**Nothing in this stack is certified, approved, TSO'd or compliant with any standard named
here.** No authority has reviewed this assessment. It is an engineering hazard assessment for
Experimental Amateur-Built use. A severity in this document describes the worst credible effect of
a failure in an airplane; it is not a classification of the software, and it is not a software
level. The classification of any real installation is the installer's, made per airplane.

**Maintained by:** Safety and Compliance. **Edition:** 6, 2026-12-10. Edition 5 was dated 2026-11-21, edition 4 2026-11-18, edition 3 earlier the same day, edition 2 2026-11-10 and the first edition 2026-11-07. A living document: a change that adds a display function adds or updates
a row here (section 6). Evidence added between editions is noted in section 8.

---

## 1. Method

- **Shape:** a functional hazard assessment at proportionate depth: each function, crossed with
  two failure modes, each given a severity. The shape is the one FAA AC 23.1309-1E uses. SAE
  ARP4761A describes the method in full; it is paywalled, and this assessment has not read it.
- **Failure modes:** **L** = total loss of the function, annunciated or obvious. **M** = misleading
  or malfunction **without** warning: the function shows a wrong value as valid.
- **Severity:** per AC 23.1309-1E Appendix 1, for an **IFR, Class I** airplane (single
  reciprocating engine, 6,000 lb or less). That is the worst credible case for the airplanes this
  stack serves. **Cat** Catastrophic, **Haz** Hazardous, **Maj** Major, **Min** Minor. A cell marked
  **TBD** has no Appendix 1 row checked for it and is flagged for analysis, not asserted.
- **Mitigating requirements:** the requirement IDs whose implementation turns an M into an L or
  lowers the probability of the failure. Every ID is written in full, exactly as it appears in its
  spec, with no ranges. IDs beginning `AI-`, `AL-`, `AS-`, `HDG-`, `HSI-`, `TC-`, `VSI-`, `XPDR-REQ-` and `EFIS-`
  are defined in this repository's `docs/*_widget_spec.md` and `docs/requirements.md`. IDs beginning
  `CFX-` are defined in canfix-spec `src/requirements.rst`. A requirement that is specified but not
  implemented is listed as such. **A mitigation is not credited until it has a test.**
- **Open:** what is still not mitigated, not tested or not assessed. Open items are collected in
  section 5.
- **Read against:** pyEfis `dev` at 5bb6dec2 (2026-11-18), plus the fixes named in the rows. What
  edition 5 adds or changes (A8, PFD-9 to PFD-15, CFG-2, GW-5, section 4 item 3) was read against
  pyEfis `dev` at bb2d25be and fix-gateway `dev` at 10c0f768 (both 2026-11-21). What edition 6
  adds (A9) was read against pyEfis `dev` at 2b431744 (2026-12-10).

## 2. Architecture assumptions

These are the assumptions every row below depends on. A feature that would break one is a design
change to raise with Safety and Compliance before it is built, not after.

**A1. Operating posture (decided 2026-11-07; scope widened 2026-11-08).** pyEfis is **not a sole
attitude source in instrument meteorological conditions. The pilot flies with independent standby
attitude, airspeed and altitude instruments.** The pyEfis `README.rst` and the wiki home page carry
this statement.

**A2. The standby is independent, element by element (restated in edition 4).** The standby has
its own transducers, its own computer and software if it has any, its own power source and its
own display; it shares none of them with the pyEfis path. It **does** share the airplane's pitot
and static ports, unless the installation provides separate ones. That is the conventional
light-airplane installation: the standby airspeed indicator and altimeter tee off the same pitot
and static lines as the air data computer. The port is the sensing element, so a blocked port
gives the primary and the standby the same wrong value, and the standby cross-check cannot catch
it. That failure is row ADS-1 (section 3.1.2); it does not reach attitude, which has no shared
port. Edition 2 said the standby shares no sensor at all; for air data that was not true of the
installations this stack serves. Appendix 1 says that "dual independent
attitude systems generally meet requirements" for the attitude row; that is the only argument by
which the attitude L cell is met. A standby fed from the same AHRS, the same gateway or the same
bus is not independent, and does not carry the argument.

**A3. Protection never depends on the advisory display.** No stall warning, terrain alert,
engine-limit alert or other protective function relies on pyEfis rendering it. Where pyEfis shows
such a cue, the cue is supplementary to a protection that works with the display dark. pyEfis
has no TAWS alerting, and nothing in this document assumes it does.

**A4. pyEfis is supplemental for navigation.** The installed IFR navigator's database governs any
IFR approach (14 CFR 91.175). pyEfis navigation guidance, procedures and the moving map are
situational awareness.

**A5. One key, one writer.** fix-gateway has no source arbitration; two plugins writing one key
fight, last writer wins. Each installation enables exactly one source per key. Real source
selection is a roadmap item, not a property today (section 3.3, row GW-3).

**A6. Common cause on the primary path.** Attitude, altitude, airspeed, heading and VSI all run in
one pyEfis process on one host, fed by one fix-gateway process. The L rows for those functions are
therefore **not independent events**: a host, power, gateway or process failure takes all of them
at once. Because of this, a standby that carries only attitude would leave the pilot without
airspeed and altitude after a single host failure, which is why A1 names all three. This text is
held as written for every installation, including one with two lanes, until the reversionary
display lands (edition note of 2026-12-11).

**A7. Experimental Amateur-Built.** E-AB carries no design standard and no software level. These
assumptions are good engineering practice, not regulatory compliance.

**A8. A source flags data it knows is invalid as `fail`, not `bad` (added in edition 5).** pyEfis
draws the two flags differently. A `fail` or `old` value is removed: red XXX, no number. A `bad`
value stays on the glass as a suspect display: the airspeed and altitude tapes keep their moving
scale and show the readout in amber inside an amber frame, and the VS readout is amber, never a
white, live-looking value (AS-ANN-001, AL-ANN-001, VSI-ANN-001). That is right for data that may be
good, and wrong for data the source knows is garbage: a plugin that marks a dead sensor only `bad`
puts an amber number on the glass where a red XXX belongs. fix-gateway holds to this today. `bad`
comes from a source's quality bit (CAN-FIX, netfix) or is carried by `compute.py` from a bad input;
no shipped computed output writes `IAS`, `ALT` or `VS`. A source or computed key that sets `bad`
for data it knows is invalid breaks this assumption, and is raised before it is built.

**A9. The primary-flight code is separate from the rest, as code (added in edition 6).** Two
rules, over the core named in `docs/safety/core_modules.yaml` (the `primary-flight` group and
the groups beside it):

- **Core modules import no non-core code.** A core module imports only core modules, the
  standard library and the third-party packages that file names.
- **Non-core code writes no primary key.** No pyEfis code writes a sensed or computed primary
  key (`PITCH`, `ROLL`, `IAS`, `ALT`, `HEAD`, `VS` and the like), and a pilot-set key that
  changes what a primary value means (`BARO`, `ALTSEL`, `HEADBUG`, `NAV1CRS` and the like) is
  written only from its core paths. Flight-plan keys are neither class; they are assessed under
  NAV-2 and A4.

The evidence is three checks in CI, each a ratchet over the same file, and every one of its
allowlists is empty: the static import check (`tools/core_imports.py check`, every literal
import, including those inside a function), the runtime check (`tests/safety/test_core_boot.py`,
a core-only screen boots with no non-core module in `sys.modules`, which also catches an import
made by name on that boot), and the write audit (`tests/safety/test_core_writes.py`, the shipped default config
booted and driven). A new crossing fails the build.

The assumption is about code, and its limits are part of it:

- **It is not fault isolation.** Core and non-core code run in one process, one interpreter and
  one GUI thread on one host, so A6 still applies. A non-core crash (a segfault in a GL driver,
  numpy or sqlite) takes the whole process, and PFD-1, 3, 5 and 7 are lost together: an L event
  that only the standby meets (A1, A2). A non-core hang on the GUI thread freezes every PFD value
  with valid flags (section 3.1.1); the freeze monitor (H5) is the mitigation for the hang, and
  only while it is running (FMON-2). A9 lowers neither event.
- **It is not memory isolation.** Nothing at run time stops non-core code in the same process from
  reaching a core object; the checks find imports and writes to the bus, not every path by which
  one Python object can touch another.
- **The write audit covers the shipped configs only.** An installer's own screen config can make
  a gauge an editor (CFG-2) or name any key in a button file (a configuration fault, as CFG-1),
  and paths no default screen places (`NAVSRC`, `NAV2CRS`, `IASSEL`, `VSSEL`, `BANKBUG`) have
  their allowed writers listed in that file, but no default screen drives them.
- **It says nothing about other writers on the bus.** Two sources on one key is A5.

A change that adds an import or a write the checks reject is a change to this assumption, and is
raised before it is built (section 6). So is a change to the groups, the third-party list or the
key classes in `core_modules.yaml`.

## 3. The assessment

### 3.1 pyEfis: primary flight display

| ID | Function | Mode | Sev. | Mechanism (where in the stack) | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| PFD-1 | Attitude | L | Cat (App. 1: met by an independent standby, A2) | Host, process or gateway failure; AHRS plugin loss (A6) | AI-ANN-001 (fail display), AI-FAIL-001 (removed when old, greyed when bad); A1, A2 | Only an independent standby lowers this cell (A1, A2) |
| PFD-2 | Attitude | M | Cat | Frozen last value after a hung gateway or socket error (fixed on `dev`, H1); a primary key with no time-to-live never goes old (fixed on `dev`, H2); a bad AHRS solution flagged valid; two sources fighting on `PITCH`/`ROLL` (A5); a hung display (section 3.1.1); a pitch offset set wrong from the system menu or at installation, at most 10 deg (GW-5) | AI-ANN-001 and AI-FAIL-001 act only when the flags are set. Recovery aids once the pilot knows: AI-CHEV-001, AI-BANK-001, AI-DCL-001 | No comparator against the standby; detection of a bad solution flagged valid rests on the pilot's scan (O2); a hung GUI thread is mitigated by H5 except while the freeze monitor is off (FMON-2) or in its first 60 s of grace; a display that stops updating while the GUI event loop still turns is outside H5 and is flagged for analysis, not claimed (O8); a pitch offset of up to 10 deg is shown on no PFD (O10) |
| PFD-3 | Altitude | L | Haz | As PFD-1 (A6) | AL-ANN-001 | Covered by the A1 standby scope for a host loss. A blocked static port is not a loss: it is ADS-1, and the standby goes with it |
| PFD-4 | Altitude | M | Cat | Frozen value (H1, H2); a misset baro setting; a hung display (section 3.1.1); a blocked static port, shared with the standby (ADS-1); a source that writes no validity, or sets no flag when it stops (fix-gateway `doc/pfd_path_requirements.md` G3, G4); a value clamped at its bound and read valid (G1); `grand_rapids_eis` `ALT` off by the offset of the EIS's own setting, about 940 ft per inHg from 29.92, if the frame's altitude field is pressure altitude and not at that setting (the datum is read from the EIS manual's display, not from a published byte table); `rpi_bmp085` correcting `ALT` with a `BARO` that is old, bad or failed (G6) | AL-ANN-001; AL-BARO-001 (baro setting shown on the tape); AL-TREND-001 (a frozen trend is a cue only in climb or descent); FIXGW-STRATUX-005, FIXGW-GRTEIS-003, FIXGW-AVDUINO-006 (`ALT` read at the `BARO` the tape shows, and bad while `BARO` or the source's own setting is unusable); FIXGW-BMP-001 (`rpi_bmp085` smoothing starts on the first sample after a start, not from 0) | A hung display has no mitigation in pyEfis (O8). A blocked static port is not caught by the standby (ADS-1, O9). The datum of the `grand_rapids_eis` altitude field is not checked on hardware: turning the EIS baro knob 1.00 inHg on the ground should move the raw field about 940 ft. `avionicsduino` with `rdam_altitude` and no RDAM display has a QNH of 0, so its `ALT` is bad on every frame (FIXGW-AVDUINO-006). A source with no validity and no flag on loss is caught only by the time-to-live and the pilot's scan (O24) |
| PFD-5 | Airspeed | L | Maj (Haz at higher performance) | As PFD-1 (A6) | AS-ANN-001 | Covered by the A1 standby scope for a host loss. A blocked pitot is not a loss: it is ADS-1, and the standby goes with it |
| PFD-6 | Airspeed | M | Maj to Cat | Frozen value (H1, H2); wrong V-speed bands from a bad aircraft profile (H4); a hung display (section 3.1.1); a blocked pitot or static port, shared with the standby (ADS-1); a source that writes no validity, or sets no flag when it stops (fix-gateway `doc/pfd_path_requirements.md` G3, G4), among them `mavlink` writing `IAS` and `TAS` 0, clean, below its minimum airspeed; a value clamped at its bound and read valid (G1) | AS-ANN-001; AS-MARK-001, AS-LSA-001, AS-HSA-001 (bands drawn as specified, but from configured values); AI-LIM-001 (pitch-limit marker, implemented; shown only when an `AOA` source such as the onspeed plugin is present); FIXGW-VWIRE-002 (`rpi_virtualwire` smoothing starts on the first message after a start, or after `IAS` has gone old, not from 0) | A3 means stall warning never depends on the display. A hung display has no mitigation in pyEfis (O8). A blocked pitot or static port is not caught by the standby (ADS-1, O9). A source with no validity and no flag on loss is caught only by the time-to-live and the pilot's scan (O24) |
| PFD-7 | Heading | L | Maj | As PFD-1 (A6); magnetometer or CAN-FIX `HEAD` loss | HDG-ANN-001, HSI-ANN-001 | |
| PFD-8 | Heading | M | Maj | Undetected error over 10 deg (App. 1 definition); magnetic interference; frozen value (H1, H2); a hung display (section 3.1.1); a source that writes no validity, or sets no flag when it stops (fix-gateway `doc/pfd_path_requirements.md` G3, G4), among them `mavlink` applying an old `MAGVAR` to `HEAD` with `HEAD` clean, a small error | HDG-ANN-001, HDG-FMT-001, HSI-FAIL-001 | A hung display has no mitigation in pyEfis (O8). A source with no validity and no flag on loss is caught only by the time-to-live and the pilot's scan (O24) |
| PFD-9 | Vertical speed | L | Min (App. 1, A1-6) | As PFD-1 (A6) | VSI-ANN-001, VSI-ANN-002 | |
| PFD-10 | Vertical speed | M | Min (App. 1, A1-6: Maj only where the operating rules require VS, which Part 91 outside Category II does not) | Frozen value; a trend computed from a frozen altitude; a blocked static port reads zero (ADS-1); a gauge configured to be editable writes VS itself (CFG-2) | VSI-ANN-001, VSI-ANN-002, VSI-DISP-001 | A VS that is wrong because altitude is frozen or the static port is blocked is graded on PFD-4 and ADS-1, not here |
| PFD-11 | Turn rate and slip | L | Min (App. 1, A1-3) | As PFD-1 (A6) | TC-ANN-001 | App. 1 notes that rate of turn is generally required for Part 91 IFR unless a third attitude is installed. A6 means a host loss takes it with attitude; whether the installation then meets that rule is the installer's |
| PFD-12 | Turn rate and slip | M | Min (App. 1, A1-3: Minor in IMC while an attitude display works) | Frozen or biased lateral acceleration | TC-DISP-001, TC-SLIP-001, TC-SLIP-002, AI-SLIP-001, AI-SLIP-002 | Minor rests on a working attitude display: the standby (A1) |
| PFD-13 | Flight path, wind, TAS, airspeed trend | L | Min (App. 1, A1-3, flight path vector; no App. 1 row for wind, TAS or trend) | As PFD-1; derived keys missing | EFIS-FPM-008 (FPM removed when an input is missing), EFIS-TAS-002 (dashes when TAS is unavailable), EFIS-WIND-011 (wind keys not defined) | Wind, TAS and trend: graded Minor here, because none is flown to and each sits beside the primary value it derives from |
| PFD-14 | Flight path, wind, TAS, airspeed trend | M | Maj (App. 1, A1-3, flight path vector: a misleading marker "could cause the pilot to temporarily maneuver the aircraft using erroneous guidance information") | Derived from wrong inputs with valid flags | EFIS-FPM-011 (FPM colour when an input is degraded), EFIS-WIND-009 (wind state by colour and content). No airspeed-trend requirement handles a bad input | Maj holds while the FPM is a display cue only. Driving a flight director or coupled guidance from it is a new row, assessed first. The airspeed trend has no requirement for a bad input (O4). The computed wind's own misleading modes are PFD-16 |
| PFD-15 | Selected altitude and deviation alert | L/M | L: Min. M: Maj (App. 1 has no altitude-alerting row; its visual-alert row, A1-11, grades by what is monitored) | Gateway-computed flag (`ALTSEL`, fix-gateway annunciate plugin) not delivered or not set; a false alert; a bug drawn away from the value set | AL-BUG-001, EFIS-ALTSEL-002, EFIS-ALTSEL-005, EFIS-ALTSEL-006, EFIS-ALTSEL-009, EFIS-ALTSEL-010 | The alert supplements the altimeter (A3). A missed alert the pilot relied on is graded one step above an annunciated loss. Both grades assume the altitude itself is right; a wrong altitude is PFD-4 |
| PFD-16 | Computed wind: the `wind_display` components (`HWIND`, `XWIND`) and the moving map's wind line and arrow (`WINDDIR`, `WINDSPD`) | M | Min (App. 1 has no row for wind) | fix-gateway `compute`: `wind_triangle` solves the wind from `GS`, `TRACKM`, `TAS` and `HEAD`, and `wind_components` resolves it against `HEAD`. The stock compute configuration computes it from fix-gateway#608 on; before that a stock install wrote no wind. (a) **False crosswind in a turn:** the GPS track lags the heading, and the lag reads as wind across the track, about 19 x lag x tan(bank) kt (19 kt per second is g), so 11 kt at 30 deg of bank with 1 s of lag. (b) **False crosswind in a slip:** the air vector is off the nose by the sideslip, an error of about TAS x sin(sideslip). (c) **False calm:** a failed input writes 0.0 under `fail`, the rule every compute output shares; a consumer that ignores the flag reads calm air. (d) A stale wind from an old input, flagged old. (e) A wrong input with valid flags reads as wind and is not detected: `TRACK` (true) wired in place of `TRACKM` in a hand-written configuration (fix-gateway#423), a heading error (PFD-8), a wrong TAS (ADS-1) | Gateway, from fix-gateway#608 (its `test_wind_triangle_shipped_config.py`): a validity gate flags both outputs `bad` past 10 deg of bank, past 0.05 g of lateral acceleration smoothed over 2 s, below 40 KTAS or 10 kt GS, while a gate key is old, bad or failed, and for 5 s after the gate reopens; `HWIND` and `XWIND` carry the flags on. While the gate is closed the last wind from an open gate and good inputs is held, under `bad`; a failed input drops it (fix-gateway#609, the same test file). Display: EFIS-WIND-009 (`bad` and `old` an amber `X`, `fail` a grey `---`). The moving map's wind line has no requirement ID (O4): `nd.py` `top_left` draws `fail` as a red `XXX`, and `bad` or `old` as the number in grey with no arrow | Minor while the wind is not flown to and nothing on the glass computes guidance from it; the landing crosswind is judged from the reported surface wind and the drift on final, not from the wind at altitude. A function that computes from it (the glide range ring of roadmap 9.1, a runway crosswind cue) is a new row, graded by its own effect, and treats `bad` and `old` as not fresh. **Inside the gate (residual):** the turn error is up to 3.4 kt per second of track lag at 10 deg of bank. The slip error grows with wing loading and falls with speed, because a fixed lateral acceleration needs more sideslip at a lower dynamic pressure: at the 0.05 g limit, with a Cessna 172's wing loading at sea level and textbook side-force slopes of 0.3 to 0.6 per radian, about 3 to 6 kt at 120 KTAS and 5 to 10 kt at 65 KTAS. These are estimates, not measured. A flat skid below 0.05 g is not detected, and an installation that never writes `ALAT` has no slip check at all. **Closed gate:** from fix-gateway#609 the gateway holds the last wind computed with the gate open and every input good, under `bad`, so the moving map shows the wind from before the turn in grey, and `wind_components` resolves it against the current `HEAD`. With nothing held (from power-on, or after a failed input dropped it) the in-turn value still goes out under `bad`, and the map shows that phantom in grey. In a long orbit or a spiral descent the held wind goes stale, still `bad`; a consumer that uses it bounds its own age (O17, closed) |
| ADS-1 | Air data: altitude, airspeed, vertical speed (common pitot or static blockage) | M | Cat (as PFD-4; PFD-6 up to Cat) | A blocked pitot or static port, shared by the pyEfis air data source and the standby (A2, section 3.1.2). Both show the same wrong value, each valid | Outside this stack: a heated pitot for IFR, an alternate static source, the preflight inspection. In this stack: none implemented. A GPS plausibility cue is the candidate (O9) | The standby cross-check does not detect it (A2); the GPS cue is not built (O9) |

#### 3.1.1 A hung display: one mechanism behind PFD-2, 4, 6 and 8

Every function on the PFD is drawn by one GUI thread, and the client watchdog that H1 added runs
on that same thread: it is a Qt timer (`src/pyefis/fix_watchdog.py`, the `QTimer` import and the
timer it creates). A call on the GUI thread that does not return stops all of it at once. Examples
are a GL driver call in the synthetic vision or the map, and a database read that blocks on a
lock. Then:

- nothing is repainted, so the glass keeps the last attitude, altitude, airspeed and heading,
  drawn with the flags they had, which were valid;
- the watchdog cannot run, so it never marks the data failed, however long the stall lasts. A
  stall that ends does not trip it either, because the gateway kept answering throughout;
- the process does not exit, so the service manager's restart never fires.

H1 closed the frozen-and-valid case for a hung gateway. It does not cover a hung display. This
is a further instance of the common cause in A6: one thread, as well as one process and one
host.

**The freeze monitor (H5, CERT12d) turns this M into an L.** A supervisor process, outside the
GUI thread and outside its interpreter lock, is kicked by the GUI thread every 250 ms. Once
armed, it kills pyEfis 3 s after the last GUI-thread kick (a 250 ms timer on that thread; the
project owner's threshold, 2026-12-06), and the service manager restarts it. A hung thread cannot
paint a flag, so the failed state is the display going dark. On the bench Pi 5 there was no PFD
for 7.5 s, then the PFD again. That gap was observed through debugfs (the console's plane on
the output), not photographed. The kick proves the GUI event loop is turning; it does not prove
the PFD repainted. A display that stops updating while the event loop still turns is outside
H5 (PFD-2, flagged for analysis). The monitor does not run, and the M cell stands, in these
cases:

- during its startup grace: from boot until 30 s of steady kicks after the first paint;
- after the loop guard: two freeze restarts in one boot leave it off until a power cycle or a
  re-arm, however far apart they come (the project owner, 2026-12-07);
- when its state file cannot be written, so the loop guard could not record a kill;
- when the pilot has disarmed it from the system menu;
- when its supervisor is dead or silent;
- when pyEfis is not run by a service manager that restarts it.

In every one of these cases the display shows `FREEZE MONITOR OFF`, except during the first 60 s
of the startup grace after a power cycle (FMON-2). After a freeze restart the cue shows for the
whole grace. The pilot's cross-check
against the standby (A1, A2) then remains the only detection (O2). The monitor's own failures
are FMON-1 and FMON-2. Safety and Compliance reviewed the mechanism and the loop guard together
(pyEfis#765) and accepted them with the changes in this text.

#### 3.1.2 A common pitot or static blockage: ADS-1

The air data source behind pyEfis and the standby airspeed indicator and altimeter usually share
one pitot line and one static line (A2). A blocked port is a single failure that reaches both:

- **Pitot blocked, drain open** (ice, an insect nest): indicated airspeed decays toward zero.
- **Pitot and drain blocked:** the pitot pressure is trapped, so indicated airspeed rises in a
  climb and falls in a descent, like an altimeter.
- **Static blocked:** altitude freezes, vertical speed reads zero, and airspeed reads low in a
  climb and high in a descent.

Every one of these is drawn with valid flags on both the primary and the standby. The pyEfis
annunciation requirements (AL-ANN-001, AS-ANN-001, VSI-ANN-001) act on the data flags, and the
flags are good: the transducer is measuring correctly the pressure it is given. The pilot's
cross-check against the standby (A1, O2) has nothing to compare, because the standby is fed the
same pressure.

The mitigations that lower the likelihood are airframe provisions, outside this stack: a heated
pitot for flight in visible moisture, an alternate static source, and the preflight inspection of
the ports and covers. The installer owns them.

The stack can add a detection cue from a source that shares no port: GPS. Two comparisons are
available from keys the FIX database already defines:

- **Altitude:** `GPS_ELLIPSOID_ALT` against `ALT`. The two are not the same quantity: the GPS
  value is height above the ellipsoid, not above mean sea level, and baro altitude departs from
  true altitude with temperature. The comparison can therefore catch a frozen altitude in a climb
  or a descent, or a gross disagreement, but not a small error.
- **Speed:** `GS` against `IAS`. They differ by the wind and by the TAS correction, so the
  comparison can catch an airspeed that decays toward zero or tracks altitude, not a small error.

The cue is not built (O9). Its thresholds and how it is shown are safety-cue choices, and they are
not set here. A cue of this kind only converts the M cell toward L once it has a test.

### 3.2 pyEfis: other functions

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| EMS-1 | Powerplant parameters | L | Min to Haz | CAN-FIX node, bus, gateway or host loss | none with an ID | No requirement IDs for the engine widgets (O4) |
| EMS-2 | Powerplant parameters | M | Haz | Wrong limits from a bad aircraft profile, so a missed exceedance (H4); frozen value (H1, H2); a gauge configured to be editable writes the engine value itself (CFG-2) | none with an ID | No IDs (O4); A3 for engine alerting |
| NAV-1 | Navigation guidance (HSI, flight plan, procedures) | L | Maj | Source or flight-plan engine loss | HSI-ANN-002 (NAV flag), HSI-ANN-003 (GS flag), HSI-FAIL-001 | |
| NAV-2 | Navigation guidance | M | Maj (LP/LPV Haz in TSO-C146e terms) | Wrong source shown; a supplemental receiver read as a primary nav radio; deviation scaled wrong; stale procedure data | HSI-SRC-001 (active source always annunciated), HSI-SRC-002 (a supplemental source, `NAVSUPP` = 1 from the gateway, is marked `SUPP`; SDRVOR3), HSI-DEV-001 (normalised deviation), HSI-FAIL-001; A4. Bearing pointers are cyan, fixed to VOR1 / VOR2, never GPS and never on the CDI's own source, so a bearing needle cannot read as a second course pointer (HSI-COLOR-001, spec 6.8; HSIBRG1, HSIBRG4) | Flight-plan engine and procedures pack have no requirement IDs (O4) |
| NAV-3 | Supplemental-source coupling caution (planned: BACKLOG SDRVOR4, not built) | L | TBD | The caution is not raised while the autopilot is coupled to a supplemental source: the gateway `cas` row is missing or its inputs are lost. The source stays marked `SUPP` on the HSI (HSI-SRC-002) | none yet: the row is specified in SDRVOR4 | Not built. No adapter couples to a bus NAV source today. Severity is for Safety and Compliance. By the project owner's ruling (SDRVOR3, 2026-11-21) coupling is never refused on `NAVSUPP`, so this caution is the only autopilot-side cue |
| NAV-4 | Supplemental-source coupling caution | M | TBD | The caution is raised with a primary nav radio coupled (a nuisance caution), or it stays up after the source changes | none yet | Not built; as NAV-3 |
| NAV-5 | ADF bearing on an HSI bearing pointer (planned: BACKLOG ADF1, ADF2; not built) | L | TBD (App. 1, A1-4, display of primary navigation information: loss is Maj, Min if two navigation systems are installed) | Receiver loss, the receiver in ANT or OFF (`ADF1RB` stays `fail`), or `HEAD` invalid: the needle is removed. The readout keeps "ADF" with dashes and the frequency, or shows "ANT", so the pilot sees the pointer is gone | none yet: HSI-ANN-001 and HSI-FAIL-001 are to apply to the ADF pointer as to the VOR pointers (specified in ADF2) | Not built. Graded as primary navigation only where a route segment or procedure relies on the NDB alone. Severity is for Safety and Compliance |
| NAV-6 | ADF bearing on an HSI bearing pointer | M | TBD (App. 1, A1-4 has no NDB row: misleading navigation is Maj for Category I ILS, and the ADF spike names Haz as the candidate on an NDB approach) | (a) An erroneous relative bearing with no warning: lightning, precipitation static, or night interference from a distant station. AIM 1-1-2.d: "ADF receivers do not have a 'flag' to warn the pilot when erroneous bearing information is being displayed". (b) The wrong station: the receiver mistuned, or the ident looked up from the frequency names a different NDB on the same frequency. (c) A heading error shifts `ADF1BRG` (`HEAD` + `ADF1RB`), so the card reading is wrong by the heading error, while the needle's angle from the nose stays the true relative bearing. This is the PFD-8 mechanism, as on a real RMI. (d) A display or compute stage that smooths or holds a bearing the receiver has flagged | Planned, none credited (no test yet): the receiver's own invalid flag drives `bad` on `ADF1RB`, and `ADF1BRG` inherits `old`, `bad` and `fail` from both `HEAD` and `ADF1RB` (MAOS-DESIGN roadmap 9.1 ADF block; ADF1); the pointer is hidden on `bad` or `fail` and never smoothed or held (ADF1, ADF2); the tuned frequency is always shown, so the pilot can identify the station aurally (AIM 1-1-2.d; FAA-H-8083-15B ch. 9 p. 9-8, operational errors of ADF); the ident is marked as a lookup, in a lighter style and never marked as checked, and no `ADF1IDENT` key exists, so no ident on the glass implies a check that never happened (ADF2); the pointer is cyan and never drives the CDI (HSI-COLOR-001); for (c), the PFD-8 mitigations (HDG-ANN-001, HSI-ANN-001) | (a) has no display-side detection at all: the receiver's flag covers loss of signal, not a steady false bearing, so the mitigation is the pilot's continuous aural identification and cross-check. No requirement IDs yet: ADF2 adds them to `hsi_widget_spec.md`. Severity is for Safety and Compliance |
| NAV-7 | RAIM prediction advisory (planned: BACKLOG RAIM3, RAIM4; library RAIM2, fix-gateway #270, not merged) | L | TBD | No prediction: no current `gnss` pack, an almanac past its age limit, or the engine is down. Specified to show `NO DATA`, never an assumed constellation (brief 3.3.2) | none yet | Not built |
| NAV-8 | RAIM prediction advisory | M | TBD | The prediction says fault detection is available when it is not, so a pilot plans an RNAV approach or route that will lose integrity monitoring. The live monitor still gates the approach (the flight-plan engine's integrity gate, an accuracy stand-in today: NAV-10), so the effect is a surprise loss of integrity in flight, not an unmonitored approach | none yet | Not built. The RAIM2 predictor is more optimistic than FAA SAPT on SAPT's own archived outage grids, and the gap is not explained (O12). Against EUROCONTROL AUGUR it misses 4 of 1655 outages, where a satellite grazes the mask (O13). Severity is for Safety and Compliance |
| NAV-9 | Loss-of-integrity annunciation (the flight-plan engine's integrity gate: `FPLINTEG`, and `LOI` on `FPLPHASE`) | L | TBD | The gate has no input: nothing writes the engine's `integrity_key` (the bench's X-Plane source writes none), or the key goes old. The engine posts `NO INTEGRITY DATA` on `FPLMSG` once per plan activation and leaves `FPLINTEG` true and `FPLPHASE` without `LOI` (fix-gateway `plugins/flightplan/engine.py`, `_compute_phase_and_integrity`). If a sequencing message posts in the same cycle, the integrity message is not posted at all: the engine marks it posted before it checks (same function). The loss is annunciated only by that one message; once it is replaced, the guidance reads as monitored, so this row behaves as an M until a standing annunciation exists | none with an ID | No standing "integrity unmonitored" annunciation. HPL1 (fix-gateway#317) specifies one, annunciate and never restrict. Severity is for Safety and Compliance |
| NAV-10 | Loss-of-integrity annunciation | M | TBD (the effect is NAV-2's M, lateral guidance shown valid without integrity, graded Maj there; the engine flies LNAV only today) | (a) The gate compares an accuracy figure with the alert limit. `integrity_key` defaults to `GPS_ACCURACY_HORIZ` (fix-gateway `config/connections/flightplan.yaml`), which MAOS-DESIGN roadmap 9.1 defines as the 95 % horizontal accuracy, HFOM, and not a protection level (project owner's ruling, 2026-11-24). Integrity is a protection level compared with the alert limit (AC 20-138D Change 2, appendix 1, PDF p. 169-170, and appendix 2, PDF p. 174). HFOM normally reads below HPL, so `LOI` is raised late, or not at all, while the protection level is already past the HAL: the unsafe direction. (b) Today's writers do not all meet even the HFOM meaning: gpsd's `eph` has a certainty gpsd calls unknown, mavlink's `h_acc` names no statistic, and the demo source writes a constant (fix-gateway `config/database/ahrs.yaml`, the comment on `GPS_ACCURACY_HORIZ`) | none with an ID. The gate itself raises `LOI` on `FPLPHASE`, sets `FPLINTEG` false and drops an active approach back to armed when its input exceeds the phase's HAL (fix-gateway `plugins/flightplan/engine.py`, `_compute_phase_and_integrity`). That turns this M into an L only once the input is a protection level | The mitigation is HPL1 (fix-gateway#317): a protection-level key family, horizontal and vertical, proposed as a roadmap 9.1 block, with the gate moved onto it and the accuracy key kept only as a stand-in annunciated as integrity unmonitored. Until then the gate is an accuracy check, and NAV-8's reliance on the live monitor rests on it (O14). Severity is for Safety and Compliance |
| NAV-11 | Vertical guidance from the flight-plan engine: the approach service level (`FPLAPRLVL`) and the glidepath deviation (`FPLVDEV`, `FPLGSI`/`FPLGSV`), on the HSI glidepath diamond through the `GPSGSI`/`GPSGSV` select when the internal plan is the GPS source (fix-gateway VNAV2b, #663: LNAV/VNAV and LNAV+V) | M | TBD (as NAV-2: Maj, with LP/LPV Haz in TSO-C146e terms) | (a) A deviation shown valid with integrity lost: the vertical protection level over the alert limit, or no protection level, no 3-D fix, lateral integrity lost, or the altitude input lost, with `FPLGSV` still 1. (b) A level that steps up or down during the approach, so the pilot flies minima the receiver no longer supports. (c) The wrong path: a coded vertical angle or MAP altitude from a different approach or cycle, or a path measured against barometric altitude. (d) The advisory LNAV+V read as a level with an alert limit (LNAV/VNAV) | Hold and flag (project owner's ruling 2026-12-15, AIM 1-1-18.d.2; roadmap 9.1 "Vertical guidance outputs"): the level is latched at activation and held; each cause sets `FPLVFLGC` and clears `FPLVDEVV` and `FPLGSV`, so the diamond is removed. fix-gateway `tests/plugins/flightplan/test_vertical.py::test_integrity_lost_after_activation_flags_and_the_level_does_not_change`, `::test_lateral_integrity_lost_holds_the_level_through_the_drop_to_armed`, `::test_a_lost_3d_fix_flags_cause_1_and_holds_the_level`, `::test_a_level_latched_as_lnav_never_steps_up_when_vertical_integrity_appears`, `::test_a_level_latched_as_lnav_plus_v_never_steps_up_to_lnav_vnav`; 10 of them fail with the latch removed. A source with no vertical protection level gets LNAV and no glidepath (`::test_a_source_with_no_vertical_integrity_data_gets_the_lateral_level_only`). For (c): the approach is found in the procedures pack by coded ident, cycle and MAP position, and its FAF-to-MAP legs must match the plan's slots; any mismatch gives no path (`test_procedures_pack.py`, 11 cases). The path is measured against `TALT`, never `ALT` (roadmap 9.1 frozen decision (e)). For (d): `FPLAPRLVL` carries `LNAV+V` as its own value | No requirement IDs (O4). (d) is not mitigated on the glass: pyEfis annunciates LNAV only until VNAV3 (pyEfis#619), so an LNAV+V glidepath draws like an LNAV/VNAV one. The full scale is measured to the threshold, not the GPIP, so the needle is up to 7% more sensitive between 1.9 and 6.2 nm. No shipped source writes a vertical protection level and the procedures pack carries no coded vertical angle yet (a makerplane-data pack change, not yet merged), so nothing is flown live. Severity is for Safety and Compliance |
| NAV-12 | Fly the missed sets ALT SEL to the missed approach altitude (GOMISS5, pyEfis#1158; `docs/going_missed_spike.md` option 2): pressed on the FPL page at the MAP's suspend, the page writes `ALTSEL` to the highest altitude coded in the missed approach, once the engine takes the RESUME | L | Min (the pilot sets ALT SEL by hand, as before GOMISS5; the box shows what is set) | No fill: the press is refused, no altitude is coded, `ALTSEL`, `ALT` or `VS` cannot be read, or a condition below holds. The page says which on its message strip (`Descending: ALT SEL left at 2120`, `ALT SEL left at 5000: above the airplane`, `No altitude reading: ...`), and the MAP strip names `ALT SEL <ft>` only while the press would set it | none with an ID. pyEfis `tests/instruments/flight_plan/test_map_strip.py::test_a_refused_resume_changes_nothing`, `::test_without_altsel_on_the_bus_the_strip_and_press_are_as_before` | |
| NAV-13 | Fly the missed sets ALT SEL | M | (a) Cat, designed out, not accepted (GM-11); (b) Maj, as AP-8 (GM-4); (c) Haz (GM-5). Safety and Compliance's provisional readings in the study's section 6 | (a) Filled during a descent: on a VS-flown approach ALT SEL is the MDA, and 4,600 above the airplane leaves the VS law nothing to capture, so the descent goes on through the MDA with nothing said. (b) Filled over the altitude ATC assigned, unnoticed: a climb through it. (c) A wrong coded altitude (a coding error, the wrong procedure): a climb that stops short of terrain, without the pilot's own read of the chart | (a) Never while the vertical mode is a descent (`APVERT` VS with `VSSEL` below 0, GS, GP, VNAV; IAS, PIT or an unreadable mode unless the airplane climbs; no mode below -100 fpm), and only at the MAP's suspend (`FPLSUSPMAP`): pyEfis `tests/instruments/flight_plan/test_map_strip.py::test_gm11_pressed_in_a_vs_descent_to_the_mda_altsel_is_unchanged`, `::test_never_before_the_map_the_pilots_own_resume_sets_nothing`, `tests/flightplan/test_missed_altsel.py::test_a_descent_never_fills`; the level-off with ALT SEL left at the MDA, and the descent through it with ALT SEL moved, fix-gateway `tests/plugins/guidance/test_guidance.py::test_a_vs_descent_to_the_mda_levels_there_unless_altsel_moves_above`. (b) An ALT SEL more than 50 ft above the airplane is never changed: `test_map_strip.py::test_gm4_a_pilot_set_altsel_above_the_airplane_is_never_changed`, `test_missed_altsel.py::test_gm4_a_pilot_set_altsel_above_the_airplane_is_never_changed`. (c) The value said with its source at the press (`ALT SEL 4600: the missed approach altitude at BOYVA`): `test_missed_altsel.py::test_gm5_the_fill_says_the_value_and_where_it_came_from`, `test_map_strip.py::test_the_fill_sets_altsel_and_says_its_source`; the chart stays the authority, as for every coded altitude. Each of these fails with its condition removed (pyEfis#1158's PR) | The line is on the FPL page's message strip, not the PFD: `APMSG` is the guidance computer's alone. (c) is the nav-data guardrails' and the pilot's, as for every coded altitude |
| TER-1 | Terrain and obstacle awareness (SVS, map) | L | Min (advisory) | GL failure; no position; pack missing | AI-SVS-001 (no terrain without a valid position, SVS UNAVAIL), EFIS-SVS-002 (terrain viewpoint from FIX position), EFIS-SVS-006 (fallback to the sky/ground gradient when terrain is unavailable) | |
| TER-2 | Terrain and obstacle awareness | M | Up to Haz if trusted like TAWS | Wrong or stale pack; datum or registration error; replayed manifest (H3) | AI-SVS-001; signed manifest and publish gate (makerplane-data); A3 (no TAWS) | Per-kind data quality requirements are not written (O7) |
| TER-3 | Terrain depiction: the height the SVS camera is drawn from, and the height the map's terrain caution bands are measured from | M | As TER-2 | The camera height input disagrees with the surface the SVS draws: a simulator runway at a different height from the NASR threshold, DEM error (GLO-30 is a surface model, so trees and buildings stand above a field), or a wrong height source. Without a floor the picture puts the aircraft under the runway or the terrain, with no warning. A height source that reads high (the aircraft is lower than drawn) shows terrain lower than it is on both the SVS and the map's caution bands. Cold air and a misset altimeter make baro altitude read high; neither reaches these displays, which read `TALT`, not `ALT` (AI-SVS-002, MAPALT1), and every `TALT` writer is a receiver's or a simulator's height: fix-gateway's `mavlink` takes the receiver's `GPS_RAW_INT.alt`, never the autopilot's estimate. A receiver's height can still read high: GPS vertical error, or an ellipsoid height sent as MSL. The runway and the terrain under it come from two sources (the NASR end elevations, GLO-30) that disagree by up to 25 ft at full resolution and 68 ft on a coarse terrain ring; before pyEfis #1044 the runway was drawn over a gap or hidden under the ground. Since #1044 the SVS moves the terrain within one mesh cell of each runway within about 2 NM onto the runway's plane, raising it or lowering it (SVSRWY1): beside a runway, terrain can be drawn lower than the DEM | SVSRWY1 (`test_svs_runway_terrain.py`): inside the runway the drawn terrain is within 1 ft of the runway at clipmap rings 0 and 1, nothing moves past one cell beyond it, nothing moves on ring 2 or coarser (ring 1's geomorph target included), and a runway with an end more than 75 ft from the DEM moves nothing. The camera floor reads the drawn mesh with the runway planes, not the DEM, so it holds over the moved terrain on either bench's heightmap fetch (`test_svs_runway_terrain.py::test_the_floored_camera_stays_over_the_drawn_ground`). AI-SVS-004 (the camera never goes below the drawn surface plus an eye height; past a 30 ft band it is still lifted and the SVS shows amber SVS HGT, so a large error is annunciated, not hidden). AI-SVS-002 (`test_svs_position_quality.py::test_svs_camera_height_is_talt_not_alt`) and MAPALT1 (`test_map_talt.py::test_caution_band_follows_talt_not_alt`): `ALT` and the baro setting never move the terrain or the caution bands. fix-gateway `tests/plugins/mavlink/test_mavlink.py::test_talt_is_the_receivers_height_not_the_autopilots_estimate` and `::test_talt_goes_bad_without_a_3d_fix`: `mavlink` writes the receiver's height whatever the autopilot's estimate does, marks it `bad` in a 2-D fix, and marks the last value `bad` at once with no fix | A height input that reads too high is not detected. No writer gates `TALT` on vertical accuracy: `gpsd` and `mavlink` write `GPS_ACCURACY_VERTICAL` beside it and do not read it. Through `mavlink`, `TALT` can be an ellipsoid height although MAVLink defines `GPS_RAW_INT.alt` as MSL: ArduPilot sends the primary GPS driver's stored height unconverted; its u-blox, NMEA, SBF, NovAtel, ERB, SiRF and DroneCAN drivers store ellipsoid height when the GPS driver option `HeightEllipsoid` is set, and its SBP, SBP2, GSOF and MAVLink `GPS_INPUT` drivers store the receiver's own height as sent, whose datum was not checked. The geoid separation is tens of metres with a sign that depends on location; where it is positive, `TALT` reads high. A too-low input inside the 30 ft band is lifted silently; the band is the project owner's ruling (SVSFLOOR1), sized against measured simulator-versus-NASR runway heights. SVSRWY1 lowers terrain that stands above a runway's plane within one mesh cell of the runway (62 m within about 1 NM, 123 m to about 2 NM), by as much as the terrain there stands above the runway. Measured (`tools/svs_runway_probe.py`, `docs/images/svsrwy1/probe_beelink.txt`) at nine airports: at most 27 ft lower (Aspen, a valley-wall vertex beside runway 15/33) and 139 ft higher (Telluride, off the mesa). Rising terrain beside a runway can be drawn that much lower than the DEM, and its caution colouring computed from the lower height; Safety and Compliance to review. Ring 2 (247 m cells, 2 to 4 NM) is not moved, by the project owner's ruling (2026-12-28, on pyEfis #1044): there it moved terrain up to 180 ft low at Aspen. From about 2 NM out a runway floats over the drawn terrain as before #1044, up to 68 ft (Telluride). The runway plane itself is up to 5 ft off the surveyed runway between its ends (Aspen, USGS 3DEP); a per-runway profile is a separate item |
| MAP-1 | Moving map | L/M | Min / TBD | As TER-1, TER-2 | none with an ID | No requirement IDs (O4) |
| MAP-2 | Moving map declutter and layer toggles (CAP-217; the traffic toggle, MAPCTL3, CAP-401) | M | (a) Min / TBD; (b) Min (AC 23.1309-1E Appendix 1, "Traffic information for situation awareness"; Safety and Compliance, 2026-12-07) | (a) A declutter level hides layers (roads and rivers, then airways, then fixes, then navaids and airports) and the pilot does not know: a level set from another head on the shared `MAPDCLTR` key, or one restored at power-up, reads as an empty map where airports or navaids exist. (b) Traffic is turned off (the pilot's toggle, by the project owner's ruling of 2026-12-05: ForeFlight and Garmin both offer one) and the map with no traffic is read as an empty sky: turned off from another head on the shared `MAPTRAFFIC` key, or restored off at power-up, so the pilot never chose it on this display | (a) MAP-DCL-003 (a non-zero level is on the map's status chip as `DCLTR -n`), MAP-DCL-001 (the route, traffic and terrain, with the terrain caution, are never hidden by declutter), MAP-DCL-002 (declutter never turns a layer on). (b) MAP-DCL-001 (only traffic's own toggle turns it off, never a level), MAP-DCL-006 (`TFC OFF` on the status chip while traffic is off, however it was turned off, ahead of `DCLTR -n`), MAP-DCL-007 (a target in alert is still drawn, flashing, with traffic off, and `TFC FAIL` still shows) | The chip is the only cue for (a) and for (b)'s non-alerted traffic; there is no alert. (b) is Minor because the map's traffic is situation awareness only: the stack computes no traffic alert (fix-gateway passes the receiver's GDL90 alert bit through as `TFCkALRT`, `plugins/stratux/traffic.py`), A3 bars any protective alert from depending on this display, and MAP-DCL-007 keeps a receiver's alert on the map with traffic off. With a receiver that never sets the bit (Stratux, the demo source), traffic off shows nothing of a conflict; with traffic on, the same receiver gives the picture and no alert. Re-assess (b) when CAP-403 (stack-computed or aural traffic alerting) lands: the toggle must not suppress that alert, and it gets its own row. Not tested: that `TFC OFF` survives clipping of the chip at the narrowest supported map width, where it follows `NO POS` and `TERR UNAVAIL`. The synthetic vision has no traffic toggle (CAP-409). |
| GLD-1 | Engine-out glide reach (the glide ring on the moving map, GLIDE5, CAP-505; planned and not built: the reachable-airport list, GLIDE6, and the best-glide bug, GLIDE7) | L | TBD (Min expected: the pilot still has the nearest page, the chart and the view outside) | Any input to fix-gateway's `glide` plugin missing or stale, the plugin stopped or not configured (it ships off), a pack missing, the layer off or decluttered: the ring and the marks are removed, and with the layer on the reason is shown from `GLDSTAT` | MAP-GLD-002 (no ring unless `GLDSTAT` says valid and every `GLD*` key is fresh; each ring bit is named on the map, and a stopped plugin, a flagged status or no keys reads `NO DATA`; never a partial ring or the last one held over), MAP-GLD-005 (no airport is marked on an invalid ring, and `NO AIRPORTS` is said, not shown as none in reach), MAP-GLD-007 (declutter hides it only at level 4); in fix-gateway, GLIDE3's plugin tests (each row of `docs/glide_guidance.md` section 5 empties the ring and sets its bit; the plugin stopped, the keys go `old` in 3 s) | The label is the only cue, and only while the layer is on: with it off, nothing says the reach is unavailable. Whether a lost ring is ever annunciated is GLIDE-ALRT's (`docs/glide_guidance.md` section 7). Over open water every absent tile is NO TERRAIN until GLIDE-OCEAN lands, so the ring is lost where a ditching decision needs it (section 5) |
| GLD-2 | Engine-out glide reach | M | TBD (candidate Haz: a pilot who turns toward a field the ring says is in reach, and lands short, off-airport, at low height) | The ring or the marks **overstate reach** with no warning: (a) a glide ratio or best-glide speed entered too high, or a POH figure for a configuration not flown (gear, flaps, cowl flaps, prop windmilling or stopped; FAA-H-8083-3C p. 3-23); (b) wind aloft differing from the wind at the starting height; (c) a slip read as wind by the wind triangle (fix-gateway `compute.py`); (d) the aircraft heavier than the weight `Vg` was published for (p. 3-23); (e) a terrain void or registration error along a path, or a field elevation error; (f) the published speed not being the best speed, as in FAA-H-8083-25C p. 7-7's propeller overspeed; (g) a `TALT` error with valid flags; (h) sinking air, which the model does not see (AIM 7-6-7.a); (i) on an E-AB before flight test, a "predicted" best glide speed (AC 90-89C para. 4.4.1, subparagraph 11) and a guessed ratio; (j) the wind held from before a turn or slip (`GLDSTAT` `0x80` WIND HELD) differs from the wind now, largest in a descending orbit and through the friction layer (AC 00-6B paras 7.3-7.4). The display can add one of its own: (k) a ring drawn at the wrong bearing or distance, or a mark on the wrong airport | MAP-GLD-001 (the ring is the published one: each radial at its own distance on its own true bearing from ownship, with no display-side reach model; (k)), MAP-GLD-003 (the ring is labelled an estimate whenever it is drawn), MAP-GLD-004 (for (j): `WIND HELD` is on the map whenever the ring or the marks are drawn on the held wind), MAP-GLD-005 (a mark only on an airport whose ident the plugin listed; (k)); in fix-gateway: `TALT`, never `ALT`, and no partial or still-air ring (`docs/glide_guidance.md` frozen decisions (c), (d)); the held wind only when `WINDSPD`/`WINDDIR` are bad but not old or failed and `WINDHELD` is fresh and true (fix-gateway#656); the configured inputs validated at entry (PERF1's PUT validation) | No margin is applied for (a) to (j); whether one should be is a threshold for GLIDE-ALRT. The mark says the wind is held, not by how much or in which direction; reach is overstated on the radials where the held wind gives more tailwind than the present wind, usually downwind. No limit on height lost since the hold (the project owner, 2026-12-22); the descending-orbit re-fly decides whether one goes back to him. The label wording, the ring's colour and line and the airport mark are placeholders until the project owner's look on the glass (GLIDE5). A sim-bench comparison of predicted against flown reach is GLIDE3's |
| FUEL-1 | Fuel over destination, range and the fuel range rings (planned, none built: the settled basis and `FUELEST`, FUELRING2, fix-gateway#680; the reserve in use, FUELRING6; the rings, FUELRING7; fuel at the alternate, FUELRING8; the map box and rings, BRF1; the EMS2 readout, FUELMM8; design `docs/fuel_range_rings.md`) | L | TBD (candidate Min: AC 23.1309-1E Appendix 1, p. A1-9, grades the display of fuel level Minor because the "pilot is required to calculate fuel range and endurance during normal flight planning operations"; the tank gauges stay the primary fuel indication) | No basis before the first settle without plan numbers (`FUELEST` NO BASIS), no active plan, VECTORS, no fuel load, no wind or no fresh `MAGVAR` (no ring), the `fuel` plugin stopped or an input old: the figure is dashed or drawn stale, and the reason is named in words (`docs/fuel_range_rings.md` section 6) | none credited. Planned in fix-gateway (FUELRING2): each `FUELEST` state reached in a unit test, exactly one bit set, and NO BASIS with no plan numbers | Not built. With no plan numbers the figure is absent for the whole climb (the spike's D2). A lost figure is shown only by its own box or readout; nothing else annunciates it |
| FUEL-2 | Fuel over destination (`FUELDEST`), fuel at the alternate (`FUELALTN`) and range along the present track (`FUELRNG`) | M (reads high) | TBD (candidate Maj: Appendix 1, p. A1-10, grades misleading fuel flow Major; these figures derive from fuel flow and are built for in-flight decisions, beyond the planning assumption of p. A1-9. Toward Haz if the glass or a caution ever invites the pilot to use them in place of the tank gauges and the plan) | The figure says the fuel reaches further than it will, with no warning: (a) **inherited from the totalizer**: a wrong load entered, or fuel lost upstream of the flow transducer (a leak, a cap) or never metered. Every figure and ring reads high by the same amount, and the rings make a wrong load look authoritative: the stack's straightest path to fuel exhaustion. (b) **The plan, before the first settle**: the unflown climb is charged at cruise fuel per nm, +1.8 gal one minute after takeoff in the spike's model with a perfect plan, and the plan's own error adds to it, +4.6 gal for a plan flow 15 % low. (c) **A turn onto a leg with a stronger headwind**: the basis after the turn is still the old leg's fuel per nm, charged at the new leg's groundspeed until the new leg settles. Measured in fix-gateway `tests/plugins/fuel/test_basis_flights.py` (150 KTAS, 16 gph, a 20 kt wind reversed by a standard-rate turn, 60 nm to go): 2.0 gal high for about 170 s with the settle window's track term, and for about 147 s without it. The track term changes only the tag, from none (SETTLED) to `CRZ RATE` (HELD), which is also the tag of every climb and descent, so it does not warn. The error is the flow times the distance to go times `2W / (V^2 - W^2)`: about 6.7 gal for a 30 kt wind over 150 nm, and `FUELRNG` over a 2.5 h endurance reads 425 nm against 325. This is the turn back toward the departure airport, read as the diversion is decided. (d) **A hold whose straight legs are longer than the 2 min window**: the downwind leg settles, untagged, on its own groundspeed, +1.5 gal over 40 nm at 120 KTAS and 12 gph with 4 min legs. With 1 min legs the window restarts at every turn and the inbound rate is held (0.0), which is right only when the course after the hold has the inbound one's wind. (e) A headwind that rises while the basis is held, in a long descent, is not seen until the next settle. (f) The present leg's wind is applied to every remaining leg, so a dogleg whose later legs are into wind reads high. (g) At the alternate, the missed approach, climb and routing are not charged beyond an optional allowance (the spike's D8) | none credited. Planned in fix-gateway (FUELRING2): the basis never takes a descent's low flow (the spike's X-Plane run 2 replayed, -1.6 to 0.0 gal and never high once settled; the model trip never high in the descent); a RESTORED load or a flow gap carried through as `bad`; the `PLAN` tag before the first settle; (c) and (d) measured by the test above. For (a): the fuel computer's load confirmation and RESTORED flag (FUELC1), and the tank gauges as primary | (c) and (d) are open (O19). (e), (f) and (g) are named, not mitigated. No margin is applied. Whether a caution acts on a PLANNED basis is the project owner's (the spike's D9, FUELMM2) |
| FUEL-3 | Fuel over destination, fuel at the alternate and range | M (reads low) | TBD (candidate Min: an unneeded diversion. Re-graded with FUELMM2, because a caution that cries wolf trains the pilot to ignore it) | The figure says less fuel than there will be. As shipped, `FUELDEST` charges the climb's fuel per nm to every remaining mile: 29 gal low one minute after takeoff on the spike's 150 nm model trip, 9.8 gal low on its X-Plane climb. On the settled basis it reads low by the descent's saving (-1.2 gal at the top of descent in the model) | none credited. Planned in fix-gateway (FUELRING2): the run 2 replay test, which fails on `dev` (6.3 gal low at one minute) | Re-graded when FUELMM2's caution exists |
| FUEL-4 | The reserve in use (`FUELRSV`, `FUELRSVSTAT`, `FUELRSVQ`; planned, FUELRING6) | M | TBD (candidate Maj) | The reserve applied is smaller than the flight needs: (a) the reserve in gallons converted at a planned flow below the flow flown; (b) night recognised late, a day reserve near dusk; (c) a pilot override stale or unseen, a day reserve at night; (d) no rules entered, a VFR reserve on an IFR flight; (e) the reserve that applies not set | Planned, none built: the larger of the planned and settled flow after the first settle, for (a); twilight at the destination for the ETA moments, one-way hysteresis, and night when the time or position is unknown, for (b); the override shown in the label and never persisted, for (c); the largest reserve set, labelled `RULES?`, for (d); `UNSET` and no reserve ring, for (e) (`docs/fuel_range_rings.md` sections 2 and 3) | Not built |
| FUEL-5 | Fuel range rings (`FUELRNGR<r>`, `FUELRNGB<r>`, `FUELRNGD<r>`; planned, FUELRING7; the map layer, BRF1) | M | TBD (candidate Maj: a turn toward an airport outside the true reach) | (a) The ring offset: a wind error of `e` moves the centre by `e` times the endurance (10 kt over 4 h is 40 nm), and the wind at the present altitude now is assumed for the whole endurance; (b) a `bad` wind drawn clean; (c) only the total ("tanks dry") ring left on the glass, read as reachable; (d) the radius inherits FUEL-2 (a) | Planned, none built: the ring wind-shaped, its wind held with the basis, a `bad` wind carried as `bad`, and no ring without a wind or a fresh `MAGVAR`; the total ring never published while the reserve ring is not (the spike's frozen decision (g)) | Not built. The ring takes the held wind vector and the held TAS, not the held groundspeed, so FUEL-2 (c) does not move it |
| DAT-1 | Data currency annunciation | L | Min | `DataAnnunciation` not shown | none with an ID | (O4) |
| DAT-2 | Data currency annunciation | M | Maj (expired data shown as current) | Updater accepts an older signed manifest (fixed on `dev`, H3) | none with an ID | (O4) |
| ANN-1 | Configurable annunciator lamps (`annunciator`, ANN1) | L | Min | A bound key missing from the database, never fresh, or old/bad/failed: the lamp is empty or drawn stale, so the pilot sees the loss; GL is not involved (QPainter) | ANN-STALE-001 (stale look, never the last state), ANN-EMPTY-001 (empty before first fresh data and for a missing key) | Minor holds while a lamp only repeats a state the pilot can confirm elsewhere (the switch, the gauge, the CAS window). A lamp that is the only indication of a system is graded by that system's function, not here |
| ANN-2 | Configurable annunciator lamps | M | TBD (Maj if a lamp is the only indication of its system) | A condition the builder wrote wrong (an inverted test, the wrong key); a key with no time-to-live (`tol` 0) whose source died holds its last value and is never old; a local condition asking for red or amber | ANN-LVL-001 (red and amber only from the key's own `annunciate` flag, so the alert limit lives once, in the gateway; a local condition asking for them draws at advisory and logs); ANN-STALE-001; ANN-RO-001 (writes no key, so it cannot become a second writer, A5) | The binding is installer configuration, like CFG-2: no check proves a condition means what its label says. A `tol` 0 key's freshness is the gateway's (H2). Severity for Safety and Compliance |
| DSC-1 | Described instruments (`user.*` types, INS9) | L | Graded by the function drawn (an engine dial is EMS-1) | The key is missing, never fresh, or old or failed: the pointer and fill bar are removed and each readout shows red `XXX`, and the bands dim; a file that fails validation, or an evaluation past its bounds, shows `INVALID INSTRUMENT` instead of any part of the drawing | INSD-EVAL-002 (the family's fail and old look; the file cannot suppress it, B7), INSD-EVAL-004 (bounded; the placeholder, never a partial drawing), INSD-LOAD-001 (a refused file is the placeholder, with the rule logged) | A third-party file can draw a correct dial with a wrong caption or a scale that disagrees with its numbers: installer configuration, as CFG-2 and ANN-2. No check proves a drawing means what its label says |
| DSC-2 | Described instruments | M | As the function drawn (EMS-2 for an engine dial) | Wrong limits from the key's aux values (H4); the file colours a normal value red or an exceeded value normal; the drawing writes a key; a value shown live after its source died | INSD-EVAL-003 (red and amber only from the key's limits and flags, at run time as well as in the file, B6), INSD-RO-001 (writes no key, so it cannot become a second writer, A5), INSD-EVAL-002 (old draws as fail), INSD-EVAL-001 (the configurator's preview draws what the device draws, held by one corpus); the validator's rules B1 to B9 (INSD-VAL-001 to 003) | A key with no time-to-live (`tol` 0) whose source died is never old (H2). A key that carries no limits draws no bands, so the file cannot show an exceedance the gateway does not define. Severity for Safety and Compliance |
| TRIM-1 | Trim position indicator (`bar_style: trim` on the vertical and horizontal bar gauges, TRIMIND1, pyEfis #1048; keys `TRIMP`, `TRIMR`, `TRIMY`) | L/M | Loss: Min. Misleading: Maj, TBD per airplane (AC 23.1309-1E Appendix 1, p. A1-8, "Display of trim indications": reviewed case by case, the most severe case the phase before takeoff; after takeoff the pilot trims out the control force). Grade higher for a high-authority electric pitch trim whose indicator is the only position reference | (a) Loss: the key failed, old, not a finite number, or not defined: a red X across the scale and no pointer, because a removed value drawn at 0 would read neutral, a believable trim setting. (b) Misleading, a valid pointer at the wrong position: a trim source that stops without setting old (the keys have no `tol`, because the `mavlink` TRIM mode writes them only on change); a sensor calibrated or wired with the wrong sign or scale. Before fix-gateway #795, also a key nothing writes (it read valid at 0) and a panel trim-button write (it cleared a source's old). (c) A takeoff band from `takeoffLow`/`takeoffHigh` in the aircraft profile that does not match the airplane: the pointer sits in green at a setting wrong for takeoff | `tests/instruments/gauges/test_trim_style.py` (failed, old and NaN draw the red X and no pointer, neither where the pointer was nor at neutral; the band only with both ends set, finite and on the scale, and cleared by a later report without them; the pointer's direction on both gauges). fix-gateway #795 (`sources` on the three keys: a key no source has written reads old, and a write from anything else, the panel's trim buttons included, neither makes it fresh nor clears a flag a source set; `tests/test_measured_keys.py`). Direction checked end to end against X-Plane's own trim commands on the sim bench (pyEfis #1048) | Not detected: a source that stops without setting old (a frozen, valid pointer); a sign or scale error in a real sensor's calibration; a takeoff band that does not match the airplane (nothing checks the profile against the trim's physical takeoff mark, as CFG-1). Each is caught only by an installation check that no builder document carries yet (O21). The stock preferences place all three axes, so an axis with no sensor shows the red X until the installer turns it off (`docs/trim_indicator.md`) Also not detected: fix-gateway's legacy `mavlink` plugin, a listed source of the trim keys, writes them outside MANUAL from its servo outputs 1, 2 and 4, and 0 before those arrive, so at start the indicator shows a fresh, valid neutral, and in CRUISE, GUIDED and AUTOTUNE it shows the controller's aileron, elevator and rudder outputs as the trim position; fix-gateway #795 does not catch it (O22) |
| TRIM-2 | Powered trim through fix-gateway's legacy `mavlink` plugin (without `inner_loop`): it sends `TRIMP`, `TRIMR` and `TRIMY`, times 10, to the flight controller as `MANUAL_CONTROL` stick input at its loop rate, in the controller's MANUAL mode (the plugin's TRIM, its default) and, in any mode, while `MAVREQADJ` asks for an adjust (`plugins/mavlink/Mav.py` `sendTrims`; the plugin's header names "servo controlled trim tabs"). pyEfis's stock trim buttons write the keys and its adjust button writes `MAVREQADJ` | M | TBD: Haz or Cat for an electric trim runaway without a failure indication, by the authority and the phase of flight; Maj with a trim-in-motion aural alert (AC 23.1309-1E Appendix 1, p. A1-8, "Trim control"). Cat where the controller is wired to the primary surfaces | A runaway or an unintended input: a stuck or wrong write to a trim key from any writer the keys accept; a touch on a trim button; the centre button stepping to neutral in one cycle. The controller moves whatever is wired, armed or not (read from ArduPilot's source, not a run): trim tabs, or the elevator, ailerons and rudder at full authority if a controller wired as the guidance computer's inner loop is loaded with `inner_loop` left off. The same message carries a throttle of zero, which holds the throttle closed in MANUAL on a controller that drives one. The plugin ships off (`MAVLINK: false`), but loading it for its attitude and GPS data turns the drive on | none | Nothing protects against inadvertent or abrupt operation, and there is no trim disconnect, no trim-in-motion alert, no runaway analysis and no preflight test (`autopilot_trim_trace.md` rows RT-1, RT-4, RT-5, RT-6, RT-12; O22). The legacy path checks nothing about the controller's outputs, where the `inner_loop` path refuses an engine output. TRIMSW1 (fix-gateway#763) moves the buttons to a request key, which separates the request from the position and adds none of these |

| MNU-1 | System menu overlay (any function under it) | L | Min | An unintended corner swipe or a `SYSMENU` write opens the overlay: the card covers the top-right of the panel and the scrim dims every instrument. It is obvious, and it ends on one tap outside the card (the tap is consumed, not passed through), on Close, or by itself after the idle timeout. One entry writes: the pitch offset on the Setup page, a level below the top (GW-5, H7). It writes only on Confirm, and closing, a tap outside, the idle timeout and Back each discard a value not yet confirmed, so an unintended opening writes nothing | none with an ID; A1 | Minor holds only while the overlay is bounded: it opens on a `SYSMENU` rising edge only, and nothing on the bus extends it (O4). A wrong pitch offset confirmed on the Setup page is GW-5's hazard, at GW-5's severity, not this row's |
| MNU-2 | System menu overlay | M | n/a | None: the overlay shows no value of its own, and every value under it keeps its own flags | none | |
| TCH-1 | Touch drag on a selected value (TOUCHADJ1, pyEfis #1192): a finger turns the value that holds edit focus, as the knob would, and holding still pushes it only on a digit entry. Values: HSI HDG and CRS, selected altitude, the altimeter setting, selected airspeed, selected vertical speed, the autopilot target boxes, COM and NAV standby, NAV CRS, the map range, the bank bug, and any gauge an installer makes touch-editable (CFG-2) | M (unintended change of a pilot-set value) | As the value's own misset row, no new top event: BARO Cat (PFD-4); ALTSEL Maj (PFD-15, AP-8 while coupled), Haz in a coupled descent where ALTSEL is the level-off at a minimum altitude (NAV-13 (a) mechanism); HEADBUG and CRS Maj while coupled (NAV-2), Min uncoupled; VSSEL Maj (AP-8); IASSEL as AP-7 while the IAS mode is coupled (the guidance computer's IAS mode flies IASSEL on pitch, held inside the speed protection's limits, so a low selection is flown at the protection's minimum), Min uncoupled; COM/NAV standby, map range, bank bug Min; CFG-2 gauges as those rows | (a) A stray touch or a swipe across an unfocused value. Designed out: a drag is armed only on a press that lands on the value already holding focus, so the first touch only selects (test: an unfocused value never changes on a drag). (b) A finger brushing or bracing on the focused value in turbulence: one step per 4 mm of travel on the glass, with no acceleration and no coasting, so a brush of under 4 mm changes nothing and travel back undoes it. (c) A finger held still on the focused value. On a touch surface the hold is the start of every drag, and a braced finger is still by definition, so a held push is not deliberate. Designed out where the push writes a new value: the hold pushes only on an instrument that opts in, and only the digit-entry confirm does (it commits the value the pilot built and is shown). BARO standard, ALTSEL/HEADBUG/CRS sync and the radio SWAP are not reachable by a hold (test: holding still on each writes nothing). Standard is reached by a drag, and the radios keep their flip-flop button. (d) Focus taken by a touch the pilot did not mean, then a drag: the focus ring and edit icon mark the value, and focus ends on a touch elsewhere, a screen change or the 10 s timeout. (e) Two fingers (a pinch on the map): the second finger cancels the drag. (f) A swipe that starts on a focused value in the system menu's corner zone: no drag starts there. (g) The value hidden under the finger: a magnified copy of the value shows beside it while the finger is down (above or below it on a sideways drag) (not on the attitude widget's bank bug, which moves along its arc) | none with an ID (O4); tests `tests/screens/test_touch_adjust.py` | The drag writes nothing itself: every step is the same `wheel_turn` / `wheel_push` call the mouse wheel and the knob make, so each value keeps its own limits, wrap and write path (A9). One outer-ring step is 4 mm of sideways travel after the 2.5 mm axis lock: 1000 ft on ALTSEL, 0.10 inHg on BARO; the readout shows the change while the finger is down. `main: touchDrag: false` turns it off panel-wide |
| TCH-2 | Touch drag on a selected value | L (the drag does not work: a touch device the panel does not see, `touchDrag: false`, a value that opts out) | Min (the knob, a panel key or the mouse still sets the value; with the knob failed as well, the value stays as last set, which is the state before TOUCHADJ1) | No touch input; the flight-plan page opts out (its list scroll wins); a press in the corner-swipe zone | none with an ID | |
| WX-1 | FIS-B weather text page (`weather_page`) | L | TBD (Min expected: FIS-B weather is for information only, FAA-H-8083-25C p. 13-23) | No `stratux` plugin with FIS-B running, a gateway too old for the weather request, or no answer from the gateway: the page shows `NO FIS-B` and the reason and lists nothing. The page's worker stops answering. The receiver loses reception while the gateway keeps answering | WX-PAGE-009 (`NO FIS-B` and the reason, no product from an earlier reply), WX-PAGE-014 (everything drawn old and `NOT UPDATED` after three refresh periods with no reply), WX-PAGE-010 (`NO FIS-B` and the last uplink time when the gateway says FIS-B is not received; the stored products stay listed with their own states), WX-PAGE-012 (the loss is annunciated on the page only: no other data is hidden and no function is locked) | Loss of reception is annunciated from the gateway's flag, set after 30 s with no uplink (fix-gateway `doc/plugins/netfix.rst`), not by the page: an uplink gap shorter than that is not shown. A gateway too old to report reception shows `FIS-B reception: not available` instead. Severity is for Safety and Compliance |
| WX-2 | FIS-B weather text page (`weather_page`), NEXRAD radar on the moving map (`nexrad` layer, WXD4) and METAR flight category on the map's airports (`flight_category` layer, WXD6) | M | TBD (Min expected; higher if a stale product is taken as current in a weather decision) | (a) A stale product drawn as current. (b) Another station's products: a nearest airport that reports no weather, a three-letter identifier given the wrong prefix, a destination taken from the wrong fix. (c) A kind that is missing read as "none": AIRMET, SIGMET, CWA and TFRs carry no station in FIS-B, and a gateway from before the `area` field never sends them. (d) A gateway clock that is wrong. (e) A decoding error in the gateway. Radar: (f) radar misplaced, by a wrong bin layout or a window image registered off the map; (g) an old block, or an older image's returns, drawn as current; (h) a picture the gateway cut at its block cap read as complete; (i) the radar's time read as the weather's time; (j) radar used for tactical avoidance. Flight category: (k) a wrong category on an airport, from a wrong computation or a report that is old; (l) a category on the wrong airport, by an ident joined to another station; (m) a missing category read as VFR, the "nothing wrong" colour; (n) a category read as a forecast or as the weather now. Source: (o) weather from the gateway's internet source (fix-gateway `wx_online`, WXNET1: NWS text from aviationweather.gov and the Iowa Environmental Mesonet radar mosaic) taken as FIS-B, or its fetch state taken as FIS-B reception | (a) WX-PAGE-004 (old, or any unknown state, drawn old), WX-PAGE-005 (the state is the gateway's alone; the page computes no age), WX-PAGE-002 (every product shows its own time), WX-PAGE-014. (b) WX-PAGE-007 (the station is always shown; the departure is never the destination), WX-PAGE-008. (c) WX-PAGE-011 (the gateway's `area` list is shown, labelled all received and not filtered by location; from an older gateway the sections say they are not available, never that none were received). (d) gateway: a product dated more than 10 minutes after the gateway clock is old (fix-gateway `doc/plugins/stratux.md`). (e) gateway: decoder goldens against an independent decoder over real captures (fix-gateway stratux tests). (f) WX-RADAR-001 (pixel goldens against a point-by-point reading of a real gateway reply; the image registered the roads layer's way), with the bin layout and block edges held by the gateway's goldens against fisb-decode. (g) WX-RADAR-004 (only `current` blocks), WX-RADAR-003 (the newer image wins; an empty newer block clears), WX-RADAR-008 (no return drawn and `RADAR NOT UPDATED` after three refresh periods with no reply). A coverage hole read as clear air: WX-RADAR-015 (CONUS "no data" and ground with no current block hatched `no radar data`, goldens over the tg30 reply). (h) WX-RADAR-011 (`PARTIAL`). (i) WX-RADAR-005/006 (the oldest drawn block's time, and `Echoes may be older than shown`, AC 00-63B 8.2.1). (j) WX-RADAR-012 (no distance, bearing or time to a cell; no alert). (k) gateway: the category per AIM 7-1-7 a with tests on both sides of every boundary, mutation-checked (fix-gateway `category.py`, WXD5); WX-CAT-001 (the gateway's category only; the display computes none), WX-CAT-006 (no dot and `CATEGORIES NOT UPDATED` after three refresh periods with no reply); the gateway lists a station only while its METAR is current. (l) WX-CAT-003 (exact ident, or K plus a three-character FAA ident; nothing else guessed), WX-CAT-005 (a dot only on an airport drawn). (m) WX-CAT-002 (no current METAR, `null` or an unknown category is no dot, never VFR). (n) the dot is the METAR's category at its observation time; the weather page shows that time. (o) gateway: one weather source per installation, and every weather, station-list and radar reply names its `source` (`fisb` or `internet`); an internet source's reply sends `fisb` as `null`, which the display reads as reception not available, never as FIS-B received, and reports its last fetch under `internet` (fix-gateway `doc/plugins/netfix.rst`). Its products keep their own times and age out by the same rules when the fetches stop. Display: each surface names a source that is not FIS-B, `RADAR (NET)` on the radar legend and the source's own wording on the weather page's reception banner, never `NO FIS-B` (WXNET2, pyEfis#735) | FIS-B weather supports strategic decisions, not tactical avoidance (AIM 7-1-9 d.4). The page cannot detect a decoding error, or a clock wrong by under 10 minutes. AIRMET, SIGMET, CWA and TFR text is every one received, not filtered by location, because the gateway decodes no geometry (WX-PAGE-011): one far from the route is listed beside one on it. Radar: a block can stay drawn up to one refresh period (15 s by default) past the gateway's 30-minute expiry; a CONUS "no data" bin and ground with no current block are hatched "no radar data" (WX-RADAR-015), but inside a regional block a coverage hole cannot be told from clear air (the regional product has no "no data" level), a CONUS hole over an older block shows that block's returns, and the reading of an empty block as coverage rests on the gateway's reading and the tg30 capture's geography, not on DO-358B itself, which was not read; the oldest time counts every block in the window image, which reaches past the screen's corners, so it can be older than anything on screen, never newer (`docs/weather_radar_spec.md` section 5). Flight category: a dot can stay one refresh period (30 s by default) past its METAR's expiry; it carries no time of its own, so a METAR up to 75 minutes old looks the same as a new one; a station that is not an airport in the pack, or outside the K-prefix ident form, gets no dot, shown as absent (`docs/weather_category_spec.md` section 5). Internet source (WXNET1): until WXNET2 is built, the glass does not name the source, and the weather page's footer reads `FIS-B reception: not available`; its radar is a public mosaic in which no echo and no radar coverage are one value, so outside the US radar network it shows no precipitation where it has no data; it neither needs nor proves FIS-B reception. Severity is for Safety and Compliance |
| FMON-1 | Freeze monitor (CERT12d, H5): a false trip | L | Maj (AC 23.1309-1E, App. 2 / AC 23.1311-1C: loss of the primary attitude display with the standby available; Catastrophic without it, A1, A2) | A normal GUI-thread stall of 3 s or more after grace. pyEfis is killed and restarted: up to 3 s frozen with valid flags, then no PFD for 7.5 s (bench Pi 5), then the PFD returns with the startup notice across the lower panel, re-arming 30 s later. Longest normal stall measured with the SVS rendering: 1.340 s, the first switch to PFD; the first visits to PFD_AI_ONLY, RADIO and EMS were 1.01 to 1.30 s; later visits and a low approach near KSBA (#74 conditions) stayed at 0.36 s or less (`docs/evidence/cert12d_freeze_monitor_svs/README.md`). Without the SVS: 0.865 s (`docs/evidence/cert12d_freeze_monitor/README.md`) | Startup grace; loop guard (at most two kills per boot, then off with the cue); pilot disarm from the system menu after a first trip. Tests: `tests/test_frame_monitor.py` | Major rests on the standby (A1, A2). The cap is per boot (the project owner, 2026-12-07): a flight sees at most two freeze restarts, the second with the cue showing through its grace. With the SVS rendering, the worst normal stall (1.34 s) is over the 1 s target and 1.66 s under the threshold; the project owner kept the 3 s threshold (2026-12-08), and bringing each screen's first build under 1 s is a follow-up. The look of the 7.5 s gap is shown by debugfs only, not photographed. The restart also needs the new pyEfis to get DRM master again: on the bench, a root screen grab in the gap stopped that, and the PFD stayed dark |
| FMON-2 | Freeze monitor: not running | L (of the monitor) | None alone; with a GUI-thread hang while it is off, Cat as PFD-2 (M) | Loop guard latched; pilot disarmed; supervisor dead, stuck or failed to start; state file unwritable; not run under a service manager; startup grace | `FREEZE MONITOR OFF`, steady amber, on every screen whenever the monitor is off after grace (or in grace for over 60 s, or after a pilot re-arm, or after a freeze restart); a dead or silent supervisor is detected within 3 s and killed, never left to fire late. Tests: `tests/test_frame_monitor.py` | Not annunciated during the first 60 s of the startup grace after a power cycle. In the grace after a freeze restart, when a recurrence of the same hang is most likely, the cue shows (the project owner, 2026-12-07), so a recurrence there freezes with the cue on it. The cue is not aural. A frozen glass keeps the cue only if it was already showing. Wording, look and placement are the project owner's |

#### 3.2.1 Crew alerting (CAS): CAS-1 to CAS-7

Added with CAS3 (pyEfis `cas_window` and `cas_marker`), on the CAS2 gateway plugin
(fix-gateway `plugins/cas.py`). The design and its severities are the makerplane brief
`briefs/crew_alerting.md` section 11, which Safety and Compliance set in its review of that brief. CAS is
supplementary (A3): every instrument keeps its own flags and colours, and CAS only adds a
message. `CASW-` IDs are defined in `docs/cas_widget_spec.md`. The gateway side has no
requirement IDs (O4); its mitigations are named by the CAS2 tests that prove them, in
fix-gateway `tests/plugins/cas/test_cas.py`.

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| CAS-1 | Crew alerting (CAS window and marker) | L | Min | The `cas` plugin stopped or crashed; a gateway hang; the link to the gateway lost | CASW-LOC-001 (`GATEWAY LINK LOST` when the link watchdog trips), CASW-LOC-002 (`CAS FAIL` when a list key is missing, old, bad or failed, or the list is not rewritten for 4.5 s), CASW-STALE-001; gateway: every `CAS*` key rewritten each second with tol 3 s (CAS2 tests); every instrument cue stays (A3) | **Two senses since CAS4:** warnings and cautions, the local `GATEWAY LINK LOST` and `CAS FAIL` included, sound a tone on every display host with an audio output, until acknowledged (CASW-AUR-001 to CASW-AUR-005), so the alert reaches the pilot wherever the window is placed. Reading the message still takes the visual cue, and its placement is an **installation requirement on the builder, not a pyEfis check** (project owner's ruling, 2026-11-23; Safety and Compliance review of CAS3): a `cas_marker` or `cas_window` in the primary field of view of every screen the pilot flies from, with the message one touch away (CASW-MRK-001); wiki *Designing Your Panel*, section **Installation requirement: crew alerts in your primary field of view**, and `cas_widget_spec.md` §7. Nothing annunciates a layout that breaks it. **The tone's own loss is not annunciated.** A missing audio device or a pulled USB adapter is logged and retried (CASW-AUR-006). A muted or zero mixer, a pulled audio cable, or a fault in the intercom or headset is not detected by pyEfis: it writes the tone and nothing is heard. Since CASCHIME1 the power-up chime proves the path at each start, by the pilot's ear (CASW-AUR-007); a loss after that is not detected. In every case the visual cue remains, which is the slice-1 baseline (CAS-8). A display host with no audio output stays one-sense (O11). **One aural host per aircraft since DSP1** (makerplane-data#256): in a configurator-built project with two or more displays, only one display is served `AuralEnabled: true` (the first created, by default; a per-device switch on the configurator dashboard moves it), so the tones are not played twice into one intercom; a one-display project keeps its tones on. A display that is not the aural host has **visual-only local alerts**: its own `GATEWAY LINK LOST` and `CAS FAIL` come from that display's own link watchdog and list checks, so they cannot sound on the aural host, whose own link may be fine. Gateway-raised warnings and cautions still sound, on the aural host. A panel built outside the configurator, or a device on a `pyefis-data` older than DSP1, keeps the pyEfis default (tones on) on every host. Not checked by pyEfis: the dashboard switches can set every display silent, so no display sounds a tone, or set two to play, so every tone plays twice. Since CASCHIME1 the power-up chime makes both audible to the pilot (no chime, or two); and an `AuralEnabled` set by hand in a panel's own `main:` wins over the served value |
| CAS-1u | Crew alerting | L, not annunciated | Maj | No screen carries a window or a marker; a window clipped off the glass | CASW-LOC-004 (`CAS NOT SHOWN` once the `CAS*` keys are live, and an error in the log); gateway: `CAS TEST` at every start, held until a display or the panel button acknowledges it, 10-minute backstop (CAS2b, fix-gateway#247) | **`CAS TEST` is credited from CAS2b (fix-gateway#247 and the bench change in pyEfis#572) on.** The 5 s design was not: it cleared before any display drew (`docs/aer-6346-evidence/README.md`, Finding). Held, it was drawn at boot and after a gateway restart and stayed until touched (bench step 14, fix-gateway `doc/evidence/aer-6497-cas-test/`; the `CAS NOT SHOWN` half passed in the earlier run, `docs/aer-6346-evidence/README.md`). Until CAS2b is on the panel, a window clipped off the glass, zero-sized or covered has no cockpit mitigation. **What the credit covers** (Safety and Compliance re-read): the pilot's power-up check, as for a lamp test. It proves each window or marker the pilot sees `CAS TEST` on (the white line, or the flashing advisory marker) before the first touch. One touch clears it on every screen, so a second screen is proven only if it is looked at first, and the check must say so. After the 10-minute backstop an unacknowledged test clears with nothing on the glass, so a clipped window found later than that is not caught; the check belongs before taxi. `CAS TEST` is an advisory and `CASTOP` is the highest unacknowledged level, so it cannot mask a caution or warning. A `CASACK` clears it only when it covers its sequence, so a stale value re-sent on reconnect does not (the CAS-6 rule). A screen the pilot flies from with no window or marker, while another screen has one, breaks the installation requirement (wiki *Designing Your Panel*, section **Installation requirement: crew alerts in your primary field of view**). The configurator's per-layout advisory (BACKLOG `LAYADV1`, rule 1; makerplane-data `configurator/public/layout_advisory.js`) checks it. When a window or marker is placed anywhere in the layout, each screen with none always showing, or with only a disabled one, is warned in the editor and in comments at the head of the saved layout, naming the shipped alerts with no other cue on that screen. Rule 2 warns of a window or marker past its screen's grid, with no size, or disabled. This lowers the likelihood, not the severity. Residual: a layout written or edited outside the configurator gets no advisory, and pyEfis only logs it, not annunciated (brief R13); a window covered by another instrument is not detected; and whether a surface sits within 15 degrees of the pilot's line of sight depends on how the display is mounted, which only the builder can check. Since CAS4 a warning or caution still sounds on such a panel once `CASSEQ` reads good (CASW-AUR-005), but the message stays unreadable, so Maj is unchanged |
| CAS-2 | One alert | L (missing while its condition exists) | Maj | The catalogue omits the key (the CHT5/6 case); `annunciate.yaml` and `cas.yaml` drift apart, so an annunciated engine key has no line; an install's edited `cas.yaml`, kept through an update, has no engine lines; an inhibit holds on a failed input; text refused at load | gateway: the per-entry catalogue tests, and refusal at load is logged with the entry named (CAS2 tests); the engine lines are generated per engine, cylinder and tank from the database counts, and a test holds the shipped `annunciate.yaml` and `cas.yaml` to the same engine keys and every shipped alarm point to an annunciate item (fix-gateway#669, `test_cas_engine.py`) | Revisited for slice 2 (fix-gateway#468, #669). Still open: an edited `cas.yaml` is not refreshed by an update and nothing reports its missing engine lines; a limit an installer sets is alerted only where `annunciate.yaml` lists the key; on a twin, oil, RPM and fuel pressure cover engine 1 only, as annunciate's items do. An engine failure in flight can raise up to 13 engine warnings (oil pressure and every CHT and EGT); the gateway publishes 12 slots, newest first within a level, and the window shows `lines` of them (default 4) and `+k`, so the first line, often the cause, sinks below the rest; AC 23.1311-1C para 9.3.c and 18.5 ask that the cause and the most urgent stay identifiable. A sensor that fails while alarmed removes its warning, correctly, since a failed number is not a reading; the gauge's failure indication is then the only cue, and no CAS line says an engine sensor has failed. The tone (CAS4) follows `CASTOP`, so it shares this row's mechanisms: an alert the plugin never raises sounds nothing either. With one aural host (DSP1), an alert sounds only if the aural host's own window logic sees it; a display-local loss on another display is visual only (CAS-1) |
| CAS-3 | Crew alerting | M (false or nuisance alert) | Maj for the systematic mechanisms; Min for an isolated one | A limit judged on a failed value; cold-start limits; a value wandering across a limit; a source that sends its own annunciate bit (CAN-FIX) clearing the flag on every frame; `NAV FAIL` on a source never received | gateway: alerts judged on valid inputs only, the C5 trigger for `NAV FAIL`, `clear_delay` (CAS2 tests); engine limits read annunciate's flag, with its deadband, engine-stopped bypass and CHT/EGT warm-up, only on a valid value, and every annunciate line holds its clear 1 s: a dither across each limit, failed values, a cold start through the warm-up, and the CAN-FIX write in both plugin start orders (fix-gateway#669, `test_cas_engine.py`; a Beelink cold start in its evidence); display: CASW-LOC-005 (its two link alerts hold 2 s after clearing, so an intermittent link does not flap them) | Slice 2 (fix-gateway#669). Closed by fix-gateway#679, systematic, Min (Safety and Compliance review of slice 2): under the 30 s warm-up (`TACH1.warmup`, now retired), a cylinder still below its CHT or EGT low alarm when the warm-up ended raised a warning, one per cylinder, on a cold morning, with the tone until acknowledged. The direct harm was distraction while taxiing; the cost, a warning level the pilot learns to acknowledge. The project owner ruled on 2026-12-23 to end each cylinder's low-alarm hold on a condition, that cylinder above its low alarm plus the deadband or IAS reaching IAS.Vgnd, rather than a clock, and fix-gateway#679 implements it; a cylinder that never warms now alarms at the start of the take-off roll. Left by that choice, Min: a cylinder that has warmed past its low alarm and then cools below it on the ground, as in a long idle hold after the run-up, alarms; and a failed airspeed on the ground ends every hold, a conservative direction whose cause is shown. Open for analysis, not asserted: the low CHT and EGT alarms stay armed in flight, so an idle or power-off descent that takes EGT below 380 degC, or a winter CHT toward 80 degC, would raise a warning per cylinder on the approach; no engine data yet places these values against the shipped limits |
| CAS-4 | Crew alerting | M (stale list shown as current) | Maj | A display keeps the last slots after the gateway stops or the plugin stops | CASW-STALE-001 (only local alerts are shown during link loss or `CAS FAIL`, and for 2 s after they clear), CASW-LOC-001, CASW-LOC-002 (the list-age check also covers a gateway that stops sending while the link watchdog is off), CASW-SRC-002 (the list is read only in one piece, between two equal `CASSEQ` reads); a read that raises on every poll is `CAS FAIL` and clears the list (`test_cas_fail_when_every_read_raises`, `tests/instruments/cas/test_model.py`) | |
| CAS-5 | Crew alerting | M (misleading text or level) | Maj | The wrong key bound to a text in the catalogue, for example left and right tanks swapped | gateway: one test per shipped entry asserting its exact text and level (CAS2 tests), the generated engine lines included, and two engines' lines told apart by an `ENGINE n` detail (fix-gateway#669); display: CASW-SRC-001 (a slot is parsed exactly, and a malformed one is dropped and logged, never repaired), CASW-WIN-002 (each level in its own colour) | An installer's own catalogue entries are tested by nobody: the catalogue is installer-owned |
| CAS-6 | Crew alerting | M (alert acknowledged before it is seen) | Maj for warnings, Min otherwise | A stale `CASACK` after a restart; a button press racing a new alert; button chatter | gateway: `CASSEQ` monotonic across restarts, a `CASACK` above it ignored, the button debounced (CAS2 tests); display: CASW-ACK-001 (a touch writes the `CASSEQ` of the list drawn, never a newer one), CASW-MRK-001 (a touch on the marker opens the list and acknowledges nothing) | The button race remains by design (brief 6.5), which is why the button is optional. One acknowledge covers every message up to the `CASSEQ` drawn, including lines beyond the window's last row (brief 6.5) |
| CAS-7 | The gateway data path, through CAS | M | As GW-1 and GW-2 | A blocking `cas` callback; an unhandled exception on an aux write | gateway: the callback only records and queues, on its own thread, and catches its own exceptions (CAS2 tests; brief bench step 13) | Display side: the CAS widgets poll 16 items every 125 ms on the GUI thread. That is not yet measured on the bench. It adds load to the GUI thread that O8 covers. Closed by a Pi 5 measurement (eglfs, PFD with SVS): paint interval, SVS frame rate and time per `_tick`, with CAS quiet and with 12 unacknowledged messages flashing |
| CAS-8 | Alert tone | L, not annunciated | Min | Mixer muted or at zero (found this way on the Beelink bench during CAS4); audio cable, intercom input or headset disconnected; `AuralVolume` 0; no audio device or adapter pulled (these two are logged) | CASW-AUR-006 (logged and retried, the display carries on); CASW-AUR-007 (the power-up chime: one chime per start on the aural host, through the alert device at the alert level, not waiting for `CASSEQ`); every visual cue stays (CASW-LOC-001/002, the marker) | **Proven at power-up since CASCHIME1, by the pilot.** `CAS TEST` is an advisory and advisories have no tone (CASW-AUR-002), so the lamp test does not reach the speaker; the chime does. It plays at the `AuralVolume` peak the alerts use, so hearing it proves every link from pyEfis to the headset (device, mixer, cable, intercom input, headset) at that level, and the pilot hearing it is the check: wiki *Customizing Beyond the Configurator*, **Alert tones**, and the power-up step in *Designing Your Panel*: "listen for the chime at power-up; no chime means no alert tones." Residual: still not annunciated; a loss after power-up (a cable pulled in flight, the mixer turned down) is not detected; the check rests on the pilot listening; the chime normally plays before engine start, so in daily use it proves the path is connected, not that the level is enough over engine noise, and the level is an **installation check** (engine running, headset on, intercom at its flight setting, display restarted, chime clearly heard; repeated after any change to the audio wiring or intercom; wiki **Alert tones**); **bus sequencing**: an intercom or audio panel on the avionics master, off for engine start while the display is on the main bus, takes the chime unpowered, so "no chime" can mean only that it played too early; **no replay**: a pilot not yet wearing the headset, or talking over it, gets no proof unless the display restarts (the wiki power-up step states both preconditions, the intercom and headset powered and on when the display starts, and says to restart the display to hear it again); and a panel with no CAS window or marker builds the player, so chimes, only once `CASSEQ` or `APDISC` reads good (a panel that never builds it has no tone to prove). O11(b) |

#### 3.2.2 Audio panel: AUD-1 to AUD-3

Added with AUD1 (fix-gateway#392), the first audio code: the gateway's
`audio` plugin, which owns the audio panel's state (`database/audio_panel.yaml`), and its
X-Plane stand-in for the mixer. The model and these rows are the AUD0 brief, fix-gateway
`doc/audio_panel_keys.md` (sections 2.7, 4.2, 6 and 8), whose decisions the project owner
accepted on 2026-12-04. Severities follow AC 23.1309-1E, Appendix 1 (Communication row),
IFR Class I. No mixer hardware (ICOM1) and no Audio page (AUD2) exist yet. The gateway
invariants I1 to I5 are named as in the brief and proven by fix-gateway's
`tests/plugins/audio` tests.

AUD0d (fix-gateway#428) retired the station's master radio listen
(`AUDhRX`), so a receiver lamp is what the seat hears. I1 lost its key and is now
"the pilot cannot turn off the listen of the COM their mic selects" (the project
owner's ruling, 2026-12-13). The old I1 read stronger than it was: with `AUD1RX` on,
the pilot could still turn COM1 and COM2 off one at a time.

AUD4 (pyEfis#931) puts the audio panel on the glass as the `audio_panel` instrument,
`instruments/audio`. It adds no function beyond these rows: it is a second control head
beside the Tessera AUDIO page (AUD2), with the same keys and meanings, and it writes only
`AUDCMD`, so the gateway's invariants hold whichever head asked. For AUD-2, its lamps
follow the state keys, never the press; it annunciates `AUDPATH` 2, 4 and 5 (ANALOG,
UNKNOWN, NOT APPLIED read PENDING) in amber; and a control whose key, or `AUDPATH` itself
(the audio plugin's heartbeat), is old, bad, failed or missing reads NO DATA and takes no
press, so it never shows a routing the plugin is not reporting. For AUD-3, it draws the
crew's ALERTS fixed on with no press and the alert level from the floor up, the bottom of
its range. A switch sends an absolute target and a level a single step, never resent, so
two heads pressing together cannot cancel or double a request
(`tests/instruments/audio/test_audio_panel.py`).

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| AUD-1 | Radio audio at the crew stations (COM receive and transmit through the audio panel) | L | Min (App. 1, Communication: total loss Minor; total loss of navigation and communication is Hazardous, and the audio panel does not take navigation with it). The panel is a common element of COM1 and COM2, the case AC 23.1309-1E paragraph 10.b(3)(a) names for a common power supply, so its loss is the loss of both radios at once | Mixer power, processor or software failure; the mixer provider stops; the gateway is lost (the mixer holds its last routing, brief D4); failover relays that do not drop; a crew station's listen or volume turned down; a headset or jack fault | The project owner's ruling 5: analog failover with relays that rest on COM1 for both crew when unpowered and a crew intercom, needing no software (ICOM1); `AUDPATH` ANALOG and UNKNOWN for the display to annunciate; gateway I1 (the pilot cannot turn off the listen of the COM their mic selects; every mode press turns both COMs on at the pilot's seat); I4 (a crew volume comes back at no less than -20 dB at power-up and restart); a mic select turns on its COM's listen (brief 2.3). Designed in ICOM1, not built: three failover layers, each failing to the next, where layer 2 (analog, on its own breaker) gives both crew COM1 listen and talk and a crew intercom, and layer 3 (passive, no power) gives both crew COM1 driven by the radio itself; relays held by the firmware, not just by power, through a watchdog toggled from the audio path, so a hung mixer drops them in about 100 ms (target); a read-back of every relay coil that drops all six if any reads open, so no seat sits half on the mixer; and a two-step run-up check (pull the mixer breaker and check layer 2, then the analog breaker too and check layer 3, about 30 s), a checklist item for ICOM4 | The gateway state and its X-Plane stand-in are built (AUD1); the mixer, its failover layers, the watchdog, the coil read-back and the annunciation on the glass are not built, and none is bench-proven (ICOM2). The run-up check is the only catch for an open COM1-side relay contact, which both seats share, and for a failover relay stuck energised (ICOM1 section 7): a skipped check leaves either latent until the failover is needed. I1 does not hold the COM the pilot's mic does not select, nor either COM when the pilot selects no mic (intercom only), nor any listen at the copilot's seat: those are crew choices or the result of a mode press (`MODE ISO` turns every copilot receiver off and leaves the copilot's mic select as it was), shown on their lamps. NAV and ADF idents are lost with the panel; the displayed ident, where a source decodes it, is the cross-check. A jack or headset fault is not detected at all (AUD0b, fix-gateway#404) |
| AUD-2 | Radio audio routing shown on the Audio page | M | Min (App. 1, Communication, misleading: Minor; Major only for a data link) | A lamp shows a routing the mixer has not applied (a dropped block, a provider fault); the mic select shown is not the radio keyed; a passenger hears the radio with the lamp off | Lamps follow the bus, not the press (AC 20-175, paragraph 2-6.b, "state of system response, if different from the commanded state"); the `AUDSEQ`/`AUDACK` read-back from the mixer, and `AUDPATH` 5 NOT APPLIED once `AUDACK` has been behind `AUDSEQ` for more than 2 s | The read-back is only as good as the provider: it must read the mixer's own routing, never echo what it sent. The X-Plane provider reads X-Plane's datarefs back and acknowledges only what it heard after sending (AUD1); ICOM1's must do the same from its hardware. `COMACTTXd` (the radio's TX report) is the cross-check for the keyed radio, where the radio reports it. The Tessera AUDIO page (AUD2) and the `audio_panel` instrument (AUD4) draw the lamps from the state keys |
| AUD-3 | Alert tones at a crew station | L | Min (as CAS-8: CAS is supplementary, assumption A3, and every visual cue stays) | Alerts turned off at a crew station; the level set below audible; the station volume at its minimum; the mixer lost; the failover path without the tones (brief D5) | Gateway I2 (the crew always hear the alerts: a request to turn them off is refused); the alert floor is the bottom of the alert level's range, so no setting goes below it (brief 5.2); the alert path bypasses the station volume (brief 2.6); D5, the analog path sums the tone in at a fixed level | The floor is an installation measurement: an installer who skips it leaves an uncalibrated floor, and nothing detects that. The "too loud" half of AC 25.1322-1 paragraph 2.b(1) is met only by the range's top (floor + 20 dB). The bypass and the D5 summing are ICOM1's to build |

#### 3.2.3 Transponder control head: XPDR-1 to XPDR-3

Added with XPDR3 (pyEfis#919), the `xpdr` instrument, the first transponder control on
the glass. The bus contract is fix-gateway `doc/transponder_control_spec.md` (XPDR0;
section 10 names these three rows) and `doc/transponder_keys.md` (XPDR1). The
transmitter stays a commercial box under its own approval; this function is the head that asks it for a
code, a mode or IDENT and shows what it reports. Requirement IDs `XPDR-REQ-` are defined
in `docs/xpdr_widget_spec.md`, each with its test in
`tests/instruments/radio/test_xpdr.py`. Severities follow AC 23.1309-1E Appendix 1,
"Transponder" row (Mode A or C; PDF page 43): total loss Minor; misleading "Minor to
Major depending on the intended function of signals from the transponder", because ATC
"may receive misleading or loss of airplane identification, or altitude, which increases
their workload". The X-Plane adapter is the only transponder on the bus today; no real
box is.

| ID | Function | Mode | Sev. | Mechanism | Mitigating requirements | Open |
|---|---|---|---|---|---|---|
| XPDR-1 | Transponder code and mode shown on the head | M | Min to Maj (App. 1, Transponder, misleading) | The head shows a code or mode the box is not set to: a request shown as if set, a frozen last value after the box or the gateway stops, a refused code left on the glass | XPDR-REQ-1 (only the report is shown; a pending or sent code is in the edit colour); XPDR-REQ-3 (a sent code yields to the report within 2 s); XPDR-REQ-4 (an unsent code is dropped); XPDR-REQ-7 (a failed, old or missing code is a red `XXXX`, lamps never their last state); XPDR-REQ-8 (the altitude is the box's report, never `PALT`) | Only as true as the adapter's report: it must read the box's own state back, never echo what it sent. The X-Plane adapter reads X-Plane's datarefs (XPDR1); a real box's plugin must do the same from its hardware |
| XPDR-2 | Special-code annunciation (7500, 7600, 7700, 7777) | M | Min to Maj (App. 1, Transponder, misleading) | A special code is set and the head does not annunciate it, or annunciates one that is not set: `XPDRSPECIAL` missing or stale, compute not running, a stale code read as "no emergency" | XPDR-REQ-5 (the word and colour come from a fresh `XPDRSPECIAL`, never derived on the head); XPDR-REQ-7 (a stale `XPDRSPECIAL` draws the stale tile, neither an emergency nor none); XPDR-REQ-6 (no special code is refused) | No CAS line for a special code: an alert is the project owner's call (spec section 12, item 3; recommendation no CAS line). The ATC-side alarm is the box's, not the head's |
| XPDR-3 | Commands to the transponder (code, mode, IDENT) | L | Min (App. 1, Transponder, total loss) | A command does not reach the box: `XPDRCMD` missing in the gateway, the adapter off or not hearing the channel, the box refusing the verb, the gateway or host lost | XPDR-REQ-1 (nothing on the glass changes on a press; the lamp or code changes only when the box reports it, so a lost command is visible as no change); XPDR-REQ-3 (a refused code shows the old code again within 2 s); XPDR-REQ-2 (a code is sent whole); with no `XPDRCMD` the keys are grey and the code cannot be entered (IFLAG row `xpdr`) | No command acknowledgement key by design (spec 4.1): the report is the acknowledgement. The panel-mount box's own controls, where it has them, are the reversion; a remote box with no head of its own has none but the Tessera page (XPDR2), which shares the gateway |

#### 3.2.4 Autopilot and flight guidance: AP-1 to AP-14

Added with FGCMON (fix-gateway#650), from fix-gateway `doc/flight_guidance.md` section 14
(BRF33), whose severities are Safety and Compliance's review of the guidance computer's
design (fix-gateway#616). The guidance computer is fix-gateway's `guidance` plugin: the GA
modes over a swappable inner loop, today ArduPlane, in simulators and SITL only. pyEfis shows
its state (the FMA, the flight director bars, the CAS lines); none of these functions is
computed on the glass. fix-gateway has no requirement IDs (O4), so the mitigations cite its
tests by file and name. **The severities are provisional:** the authority cells depend on the
servo torque the bench gate (FGCDISC, brief section 9.10) has not measured. Severities follow
AC 23.1309-1E Appendix 1, "Autopilot" row (page A1-6): loss "Minor, with warning. Major,
without warning"; malfunction without warning "Major, single axis and limited authority.
Hazardous, multiaxis and limited authority. Catastrophic, if authority is unlimited". This
design is two-axis, so its malfunction cell is Hazardous at best. Also read: "Display of
flight guidance commands" and "Autopilot, inability to disengage with A/P disconnect switch"
(page A1-7). There is no AP-11: Safety and Compliance's not-independent monitor is folded into
AP-2.

Tests below are fix-gateway's, under `tests/plugins/guidance/`: `test_guidance.py` (SITLAP1)
and `test_monitors.py` (FGCMON). Each FGCMON test fails with its monitor removed
(fix-gateway#650). None of the hardware layers (the clutch driver's release, the stick
disconnect switch, the master switch, the clutch-power sense) is built; where a row rests on
one, the Open cell says so.

| ID | Function | Mode | Sev. (provisional) | Mechanism | Mitigation, and its test | Open |
|---|---|---|---|---|---|---|
| AP-1 | Autopilot, loss annunciated | L | Min, with a visual and aural warning (App. 1; AC 25.1329-1C para 27b(2)) | Guidance computer stopped; the inner loop or its link lost; a gateway hang | `AP LINK LOST` (CAS-1's window; fix-gateway `cas.yaml` `APLINK`); an `AUTO` disconnect with `APDISC` latched: `test_the_inner_loop_going_old_is_an_auto_disconnect`, `test_a_mode_the_guidance_computer_did_not_set_is_an_auto_disconnect`, `test_commands_stopping_disengages_the_inner_loop` | The clutch driver's release when commands stop (brief 9.5) is not built; the inner loop's own 2 s command-loss release is the stand-in (O18). APDISC1's tone is the aural half |
| AP-1u | Autopilot, loss not annunciated | M | Maj | Disengaged with the alert never set; the FMA off the screen; a hardware release the software does not see (the master switch, the clutch driver, a relay, a wiring fault) | APDISC1's latch from the source; the engaged state is the inner loop's report, never the request: `test_ap_is_not_shown_engaged_before_the_inner_loop_takes_it` | The engaged state from clutch power (brief 9.8) is not built, so a hardware release shows only when the inner loop reports it (O18). The FMA's placement is an installation requirement, as CAS-1's |
| AP-2 | Uncommanded or wrong control: a hardover, a turn the wrong way, a runaway pitch, a request echoed but not flown | M | Haz; Cat until limited authority is shown | A guidance computer fault; an inner loop fault; a wrong attitude estimate in the inner loop; the flight controller also the EFIS's AHRS, so no monitor is independent; servo sense reversed at installation; LVL failing to recover | The three monitors of brief 9.6, as CAS lines. Response check, `AP MISTRACK` caution: `test_a_heading_echoed_but_never_flown_raises_ap_mistrack_and_stays_on`, `test_a_vs_the_airplane_cannot_fly_raises_ap_mistrack`; servo sense reversed, a turn the wrong way with the right command: `test_a_turn_the_wrong_way_with_the_right_command_raises_ap_mistrack`; in NAV, against a moving target (its intercept winding back), the turn rules (HDG keeps the hold rule: `test_hdg_is_unchanged_a_bug_chased_11_deg_behind_is_still_ap_mistrack`): `test_a_moving_target_with_the_bank_away_from_it_is_ap_mistrack`, `test_a_moving_target_with_no_bank_toward_it_is_ap_mistrack`, and the hold rule once it is steady: `test_the_hold_rule_applies_once_the_target_has_been_steady_10_s`; what the trade buys, no trip on a normal capture: `test_navs_capture_chased_11_deg_behind_is_not_ap_mistrack`. Attitude comparison, `AP MISCOMPARE` warning: `test_the_inner_loops_bank_5_deg_off_the_efis_for_2_s_is_ap_miscompare`, `test_the_inner_loops_pitch_off_the_efis_is_ap_miscompare`. Envelope monitor, `AP LIMIT` warning, disengage and the heartbeat stopped: `test_a_hardover_past_the_limit_for_2_s_is_ap_limit`, `test_a_pitch_outside_20_deg_for_2_s_is_ap_limit`, `test_ap_limit_stops_the_heartbeat_until_the_disconnect_is_acknowledged`; in a recovery, the trend: `test_lvl_whose_recovery_diverges_is_ap_limit`, `test_lvl_that_is_not_inside_the_envelope_in_10_s_is_ap_limit`. The independence refusal: `test_ap_is_refused_when_the_monitor_is_not_independent`; the first-message rule: `test_a_value_written_once_is_not_yet_the_airplane`; the lines reach CAS: `test_planted_faults_reach_the_cas_window_at_their_levels` | In NAV, an airplane banked toward a moving target by 3 deg or more but lagging it is not a mistrack until the target has been steady for 10 s, and then only after the hold rule's 10 s: a deliberate trade against the nuisance trip the X-Plane soak showed on a normal NAV capture (fix-gateway#650, run xp2; project owner's ruling, 2026-12-22). So an inner loop with lost authority (a slipping clutch, a servo at its current limit) that banks only 3 to 5 deg after a moving target goes unflagged for that time. The target counts as steady only once it stays within 2 deg for 10 s, with no fixed bound: under NAV it can keep moving because the airplane lags it, since the intercept grows with cross-track, until the NAV law's 45 deg intercept limit stops it (`INTERCEPT_MAX_DEG`, fix-gateway `guidance/laws.py`, SITLNAV1). The rule is NAV's alone: in HDG, a bug being turned is judged by the hold rule as before (project owner's ruling). Limited authority is credited only when FGCDISC shows the clutch breakaway force is within what a pilot can hold, and a hardover at that torque, from cruise and at Vne, is recoverable within the structural limits after a recognition time of at least 1 s (AC 25.1329-1C, page 77). The heartbeat stops in software; nothing drops a clutch on it until FGCDISC (O18). All three monitors run in the gateway they watch, so a gateway hang takes them with it (common cause): that case is AP-1. Servo sense reversed at installation is caught only by the monitors in flight, not before. The refusal checks the writing plugin, not the physical source. The EFIS's attitude and air data not coming from the flight controller is an installation requirement |
| AP-3 | Unable to disengage with the disconnect switch | L | Min if the pilot can overcome the clutches in both axes and a disconnect is readily available in flight (the App. 1 note); otherwise as AP-2 | A relay or wiring fault; the inner loop ignoring a disengage | Software: a `DISC` reaches the inner loop as `DISENG`, and an inner loop found engaged that the guidance computer did not engage is disengaged: `test_disc_and_ap_while_engaged_are_the_pilots_disconnect`, `test_an_inner_loop_engaged_at_start_is_disengaged` | The master switch (brief 9.3, credited only with its preflight test) and overpowerable servos (9.4) are not built (O18) |
| AP-4 | FMA shows a mode not being flown | M | Maj (no App. 1 row; treated like a misleading guidance cue) | Annunciating a request; a stale state shown as current; a new quorum leader commanding its own modes | The mode shown is the mode the inner loop echoes: `test_a_heading_the_inner_loop_never_takes_is_refused_and_not_shown`, `test_an_engage_the_inner_loop_never_takes_is_refused_and_disengaged`; engaged, a target the inner loop stops echoing is `AP MISTRACK`: `test_a_target_the_inner_loop_stops_echoing_while_engaged_is_ap_mistrack`; stale removed (every state key has a tol; AFC1's contract); a change of leader disengages: `test_a_change_of_leader_disengages_as_a_lane_change` | An echo is not flight: a mode echoed and not flown is AP-2's `AP MISTRACK` |
| AP-5 | Flight director cue misleading | M | Maj (App. 1, "Autopilot guidance or flight director cue on display") | Bars from a stale or wrong command | Bars only from the inner loop's own fresh command, 1 s tol: `test_the_fd_bars_are_the_inner_loops_command`. While coupled, the inner loop's command is compared with the guidance computer's own law (FGCFD), more than 10 deg apart for 3 s is a mistrack: `test_the_inner_loops_command_far_from_the_fd_law_is_a_mistrack`, `test_a_flight_with_turns_and_a_capture_raises_no_comparison`; and it raises the `AP MISTRACK` caution: `test_the_inner_loops_command_far_from_the_fd_law_raises_ap_mistrack` | The comparison runs only while the autopilot is engaged: with the flight director alone, the bars come from the guidance computer's own law, so there is nothing to compare. With the flight director alone, a wrong law or a wrong but valid input (`HEAD`, `TRACK`, `ALT`, `VS`) is caught only by the pilot's cross-check of raw data; input validity removes only stale or bad values. It was not part of the X-Plane turbulence soak of 2026-12-22 (that tree predates FGCFD); the next soak covers it |
| AP-6 | Two guidance computers command at once | M | As AP-2 | A network partition giving two quorum leaders (proposed GW-6) | Only the leader commands (brief section 2): `test_a_change_of_leader_disengages_as_a_lane_change` | GW-6 must close before two lanes fly servos |
| AP-7 | Speed excursion while coupled | M | Haz (X-Plane's SR22 through the inner loop, fix-gateway `doc/evidence/aer-8909-stallprof1/sp4/`: a VS +700 climb at 25% power and an idle cut in ALT both held the 84.5 kt minimum, 1.3 x the profile's Vs 65; while engaged the lowest IAS was 83.2 kt and the highest AOA 6.6 deg) | VS or a capture at the wrong power with the pilot on the throttle; ALT or LVL hold with too little power, or none, pitching up as the speed decays; a blocked pitot (ADS-1) fooling the protection; NAV's bank floor adding load factor and induced drag at low speed (ALT or LVL hold at fixed power) | FGCSPD (fix-gateway#674, brief 9.7), under `test_speed.py`. Inside 5 kt of the minimum, k x Vs x sqrt(n), or of the maximum, Vne - 10 kt, VS, the capture, ALT and LVL hold fly a vertical rate that holds the limit speed, giving up altitude at idle, with the `AP MIN SPEED` or `AP MAX SPEED` caution from `APSPD`; the mode is unchanged and nothing disengages: `test_vs_climb_at_too_little_power_holds_the_minimum_speed`, `test_alt_and_lvl_at_idle_give_up_altitude_to_hold_the_minimum_speed`, `test_a_capture_at_too_little_power_is_bounded_too`, `test_a_descent_at_cruise_power_is_held_off_the_maximum_speed`, `test_the_over_speed_protection_never_climbs`, `test_a_fast_deceleration_is_met_before_the_band_and_sent_at_once`. It acts only when `IAS`, groundspeed less a slowly followed reference wind, and `AOA` where the owner has calibrated it all put the speed in the band; apart by 15 kt (15% for `AOA`) for 2 s, or no second source, is `AP SPD MISCOMPARE`, and nothing is flown: `test_a_blocked_pitot_in_a_descent_is_caught_not_acted_on`, `test_a_blocked_pitot_in_a_climb_is_caught_too`, `test_with_no_second_source_it_does_nothing_and_says_so`, `test_aoa_alone_is_enough_and_a_bad_vane_is_caught`. `AOA` counts only on the owner's `0g` and `Stall` (`db_item.owner_aux`): the shipped -1 and 15.5 describe no vane, and with them the check is off and logged: `test_a_shipped_aoa_calibration_is_no_second_source`, `test_the_owners_aoa_calibration_is_a_second_source`; two mutants that act on the blocked pitot fail (`test_mutant_ias_alone_would_pitch_down_on_the_blocked_pitot`, `test_mutant_a_live_wind_absorbs_the_pitot_and_the_check_agrees`). ArduPlane SITL strips, VS at 25% power and ALT at idle (fix-gateway `doc/evidence/aer-8762-fgcspd/`). X-Plane strips on the SR22 with the profile's Vs and the shipped AOA calibration, so groundspeed was the second source: VS +700 at 25% power, worst 84.1 kt, and an idle cut in ALT, worst 83.2 kt with 2,508 ft given up and ALT still the mode shown (fix-gateway `doc/evidence/aer-8909-stallprof1/`). NAV's bank floor opens only above the same k x Vs x sqrt(n): `test_the_floor_follows_the_stall_margin_down_and_reopens_above_its_gate`, `test_the_floor_stays_off_unless_stated_soundly` (fix-gateway `tests/plugins/guidance/test_nav.py`). The stall speed and Vne come from the owner's aircraft profile (`IAS` Vs, Vs0, Vne) or `stall_vs_kias`, never from a value the package ships (fix-gateway#697): `test_the_profiles_vs_alone_arms_the_minimum_speed`, `test_the_shipped_defaults_alone_arm_neither_side`, `test_the_owners_vs0_alone_never_sets_the_minimum`, `test_the_profiles_vs_alone_serves_the_floor`, `test_the_shipped_vs_never_serves_the_floor`, `test_the_profiles_vs0_alone_never_serves_the_floor`, and fix-gateway `tests/test_shipped_aux.py` | Supplementary to an independent stall warning (A3), never a replacement. Not caught: a pitot already wrong before the reference wind was first learned, or one drifting slower than 0.1 kt/s (an owner-calibrated `AOA` covers both); a real under-speed is caught late by up to the second source's error, 15 kt; a wind changing faster than the reference follows it, as in a descent through a shear, is that error. While `AP SPD MISCOMPARE` stands, nothing protects the speed but the pilot and A3. At an idle cut, SITL's model dipped to 25.7 kt against a 35.3 kt minimum before ArduPlane's descent built, within 1 kt of that model's stall at about 25 kt; the strip is a known failure of the SITL leg, and the dip on a GA airplane is not measured. That plane is not a GA airplane; the Haz grade rests on the X-Plane strips, and they are narrow. They were flown wings level only (bank within 2.5 deg), so the minimum at n > 1 and NAV's bank floor were not flown. They are one airframe model. No real vane has been flown through the cross-check. With no groundspeed and no owner AOA calibration there is no second source, so `AP SPD MISCOMPARE` stands from every engage: nothing protects the speed, and a caution that is always on teaches the pilot to stop reading it. An owner who writes exactly the shipped `0g` -1 and `Stall` 15.5 reads as unset, and the AOA is not used. Each side is off, and the log says which and why, with no clean stall speed (`stall_vs_kias` or the owner's `IAS` Vs; Vs0, the flapped stall, only raises it) for the minimum and NAV's floor, or no owner `IAS` Vne for the maximum. The profile alone arms the protection, so a wrong profile Vs or Vne is a wrong limit, and the configurator's speed-order check is its only screen. A shipped default is told from the owner's number by comparing each line with the package's own copy of the file: an owner who keeps the package's exact number in a shipped file reads as unset (no limit, logged), and a copy of a shipped file saved outside both the configuration directory and the package counts as the owner's (start-up logs that the package ships no copy of it). IAS mode is not offered yet (`APCAPS`) |
| AP-8 | Altitude bust | M | Maj | The capture late for the airframe's lag; `ALTSEL` changed mid-capture; a frozen `ALT` zeroing the datum offset | The lag-led capture, the target never past `ALTSEL`: `test_vs_to_altsel_captures_without_passing_it`, `test_a_new_altsel_during_the_capture_cancels_it`; the filtered datum offset (fix-gateway `tests/test_inner_loop.py`): `test_the_offset_otherwise_drifts_only_slowly`, `test_the_offset_steps_on_a_baro_change`, `test_a_frozen_alt_cannot_carry_the_target_with_the_airplane`; and its miscompare, `AP MISCOMPARE`: `test_an_altitude_datum_drifted_100_ft_is_ap_miscompare` | The capture's lag is measured per airframe (`capture_lag_s`); only the SR22 is measured |
| AP-9 | Uncommanded engage | M | Maj, provisional (overpowerable servos keep it there) | A replayed request after a restart; the software path that re-closes the clutch relay | AFC9: the line on `APCMD` at start is never acted on (`tests/test_autopilot_adapters.py::test_what_is_on_apcmd_at_start_is_never_replayed`); the line on `ILCMD` at start is never acted on (`tests/test_inner_loop.py::test_what_is_on_ilcmd_at_start_is_not_acted_on`) | No relay close while the switch is held (brief 9.2) is not built (O18) |
| AP-10 | Transient at an automatic release, from out-of-trim | M | Haz until the stick-force step at a release is measured | A standing pitch force from a power or trim change, released by the clutch driver, the master switch, the envelope monitor or, at attitude level, the provider's bounds | Decision D8 ruled (b), out-of-trim sensing (APTRIM1, fix-gateway#740, brief 9.9): the `AP TRIM` caution with `TRIM NOSE UP` or `TRIM NOSE DOWN`, from the pitch effort the inner loop holds, so the pilot trims before a release can bite; it refuses nothing and holds no disconnect: `test_out_of_trim_raises_ap_trim_and_the_autopilot_stays_on`, `test_a_disconnect_is_never_held_by_it`, `test_an_effort_that_goes_old_while_ap_trim_shows_keeps_it_up`, `test_with_no_effort_sensed_there_is_no_ap_trim_and_the_rest_flies` (fix-gateway `tests/plugins/guidance/test_trim.py`) | Not credited until FGCDISC measures the stick-force step on the real servo. The effort comes from the elevator command in the simulators; on an aircraft it is servo current or link strain, not built. Residual (brief 9.9): a release within about 11 to 20 s of a power or trim change, or about 20 s of an engage; a standing effort below the 5 percent limit, never announced; a change made in a sustained turn, announced after the rollout; an inner loop that cannot sense its effort has no `AP TRIM` |
| AP-12 | Autopilot engaged with its monitor lost (brief 7.3) | L | Maj, provided the caution stays up as long as the condition | An attitude or air-data input old or bad; the inner loop's own attitude or datum lost | `AP MISTRACK`, "Monitor lost", for as long as the condition holds, with the autopilot left on and the heartbeat running: `test_a_lost_efis_input_raises_ap_mistrack_and_keeps_the_heartbeat`, `test_the_inner_loops_own_attitude_lost_is_monitor_lost`; `AP` and every mode change refused while an input is lost: `test_a_lost_input_while_engaged_is_said_and_the_autopilot_stays_on` | The pilot is the remaining detection. While the EFIS's attitude is lost, `AP LIMIT` does not run: a hardover then is the pilot's alone to catch, with the `AP MISTRACK` caution up. With `TRACK`, `ALT` or `VS` lost, the response check does not run; with the inner loop's own attitude or datum lost, the attitude comparison does not run |
| AP-13 | Autopilot modes of fix-gateway's legacy `mavlink` plugin (without `inner_loop`): the flight controller's own CRUISE (heading hold), GUIDED (to `WPLAT`/`WPLON`) and AUTOTUNE, commanded from the `MAVREQ*` keys by pyEfis's stock autopilot buttons, with the adjust request steering by the trim keys (`plugins/mavlink/Mav.py` `checkMode`, `setMode`, `sendTrims`) | M | TBD: Cat if the controller's authority is unlimited (App. 1, "Autopilot", malfunction without warning); nothing in the stack limits or watches it | A wrong mode, target or stick input flown by the controller with no check in the stack; the plugin ships off (`MAVLINK: false`), but loading it for its attitude and GPS data enables the mode path | none | None of the guidance computer's monitors, engagement annunciation or disconnect warning applies (`doc/autopilot_keys.md`: with the MAVLink plugin and no guidance plugin there is no autopilot annunciation), and the path is not held to simulators as `connections/guidance.yaml` holds the guidance computer. The controller's own failsafes are drone actions (brief 9.5). Whether it is retired is TRIMDRV1's (O22) |
| AP-14 | NAV armed and waiting on a path it is not closing | M | Haz (provisional). App. 1 has no mode-annunciation row; graded as AP-4's misleading cue, and raised to Hazardous because the case found leaves a missed approach's protected airspace, near terrain, under missed-approach workload | Pressed away from its path, NAV arms and captures only within reach of the path, closing (fix-gateway `plugins/guidance/computer.py`, `_nav_request` and `_nav_laws`). Nothing limits the wait and nothing is said, while `GPS` in white tells the pilot it will capture (AC 25.1329-1C 44.c(1): an armed mode conveys "what it will be doing"; 63.c(2): an armed LNAV engages "at a point where the lateral flight path can be smoothly acquired"). In LVL, or ROL wings level, the airplane does not turn toward the path, so it never closes. Found on the X-Plane bench (the going-missed study, pyEfis#1120, section 3.2): at KTRI RNAV (GPS) RWY 9, Fly the missed starts the direct leg's coded turn where the airplane is at the press; NAV pressed 54 s later armed and never captured, and the airplane flew straight on, 8.4 nm past the MAP after 3 min. A second NAV press disarms it, logged and not said (`_nav_request`) | none | Not built: the study drafts the message on `APMSG` after a stated time, and keeping NAV coupled through the MAP's suspend, which removes the missed-approach case (O23). The pilot's cross-check of the CDI and the map is the only detection today, and the case found shows it is not reliable there |

#### 3.2.5 The requirement trace for the autopilot and trim rows

`autopilot_trim_trace.md` traces each requirement the FAA's published material states for an autopilot or a trim
system to the design feature that answers it and the test that shows it. Each row above names its rows there (that
record's section 6 gives the same list from the other side):

- AP-1: RA-4, RA-29.
- AP-1u: RA-4, RA-6.
- AP-2: RA-9, RA-10, RA-11, RA-14, RA-15, RA-16, RA-25, RA-30, RA-31.
- AP-3: RA-1, RA-2, RA-3, RA-8.
- AP-4: RA-5.
- AP-5: RA-5, RA-16.
- AP-6: RA-19.
- AP-7: RA-27, RA-28.
- AP-8: RA-11, RA-12, RA-13, RA-31, RA-32.
- AP-9: RA-18, RA-20.
- AP-10: RA-7, RT-7, RT-8, RT-9, RT-10.
- AP-12: RA-14, RA-25.
- AP-13: RA-1, RA-4, RA-5, RA-9, RA-10, RA-14.
- TRIM-1: RT-2.
- TRIM-2: RT-1, RT-4, RT-5, RT-6, RT-12.

### 3.3 fix-gateway: the data path

fix-gateway's failures appear in the pyEfis rows as their mechanisms. These rows name them at the
source, so a gateway change can find its row.

| ID | Failure | Effect at the display | Sev. | Mitigation today | Open |
|---|---|---|---|---|---|
| GW-1 | Process crash or orderly close | All PFD functions lost and flagged (PFD-1, 3, 5, 7) | Cat (met only by A2) | Client marks all keys failed on a clean close | Covered by the A1 standby scope |
| GW-2 | Hang, deadlock or socket error | All PFD values frozen and shown valid (PFD-2, 4, 6, 8) | Cat | Client watchdog marks every key failed after 2 s of silence (H1); every displayed key has a time-to-live (H2) | The watchdog runs on the display's GUI thread, so it does not cover a hung display (section 3.1.1, O8) |
| GW-3 | Two sources write one key. **Two-lane mechanism (added 2026-12-11):** one lane's value reaches the other lane over CAN-FIX under a key that lane displays as its own. The CAN-FIX input map has no filter on the sending node, so with the default `canfix/map.yaml` a lane that puts its `PITCH` on the bus becomes a second writer of the other lane's `PITCH` | Value alternates between sources, each flagged valid; in the two-lane case the PFD shows the other lane's attitude as its own | Cat for attitude, by PFD-2 | A5 (configuration rule only). For a two-lane panel, the shipped example's lane-tagged rule (fix-gateway `src/fixgw/config/canfix/two_lane_map.yaml`, header): no lane ingests a primary flight value from the bus, no lane transmits one under its CAN-FIX parameter id, and a value shared for comparison travels only under a lane-tagged key no lane displays as its own. Tested by fix-gateway#227 (CERT13a), `tests/integration/test_two_lanes.py`: `test_cross_lane_attitude_is_not_ingested` (lane 2 sends its `PITCH` as owner; lane 1's `PITCH` holds its own value for 3 s; the same test on `map.yaml` is a strict expected failure, so the mechanism is shown, not assumed) and `test_two_lane_map_is_map_minus_own_source_inputs` (the example takes none of `PITCH`, `ROLL`, `IAS`, `ALT`, `TAS`, `VS`, `ALAT`, `ROT`, `AOA` from the bus and sends none) | Source selection is a roadmap item; no interlock (O5). The two-lane credit covers the shipped example only: a two-lane panel built on `map.yaml` or a hand-edited map has the mechanism, and nothing detects it. Only `PITCH` is exercised live; the other keys rest on the map check. `HEAD` stays on the bus by design (one sender, the puck); a lane with its own heading source that sends it is a configuration rule, untested. The lane-tagged keys do not exist yet (brief L3), so no lane shares a value for comparison today. The missing node filter is fix-gateway `doc/pfd_path_requirements.md` G2. **Stratux (G10):** the shipped `connections/stratux.yaml` sets `source: ""`, so once the plugin is loaded it writes `PITCH`, `ROLL`, `HEAD` and `ALT`, clean, from any sender on the network; the plugin is off by default, and FIXGW-STRATUX-003 states the filter without endorsing the empty default |
| GW-4 | Computed key from bad inputs | Derived value wrong but valid | as PFD-14; the wind as PFD-16 | none with an ID | The computed keys have no requirement IDs (O4); the primary flight path's are in fix-gateway `doc/pfd_path_requirements.md`, which leaves `compute` out |
| GW-5 | Pitch offset `PITCHSET` set wrong | Attitude biased by the offset, at most 10 deg, shown valid (PFD-2) | Cat, by PFD-2 | H6: no knob writes the offset; the key's range is -10 to +10 deg and `rpi_bno055` clamps what it applies to the same bound; the offset is held (`tol: 0`) and persisted; `rpi_bno055` applies none while the key is old, bad or failed, or holds a value that is not a finite number (fix-gateway#533; before it, a NaN passed both clamps and was applied as the full +10 deg, GW-7). H7: pyEfis writes `PITCHSET` only from the system menu's Setup page (`src/pyefis/pitch_offset.py`, its one core write path in core_modules.yaml; the write audit fails on any other), never from a knob, a button or a binding. The pilot steps a pending value by 0.1 deg and nothing is written until Confirm. Close, a tap outside, the idle timeout and Back each discard it. Confirm is refused outside the bound, and while the key is missing, bad or failed, because a write carries the item's flags; a key that holds a value that is not a finite number shows the entry unavailable, as a failed key does, and an open page refuses every button (pyEfis#856). After the write, the page asks the gateway for the key and shows the reply, so a clamp or a refused write is visible; no reply within 2 s shows as not confirmed | The offset is set from the pyEfis system menu (PSET2), in flight or on the ground by the project owner's ruling (2026-12-06), or by the key's initial value in the gateway configuration. A wrong value confirmed on the menu is applied at once; the menu page shows it, but nothing on the PFD does, so an offset set wrong within the bound is caught only by the standby cross-check (A1, O10). An offset that goes old, bad or failed, or is written as a value that is not a finite number, is dropped, so the displayed pitch steps by up to 10 deg with valid flags. A non-finite value reaches the key only from netfix `@w`, a `state_persist` restore of a stored NaN, or the initial value in the gateway configuration; the menu steps a number and cannot write one. For about 2 s after a gateway start, a restart in flight included, until `state_persist` restores it, the initial value applies. Only `rpi_bno055` applies the offset: with any other attitude source the menu sets a value that moves nothing, and the page cannot tell the pilot which case applies. A value set while the source ignores it is still held and persisted, and applies at once, with valid flags, when `rpi_bno055` later becomes the source, including on the gateway update that makes `rpi_bno055` start (fix-gateway#486). After any change of attitude source or gateway update, check level attitude on the ground against the standby (A1) before flight. The severity was re-assessed for the bound by Safety and Compliance (2026-12-09) and stays Cat: a 10 deg bias is wider than the pitch band of normal flight, so a pilot who flies the displayed attitude in IMC holds about 10 deg nose-down (roughly 1700 ft/min at 100 kt, terrain on an approach) or 10 deg nose-up (airspeed decays toward a stall), with altimeter and VSI disagreeing with the PFD; a narrower bound is the project owner's choice |
| GW-7 | A float key, or one of its aux values (a limit), is written a value that is not a finite number: NaN or either infinity. Before fix-gateway#645, `_store` coerced with `float()`, which accepts the text `nan` and `inf`, then bounded the value by comparison. A NaN failed every comparison, so it was stored as NaN with its flags clean; an infinity was clamped to the bound on a bounded key and kept on an unbounded one; `set_aux_value` did the same to a limit. Paths in: netfix `@w` and the value sentence, a `state_persist` restore of a stored NaN, an initial value in the configuration, and any plugin that does not filter its source (`dronecan`, `avionicsduino` and `fgfs` filter; the rest are not surveyed) | Unmitigated, as on `dev` before 2026-12-21: every consumer that tests the value against a threshold gets false, and the value carries valid flags. pyEfis gauges draw no warn or alarm colour (`instruments/gauges/abstract.py`, `setColors`). fix-gateway `annunciate` raises no low or high annunciation, and clears one already raised, because its deadband hold tests false too; a NaN limit never alarms again. On `PITCHSET`, `rpi_bno055` applied the NaN as the full +10 deg (GW-5), and the pyEfis pitch-offset entry raised on it and the process aborted, which takes every instrument on that display off the glass until it restarts (PFD-1, PFD-3, PFD-5, PFD-7). The other consumers were surveyed on 2026-12-20 (`nan_float_key_survey.md`, sections 3 to 5). On the PFD, a NaN `PITCH` makes the attitude indicator fill with sky or hold the last pitch, and stop showing bank, with valid flags and no unusual-attitude chevrons; a NaN `IAS`, `ALT` or `HEAD` aborts the pyEfis process, and a restart aborts again while the gateway holds the value, on every display that shows a PFD at once. An engine or fuel alarm already showing is cleared, on the gauge and in `annunciate`. A NaN `NAVSRC` stops the CAS cycle, and `state_persist` restores it at every boot | Cat, by the worst unmitigated consumer: the misleading attitude (PFD-2) and the loss of every PFD display at once, leaving only the standby (PFD-1, A2), both run (`nan_float_key_survey.md`); GW-5 before its fix. On an engine or fuel key, a missed exceedance or a wrong fuel figure: Haz, as EMS-2. Re-assessed 2026-12-27 against fix-gateway#645 and pyEfis#955 and held at Cat: the two layers lower the likelihood, not what an unguarded NaN does. Likelihood is not scored. Since fix-gateway#645 no writer path stores a non-finite value, so a misleading or common-cause effect needs the database rule bypassed and the display's own guard missing as well. The survey of which source plugins can emit a non-finite value is still open; with the rule in place it would rate how often a key reads bad, not how often a consumer is misled | Two layers, in two processes. (1) fix-gateway#645 (merged 52fe8bb5, 2026-12-21): `_store` and `set_aux_value` refuse a NaN or an infinity on a float key or any of its aux values, bounded or not, from every writer. The key keeps its last finite value and its time stamp, so it also goes old after its time-to-live, and reads bad (`_refuse`, `_refuse_aux`, `_bad_now`) until a finite value of that value, or of that aux, is written; clearing bad by hand does not end it, and a writer's own bad survives the finite write. The write still fires the callbacks, one log line marks each episode, and it is not a raise, so no plugin thread stops on it. `annunciate` keeps an alarm already raised and alarms on the kept limit. `bool`, `int` and `str` keys are unchanged. (2) pyEfis#955: every widget treats a NaN as failed and draws its own fail look, at build and live, the next finite value clears it, and a knob step from one writes nothing; no widget aborts on one. An infinity never reaches a widget: the FIX client library (`pyavtools.fix`, upstream) clamps every value to the key's bound first, so only the gateway rule covers infinities. pyEfis#952: a gauge shows the database's bad flag where a NaN showed no alarm. For `PITCHSET`, also fix-gateway#533 (`rpi_bno055` applies no non-finite offset, GW-5, H6) and pyEfis#856. Tests in H8 | With both on `dev`, a non-finite write reaches no consumer as a number, and O16 is closed. Left: (a) the key shows its last finite value flagged bad, and on a key with a time-to-live of 0, such as `PITCHSET`, it stays so until a finite write. A consumer that ignores the bad flag shows or uses that stale value as good: the general bad-flag mechanism, not one particular to NaN. pyEfis gauges (pyEfis#952) and the inner loop's altitude datum (it is not fed a bad `ALT`, `inner_loop.py`) honour it; the other gateway consumers in survey section 5 were not re-checked for it. (b) A value a plugin reads or computes and uses without writing it to a key is outside the database rule; not surveyed plugin by plugin. (c) If a non-finite value ever reached pyEfis other than through this gateway (another FIX server, or a gateway from before the rule): a NaN on the HSI's TO/FROM, nav type, bearing source or ADF frequency reads as unknown and `TurnCoordinator_Tape` keeps its last value, none with a fail look, and an annunciator value lamp lights on a NaN; an infinity is clamped to the key's bound by the client library and drawn valid, so a `PITCH` of -inf shows -90 deg and an `IAS` of +inf the top of the scale. Through this gateway neither can reach them. Their look is the project owner's. (d) A NaN `min` or `max` in a key's own configuration turns that clamp off with no log, so a write beyond the intended bound reads with clean flags; config-only, a load-time check would close it, not yet proposed. (e) Likelihood unscored, the source-plugin survey open (severity column) |

### 3.4 CAN-FIX, makerplane-data and the configurator

| ID | Failure | Effect | Sev. | Mitigation today | Open |
|---|---|---|---|---|---|
| CAN-1 | Node or bus loss | EMS-1, PFD-7 | as those rows | CAN hardware CRC; node data flags; CFX-COM-008 (node sends a self-identifying frame at least every 2 s; a "should"), CFX-ELE-001, CFX-ELE-002, CFX-ELE-003 (supply range, reverse polarity) | CFX-COM-008 binds the node to send, not the receiver to notice silence: nothing requires fix-gateway's CAN-FIX plugin to flag a node that stops (O6) |
| CAN-2 | Corrupted or wrong-unit frame accepted | EMS-2, PFD-8 | as those rows | CAN hardware CRC; CFX-COM-005 (no data type or unit substitution); CFX-COM-001 (mandatory node messages, sub-items .1 to .6) | CFX-COM-005 is a sender obligation; no receiver-side range or unit check is specified (O6) |
| PKG-1 | Corrupted or tampered pack | TER-2, NAV-2 | as those rows | Ed25519 manifest, verify before trust, per-pack sha256, atomic swap | none |
| PKG-2 | Older valid manifest replayed | DAT-2, TER-2 | Maj | The updater refuses a signed manifest older than its cache (H3) | |
| PKG-3 | Source data wrong at ingest | TER-2, NAV-2 | as those rows | `schema_guard`, publish gate, pack reports bound into the manifest | Data quality requirements per kind (O7) |
| CFG-1 | Wrong V-speeds or engine limits saved | PFD-6, EMS-2 | Haz to Cat | The configurator server rejects an out-of-order or out-of-range profile (H4) | The profile reaches the aircraft by a manual install; the human check against the POH leaves no record (tool inventory, row C1) |
| CFG-2 | Screen config makes a gauge editable | The gauge writes the value it displays: a knob or touch edit sets `VS` or an engine value to the dialled number and sends it to the gateway, shown valid until the source next writes (PFD-10, EMS-2). pyEfis becomes a second writer of a sensed key (A5) | as those rows | No shipped config makes a sensed gauge editable. The write audit fails on a VS readout given an `encoder_order` (`tests/safety/test_core_writes.py`) | The rule holds by config, not by code: `gauges/abstract.py` defaults a gauge's `encoder_set_key` to its own `dbkey`, and `encoder_order` or `touch_edit` makes it an editor. The audit covers the shipped configs only, not an installer's own |

### 3.5 Fixes cited in the rows

Each was a known path to a misleading or wrong cell in the first edition. Each is merged to its
repository's `dev` branch with tests; this document does not say which release carries it.

| Ref | What was wrong | Fix | Test evidence |
|---|---|---|---|
| H1 | A gateway that hung with its socket open left the last attitude and air data on the glass, shown valid | pyEfis#411: a client watchdog marks every key failed after 2 s of silence; red XXX | `tests/test_fix_watchdog.py` against the real client and a fake gateway; on the Beelink bench a stopped gateway went red XXX within 2 s |
| H2 | Three displayed keys (`TIMEL`, `EGTMAX1`, `CHTMAX1`) had a time-to-live of 0, so they never went old | fix-gateway#140: time-to-live 2000 ms on those keys, plus a test over every key pyEfis displays | Unit test; fails on the previous `dev` for exactly those keys |
| H3 | The device updater accepted an older, validly signed manifest, so expired data could be shown as current | makerplane-data#167: refuse a manifest older than the cache | Unit tests that fail on the previous `dev`; replay refused on the Pi 5 bench with the production key |
| H4 | The configurator saved an aircraft profile with V-speeds or bands out of order | makerplane-data#168: server-side validation, one rule per test | 18 tests; 15 fail against the previous checks |
| H5 | A hung GUI thread froze every PFD value with valid flags, and the client watchdog could not trip because it runs on that thread (section 3.1.1) | pyEfis#765 (CERT12d): a supervisor process kills pyEfis 3 s after the last GUI-thread kick (a 250 ms timer on that thread), so the service manager restarts it; startup grace, loop guard, pilot override and the `FREEZE MONITOR OFF` cue (FMON-1, FMON-2) | `tests/test_frame_monitor.py` blocks the GUI thread of a real pyEfis-on-Qt process with the real supervisor; each safeguard has a mutation that fails its test. On the bench Pi 5 a GUI-thread-only hang froze `dev`'s glass with valid flags for 10 s, and the branch was killed 3.00 s after the last kick and back on the PFD 7.5 s later (the gap observed through debugfs, not photographed) (`docs/evidence/cert12d_freeze_monitor/`) |
| H6 | A pitch offset set on the baro knob, without the push, reached `PITCH` with valid flags, up to 180 deg, and was applied whatever its flags (GW-5). **Added 2026-12-13:** a `PITCHSET` that was not a number passed the database's clamp with clean flags, and `rpi_bno055`'s clamp made it the full +10 deg, applied to `PITCH` with valid flags (GW-5, GW-7) | fix-gateway PSET1 (billmallard/fix-gateway#448): the shipped baro connection and its two example templates write no `PITCHSET`; the key's range is -10 to +10 deg, `tol: 0`, restored by `state_persist`; `rpi_bno055` clamps the applied offset to 10 deg and applies none while the key is old, bad or failed. fix-gateway#533: nor while it is not a finite number, with one warning in the log | `tests/plugins/rpi_bno055/test_rpi_bno055.py` runs the real plugin loop against the shipped database with the sensor stubbed, and `tests/plugins/rpi_rotary_encoder/test_rpi_rotary_encoder.py` drives the shipped connection; 10 assertions fail on the previous `dev`. For #533, `test_an_offset_that_is_not_a_number_is_not_applied`, for `nan` and `-nan`, writes the text through `database.plugin_write` (netfix's `@w` path) and a NaN round-tripped through JSON (what `state_persist` restores) and runs the real plugin loop: 2 fail on `dev` e8020339 (`assert 10.0 == 0`) and pass on #533, run on both sides by Safety and Compliance. Not run on a BNO055 or an encoder |
| H7 | Once the offset left the knob, only the gateway's initial value set it, and `rpi_bno055` truncated the offset to whole degrees, so a fractional setting moved `PITCH` by less than it showed (GW-5) | pyEfis PSET2 (pyEfis#761): the system menu's Setup page sets `PITCHSET` in 0.1 deg steps, writes once on Confirm inside +/-10 deg, discards on every way out, refuses a missing, bad or failed key, and shows the gateway's read-back. `PITCHSET` leaves the sensed and computed class for the pilot-set class, with `pitch_offset.py` as its one core write path. fix-gateway#486: pyEfis is the key's one registered writer, `rpi_bno055` applies the value as held, and `rpi_bno055` starts again: since the plugin base gained its `loop_body()` template it had failed to start on every install, so no offset reached `PITCH` anywhere | `tests/test_pitch_offset_menu.py` (24 tests, against the menu and the pyavtools item, with a simulated gateway reply) and the updated `tests/test_system_menu.py`; the write audit (`tests/safety`) with `PITCHSET` pilot-set; `tools/check_fix_writers.py` fails at fix-gateway `dev` and passes at #486; fix-gateway `tests/plugins/rpi_bno055/test_rpi_bno055.py::test_a_fractional_offset_is_applied_whole` and `::test_the_plugin_starts_and_stops` fail on the previous `dev`. A private Beelink session ran the real plugin on a level stand-in sensor: a confirmed +5.0 deg moved `PITCH` to 5.0 and survived a restart of pyEfis and the gateway (`docs/images/aer7731_pset2/`). Not run on a BNO055 |
| H8 | A NaN written to any float key was stored with clean flags and an infinity clamped to a good-looking bound, so every threshold test passed it: alarms cleared or never raised, a NaN limit silenced, and a NaN on `IAS`, `ALT` or `HEAD` aborted every pyEfis display at once, again on restart (GW-7) | fix-gateway#645: a non-finite value or aux value on a float key is not stored; the key keeps its last finite value and reads bad until a finite write. pyEfis#955: a non-finite value shows as failed in every widget, which never aborts on one. pyEfis#952: the gauge shows that bad flag | fix-gateway `tests/test_nonfinite_values.py`, 62 tests over each writer path, `annunciate` and the clear rule: 57 fail on the commit before the merge (904f5b1a) and all 62 pass on the merge 52fe8bb5 and on `dev` 619be32a, run on both sides by Safety and Compliance. pyEfis `tests/safety/test_nan_display.py`, `test_nan_readers.py` and `tests/instruments/gauges/test_nonfinite_bad.py`: 69 pass on `dev` ca53c528, run by Safety and Compliance; their failures on the earlier `dev` are as reported on pyEfis#955, not re-run. `tests/safety/test_nan_sweep.py` builds every registry instrument on NaN and on +inf. Independently, QA ran its own harness, none of the authors' tests, on both sides of each change (fix-gateway 904f5b1a against `dev` 619be32a, pyEfis 7bab7ab2 against `dev` 194a07c1): 11 gateway entry-point tests (netfix `@w`, the value sentence and an aux limit over TCP, plugin writes, `state_persist` restore and round trip, `initial:`, an init file, `annunciate` on a held alarm and on a non-finite limit) fail 11 on the base and pass 11 on `dev`; 23 survey widgets, each in its own process, abort on 7 and draw no fail look on the rest on the base, and on `dev` all 23 survive and match their own fail frame pixel for pixel; end to end, a real gateway and pyEfis client with a NaN written over netfix abort the display with both on the base and show the key bad with either fix. Not run on a bench with NANKEY1 in the gateway |

## 4. What this assessment says

1. **The Catastrophic cells are all M cells, plus one L cell that only the standby can lower.**
   Every M cell on the primary path rests on the data flags being set. H1 and H2 closed two
   known paths by which they were not. A third known path, a hung display (section 3.1.1), is
   closed by H5 except while the freeze monitor is off, which the display shows (FMON-2, O8). That path, and any path nobody has found yet, is
   detected only by the pilot's cross-check against the standby (O2).
2. **The standby is load-bearing.** It is the only thing that lowers the attitude L cell, and the
   only cross-check for an M cell the stack fails to flag. That is why A1 and A2 exist. It is not
   a cross-check for a blocked pitot or static port, which it shares (ADS-1). For that failure,
   the protection is the airframe's heated pitot and alternate static source, and the only
   in-stack detection would be a GPS comparison that does not exist yet (O9).
3. **The instrument specs are a real mitigation record.** Every primary instrument has an
   annunciation requirement (AI-ANN-001, AL-ANN-001, AS-ANN-001, HDG-ANN-001, VSI-ANN-001,
   VSI-ANN-002, TC-ANN-001, HSI-ANN-001, HSI-ANN-002, HSI-ANN-003), each with tests. They take a
   value off "valid, without warning", but only once the flag reaches them, and what they leave
   depends on the flag. Under `fail` or `old` the value is removed: an L. Under `bad` the
   airspeed, altitude and VS readouts stay on the glass in amber: an annunciated suspect display,
   not an L (AS-ANN-001, AL-ANN-001, VSI-ANN-001 and VSI-ANN-002, cited by PFD-3, PFD-4, PFD-5,
   PFD-6, PFD-9 and PFD-10).
   That is not an M either, because it carries a warning. The argument holds only while sources
   use `fail` for data they know is invalid (A8).

## 5. Open items

| # | Open item | Rows | Owner, path |
|---|---|---|---|
| O1 | **Closed 2026-11-08.** The standby's scope is attitude, airspeed and altitude (A1, A6); the user documentation carries it | PFD-1, PFD-3, PFD-5, GW-1 | Done |
| O2 | No comparator between pyEfis and the standby; detection of an unflagged M rests on the pilot | PFD-2 | Not proposed now |
| O3 | **Closed 2026-11-21 (edition 5).** PFD-9 to PFD-15 are graded against AC 23.1309-1E Appendix 1; where App. 1 has no row (wind, TAS, trend, altitude alerting) the cell says so | PFD-9 to PFD-15 | Done |
| O4 | **Narrowed 2026-12-31 (fix-gateway#870).** The gateway's primary flight path, from the database through the Net-FIX server and the source plugins of `PITCH`, `ROLL`, `HEAD`, `IAS`, `TAS`, `ALT`, `BARO`, `VS`, `ALAT` and `ROT`, has requirement IDs, each proved by the tests that cite it (fix-gateway `doc/pfd_path_requirements.md`); `rpi_bmp085` is on the path with none. Still open: functions with no requirement IDs: engine widgets, moving map, data annunciation, flight-plan engine, fix-gateway's computed keys (GW-4) and the rest of fix-gateway; and no requirement for the airspeed trend under a bad input | EMS-1, EMS-2, NAV-2, MAP-1, DAT-1, DAT-2, GW-4, PFD-14 | Owners of each spec |
| O5 | No interlock against two sources on one key. **Narrowed 2026-12-11 (CERT13a), for the cross-lane case only:** the shipped two-lane example ingests no primary flight value from the bus, and a test shows it (GW-3). Still open: any interlock at all, a two-lane panel on any other map, and the lane-tagged keys themselves (brief L3) | GW-3 | Source selection on the fix-gateway roadmap; lane-tagged keys with the comparator (L3) |
| O6 | CAN-FIX requirements bind senders only: nothing specifies that a receiver flags a silent node or an out-of-range frame | CAN-1, CAN-2 | fix-gateway CAN-FIX plugin |
| O7 | No data quality requirements per pack kind (accuracy, resolution, completeness, timeliness) | TER-2, PKG-3 | makerplane-data check catalogue |
| O8 | **Narrowed 2026-12-06 (CERT12d, H5; reviewed by Safety and Compliance on pyEfis#765).** The freeze monitor kills pyEfis 3 s after the last GUI-thread kick (the project owner's N) and is shown off when it is not running (FMON-1, FMON-2). As first written: a hung GUI thread freezes every PFD value with valid flags, and the client watchdog cannot trip because it runs on that thread (section 3.1.1). Candidate remedy: a frame-liveness check off the GUI thread, for example a separate thread or a service-manager watchdog fed from the paint loop, that blanks or flags the display after N seconds without a repaint. N is a safety-cue threshold and is the project owner's decision. The assumption once held here, that the primary-flight code is separate from the rest, was entered in edition 6 as A9, when the core checks had no exceptions left; it separates code only and does not narrow this item | PFD-2, PFD-4, PFD-6, PFD-8, GW-2 | pyEfis maintainers, with Safety and Compliance |
| O9 | A blocked pitot or static port, shared with the standby, gives both the same wrong air data with valid flags (section 3.1.2). Candidate cue: a GPS plausibility check, `GPS_ELLIPSOID_ALT` against `ALT` and `GS` against `IAS`. Its thresholds and presentation are safety-cue choices and are the project owner's decision | ADS-1, PFD-4, PFD-6, PFD-10 | pyEfis maintainers, with Safety and Compliance |
| O10 | **Narrowed again 2026-12-10 (PSET2, H7).** The pilot sets the offset from the system menu: stepped, confirmed, written once and read back, with pyEfis its one writer. Still open, as below: no PFD cue (left out of PSET2 by the project owner's ruling, "rarely seen"), and only `rpi_bno055` applies the offset. **Narrowed 2026-12-09 (PSET1, H6; the project owner's ruling of 2026-12-06).** The offset is off the baro knob, bounded to -10 to +10 deg, held and persisted, and not applied while invalid. Still open: a non-zero offset is shown on no PFD, so an offset set wrong within the bound biases `PITCH` with valid flags and only the standby cross-check catches it (A1). A PFD cue for a non-zero offset was a candidate and was not chosen; it is a safety-cue choice and the project owner's. As first written: a pitch offset set on a gateway encoder biases `PITCH` with valid flags, and the same knob sets `BARO` when pushed (GW-5) | GW-5, PFD-2, MNU-1 | fix-gateway and pyEfis maintainers, with Safety and Compliance |
| O11 | **Narrowed 2026-11-23 (CAS4).** Warnings and cautions now sound a tone on every display host with an audio output (brief section 7; CASW-AUR-001), so the second sense no longer rests on where the window is placed. The visual condition stands for reading the message. The window is on its own screen or absent on the benches and the shipped panel, by the project owner's ruling that placement is the builder's, so the placement condition is restated around the marker: a `cas_marker` or `cas_window`, and any warning or caution `annunciator` lamp, in the primary field of view of every screen the pilot flies from (Safety and Compliance review of CAS3). It is discharged as a stated **installation requirement on the builder, not a pyEfis check** (project owner's ruling, 2026-11-23): wiki *Designing Your Panel*, section **Installation requirement: crew alerts in your primary field of view**; `cas_widget_spec.md` §7; `annunciator_widget_spec.md` §8; basis in `avionics_reference.md` §14.5. Still open: (a) a display host with no audio output (the Pi 5 bench today: its monitor has no speakers) stays one sense, and so, by design since DSP1, does every display that is not the aircraft's aural host for its own local alerts (`GATEWAY LINK LOST`, `CAS FAIL`; CAS-1); (b) loss of the tone is not annunciated (CAS-8): a missing device or adapter is logged, but a muted mixer or a pulled cable is not detected by pyEfis. **Narrowed 2026-12-06 (CASCHIME1, project owner's decision on pyEfis#759):** the aural host plays a power-up chime through the alert path at the alert level (CASW-AUR-007), so the whole audio chain is proven by ear at each start, and the pilot hearing it is the check. Still open: a loss after power-up, and a local `AURAL FAIL` advisory, which would cover only the logged cases; (c) `HDG FAIL` and `NAV FAIL` should rise above caution when that source is coupled to the autopilot on an approach (phase-of-flight re-levelling, R2), which the first slice leaves out | CAS-1, CAS-2, CAS-8 | pyEfis maintainers, with Safety and Compliance; the project owner for the tone sounds and for audio hardware |
| O12 | The RAIM2 predictor (fix-gateway #270) is **more optimistic than the FAA's SAPT**, the misleading direction for NAV-8. It implements the published DO-208 baseline (TSO-C129, sigma 33.3 m, Pfa 1/15000, Pmd 1e-3, 5 deg mask). On SAPT's archived NPA outage grids (Wayback Machine, 10 dates 2016-2025) it predicts far fewer outages. At KSMX on 2024-12-18, SAPT lists 88 outage minutes and RAIM2 lists none under every input SAPT plausibly used: each almanac of that week, the NANUs read four ways, a 5 or 2 deg mask, either receiver standard. Removing one healthy satellite (PRN 17) recovers 60 of the 88 minutes there, but no published notice removes it, and across CONUS on five dates the most helpful satellite differs by date (PRN 14 or 17, 6, 30, 30 or 7, 3) and none recovers more than half of SAPT's minutes. So a missing input does not explain the gap; SAPT is systematically more conservative by a route not yet identified. Switching the golden reference does not close this item. It closes when the gap is explained: by a live SAPT query with recorded inputs (BACKLOG RAIM2b), or by SAPT's algorithm description. Until then RAIM3 and RAIM4 present the prediction as advisory only, as brief 3.3.2 already requires | NAV-8 | fix-gateway maintainers (RAIM2b), with Safety and Compliance |
| O13 | The RAIM2 predictor **misses 4 of the 1655 AUGUR outages** in its golden tests (fix-gateway #270, `tests/raim/test_raim_golden_augur.py`), each the misleading direction for NAV-8. All four are at a 10 deg mask on 2026-11-23 and 11-24: EDFY 04:35Z and 04:31Z, and LTCC 07:04Z and 07:00Z. In each, one satellite (PRN 26 at EDFY, PRN 27 at LTCC) culminates 0.2 to 0.4 deg above the mask. RAIM2 uses it, as the mask is defined, and AUGUR does not, so RAIM2 predicts fault detection available for 5 to 16 min while AUGUR predicts an outage. AUGUR does not publish its elevation convention. A uniform mask margin was tried (project owner's condition, 2026-12-01): 0.25 deg closes all four but raises the minutes RAIM2 over-warns in that case by 51% and drops edge agreement within one minute from 170 to 153 of 235 outages; 0.5 deg raises over-warning by 116% and drops edge agreement to 100. Both break the over-warning cap the same tests pin, so the library keeps the mask as defined, and the tests pin the four as known misses: a new miss fails, and so does one of these disappearing. It closes when a mask rule is found that catches these without breaking the cap, or when AUGUR's convention is known. Until then, as for O12, RAIM3 and RAIM4 present the prediction as advisory only | NAV-8 | fix-gateway maintainers, with Safety and Compliance |
| O14 | The flight-plan engine's integrity gate compares HFOM, an accuracy figure, with the HAL, so it raises `LOI` later than a protection-level check would, and with no input it leaves `FPLINTEG` true after one message (NAV-9, NAV-10). It closes when the gate reads a protection level and a source that reports none is annunciated as integrity unmonitored for as long as it is selected (HPL1, fix-gateway#317) | NAV-8, NAV-9, NAV-10 | AVIONICS (HPL1), with Safety and Compliance |
| O15 | **Closed 2026-12-21 (fix-gateway#652).** The project owner chose the receiver's height. fix-gateway's `mavlink` now writes `TALT` from `GPS_RAW_INT.alt` and never from `GLOBAL_POSITION_INT.alt`. It is `bad` in a 2-D fix, and with no fix it is not written and the last value is marked `bad` at once. `tests/plugins/mavlink/test_mavlink.py::test_talt_is_the_receivers_height_not_the_autopilots_estimate` holds `TALT` against the estimate moving, in either message order, and `::test_talt_goes_bad_without_a_3d_fix` holds the fix rule; both fail with the plugin before #652. The `writers.yaml` `TALT` `mavlink` datum cell declares `GPS_RAW_INT.alt` and names the estimate as never used. What stays open moves to TER-3's residual: no vertical-accuracy gate, and an ellipsoid height sent as MSL. As first written: with fix-gateway's `mavlink` as the position source, `TALT` is the autopilot's height estimate (`GLOBAL_POSITION_INT.alt`), which is barometric in ArduPilot's default configuration, so cold air or a pressure change in flight can make it read high: terrain drawn lower than it is on the SVS and the map's caution bands, with valid flags (TER-3). Not measured. `writers.yaml` declares that datum as `msl` without saying the height may be barometric. Candidates: take `TALT` from the receiver's own MSL height (`GPS_RAW_INT.alt`), or declare the datum honestly and say in the installation guidance that the autopilot's height source must be GPS | TER-3 | Done |
| O16 | **Closed 2026-12-27 (fix-gateway#645, pyEfis#955, pyEfis#952; H8).** A float key could hold a value that is not a finite number with clean flags, and every threshold consumer then evaluated false (GW-7). Each closing condition is met on `dev`: the database rule refuses a non-finite value or limit and flags the key bad; the clear rule is written (`doc/database.rst`, "Non-finite values") and tested; a test per writer path (netfix `@w` and value sentence, a `state_persist` restore, a plugin write, an init file) fails before the rule; a NaN limit is refused at the database, so it silences nothing; a pyEfis gauge test shows the bad flag where a NaN showed no alarm; and pyEfis no longer aborts on a non-finite value from any source. What remains is GW-7's residual, not an open item: a stale value flagged bad read by a consumer that ignores flags, four readouts and the annunciator lamps with no fail look, and the source-plugin survey | GW-7, GW-5, EMS-2 | Done |
| O17 | **Closed 2026-12-20 (fix-gateway#609).** While the wind's validity gate is closed (a turn, a slip, low speed, and 5 s after), fix-gateway writes the in-turn wind under `bad`: the moving map draws that phantom wind as a grey number, and a consumer that ignores `bad` reads it as wind. **Decided 2026-12-17 (Safety and Compliance):** hold the last wind computed with the gate open and no input flagged, still under `bad`; drop the held value when an input fails; with no held value (from start, or after a failure), write as today. A failed input keeps 0.0 under `fail`. Built as decided: fix-gateway#609 is on `dev`, and its `test_wind_triangle_shipped_config.py` flies a turn and holds the wind from before it, drops the hold on a failed input, writes the computed value under `bad` with nothing held, and never holds a wind from a bad input. Its own residual, which stays in PFD-16, for any consumer of the held value: in a long orbit or a spiral descent the held wind goes stale, still flagged `bad` | PFD-16 | Done |
| O18 | The autopilot's hardware layers are not built: the clutch driver that drops clutch power when the guidance computer's heartbeat (`APHBEAT`) or the inner loop's command stream stops, the engaged state from clutch power, the stick disconnect switch, the master switch and its preflight test, and servos a pilot can overpower (fix-gateway `doc/flight_guidance.md` sections 9.2 to 9.5, 9.8; row FGCDISC). Until they are, the rows that rest on them credit only the software path, the guidance computer runs in simulators and SITL only, and the AP-row severities stay provisional on the servo torque FGCDISC measures | AP-1, AP-1u, AP-2, AP-3, AP-9, AP-10 | fix-gateway maintainers (AVIONICS), with Safety and Compliance; the bench servo is the project owner's field work |
| O19 | After a turn onto a leg with a stronger headwind, and on the downwind leg of a hold whose legs are longer than the 2 min settle window, fuel over destination, fuel at the alternate and range read high with no distinct cue (FUEL-2 (c), (d)): for about 3 min after the turn, or for the length of the leg. The settle window's track term does not remove (c); it only moves the tag from none to `CRZ RATE`. Candidate remedy: a held basis that keeps the settled flow and TAS and takes the wind component along the course to the destination, from `WINDSPD` and `WINDDIR`. Expected to remove both, not yet measured. The simpler form, this instant's `GS - TAS` as the PLANNED basis already uses, removes (c) but swings on each leg of a hold (+1.7 gal over 60 nm on the downwind leg) and leaves (d). **Safety and Compliance's condition (2026-12-25):** FUELRING2 may reach `dev` with (c) and (d) open, because nothing shows or alerts on these keys; no display or caution reads `FUELDEST`, `FUELRNG` or `FUELALTN` (BRF1, FUELMM8, FUELMM2) until this item closes or the project owner accepts it. It closes when the remedy is on fix-gateway `dev` and the reversal and hold traces of `test_basis_flights.py` show (c) gone once the turn is complete and (d) no higher than with the track term alone | FUEL-2, FUEL-3 | fix-gateway maintainers (AVIONICS), with Safety and Compliance |
| O20 | The fuel computer's own outputs (fuel remaining, endurance, the totalizer's flow integral) have no row in this assessment. FUEL-2 (a) names the totalizer's errors only as they pass into the projections | FUEL-2 | Safety and Compliance, next edition |
| O21 | The trim indicator has no installation check: nothing tells the builder to run each trim from stop to stop and to the takeoff mark and confirm the pointer's direction, its ends and the takeoff band against the airplane, so a sign error, a scale error or a wrong band reaches the first takeoff unseen. A trim source that stops without setting old is not caught by the database (no `tol`), only by the writer's own hold | TRIM-1 | AVIONICS: a pre-first-flight check in the builder documentation; fix-gateway: every new trim source holds its keys old when its sensor goes quiet (`doc/trim_keys.md`) |
| O22 | fix-gateway's legacy `mavlink` plugin drives the flight controller outside the guidance computer: the trim keys as stick input in MANUAL and on any adjust request (with the throttle held at zero), the controller's own autopilot modes from `MAVREQ*`, and the trim keys written back from its servo outputs. None has the trim or autopilot protections (`autopilot_trim_trace.md` RT-1, RT-4, RT-5, RT-6, RT-12; RA-1, RA-4, RA-5, RA-9, RA-10, RA-14). Open until the drive is retired, or, by the project owner's ruling, re-homed on TRIMSW1's request key with its protections | TRIM-1, TRIM-2, AP-13 | fix-gateway maintainers (AVIONICS), with Safety and Compliance (backlog TRIMDRV1); a pyEfis follow-on for the adjust, heading-hold and flight-plan buttons |
| O23 | NAV armed on a path it is not closing waits without a word, and a second NAV press disarms it without a word (AP-14). The message's time, text and the lateral modes it applies in are a safety cue and the project owner's: on a vector in HDG a heading away from the course is normal, so a message there would be a nuisance; in LVL or ROL wings level, or with the plan in the missed approach, it is not | AP-14 | AVIONICS, fix-gateway guidance computer, after the project owner's ruling |
| O24 | Most gateway sources set no flag when they stop, and most write their primary flight values with no validity (fix-gateway `doc/pfd_path_requirements.md` G3, G4). On a bus or serial error `canfix`, `rpi_bno055`, `rpi_bmp085`, `grand_rapids_eis` and `avionicsduino` end their thread, and `mavlink`, `stratux` and `dynon` stop writing; their keys go old only when the time-to-live runs out (FIXGW-DB-002). Only `onspeed` sets fail on port loss. `mavlink`, `stratux`, `dynon`, `avionicsduino`, `rpi_bno055` and `grand_rapids_eis` write clean whatever the sensor's state. So a source that stops is flagged only after its time-to-live, and a source that writes a wrong value clean is caught only by the pilot's scan, against the standby for the values A1 gives it. No severity moves: each row is graded on its effect and already stands at that grade. It closes, source by source, when a source flags its keys on loss and carries its sensor's validity onto the values it writes, or when the project owner accepts the residual for that source | PFD-2, PFD-4, PFD-6, PFD-8 | fix-gateway maintainers (AVIONICS), with Safety and Compliance |

## 6. Keeping it current

- **A change that adds a display function adds or updates a row here.** A row needs the function,
  both modes, a severity or TBD, the mechanism, and the requirement IDs, written in full. A
  contributor who cannot assign a severity writes TBD and asks Safety and Compliance; the row is
  what is required, not the classification.
- A change that weakens an assumption in section 2 is raised before it is built.
- **An autopilot or trim change also moves the requirement trace.** Its definition of done names the
  rows of `autopilot_trim_trace.md` it moves and the state it moves each to, and its PR updates them
  (that record's section 7). An autopilot or trim row here links to at least one of its rows (3.2.5).
- This file is the one copy. Other repositories link here rather than copying it.

## 7. Sources

- FAA AC 23.1309-1E, Appendix 1 (severity by function; pages A1-1 to A1-3, A1-6 and A1-11 for
  the rows used here) and Figure 2. Read.
- FAA AC 25-11B Table 4-6, as cited by `docs/vsi_widget_spec.md`. Edition 4 graded PFD-10 from it;
  it is transport-category guidance, and edition 5 grades PFD-10 from AC 23.1309-1E instead.
- 14 CFR 91.175 (IFR approach minimums and navigation).
- AIM, effective 2026-07-09, 1-1-2 (NDB frequency range and disturbances), and FAA-H-8083-15B
  Instrument Flying Handbook, chapter 9 (ADF relative and magnetic bearing; operational errors of
  ADF, p. 9-8), for NAV-5 and NAV-6.
- AIM, effective 2026-07-09, 7-1-9 d.4 and e.3 (FIS-B: strategic, not tactical; product
  lifecycles and indications of system failure), and FAA-H-8083-25C Pilot's Handbook of
  Aeronautical Knowledge, p. 13-23 (FIS-B weather is for information only and can be up to 20
  or 30 minutes old), for WX-1 and WX-2.
- AC 00-63B (6/3/24), paras 8.2.1 (a radar image is older than its time stamp) and 8.2.5 (the
  pilot must know the meaning of the symbols), and AIM 7-1-9 f.1(b) (a modified NEXRAD scaling
  must be described), for WX-2's radar causes.
- AIM, change of 2/20/25, 7-1-7 a, page 7-1-22 (the flight-category definitions), and AC 00-63B
  para 8.2.5 (the legend), for WX-2's flight-category causes.
- This repository's `docs/ai_widget_spec.md`, `airspeed_widget_spec.md`, `altimeter_widget_spec.md`,
  `annunciator_widget_spec.md`,
  `heading_widget_spec.md`, `hsi_widget_spec.md`, `tc_widget_spec.md`, `vsi_widget_spec.md`,
  `requirements.md`, `instrument_verification_status.md`, `weather_page_spec.md`, `weather_category_spec.md`,
  `weather_radar_spec.md`, `README.rst`.
- canfix-spec `src/requirements.rst` (32 IDs).
- fix-gateway `src/fixgw/config/database/ahrs.yaml` (`ALT`, `IAS`, `GS`, `GPS_ELLIPSOID_ALT`,
  `PITCHSET`), `src/fixgw/plugins/rpi_bno055/__init__.py`, `src/fixgw/plugins/rpi_rotary_encoder/__init__.py`
  and `src/fixgw/config/connections/baro_rpi_rotary_encoder.yaml`; for H6, `src/fixgw/config/connections/state_persist.yaml`; for H7, `src/fixgw/database/writers.yaml`
  and this repository's `src/pyefis/pitch_offset.py` and `src/pyefis/system_menu.py`.
- fix-gateway, for GW-7: `src/fixgw/database.py` (`_store`), `src/fixgw/plugins/annunciate.py`
  (`evaluate`) and the plugins that filter non-finite values (`dronecan/mapping.py`,
  `avionicsduino/mapping.py`, `fgfs/__init__.py`), read at `dev` e8020339 (2026-12-13); with this
  repository's `src/pyefis/instruments/gauges/abstract.py` (`setColors`), read at `dev` 7d7261a6.
  For the 2026-12-27 re-assessment: `src/fixgw/database.py` (`_store`, `_refuse`, `set_aux_value`,
  `_refuse_aux`, `_bad_now`), `doc/database.rst` and `tests/test_nonfinite_values.py`, read at `dev`
  619be32a; this repository's `src/pyefis/common/__init__.py` (`non_finite`) and the tests in H8, at
  `dev` ca53c528.
- fix-gateway, for GW-3's two-lane mechanism: `src/fixgw/config/canfix/two_lane_map.yaml`,
  `two_lane_1.yaml`, `two_lane_2.yaml` and `tests/integration/test_two_lanes.py`, read at `dev`
  3812252 (2026-12-11); and the makerplane brief `briefs/redundant_lanes.md`, sections 5, 8 and 10.
- fix-gateway, for TER-3 and O15: `src/fixgw/database/writers.yaml` (`TALT`), `tests/arch/test_key_writers.py`
  and `src/fixgw/plugins/mavlink/Mav.py`, read at `dev` e8020339 (2026-12-13); ArduPilot
  `libraries/AP_NavEKF/AP_NavEKF_Source.cpp` on `master`, read 2026-12-13 (`EK3_SRC1_POSZ`, default
  barometer). AC 20-185A Appendix C.1 (terrain alerting with an SVS) for the question.
- fix-gateway, for O15's close and TER-3 since fix-gateway#652: `src/fixgw/plugins/mavlink/Mav.py`,
  `src/fixgw/plugins/gpsd/__init__.py`, `src/fixgw/database/writers.yaml` (`TALT`) and
  `tests/plugins/mavlink/test_mavlink.py::test_talt_is_the_receivers_height_not_the_autopilots_estimate`
  and `::test_talt_goes_bad_without_a_3d_fix`, read and run at `dev` 0d8cb2f6 (2026-12-21).
  ArduPilot `libraries/AP_GPS/` on `master` bcc7aaf5, read 2026-12-21: `AP_GPS.cpp`
  (`send_mavlink_gps_raw`), `GPS_Backend.cpp` (`set_alt_amsl_cm`), `AP_GPS.h` (`HeightEllipsoid`),
  `AP_GPS_SBP.cpp`, `AP_GPS_SBP2.cpp`, `AP_GPS_GSOF.cpp` and `AP_GPS_MAV.cpp`. The Swift (SBP) and
  Trimble (GSOF) protocol documents were not read.
- FAA-H-8083-25, Pilot's Handbook of Aeronautical Knowledge, chapter on flight instruments
  (pitot-static blockage behaviour).
- The fix pull requests in section 3.5.
- For the autopilot and trim rows (3.2.4, TRIM-1, TRIM-2): `autopilot_trim_trace.md` and its source
  register, with copies of the FAA documents in `sources/`: 14 CFR 23.1329, 23.672, 23.677 and
  23.1322 (1-1-16 edition); AC 23-17C (2011-11-17), section 23.1329 paras 2 and 3 and section
  23.677; AC 23-8C (2011-11-16), section 23.677; AC 25.1329-1C with Change 2 (2026-02-13); AC
  23.1309-1E Appendix 1, pp. A1-6 to A1-8. Read for TRIM-2: fix-gateway `src/fixgw/plugins/mavlink/Mav.py`
  (`sendTrims`) and `__init__.py`, and `src/fixgw/config/preferences.yaml`, at `dev` d0400e93.
- **Not read:** SAE ARP4761A and ARP4754B (paywalled). The shape here is from FAA public guidance
  and the SAE abstract.

## 8. Edition notes

Evidence added between editions, each note dated. A note changes no row, severity or open item
unless it says so.

### 2027-01-01: two Pi sources start their smoothing on the first sample (fix-gateway#878; PFD-4, PFD-6)

**Record:** fix-gateway#878 closes gap G7 of `doc/pfd_path_requirements.md`. `rpi_bmp085` and `rpi_virtualwire`
smoothed `0.8 * last + 0.2 * new` from a seed of 0, so after a start, a restart in flight included, the first
values were pulled toward 0 and written clean: the first 120 kt message wrote `IAS` 24, and 8000 ft wrote `ALT`
1600. Each filter now starts on its first sample. `rpi_virtualwire` starts again on the first message after `IAS`
has gone old, and `dynon` restarts its 128-sample vertical-speed mean after `VS` has gone old, so no sample from
before an outage is in either. A test per plugin fails on the code before the change.

- **PFD-4** loses the G7 mechanism and credits FIXGW-BMP-001. **PFD-6** loses it and credits FIXGW-VWIRE-002.
- **`dynon` vertical speed.** FIXGW-DYNON-004 removes a mechanism no row named: a level aircraft read 900 fpm
  after an outage that ended a 1200 fpm climb. PFD-10 is graded on a frozen or wrong VS whatever its cause, so the
  row is unchanged.
- **`rpi_bmp085` is not restarted after `ALT` goes old.** It has no outage path to restart from: a sensor error
  ends its thread (G3). An I2C read that blocks past the time-to-live would smooth from the last value before the
  block once `ALT` returns; the residual is judged too small for a gap.
- **The edition note of 2026-12-31 on fix-gateway#870 is left as written.** It records the gaps as they stood
  that day; this note retires G7 from the rows.
- **No severity changes.** Both rows already stood at the grade of a wrong value written clean, which G1, G3 and
  G4 still reach.

### 2026-12-31: a finger drag turns a selected value (pyEfis #1192, TOUCHADJ1; TCH-1, TCH-2)

**Record:** pyEfis#1209 lets a finger turn the value that holds edit focus when the knob has failed or the panel
has none. The project owner chose drag over on-screen pads on 2026-12-31. Up or down is the inner knob, one
step per 4 mm on the glass. Right or left is the outer ring, on a value that has one. Every step goes through the
path the mouse wheel takes, so no value gains a write path.

- **TCH-1 and TCH-2 are new rows.** TCH-1 takes each value's own misset grade, with no new top event. TCH-2 is Min.
- **The hold pushes only where the push confirms a digit entry.** A held finger never sets standard, syncs a
  target or swaps a radio. Each of those is tested to write nothing.
- **No other row, severity or open item changes.**

### 2026-12-31: three sources read `ALT` at the tape's `BARO` (fix-gateway#881; PFD-4)

**Record:** fix-gateway#881 makes `stratux`, `grand_rapids_eis` and `avionicsduino` (`rdam_altitude`) re-read
their altitude at `BARO` through one helper, `airdata.altitude_at_baro`, and closes gap G5 of
`doc/pfd_path_requirements.md` with FIXGW-STRATUX-005, FIXGW-GRTEIS-003 and FIXGW-AVDUINO-006. Each source's own
setting is named: 29.92 for the Stratux pressure altitude, the frame's baro field for the EIS, the frame's QNH
for the RDAM. `ALT` is bad while `BARO` is missing, bad, failed or outside 25 to 33 inHg, and bad and
uncorrected while the source's own setting is outside that band.

- **PFD-4** loses the G5 mechanism and its open-items sentence, and credits the three requirements.
- **One residual stays in PFD-4.** The `grand_rapids_eis` datum comes from the manual, not from a byte table.
  If the field is pressure altitude, `ALT` is off by the offset of the EIS's own setting. While the panel and
  EIS settings agree, that is the error the row carried before, so the change adds none. A ground test settles
  it, and the row names the test.
- **The bad value is the uncorrected altitude.** With an unusable own setting or `BARO`, the helper passes the
  source's altitude through, flagged bad, rather than applying the setting: a `BARO` of 0 would move `ALT`
  145,442 ft. `mavlink` and `onspeed` still apply an implausible `BARO` and flag `ALT` bad. Both are flagged,
  so no grade moves.
- **No severity changes.**

### 2026-12-31: the gateway's primary flight path requirements (fix-gateway#870; PFD-4, PFD-6, PFD-8, GW-3, GW-4, O4, O24)

**Record:** fix-gateway#870 numbers the requirements of the gateway's primary flight path and lists its known
gaps G1 to G10 (`doc/pfd_path_requirements.md`). The gaps are mechanisms these rows already reach, so they are
named in the rows here.

- **PFD-4, PFD-6 and PFD-8** name the gaps that reach them: G1, G3 and G4 in all three, as PFD-2 already names a
  bad solution flagged valid; G5, G6 and G7 in PFD-4; G7 in PFD-6.
- **GW-3** names G2 (no CAN-FIX node filter) and G10 (Stratux attitude from any host by default).
- **O4 narrows** to what still has no requirement IDs, GW-4's computed keys among them. **O24 is new.**
- **No severity changes.** Each row is graded on its effect, and each already stands at the grade these
  mechanisms reach.
- **G8 and G9 are named here, not in the rows.** G8, `dynon` ending its thread on a malformed field after part
  of the frame is written, reaches the rows as G3 does: a stop with no flag. G9, an unchecked
  `grand_rapids_eis` 2004 frame or an implausible `BARO`, is a wrong value written clean, as G4 is. Neither
  moves a grade.

### 2026-12-30: Fly the missed sets ALT SEL (NAV-12, NAV-13)

**Record:** the project owner chose the going-missed study's option 2 (pyEfis#1120, `docs/going_missed_spike.md`
section 10), and GOMISS5 (pyEfis#1158) builds its one new rule: Fly the missed, at the MAP's suspend, also sets
ALT SEL to the highest altitude coded in the missed approach.

- **NAV-12 and NAV-13 are new.** They carry the study's GM-4, GM-5 and GM-11 as NAV-13 (b), (c) and (a), with
  the study's provisional severities. GM-11 stays designed out: the fill never happens while the vertical mode
  is a descent, nor before the MAP, and each condition has a test that fails without it.
- **Not assessed here:** options 1 and 3's rows (GM-1 to GM-3, GM-6 to GM-10, GM-12 to GM-14). They are rows
  once their items are built.

### 2026-12-29: NAV armed and not closing (AP-14, O23)

**Record:** the going-missed study (pyEfis#1120, `docs/going_missed_spike.md`) reproduced on the X-Plane
bench a missed approach flown straight ahead with NAV armed. The mechanism is in the code on `dev`, so it is
logged here now, whichever of the study's options is chosen.

- **AP-14 is new, Hazardous, provisional, nothing credited.** An armed NAV captures only when closing on its
  path, and nothing says when it is not. On the missed approach the lateral mode is wings level after the
  MAP's suspend, so a late NAV press arms and never captures.
- **O23 is new.** The message the study drafts is a safety cue, so its time, text and scope are the project
  owner's. Scoped to every lateral mode it would sound on most radar vectors.
- **Not assessed here:** the hazards the study's three options would add. They are rows only once one is
  chosen and built; the review of them is on the study's pull request.

### 2026-12-28: the autopilot and trim requirement trace (TRIM-2, AP-13, AP-10, TRIM-1, O22)

**Record:** `autopilot_trim_trace.md` traces each requirement the FAA's published material states for an
autopilot or a trim system to the design feature that answers it and the test that shows it, and section 3.2.5
links every AP row and both trim rows to it. Five rows change here.

- **TRIM-2 is new, with open item O22.** The trace found a powered trim path in the stack: fix-gateway's legacy
  `mavlink` plugin, without `inner_loop`, sends the trim keys to the flight controller as stick input in its
  MANUAL mode, and its header names servo trim tabs as a use. It has none of the trim protections. The severity
  is TBD because it turns on the authority of whatever an installer connects; AC 23.1309-1E puts an
  electric trim runaway with no failure indication at Hazardous or Catastrophic. AVIONICS's review
  widened it: the drive also runs on any adjust request, moves the surfaces armed or not, and holds
  the throttle at zero in the same message.
- **AP-13 is new.** The same plugin commands the flight controller's own autopilot modes from the
  `MAVREQ*` keys, with no monitor, no annunciation and no disconnect warning (AVIONICS's review).
- **TRIM-1's open cell** names the same plugin writing the trim keys back from its servo outputs, a
  valid neutral at start.
- **AP-10's mitigation cell** cites `AP TRIM` (APTRIM1, fix-gateway#740) and its tests in place of "none built".
  Its severity stays Hazardous, now until the stick-force step at a release is measured, since D8 has been ruled;
  `AP TRIM` is not credited until FGCDISC measures it on the real servo.
- **Not re-read for this note:** the other AP rows against the attitude-level mechanisms of fix-gateway
  `doc/flight_guidance.md` section 9.11. The trace's rows RA-9 to RA-16 and RA-31 cite them.

### 2026-12-28: the trim position indicator (pyEfis #1048, fix-gateway #795, TRIM-1)

**Record:** pyEfis #1048 adds a trim style to the bar gauges (a neutral mark, a pointer, the ends named, an optional
takeoff band, and a red X with no pointer when the position is failed or old) and puts it on the stock trim
includes. Row TRIM-1 and open item O21 are new.

- **Why no pointer when failed or old.** The gauges remove a failed or old value by drawing it at 0. On a trim
  scale 0 is neutral, so the plain bar gauge showed a failed trim as a pointer at neutral, which is a believable
  setting and the misleading direction before takeoff.
- **What the review found beyond the display.** On fix-gateway before #795, the three trim keys read valid at 0
  when nothing wrote them, so an airplane with no trim sensor showed three valid neutral pointers. A panel
  trim-button write also cleared the old flag the X-Plane adapter had set, so one tap on a failed indicator drew a
  valid neutral pointer until the simulator answered again. Both were reproduced in-process against
  `fixgw.database`, not on hardware. fix-gateway #795 closes both: the keys name their `sources`, a key no source has
  written reads old, and no other writer can make it fresh.
- **What it shows, as an engineering list.** Direction of trim movement, position within the range, neutral, and
  a takeoff range: the four items 14 CFR 23.2300(b)(2) lists for a trim indication. That rule is a part 23 design
  requirement and does not apply to this stack; it is used here only as a checklist of what a trim indication carries.
- **Not checked:** not flown, and no real trim sensor has fed these keys; the bench check used X-Plane's trim.
  The takeoff band has not been drawn from a real aircraft profile. The installation check in O21 does not exist yet.

### 2026-12-27: the SVS terrain meets the runway (pyEfis #1044, SVSRWY1, TER-3)

**Record:** TER-3's failure condition, mitigation and residual change; its severity does not. pyEfis #1044 found SVS
runways drawn above the terrain under them: 2 to 10 ft at Aspen, up to 25 ft at Telluride at full DEM resolution,
up to 68 ft on clipmap ring 2. Overlays are not depth-tested, so a runway above the drawn ground floated over a gap
and one below it was hidden.

- **What changed.** The terrain vertex shader moves every vertex whose mesh cells touch a runway rectangle onto the
  runway's plane (the straight line between its NASR end elevations), on rings 0 and 1 only (within about 2 NM). Each
  covering triangle then lies on the runway; the next cell ramps back to the DEM.
- **The new hazard.** Lowering. Where terrain beside a runway stands above the runway's plane, the vertices within
  one cell are drawn at the runway's height, and their caution colouring follows. On ring 1 a cell is 123 m.
- **Checked:** `tools/svs_runway_probe.py` from the installed packs at KASE, KTEX, KEGE, KHKY, KMRN, KGCY, KGPM, KTVL
  and KSBA: runway minus drawn terrain within 1 ft along both edges and the centreline at rings 0 and 1
  (0.8 ft worst, the KSBA parallels; 0.0 elsewhere). The same probe prints how far moved vertices went: at most
  27 ft lower (Aspen) and 139 ft higher (Telluride). Built first for rings 0 to 2, ring 2 moved terrain up to
  180 ft lower at Aspen and 767 ft higher at Telluride; the project owner ruled it out (2026-12-28, on pyEfis #1044).
  The camera floor first read the DEM, so beside a runway the camera sat under the moved shoulder (Aspen, found by
  the project owner in X-Plane on the staged branch: 0.9 ft under; Telluride up to 20.8 ft under); it now reads the
  drawn mesh, checked on both benches with positions written to the bus at Aspen and Telluride. **Not checked:**
  not flown in an aircraft. No limit on how far a vertex may move is set; the lowered case is Safety and
  Compliance's under TER-3.

### 2026-12-27: where the SVS draws a runway on short final (pyEfis #1049, TER-2)

**Record:** pyEfis #1049 found the SVS runway out of place sideways near the ground, a registration error of the
kind TER-2 lists, from three faults; its fix removes them and changes how the SVS camera's position is derived. No
row, severity or open item changes.

- **What was wrong.** (a) Cached overlay buffers were scaled by the cosine of the latitude at upload, the camera by
  each frame's: flying north or south the runway was drawn east or west of its place, by up to 3 m at Aspen at
  58 ft, and returned in one frame. (b) Runway vertices were float32 degrees, each up to 0.35 m off. (c) The camera
  jumped to each position fix, so the fix's own error (0.4 to 0.7 m from X-Plane, 2.4 m from a GDL 90 report) moved
  the picture between frames. (a) and (b) drew the runway where it is not; (c) drew it unsteadily. None was
  annunciated. All three date from June 2026.
- **What changed.** Overlays are positioned relative to the aircraft from a nearby anchor, with the frame's own
  cosine, from double-precision geometry. The camera's position closes on each fix with a 1 s time constant
  (`position_smoothing_s`), moving meanwhile with `GS`, `TRACK` and `VS`; a fix more than 100 m or 150 ft from the
  pose, or one after a hold, is taken at once; dead reckoning still stops 2 s after the last fix.
- **What the smoothing can hide.** A true sideways move the dynamics do not report is shown late: 63 % of it after
  1 s. In steady flight `GS` and `TRACK` carry the motion and nothing lags. The SVS position is not used for
  guidance; the HSI, the CDI and the map read the bus, not this pose.
- **Checked:** `tools/svs_approach_probe.py` on both sides of the change, on a desktop GPU: exact poses at Aspen 15,
  the drawn edge a median 14 px and up to 150 px from true at 50 to 100 ft before, never more than 0.7 px after;
  X-Plane's float32 position at 50 Hz, 16 px between frames before, 0.4 px after. `test_svs_overlay_frame.py` and
  `test_pose.py` pin each fault. **Not checked:** not flown, on the bench or in an aircraft; a real receiver's noise
  is modelled, not measured; the severity of a runway drawn out of place is Safety and Compliance's, under TER-2.

### 2026-12-27: vertical guidance from the flight-plan engine (VNAV2b, NAV-11)

**Record:** fix-gateway#790 (VNAV2b, fix-gateway#663) gives the flight-plan engine the LNAV/VNAV and LNAV+V levels
on the approach's coded vertical angle, with the keys the project owner ratified on 2026-12-23, and routes its
glidepath into the internal-plan slot of the `GPSGSI`/`GPSGSV` select. VNAV2a's brief (fix-gateway
`doc/vertical_guidance_keys.md`, section 8) puts this row in VNAV2b.

- **NAV-11 is added**, misleading mode only, severity TBD. Loss of vertical guidance is NAV-1's mechanism.
- **Checked:** the fix-gateway tests named in the row, run on the PR branch; the hold tests run red with the latch
  removed. **Not checked:** no flight or bench run, since no source writes a vertical protection level and the pack
  has no coded vertical angle yet.

### 2026-12-27: a value that is not a finite number, after the database rule (GW-7, O16)

**Record:** fix-gateway#645 (merged into `dev` 2026-12-21 as 52fe8bb5) refuses a NaN or an infinity on a float key
or any of its aux values: the key keeps its last finite value and reads bad until a finite write. pyEfis#955 (merged
the same day as 18516ce1) shows a non-finite value as failed in every widget and never aborts on one, and pyEfis#952
pins the gauge side of the bad flag.

- **GW-7's severity is held at Cat.** The two layers stop a non-finite value at the database and again at the glass,
  which lowers the likelihood; they do not change what an unguarded NaN does to the attitude indicator or to every
  PFD at once. The effect column now says it describes the unmitigated case.
- **GW-7's mitigation cell** replaces "For any other key: none" with the database rule, its clear rule and the display
  guard. **Its residual cell** is rewritten: a stale value flagged bad, read by a consumer that ignores the flag;
  values a plugin uses without writing them to a key; four readouts and the annunciator lamps with no fail look; and
  the likelihood, still unscored.
- **The source-plugin survey is still open.** It is not filed as an item: with the rule in place it rates how often a
  key reads bad, an availability question, not how often a consumer is misled.
- **O16 is closed**, each of its closing conditions met (O16 lists them). **H8** is added.
- **Checked:** fix-gateway `tests/test_nonfinite_values.py` run on both sides of the merge (57 of 62 fail on 904f5b1a,
  62 pass on 52fe8bb5 and on `dev` 619be32a); the pyEfis NaN display, reader and gauge tests pass on `dev` ca53c528;
  the rule read in `database.py` at `dev` 619be32a; an independent both-sides check by QA on its own harness, every
  writer path and 23 widgets, red on the bases and clean on `dev` (H8). QA also found the two residuals added as (c)
  and (d) in GW-7: an infinity from another FIX server is clamped by the client library and drawn valid (read in
  `pyavtools/fix/__init__.py`), and a NaN bound in a key's configuration turns its clamp off. **Not checked:** no bench run with the rule in the gateway; the
  earlier failure of the pyEfis tests is taken from pyEfis#955, not re-run.

### 2026-12-26: the speed protection flown on a GA airplane's model, and the AOA calibration (fix-gateway#749)

**Record:** fix-gateway#749 (merged into `dev` 2026-12-26 as 55057d00) stops the speed protection's cross-check from
using the AOA calibration the package ships (`default.ini`'s `0g` -1 and `Stall` 15.5), and adds the X-Plane flights
of the profile-armed protection (fix-gateway `doc/evidence/aer-8909-stallprof1/`). With the shipped calibration and the
profile's stall speed, the AOA check read 195 kt at cruise and the protection stood in `AP SPD MISCOMPARE` (`sp2/`).

- **AP-7 is re-graded Haz** (Safety and Compliance, 2026-12-26). Its Cat condition is met: an idle cut in ALT and a VS
  climb short of power, flown through the inner loop on X-Plane's SR22, held IAS above the stall. While engaged in
  `sp4/` the lowest IAS was 83.2 kt against the 84.5 kt minimum (1.3 x Vs 65, so 1.27 x Vs), the highest AOA 6.6 deg.
  The 1.3 kt under the minimum is within the 2 kt the protection's integral allows at entry. Haz is provisional, as on
  the other AP rows, until flight on an airframe.
- **AP-7's mitigation cell** says `AOA` counts only on the owner's calibration and cites the new tests and the X-Plane
  strips. **Its residual cell** adds what the strips did not cover (bank, other airframes, a real vane), the standing
  miscompare with neither second source, and the owner who writes exactly the shipped numbers.
- **Checked:** `tests/plugins/guidance/test_speed.py` at 55057d00, run locally, 30 passed, including both cited tests.
  The figures above are from `sp4/keys.csv` by script, on the 1653 rows with the autopilot engaged (largest bank
  2.5 deg); the file is the same blob at the PR's reviewed head 2aa816d4 and at the merge. **Not checked:** a turn, a
  second airframe model, an owner AOA calibration in flight, or any real vane.

### 2026-12-26: the aircraft profile's stall speed arms the speed protection (fix-gateway#697)

**Record:** fix-gateway#697 (merged into `dev` 2026-12-25 as 94079413) takes the speed protection's stall speed and
Vne, and NAV's bank floor's stall speed, from the owner's aircraft profile with no `stall_vs_kias`. The values the
package ships (`default.ini`'s `IAS` Vs 45, Vs0 40 and Vne 140, and the example airplane and engine files) set no
limit. Before this, the protection's minimum and the floor were off unless `stall_vs_kias` was stated, and the shipped
Vne 140 set a 130 kt maximum with no profile at all.

- **AP-7's mitigation cell** cites the new tests. **Its residual cell** replaces "Off with no stall speed stated" with
  when each side is off, what the profile now arms, and the two known misreadings of where a number came from. No
  severity, other row or open item changes; the Cat condition still waits on the X-Plane idle cut.
- **Two cases were fixed in review before the merge:** an owner's Vs0 alone set the minimum at 1.3 x the flapped stall
  rather than the clean one (now off, and logged), and `default.ini` named by an absolute path counted as the owner's
  numbers (now matched to the package's copy by where it resolves).
- **Checked:** every cited test exists in fix-gateway at `dev` 94079413, by reading. The new provenance and floor
  tests passed locally at the PR's last head, 0a94612c, and both cases above were reproduced on the head before it and
  shown fixed on 0a94612c. **Not checked:** no bench or X-Plane flight with an installed profile; that flight is still
  owed.

### 2026-12-25: an old value is removed on every primary instrument (IFLAG7)

**Record:** IFLAG7 (pyEfis #706) makes the attitude indicator, the turn coordinator, the VSI dial,
the heading tape, the heading display and the airspeed box draw an old value, or one never
written, as their own fail look, as the tapes already did. The project owner ruled on #706
(2026-12-25) that none of these instruments is an exception to A8.

- **Before this,** six primary instruments kept an old value on the glass in a degraded look:
  the AI greyed its sky and ground with the attitude still drawn, the turn coordinator and VSI
  dial greyed the airplane, ball and needle, the heading tape showed an amber `HDG` box, and the
  heading display and airspeed box blanked the number. Section 4 item 3's "under `fail` or `old`
  the value is removed" did not hold for them; it now does.
- **PFD-1's mitigation cell is changed:** AI-FAIL-001 now reads "removed when old, greyed when
  bad". No severity, other row or open item changes. AI-FAIL-001, TC-ANN-001 and HDG-ANN-001
  are re-written in their specs to match; `bad` keeps each instrument's degraded look.
- **Checked:** `tests/safety/test_old_removed_primary.py`, run locally: for each of the six, old
  set in flight and old set before the build at 0 are pixel-identical to the same screen
  failed, and 13 of its 19 tests fail on `dev`. **Not checked:** no bench frame; the renders
  are the real widgets offscreen.

### 2026-12-25: fuel over destination, range and the fuel range rings (FUELRING1)

**Record:** the design spike `docs/fuel_range_rings.md` (FUELRING1, ratified by the project owner
2026-12-24) and its first build row, FUELRING2 (fix-gateway#680), which moves `FUELDEST` and
`FUELRNG` onto a settled basis and adds `FUELEST`. Nothing in this note is built on `dev`.

- **FUEL-1 to FUEL-5 are added** to section 3.2, from the spike's section 8 drafts. Severity stays
  **TBD**, with candidates, as GLD-1 and GLD-2 were; nothing is credited until its build and tests are
  on `dev`.
- **The draft row "Basis wrong after a course change" is revised (FUEL-2 (c)).** The spike credited it
  to the track test in the settle window. FUELRING2's tests measured it: the track term restarts the
  window, so the basis after the turn is tagged HELD rather than SETTLED, but it is the same old-leg
  fuel per nm, and the figure reads 2.0 gal high for about 170 s instead of 147 s. The row now names
  the track term as a change of tag only. The long-leg hold, which the track term does not see, is
  added as (d). Both are open as O19, with the condition that no display or caution reads these keys
  until it closes.
- **The track term is kept.** It is right for the 1 min hold, which without it settles on the hold's
  own mean groundspeed (+1.4 gal over 40 nm at 120 KTAS and 12 gph), and it removes an untagged
  SETTLED figure from the turn.
- **O20 is opened:** the fuel computer's own outputs have no row.
- **Checked:** AC 23.1309-1E Appendix 1, pp. A1-9 and A1-10, read in the text corpus (fuel level
  Minor in every mode; misleading fuel flow Major). fix-gateway `tests/plugins/fuel/test_basis_flights.py`
  at the FUELRING2 head 38db70ce, run locally, 4 passed; the error formula in FUEL-2 (c) reproduces
  the test's 60 nm case to within the turn's own distance (1.7 gal straight, 2.0 with the turn).
  **Not checked:** the candidate remedy in O19, which is not built or measured; every figure here is
  from a model or a simulator, not a flight.

### 2026-12-24: speed protection while coupled (fix-gateway#674)

**Record:** FGCSPD (fix-gateway#674, merged into `dev` 2026-12-24 as 257ba4b6) builds the under- and over-speed
protection of brief 9.7, with its cross-check, in VS, the capture, ALT and LVL hold, on the limits the project owner
accepted on 2026-12-23.

- **AP-7's mitigation and open cells** now cite the build and its tests in place of "none built". Its mechanism
  names ALT and LVL hold and NAV's bank floor, as fix-gateway `doc/flight_guidance.md` section 14 does.
- **Its severity is not re-graded** (Safety and Compliance, 2026-12-24). The only closed-loop strip of an idle cut is
  on ArduPlane SITL's plane, which is not a GA airplane, and its speed dipped to within 1 kt of that model's stall.
  The Cat condition now names its evidence: an idle cut in ALT and in a VS climb, flown through the inner loop on a
  GA airplane's model in X-Plane, keeping IAS above the stall. With that, Haz stands, provisional like the other AP
  rows until flight on an airframe.
- **Checked:** every cited test exists in fix-gateway `tests/plugins/guidance/test_speed.py` at `dev` 257ba4b6, by
  reading; they and the SITL leg passed in CI on the PR's last head, f969730b. **Not checked:** no airframe, X-Plane
  or bench flight; the ArduPlane SITL model is not a GA airplane, and its idle-cut dip is listed in the row.

### 2026-12-23: the glide ring on the moving map (GLIDE5)

**Record:** GLIDE5 adds the moving map's `glide` layer, which draws fix-gateway's
`glide` plugin's reach (GLIDE3, GLIDE-WIND) and is the first consumer of `GLDSTAT`.

- **GLD-1 and GLD-2 are added** to section 3.2, from the drafts in
  `docs/glide_guidance.md` section 8, with requirement IDs MAP-GLD-001 to MAP-GLD-007
  (`docs/moving_map_spec.md` section 5.16). Severity stays **TBD** for Safety and
  Compliance; the candidates are the brief's, not a grading.
- **GLD-2 (j) is now a marked error.** The brief's draft said it would be only once the
  glass drew `0x80`; the map now does (MAP-GLD-004). GLD-2 gains (k), the display's own
  way to overstate reach (a radial drawn at the wrong place, a mark on the wrong airport),
  mitigated by MAP-GLD-001 and MAP-GLD-005.
- **Checked:** `tests/instruments/test_map_glide.py`, run locally; eight mutants of the
  layer and the airports mark (bearing index, status gate, old gate, held text, list count,
  flagged radial, mark predicate, ownship position) each fail at least one test. **Not
  checked:** the reach itself, which is GLIDE3's; the look, which is the project owner's.

### 2026-12-22: the receiver's height for `mavlink` `TALT` (fix-gateway#652, O15)

**Record:** fix-gateway#652 (TALTSRC2, merged into `dev` 2026-12-21 as 0d8cb2f6) builds the
project owner's choice for O15: `TALT` from the receiver, not from the autopilot's estimate.

- **O15 closes.** `mavlink` writes `TALT` from `GPS_RAW_INT.alt`, `bad` in a 2-D fix and marked
  `bad` at once with no fix; the `writers.yaml` datum cell says so.
- **TER-3 narrows.** The barometric path is gone from its cause and residual: every `TALT` writer
  is now a receiver's or a simulator's height. Its mitigation cites the two fix-gateway tests. Its
  severity is unchanged, as TER-2.
- **TER-3 gains a residual.** MAVLink defines `GPS_RAW_INT.alt` as MSL, but ArduPilot does not
  always fill it that way. It sends the primary GPS driver's stored height without conversion. Its
  u-blox, NMEA, SBF, NovAtel, ERB, SiRF and DroneCAN drivers store MSL unless the GPS driver
  option `HeightEllipsoid` is set, and then they store ellipsoid height. Its SBP, SBP2, GSOF and
  MAVLink `GPS_INPUT` drivers store whatever height the receiver sends, and those protocols were
  not read. An ellipsoid height reads high wherever the geoid separation is positive. The gateway
  does not detect it, nor a high GPS vertical error: no writer gates `TALT` on
  `GPS_ACCURACY_VERTICAL`.
- **Checked:** `Mav.py`, `gpsd/__init__.py` and `writers.yaml` at fix-gateway `dev` 0d8cb2f6, by
  reading. The two tests were run there, 3 cases passed; with #652's `Mav.py` reverted under them,
  all 3 fail. The ArduPilot drivers were read at `master` bcc7aaf5. **Not checked:** PX4 and other
  autopilots, and how a real installation sets `HeightEllipsoid`. Nothing was flown or put on the
  bench.

### 2026-12-21: the autopilot and its monitors (fix-gateway#650)

**Record:** FGCMON adds section 3.2.4 with rows AP-1 to AP-12 (no AP-11), from fix-gateway
`doc/flight_guidance.md` section 14, and open item O18. The guidance computer raises three CAS
lines from its monitors: `AP MISTRACK` (a caution), `AP MISCOMPARE` and `AP LIMIT` (warnings);
only `AP LIMIT` disengages, and it stops the heartbeat the clutch driver will watch.

- **Checked:** every fix-gateway test cited in the rows exists and passes on the PR's head;
  each FGCMON monitor was removed from the source in turn and its tests failed; the monitor
  sequence passes on the stand-in and on ArduPlane SITL, and with each monitor removed its step
  fails on the stand-in. Severities are those of the design review on fix-gateway#616.
  **Not checked:** no hardware layer is built (O18); the CAS lines on the X-Plane bench are
  checked separately. Safety and Compliance reviewed the rows at fix-gateway#650 head `2d269416`
  and passed them with five changes, made here; the engaged no-echo test (AP-4) was added to
  #650 for it.

### 2026-12-20: the closed-gate wind hold (fix-gateway#609, O17)

**Record:** fix-gateway#609 builds the hold ruled on 2026-12-17 (conditions H1 to H4 of that
ruling, quoted in O17).

- **O17 closes.** H1: a wind is held only when computed with the gate open, the settle included,
  and no input old, bad or failed. H2: a failed input writes 0.0 under `fail` and drops the hold;
  with nothing held, a closed gate writes the computed value under `bad`, never `fail`. H3: the
  held wind goes out under `bad` while the gate is closed, and `wind_components` resolves it
  against the current `HEAD`. H4: the tests fly a turn, fail an input, start with nothing held,
  and hold nothing from a bad input.
- **PFD-16's closed-gate text** now describes the hold, and its mitigation cites #609. Its
  severity is unchanged (Minor).
- **Checked:** `windTriangle` in `src/fixgw/plugins/compute.py` at fix-gateway `dev` a6b7352f,
  which contains #609's merge a3c8d81b, by reading; `test_wind_triangle_shipped_config.py` run
  there, 16 passed; with #609's `compute.py` and `compute.yaml` reverted under its tests, the turn
  test and the bad-input test fail and the other 14 pass. **Not checked:** nothing was flown or put
  on the bench.

### 2026-12-20: what the consumers do with a NaN (GW-7, O16)

**Record:** `nan_float_key_survey.md` traces every pyEfis widget and fix-gateway consumer that reads
a float key, with the value NaN and its flags clean. Each primary-flight and engine widget on the
shipped PFD was built and painted in its own process (`evidence/nan_survey/`); the rest were read.

- **GW-7's severity is held at Cat, on new evidence.** Its rating had rested on the `PITCHSET` path,
  now fixed. The survey adds a misleading attitude shown valid (PFD-2) and the abort of every PFD
  display at once on a NaN `IAS`, `ALT` or `HEAD`, with a restart that aborts again while the value
  is held (PFD-1, met only by the standby, A2). Both were run. An engine or fuel alarm already
  showing is cleared, on the gauge and in `annunciate` (EMS-2, Haz, run on the gateway). The
  likelihood is still not scored: the sources are not surveyed.
- **GW-7's effect column** replaces "not surveyed" with these results.
- **O16 is narrowed and widened.** The survey closes. Two gaps are added that the candidate rule
  as drafted does not reach: a NaN limit (aux value) and a pyEfis abort on a NaN from any source.
- **Checked:** pyEfis `dev` 19f0319d (run and read; first run at cdc05d4e, and every result repeated at 19f0319d) and fix-gateway `dev` a6b7352f (run for
  `annunciate` and `cas`, read for the rest). **Not checked:** the synthetic-vision attitude path,
  which was read and not run; Qt's handling of a NaN angle or coordinate, which is undefined, so a
  blank pointer may differ between builds; the inner-loop and fuel rows, read only. Nothing was run
  on the bench or in the sim.

### 2026-12-19: the transponder control head (pyEfis#919)

**Record:** XPDR3 adds the `xpdr` instrument, the first transponder control on the glass, and
section 3.2.3 with rows XPDR-1 to XPDR-3, as fix-gateway `doc/transponder_control_spec.md`
section 10 asked. Their requirement IDs are `XPDR-REQ-1` to `XPDR-REQ-9`
(`docs/xpdr_widget_spec.md`).

- **Checked:** every requirement cited in the rows has a passing test in
  `tests/instruments/radio/test_xpdr.py`; the one-send rule (XPDR-REQ-2), the sent code
  yielding to the report (XPDR-REQ-3) and the special-code colour (XPDR-REQ-5) were each
  broken in the source once and their tests failed. Severities read from AC 23.1309-1E
  Appendix 1, "Transponder" row. **Not checked:** no real transponder; the X-Plane adapter
  stands in for one. Safety and Compliance has not reviewed the rows.

### 2026-12-17: the computed wind (fix-gateway#608)

**Record:** fix-gateway#608 makes the stock compute configuration compute the wind, behind a
turn and slip validity gate. Until then a stock install wrote no `WINDSPD`, `WINDDIR`, `HWIND`
or `XWIND`, and the wind display showed `---` (EFIS-WIND-011).

- **PFD-16 is added** for the computed wind's misleading modes, graded Minor. PFD-13 keeps the
  wind's loss; PFD-14 and GW-4 point to PFD-16.
- **The fail behaviour is ruled.** A failed input keeps 0.0 under `fail`, the rule every compute
  output shares; every display consumer in the stack draws `fail` as a failure. A closed gate is
  to hold the last wind computed with the gate open, still flagged `bad` (O17, added), because the
  in-turn value is the turn's error, not the wind, and the moving map draws it.
- **A `bad` wind is not hidden everywhere.** The wind display hides it behind an amber `X`; the
  moving map's wind line draws the number, in grey (`nd.py` `top_left`).
- **Checked:** `windTriangle`, `windComponents` and `_publish` in `compute.py` and the stock
  `connections/compute.yaml` at fix-gateway `aer-8363/wind2-stock-compute` 4ef06ba5, and
  `top_left` in `nd.py` and EFIS-WIND-009 at pyEfis `dev` cdc05d4e, by reading. The turn error is
  derived (in a coordinated turn the velocity turns at g x tan(bank) / TAS, so a track lag
  of t seconds reads as g x tan(bank) x t of wind); the slip figures are estimated from a Cessna 172's wing loading and textbook
  side-force slopes. **Not checked:** the gate's tests were not run here, nothing was flown or
  run on the bench, and the GPS track lag of any receiver was not measured. The gate is credited
  from fix-gateway#608 on.

### 2026-12-13: a value that is not a number (fix-gateway#533, pyEfis#856)

**Record:** QA's independent check of the pitch offset on the sim bench wrote
`@wPITCHSET;nan` over netfix. The gateway stored it with clean flags, `rpi_bno055` applied it as
the full +10 deg to `PITCH` with valid flags, and opening the pitch-offset page aborted pyEfis.
Safety and Compliance reviewed the gateway remedy before its merge and ruled on the wider rule (GW-7).

- **GW-5 changes.** Its mitigation gains a fourth condition: `rpi_bno055` applies no offset that
  is not a finite number (fix-gateway#533), and the menu treats one as unavailable (pyEfis#856).
  The residual is the one GW-5 already carried: a dropped offset steps the displayed pitch by up to
  10 deg with valid flags, and a NaN is one more trigger for the drop, not a new outcome. The
  severity is unchanged. H6's fix and test columns are extended to match.
- **GW-7 is added.** The `PITCHSET` path is one case of a wider one: any float key can hold a NaN
  with clean flags, and every consumer that compares it against a threshold gets false. The
  severity follows the worst consumer. The likelihood is flagged for analysis, not scored.
- **O16 is added** for every key but `PITCHSET`, and for the database-level rule.
- **Checked:** `_store` and `annunciate.evaluate` at fix-gateway `dev` e8020339 and `setColors`
  at pyEfis `dev` 7d7261a6, by reading; #533's test run on both sides by Safety and Compliance;
  #856's tests as reported by its author (3 failed and 2 errors on `dev`, all pass on the fix), not
  rerun here. **Not checked:** what the PFD widgets draw from a NaN, and which
  source plugins other than the three filtering ones can emit one. Neither fix was run on a BNO055
  or the bench.

### 2026-12-13: the altitude the terrain displays read

A weekly study, against AC 20-185A Appendix C.1, asked whether the terrain caution
colouring is driven by baro altitude, which reads high in cold air and so shows terrain lower than
it is. On pyEfis `dev` it is not: the SVS camera (AI-SVS-002, SVSALT1, pyEfis `a64a3f0c`) and the
map's caution bands (MAPALT1) read `TALT`, and tests hold both against a baro change. No new row.

- **TER-3 changes.** It now covers the map's caution bands as well as the SVS camera, names the
  sign of the error (a height that reads high shows terrain low), and names the one path left for
  a baro error: a `TALT` writer whose height is barometric. The severity is unchanged, as TER-2.
- **O15 is added** for that path, fix-gateway's `mavlink` writer.
- **Checked:** every `TALT` writer and its declared datum in fix-gateway `dev`
  `src/fixgw/database/writers.yaml` (`gpsd`, `mavlink`, `navigator_adapter`; the simulators
  `demo`, `fgfs`, `xplane`); `tests/arch/test_key_writers.py` pins that set to `LAT`'s and
  `LONG`'s, and `dynon` no longer writes `TALT`. The ArduPilot default is from
  `libraries/AP_NavEKF/AP_NavEKF_Source.cpp` on ArduPilot `master` (`1_POSZ`, default `BARO`).
  PX4 and other autopilots were not checked. The pose's 2 s vertical-speed extrapolation
  (`pose.py`) uses the baro `VS` between `TALT` samples; at 5 Hz `TALT` its share is a few feet.

### 2026-12-11: two lanes, slice 1 (CERT13a)

**Record:** fix-gateway#227 (merged 2026-11-22, CI green on the merge commit `7df2e191`): the
two-lane example configs `src/fixgw/config/two_lane_1.yaml`, `two_lane_2.yaml` and
`canfix/two_lane_map.yaml`; the CI test `tests/integration/test_two_lanes.py`; and the Beelink
bench runs in `doc/evidence/aer-6243-two-lanes/`. The design is the makerplane brief
`briefs/redundant_lanes.md`, whose section 10 proposes the rows below.

- **GW-3 changes.** It gains the cross-lane mechanism (brief gap Q3) and, as a mitigation, the
  lane-tagged rule in `two_lane_map.yaml` with `test_cross_lane_attitude_is_not_ingested`. The
  severity is unchanged: Cat for attitude, by PFD-2. The credit is for the shipped two-lane
  example only. O5 is narrowed to match, and stays open.
- **A6 is held, not rewritten.** Its text stays as written for every installation until the
  edition that credits lane 2's reversionary display (brief L5, pyEfis#646), and then is
  rewritten only for an installation with two lanes. The brief proposed rewriting it when slice 1
  lands. That trigger is too early, for two reasons. First, no installation has two lanes: the
  only two-lane configuration is fix-gateway's example, run on the bench. Second, slice 1 proves
  that lane 2's gateway keeps its data live and takes the lead when lane 1 dies. It does not put
  that data in front of the pilot. Until L5, lane 2 has no reversionary PFD, so a single host,
  process or gateway failure on lane 1 still takes attitude, altitude, airspeed and heading off
  the glass the pilot flies. A6 written for two lanes now would say those losses no longer share
  one cause, and on the panel they still do.
- **No credit for PFD-1, PFD-3, PFD-5 or PFD-7.** Their mechanisms and mitigations are unchanged
  until the reversionary-display slice (pyEfis#646) lands with its test. The standby still
  carries those cells (A1, A2).
- **Not entered here, by scope.** Slice 1 also pins that a cut bus gives two leaders (brief gap
  Q1, `test_partition_today_makes_two_leaders`). That is the proposed GW-6, an autopilot-command
  condition that waits on quorum hardening (brief L4). GW-1's two-lane effect waits on L2 and L5,
  PFD-2/4/6/8 on the comparator (L3), and the LANE rows on L3 and L5.

### 2026-11-25: display timing under sustained load on the bench Pi 5 (CERT20b)

**Record:** [`docs/evidence/cert20b_hot_soak/README.md`](../evidence/cert20b_hot_soak/README.md),
with the commands, scripts and raw logs beside it. The run is pyEfis#571; the pass line, verdict
and scope were added to the record by pyEfis#577.

- **Result.** The PFD keeps its rate on the bench Pi 5 at room ambient. The run was 32 min of
  the full stack (fix-gateway and pyEfis on eglfs, cycling every screen), compared over a cool
  window (the first 10 min) and a hot window (the last 10 min). The SoC was never throttled: the
  `get_throttled` bits were 0 in every sample. It plateaued at 62-68 C, about 12 C under the
  Pi 5's 80 C soft limit.
- **Pass line (project owner, 2026-11-25),** for every SVS screen (PFD, PFD_AI_ONLY,
  MAP_CTL_TEST) in both windows:

  | Limit | Worst measured | Verdict |
  |---|---|---|
  | Median frame interval 66.7 ms or less | 44.1 ms | pass |
  | p99 frame interval 100 ms or less | 70.8 ms | pass |
  | Longest gap 150 ms or less, outside a screen switch | 96.5 ms | pass |
  | Roll data-to-glass p99 120 ms or less | 104.2 ms | pass |
  | Hot at most 10% worse than cool (median interval, p99 interval, roll p99) | +5.8% | pass |

  Every limit passes. The tightest is roll data-to-glass p99: 104.2 ms against 120.
- **The latency line covers the display only.** The 120 ms is data-to-glass inside the display:
  from the gateway's input to the buffer swap. No sensor latency is in it, and the panel's
  scanout is not in it either. Whether the full sensor-to-glass path meets the 100 ms in
  AC 25-11B section 5.9 is unverified until a source's own latency is measured. A source can
  exceed that budget on its own: CERT13h2's late OnSpeed altitude is one. "Passes the latency
  line" is not a statement about the whole path.
- **Hot-soak and thermal-limit testing is out of scope now** (project owner's ruling,
  2026-11-25). It comes later in the program as environmental testing on flight-ready hardware,
  not on this bench. This result says nothing about the display with the SoC held at its limit,
  and no follow-on on this bench is planned.
- **What it changes here.** No row. It is evidence that, on this bench, sustained load does not
  slow the PFD past the pass line; it is not a mitigation for a hung display (section 3.1.1, O8),
  which is a stall, not a slow frame. It does not close the CAS-7 measurement either: that asks
  for CAS quiet against 12 unacknowledged messages flashing, and this run did not vary CAS.
