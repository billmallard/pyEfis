# What the consumers of a float key do with a NaN

**Nothing in this stack is certified, approved, TSO'd or compliant with any standard named
here.** No authority has reviewed this survey. It is evidence for one row of the functional hazard
assessment (`fha_avionics_stack.md`, GW-7 and open item O16), written for Experimental
Amateur-Built use.

**Surveyed:** pyEfis `dev` 19f0319d and fix-gateway `dev` a6b7352f, 2026-12-20.
**Re-run (pyEfis half):** after NANDISP1 (pyEfis#943), at 1dbc1228, 2026-12-21. The
"After NANDISP1" column in sections 3 and 4 gives the new outcomes; section 7 says what was run
and what is left.

## 1. The question

GW-7: a float key can hold a NaN with its flags clean. fix-gateway's `database._store` coerces with
`float()`, which accepts the text `nan`, then bounds the value by comparison, and a NaN fails every
comparison. Netfix sends it on as `KEY;nan;00000`. pyEfis's client (`pyavtools.fix`, the item's
`value` setter) does the same `float()` and the same comparison clamp, so the NaN reaches every
pyEfis widget with old, bad and fail all false. Because `nan != nan`, the client also emits
`valueChanged` on every write of it, repeated or not.

GW-7 was rated Catastrophic on its worst known consumer (the pitch offset, GW-5) and held there
until the other consumers were surveyed. This is that survey: for each widget and check that reads
a float key, what it shows or decides when the value is NaN with clean flags.

## 2. How it was checked

- **Run.** `evidence/nan_survey/nan_probe.py` builds each primary-flight and engine widget against
  the pyEfis test database, gives the key a finite value, writes NaN with clean flags, and paints
  the widget. Each case runs in its own process with a real `QApplication` and no test harness,
  so an exception in a slot or a paint reaches PyQt6 as it does on the glass. pyEfis installs no
  `sys.excepthook`, and PyQt6 then calls `qFatal`: the process aborts (exit -6, SIGABRT). The
  commands and the rendered frames are in `evidence/nan_survey/`.
- **Read.** Every other row was traced by reading the code, from the key's slot to the line that
  draws or decides. A row marked *read* was not run. Where the outcome depends on what Qt does
  with a NaN coordinate or angle, which is undefined, the row says so.

![Each widget with its finite value, then after the NaN; a dark red panel is a process that aborted](evidence/nan_survey/widgets_before_after.png)

![The attitude indicator over a NaN pitch, two of 8 runs](evidence/nan_survey/ai_pitch_nan_runs.png)

The outcome classes are the ones the pilot meets:

- **Abort**: the pyEfis process exits. Every instrument on that display leaves the glass until it
  restarts (FHA PFD-1, PFD-3, PFD-5, PFD-7).
- **Misleading**: a value or a cue that is wrong and shown valid.
- **Blank**: the pointer, needle or symbol is not drawn, with no failure flag.
- **Text `nan`**: the readout prints `nan` in its normal colour.
- **Silent non-alarm**: a threshold test is false, so a warning or alarm colour, cue or
  annunciation is not raised, or one already raised is cleared.

## 3. pyEfis: primary flight widgets

| Widget (shipped PFD) | Key | Outcome with NaN, flags clean | Line | How | After NANDISP1 |
|---|---|---|---|---|---|
| Airspeed tape | IAS | **Abort** on the write. The slot redraws the numeric box, which does `int(self._value / ...)` | `instruments/NumericalDisplay/__init__.py:201`, from `instruments/airspeed/__init__.py:503` | Run | **Fail look**: the failed-tape X and the readout's XXX. Run (probe, test) |
| Altimeter tape (numeric box on, as shipped) | ALT | **Abort** on the write, same line | `NumericalDisplay/__init__.py:201`, from `instruments/altimeter/__init__.py:506` | Run | **Fail look**: failed-tape X, readout XXX. Run (probe, test) |
| HSI | HEAD | **Abort** at paint: `round(self._heading / step)` | `instruments/hsi/__init__.py:1131` | Run | **Fail look**: HDG flag, numerals hidden, MAG readout red XXX. Run |
| Heading box | HEAD | **Abort** at paint: `int(value) % 360` | `instruments/hsi/__init__.py:2982` | Run | **Fail look**: red XXX. Run |
| Wind display | HWIND, XWIND | **Abort** at paint: `abs(round(value))` | `instruments/wind/__init__.py:167` | Run | **Fail look** on that row: dim dashes. Run |
| Any of the four above, display restarted while the gateway still holds the NaN | IAS, ALT, HEAD | **Abort** again while the widget is built, so the display does not come back until the key holds a number | as above | Run (airspeed, altimeter, HSI) | Builds and shows the fail look; the next number clears it. Run (all four, the h:mm readout, the AI and the heading tape) |
| HSI | ROT (turn-rate arc, on by default) | **Abort** at paint: `int(round(-d * 16))`; the cap and the near-zero test are both false for NaN | `hsi/__init__.py:1056` | Read | Turn trend withdrawn, as on a failed ROT. Read; the sweep survives |
| HSI | TOFROM, NAVTYPE, BRGnSRC, ADF1FREQ | **Abort** at paint or in a slot, each an `int(round(...))` of the value | `hsi/__init__.py:1276`, `:2772`, `:2087`, `:2250` | Read | Read as unknown, as an absent key: no TO/FROM, no type tag, no bearing source, ADF frequency dashes. **No fail look of their own** (named in the PR). Read |
| Airspeed tape TAS box; airspeed box | TAS, GS, IAS | **Abort**: `str(int(round(...)))` | `airspeed/__init__.py:845`, `:971` | Read | TAS box dashes (`tape_invalid`); airspeed box XXX. Run (probe, sweep) |
| VSI trend tape (`Alt_Trend_Tape`) | VS | **Abort** in the slot: `str(int(self._vs))` | `instruments/vsi/__init__.py:904`, `:907` | Read | **Fail look**: XXX, graduations and bar hidden. Run (sweep) |
| Selected-altitude box on the altimeter tape | ALTSEL | **Abort** at paint | `instruments/altimeter/altsel.py:158` | Read | Dashes (`BugBinding.state` invalid). Read; the sweep survives |
| Baro box, hPa units | BARO | **Abort** at paint; in inHg (the default) it prints `nan` | `altimeter/__init__.py:605` | Read | Red XXX in both units. Read |
| Mode annunciator; autopilot target boxes | VSSEL, IASSEL, APALTREF, ALTSEL, HEADBUG | **Abort** at paint, while that mode or box is shown | `instruments/autopilot/fma.py:102-111`; `instruments/autopilot/__init__.py:745` | Read | Mode name without a target, or dashes (`BugBinding.state`). Read; the sweep survives |
| Attitude indicator | PITCH | **Misleading.** In 8 repeated runs, from 10 deg nose-up, the picture either filled with sky with no horizon and no ladder (6 runs) or held the last pitch (2 runs). With roll then moved to 30 deg, no run showed the bank: the picture stayed wings-level or broke into a wedge. No flag in any run. It came back within frames of PITCH holding a number again. The unusual-attitude chevrons are suppressed (every test false); with synthetic vision on, the view is clamped to +89 deg nose-up | `instruments/ai/ai_widget.py:2206` (slot), `:1813-1815` (chevrons), `:1631` (SVS clamp) | Run (no SVS); SVS read | **Attitude fail**, as on a failed PITCH; FD, FPM and chevrons go with it. Run (test: NaN, +inf, -inf) |
| Attitude indicator | ROLL | **Misleading or blank.** The picture is drawn through `rotate(nan)`: in the run the sky and ground vanished and only the aircraft symbol stayed, with no flag. The excessive-bank caution is suppressed | `ai_widget.py:1720-1725`, `:1887` | Run | **Attitude fail**, as on a failed ROLL. Run |
| Attitude indicator | ALAT, AOA | **Silent non-alarm**: no slip caution, no pitch-limit cue | `ai_widget.py:1884`, `:1964` | Read | ALAT: attitude fail, as a failed ALAT gives today; AOA: pitch-limit cue withdrawn, as on fail. Read |
| Flight director | FDPITCH, FDROLL (or PITCH, ROLL) | **Misleading.** The clamp `max(lo, min(hi, nan))` returns its upper bound, so the pitch cue pins at full fly-down and the cross-pointer roll bar at full right | `ai_widget.py:1375`, `:1388` | Read | FD withdrawn on a non-finite FDPITCH, FDROLL or attitude. The clamp itself is unchanged and no longer sees one. Read |
| Flight path marker | VS, GS, TRACK, HEAD, MAGVAR | **Misleading.** The marker is kept and pinned to an edge of its box; a NaN GS passes the minimum-speed gate | `ai_widget.py:1268`, `:1326-1327` | Read | Marker withdrawn, as on a failed input; a non-finite MAGVAR removes the SVS as a bad one does. Read |
| Heading tape (`DG_Tape`) | HEAD | **Misleading.** In the run the tape moved from 090 to 360 and showed north, valid | `hsi/__init__.py:3100` | Run | **Fail look**: red XXX window; the tape is not scrolled to north. Run |
| HSI | CDI, GSI, COURSE | **Blank.** The deviation bar, the glideslope diamond or the whole course pointer is not drawn, and no NAV or GS flag is raised | `hsi/__init__.py:1244`, `:1274`, `:1304` | Run (CDI, GSI); COURSE read | NAV flag (CDI, COURSE) or GS flag (GSI); bar or diamond withdrawn. Run (CDI, GSI); COURSE read |
| HSI | GSV, CDIV | **Silent.** A NaN glideslope validity hides the scale without a GS flag; a NaN CDI validity reads as signal present | `hsi/__init__.py:2016`, `:2024` | Read | A non-finite GSV keeps the scale up with the GS flag; a non-finite CDIV reads as no lateral signal (NAV flag). The map ND follows the same GS rule. Read (ND rule test) |
| Airspeed dial, altimeter dial, VSI dial | IAS, ALT, VS | **Blank**: no needle, no flag | `airspeed/__init__.py:212`, `altimeter/__init__.py:180`, `vsi/__init__.py:176` | Run | **Fail look**: XXX, no needle. Run |
| PFD VSI dot | VS | **Misleading.** The dot is placed by `scale_y`, whose descent branch ends in `min(float(h), nan)`, which returns `h`: the dot is drawn at the bottom of the scale, maximum descent, shown valid | `vsi/__init__.py:465-466`, `:575` | Run | **Fail look**: failed-tape X, no dot. Run |
| Airspeed trend bar (`AS_Trend_Tape`) | IAS | **Misleading**: pinned at full-scale acceleration, and held there for 3 s after the value returns | `vsi/__init__.py:672` | Read | No bar, and the history is dropped, so no rate is held after it. Read; the sweep survives |
| PFD VSI selected-VS bug | VSSEL | **Misleading**: pinned at the bottom, maximum descent | `vsi/__init__.py:465-466` (the same `scale_y`) | Read | Bug not drawn (`BugBinding`). Read |
| Turn coordinator | ALAT, ROT | **Blank**: the ball, or the airplane symbol, is not drawn; no excessive-slip caution | `instruments/tc/__init__.py:152-163`, `:224` | Run | **Fail look**: XXX on the ball or the airplane. Run |
| Value text (`ValueDisplay`) | any | **Text `nan`** in the normal colour | `instruments/misc/__init__.py:308` | Run | **Fail look**: xxx in the bad colours. Run |
| Baro knob, selected-altitude knob | BARO, ALTSEL | **Misleading write.** A knob step from NaN writes the key's maximum (31.50 inHg; the selected altitude's top) back to the gateway | `altimeter/__init__.py:716-717`, `altsel.py:82` | Read | Baro: a step writes nothing; a push sets standard with nothing saved. ALTSEL: steps as from a failed ALTSEL (sync to a usable ALT, else from 0, as today), never the key's maximum. Read |

## 4. pyEfis: engine gauges and alerting

| Consumer | Key | Outcome with NaN, flags clean | Line | How | After NANDISP1 |
|---|---|---|---|---|---|
| Arc, horizontal bar, vertical bar and numeric gauges | any engine key | **Silent non-alarm.** All four limit tests in `setColors` are false, so the value takes the normal text colour. A gauge already in alarm goes from red (`#ff0000`) to white (`#ffffff`) when the NaN arrives | `instruments/gauges/abstract.py:468-476` | Run (all four types) | **Fail colours** (`#800000`, not white) and XXX: the fail path. Run (all four) |
| Same gauges, readout and pointer | any | **Text `nan`**; the pointer or indicator line is not drawn. A segmented bar may draw as full (read) | `abstract.py:250-252`; `gauges/arc.py:186-190`; `horizontalBar.py:178-188`; `verticalBar.py:329-339` | Run | XXX; pointer at 0 in the bad colours, as on fail. Run |
| Endurance readout, `h:mm` format (shipped on the EMS2 fuel page) | ENDUR | **Abort** at paint: `int(float(seconds))`. The gateway's fuel computer writes 86400 s rather than NaN on a NaN flow (section 5), so this needs a NaN from another writer of ENDUR | `instruments/gauges/numeric.py:33`, from `:60` | Run | **Fail look**: XX:XX. Run |
| Vertical bar peak and lean modes | EGT, CHT | **Latches.** A peak reset or lean press while the value is NaN stores NaN as the reference, and every later comparison is false until the next reset, after the data has recovered | `verticalBar.py:94-98`, `:195-202`; `abstract.py:501` | Read | A reset while non-finite stores 0.0, not NaN, so nothing latches; the peak readout shows the fail look meanwhile. Read |
| Hottest-cylinder selection | CHT, EGT | **Silent.** A NaN score stops the swap loop, so a hotter cylinder held off screen is not promoted into view while the NaN lasts | `screens/screenbuilder_cylinders.py:189`, `:203-207` | Read | Shown as failed: takes a slot, xxx. Run (test) |
| Gauge knob edit on an int request key; radio tuning knob | the edited key | **Abort** on the first knob detent: `int(round(value))` | `abstract.py:713`; `gauges/radio_tuning.py:89` | Read | A step from an unavailable value writes nothing. Read |
| Annunciator value lamp | any | **Misleading**: `bool(nan)` is true, so the lamp lights. Value lamps are capped at status or advisory | `instruments/annunciator/__init__.py:200` | Read | **Unchanged**: lights. No fail look on the lamp (named in the PR; the look is Bill's). Read |
| Annunciator `when:` lamp | any | **Silent non-alarm**: `OILP lt 25` is false, so the lamp stays off | `instruments/annunciator/__init__.py:195`, `instruments/conditions.py:96` | Read | **Unchanged**: silent. Left out (named in the PR). Read |
| Annunciator enum lamp | any | Guarded (`math.isfinite`) | `annunciator/__init__.py:182` | Read | Guarded, unchanged |
| Described instruments | any, and their limits | Guarded: a NaN value or limit is treated as missing. The readout and pointer are blank, with no fail look, and no alarm colour | `instruments/described/evaluate.py:138` | Read | Guarded, unchanged |
| CAS window and tone | CASSEQ, CASCNT, CASTOP | Not exposed: int keys, which the client refuses NaN for. pyEfis takes no float threshold decision for CAS | `instruments/cas/model.py:218-230` | Read | Not exposed, unchanged |
| Link watchdog | frame timing | Not exposed: a NaN still arrives as a frame | `fix_watchdog.py:110` | Read | Not exposed, unchanged |

## 5. fix-gateway

Most gateway consumers run as database callbacks on the writer's thread. `database._call_each`
(`src/fixgw/database.py:229-239`) catches and logs an exception there, so a raise kills no thread:
the consumer's output stops being written, goes old after its time-to-live, or stays frozen with
clean flags if that is 0. Plugins with their own loop are noted.

| Consumer | Key | Outcome with NaN, flags clean | Line | How |
|---|---|---|---|---|
| `annunciate`, low and high limits | every annunciated key | **Silent non-alarm, and an alarm already raised is cleared.** Every comparison, the deadband hold included, is false, so `annunciate` is set false. Run on the shipped configuration: a fuel tank in low alarm, then `nan` through `plugin_write` (the netfix `@w` path), reads `(nan, False, False, False, False, False)` with the alarm cleared; a NaN written to a healthy tank raises none | `src/fixgw/plugins/annunciate.py:224`, `:232`, `:239` | Run (2 tests, both fail on `dev`) |
| `annunciate`, start bypass | as above | The bypass releases on `x > low limit`, which stays false: the alarm stays bypassed while the NaN is held | `annunciate.py:209` | Read |
| `cas`, nav source | NAVSRC (a float key, on the `state_persist` list) | **CAS lost.** `int(round(NAVSRC))` raises on every cycle; the loop catches it and skips the publish, so every CAS key goes old and the displays show CAS FAIL. A NaN that `state_persist` stored is restored at every boot, so the loss comes back with every power-up | `src/fixgw/plugins/cas.py:538`, `:670-684`; `config/connections/state_persist.yaml` | Run (raises on `dev`) |
| `compute` sum and average | e.g. FUELQT, a CHT average | **Propagates** the NaN to the output with clean flags | `src/fixgw/plugins/compute.py:241` | Read |
| `compute` max, min, span | e.g. hottest CHT | **Depends on input order**: NaN out if the NaN input is first, otherwise that input is silently left out | `compute.py:372-375` | Read |
| `compute` select | NAVSRC, the bearing selectors | Raises in the callback: COURSE, CDI, GSI and the rest stop updating. COURSE has a time-to-live of 0, so it freezes with clean flags | `compute.py:892`; `config/database/ahrs.yaml:262` | Read |
| `compute` derived keys | DALT, PALT, TRACKM, XTE, wind, HWIND, XWIND | **Propagate** with clean flags (GW-4's mechanism with a NaN input) | `compute.py:198`, `:996`, `:1345-1433` | Read |
| `fuel` | fuel flow, FUELREM, ENDUR | **Misleading.** A NaN flow makes `used` NaN until the next load, so FUELREM is `max(0.0, load - nan)`, which is 0.0, with clean flags; on the NaN sample ENDUR is `min(86400.0, nan)`, 24 h, with clean flags | `src/fixgw/plugins/fuel/computer.py:111`, `:315`, `:329` | Read |
| Inner loop altitude datum | ALT and the autopilot's own altitude | **Wrong command.** A NaN first reading makes the datum offset NaN for good, so the altitude target sent to the autopilot is NaN, and the miscompare test is always false; a later NaN makes the offset creep at its drift limit. The vertical-speed ramp's stop test is always false, so the ramp runs past its altitude limit | `src/fixgw/inner_loop.py:227-233`, `:239-242`; `src/fixgw/plugins/mavlink/inner_loop.py:413`, `:427-429` | Read |
| `mavlink` trims | TRIMP, TRIMR, TRIMY | `int(nan * 10)` raises; the plugin drops and reopens the link on every pass, so the keys it writes go old on and off while the NaN is held | `src/fixgw/plugins/mavlink/Mav.py:610-613` | Read |
| `gdl90_out` | position, altitude, speed | `int(round(...))` raises in the plugin's own loop, which has no handler: GDL90 output to an EFB stops until the gateway restarts | `src/fixgw/plugins/gdl90_out/messages.py:61`, `:68`; `gdl90_out/__init__.py:464-478` | Read |
| `state_persist` | the persisted keys | Stores a NaN (JSON accepts it), restores it at boot with clean flags; `!=` is always true for NaN, so it rewrites the file every second while the NaN is held | `src/fixgw/plugins/state_persist/__init__.py:70`, `:87`, `:100` | Read |
| `rpi_bno055` | PITCHSET | Guarded (`math.isfinite`) | `rpi_bno055` (fix-gateway#533) | Run (with #533) |
| `dronecan`, `avionicsduino`, `fgfs` | their inputs | Guarded at ingest | as in GW-7 | Read |
| Limits (aux values) | `lowAlarm`, `highAlarm` and the rest | `set_aux_value` coerces and bounds a limit the same way, so a NaN limit is stored, and every test against it is false in `annunciate` and in the pyEfis gauges: that limit never alarms | `src/fixgw/database.py:194-211` | Read |

## 6. What this changes in GW-7

**GW-7 stays Catastrophic, now on the consumers themselves.** Its rating rested on one path
(`PITCHSET`), which is fixed. The survey finds three more routes to a Catastrophic or Hazardous
effect, two of them run:

1. **Misleading attitude, unflagged (PFD-2, Cat).** A NaN `PITCH` fills the attitude indicator
   with sky, no horizon and no ladder, or holds the last pitch, and it stops showing bank, with
   valid flags and no chevrons, for as long as the NaN lasts. A NaN `ROLL` blanks the sky and ground with no flag. The flight director
   pins at full fly-down and full right. Run, 8 of 8 times.
2. **Every display on the bus, at once (PFD-1, PFD-3, PFD-5, PFD-7).** A NaN on `IAS`, `ALT` or
   `HEAD` aborts the pyEfis process, and a restart aborts again while the gateway holds the value.
   Every display that shows a PFD subscribes to those keys, so one bad value takes all of them off
   the glass together: a common-cause loss that a second pyEfis display does not cover. Only the
   independent standby (A2) is left. Run.
3. **Missed exceedance and wrong fuel figures (EMS-2, Haz).** An engine or fuel alarm already
   showing is cleared, on the gauge and in `annunciate`, and a NaN raises none. FUELREM reads 0 and
   ENDUR 24 h with clean flags. Run (alarms); read (fuel).

Also found: a NaN `NAVSRC` stops the whole CAS cycle, at every boot once persisted (run); the
inner loop can send the autopilot a NaN altitude target (read).

**Likelihood is still not scored.** It needs a writer that emits a non-finite value. This survey
covers consumers. The sources are open, as before: three ingest plugins filter, the rest are
unsurveyed, and netfix `@w`, `state_persist` and the initial configuration accept one.

**What the candidate remedy covers.** The database rule drafted as fix-gateway#537 (a non-finite
write is not stored; the item keeps its last finite value and is flagged bad) reaches every row
above that starts at a key value, gateway and pyEfis alike, because no consumer then sees a NaN. It
does not reach three things, which the item should take or name:

- **Limits.** A NaN aux value (`lowAlarm` and the rest) takes the same path through
  `set_aux_value` and silences that limit.
- **pyEfis on its own.** A widget that turns any value into an integer still aborts on a NaN from
  anywhere other than the gateway. The display must not abort on a value it is handed (the GW-7
  remedy text already says so; only the pitch-offset entry is fixed).
- **The persisted file.** A NaN already in the `state_persist` file is restored at boot. The rule
  stops it at the write, provided the restore takes the same path; a test of that path is in
  #537's definition of done.

## 7. After NANDISP1 (pyEfis#943)

pyEfis now treats a non-finite value (NaN, -NaN, +inf, -inf) as a failed value, decided where it
already decides validity (Architecture's ruling on pyEfis#943): `non_finite()` in `pyefis.common`,
called from `BugBinding.state`, `tape_invalid` and the gauge base's `setValue`, and a widget-local
guard in each widget with its own value slot. The value is never stored as drawn state, the
widget draws its existing fail look, and the next finite value clears it. A knob step from an
unavailable value writes nothing.

**What was run, at 1dbc1228:**

- `evidence/nan_survey/nan_probe.py`: every case exits 0 and paints, the three restart cases
  included; the four gauges in alarm now take the fail colours (`#800000`) instead of going white.
  The output is in `evidence/nan_survey/README.md`, and the frames, beside the same cases on
  `dev`, in `evidence/nan_survey/nandisp1_before_after.png`.
- `tests/safety/test_nan_display.py`: each Run row above with NaN, +inf and -inf, and eight
  restart cases; each grab must be the widget's own fail look, pixel for pixel. All fail on
  `dev`.
- `tests/safety/test_nan_sweep.py` (`tools/nan_sweep.py`): every registry instrument type built
  with NaN, then +inf, in every float key, at build and live, each in its own process with no
  exception hook. All 42 types survive both.

**Left out, for O16:**

- **No fail look to draw**, so only the abort is removed: the HSI's TO/FROM, nav type, bearing
  source and ADF frequency read as unknown (as an absent key); `TurnCoordinator_Tape` keeps its
  last value. A look for these is Bill's call.
- **Annunciator lamps**: a value lamp still lights on a NaN (`bool(nan)`), and a `when:` lamp
  still stays dark. Neither has a fail look; the lamp's look is Bill's.
- **Limits**: a NaN `lowAlarm`/`highAlarm` aux value still silences that limit on the gauges, as
  in `annunciate`. The item scoped key values only.
- **The gateway** (section 5) is fix-gateway#537's, and `pyavtools.fix` is upstream.

## 8. After NANKEY1 (fix-gateway#645)

The database now refuses a NaN or an infinity written to a float key or to any of its aux values,
from every writer: the key keeps its last finite value and its time stamp and reads bad until a
finite value is written (`_refuse`, `_refuse_aux`, `_bad_now` in `src/fixgw/database.py`; the
clear rule in fix-gateway `doc/database.rst`). Through the gateway, no row in sections 3 to 5 is
handed a non-finite value any more; each gets the last finite value with the bad flag.

- **Limits** (section 7) are covered: a non-finite limit is not stored, the kept limit still
  alarms, and the item reads bad.
- **The readouts with no fail look and the annunciator lamps** (section 7) can no longer be
  handed a non-finite value through the gateway; they behave as section 7 says only if one
  reaches pyEfis some other way.
- **What a reader now sees is a stale value flagged bad.** A consumer that honours the flag shows
  or treats it as bad: the pyEfis gauges (pyEfis#952) and the inner loop's altitude datum, which
  is not fed a bad `ALT`. The other gateway consumers in section 5 were not re-checked for it.
- **Infinities** are covered by the gateway rule alone. The FIX client library (`pyavtools.fix`)
  clamps every value to the key's bound before a widget sees it, so an infinity from any other
  FIX server is drawn valid at the bound; pyEfis's own guard (section 7) only ever sees a NaN.
- **A NaN `min` or `max`** in a key's own configuration still turns that clamp off with no log.
  The rule covers written values and limits, not the bounds.
- **Likelihood** is still not scored, and the survey of the source plugins is still open. With
  the rule in place it would rate how often a key reads bad, not how often a reader is misled.

`tests/test_nonfinite_values.py` in fix-gateway: 57 of 62 fail on 904f5b1a, the commit before the
merge, and all 62 pass on the merge 52fe8bb5 and on `dev` 619be32a. GW-7 and O16 in the assessment
carry the result.
