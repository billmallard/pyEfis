# NANDISP1 audit: integer conversions of FIX-key values in src/pyefis/instruments

Branch `aer-8619/nandisp1-non-finite`: audited at 3508dce9 against `git diff origin/dev -- src`; the
six sites it found open were fixed in 1dbc1228 (marked below). Made for pyEfis#943's scope:
"every integer conversion site ... List them in the PR."
Scope: `int(`, `round(` (one-argument form, which returns int and raises on NaN/inf),
`math.ceil/floor` -> `int`, and `%d` / `:d}` formatting applied to a FIX key value or state
derived from one. Key types from `fgw-dev/src/fixgw/config/database/*.yaml`.

Python facts relied on: `int(nan)`, `round(nan)`, `math.ceil(nan)` raise ValueError;
`int(inf)`, `round(inf)`, `math.ceil(inf)` raise OverflowError. No `sys.excepthook` is set
anywhere in `src/`, so an exception escaping a Qt virtual (paintEvent, mouse/key handler)
reaches PyQt6's default handler, which calls qFatal (aborts the process).

Starter-grep hits that are pure geometry or config (ignored per the brief):
edit_focus.py:76, airspeed/__init__.py:109/145, altimeter/__init__.py:90/120/169,
vsi/__init__.py:61/63/847-861, hsi/__init__.py:716-731/844/861/1161-1162,
ai/svs_gl.py:671-672/890-891, ai/svs.py:220/238, map/__init__.py:1380,
map/layers/__init__.py:793, tab_section/__init__.py:179, misc/__init__.py:185-201.
`%d` hits that only format key names, log lines, counts or loop indices (e.g. `"TFC%dTGT" % n`,
`"AUD%d%s"`, `"COM%d" % self._radio_id`, perf/log lines, weather/__init__.py:396) are also omitted.

## Table

### live_binding.py
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| live_binding.py:175 | `int(round(float(raw)))` (enum/index_ladder) | MAPORIENT, MAPNDMODE, MAPDCLTR, MAPSTYLE (the map's enum binds) | NOT A FLOAT KEY | All shipped enum binds are int keys (map.yaml). If a screen pointed an enum `*_key` at a float key: NaN caught (ValueError), inf raises (except omits OverflowError). |

### airspeed/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| airspeed/iassel.py:47 | `int(hi)` | IASSEL `max` metadata | NOT A KEY VALUE | Item range metadata, not the value. |
| airspeed/iassel.py:51 | `int(max(lo, min(hi, value)))` | IASSEL / IAS | GUARDED | Inputs only from :63/:76, both guarded. |
| airspeed/iassel.py:63 | `int(ias + 0.5)` | IAS | GUARDED | `Airspeed_Tape._current_ias` and `AutopilotPanel._current_fn` return valid=False on `non_finite`. |
| airspeed/iassel.py:76 | `int(round(base))` | IASSEL (else IAS) | GUARDED | `is_set()` needs `BugBinding.drawable()` (STATE_INVALID on non-finite); fallback is the guarded synced value. |
| airspeed/__init__.py:314 | `int(round(self.Vne * 1.25))` | IAS aux `Vne` | NOT A KEY VALUE | An aux, read once in `__init__`; outside NANDISP1 (a NaN aux would raise here). |
| airspeed/__init__.py:660 | `int(round(self._iassel.value))` | IASSEL | GUARDED | BugBinding.state via `ias_target_set()` -> `is_set()` -> `drawable()`. |
| airspeed/__init__.py:865 | `int(round(self._tas))` | TAS | GUARDED | `_tas` stored raw, but `tas_text` returns `---` first on `tape_invalid(self.tas_item)`. |
| airspeed/__init__.py:991 | `int(round(d))` | IAS / TAS / GS (box mode) | GUARDED | `Airspeed_Box.setASData`: `non_finite(d)` -> "XXX". |

### altimeter/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| altimeter/altsel.py:56-57 | `round_to_step`: `int(q + 0.5)`, `int(n*step)` | ALT | GUARDED | `current_alt` (tape `_current_alt`, autopilot `_current_fn`) valid=False on `non_finite`. |
| altimeter/altsel.py:82 | `int(max(lo, min(hi, value)))` | ALTSEL | GUARDED | `step()` uses `binding.value` only when `drawable()`; ALTSEL is int (gcu.yaml) anyway. |
| altimeter/altsel.py:158 | `str(int(round(conv(binding.value))))` | ALTSEL | GUARDED | `binding.drawable()` (BugBinding.state); int key anyway. |
| altimeter/__init__.py:516 | `round(self._altimeter / self.round_to)` | ALT | GUARDED | never stored: `Altimeter_Tape.setAltimeter`; branch sits behind `if self._nonfinite`. |
| altimeter/__init__.py:618 | `"{0:d}".format(int(round(v * HPA_PER_INHG)))` | BARO | GUARDED | Only caller `_paint_baro` takes the XXX branch on `item.fail or non_finite(item.value)`. |
| altimeter/__init__.py:728 | `int(round(item.value * HPA_PER_INHG))` | BARO | GUARDED | `baro_step` returns early on `non_finite(item.value)`. |

### NumericalDisplay/ and gauges/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| NumericalDisplay/__init__.py:216 | `int(self._value / 10**scroll_decimal)` | any readout (IAS, ALT tapes) | GUARDED | never stored: `NumericalDisplay.setValue`. |
| gauges/abstract.py:736 | `int(round(value))` | gauge encoder key (int dtype) | GUARDED | `_encoder_write` returns on `self._nonfinite or non_finite(value)`. |
| gauges/verticalBar.py:200 | `str(round(dv))` | gauge key | GUARDED | gauge setValue holds 0.0; peak text gated `not self.failed`. |
| gauges/numeric.py:33 | `int(float(seconds))` (h:mm) | h:mm gauge key (e.g. ENDUR) | GUARDED | gauge setValue holds 0.0; `getValueText` returns the X mask while `self.failed`. |
| gauges/radio_tuning.py:89 (via gauges/abstract.py:699) | `int(round(float(report_mhz) * 1000))` | gauge radio key | GUARDED | `_radio_detent` returns on `self._nonfinite`; value is held 0.0. |
| gauges/radio_tuning.py:89 (via radio/__init__.py:337) | `int(round(float(report_mhz) * 1000))` | COMSTDFREQd, NAVnSTDFREQ (float) | FIXED (1dbc1228) | `ComRadio._standby_report` checks fail/old only; a knob/touch detent with no active edit seeds from NaN/inf and raises (ValueError/OverflowError). |

### radio/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| radio/__init__.py:183 | `int(value)` | `radio_id` option | NOT A KEY VALUE | Screen option. |
| radio/__init__.py:352 | `int(khz)` | tuner target | NOT A KEY VALUE | Int target built by the tuner; a non-finite seed raises earlier at radio_tuning.py:89. |
| radio/__init__.py:741 | `int(round(float(item.value)))` | NAVnTYPE (float) | GUARDED | `non_finite(item.value)` -> `("", LAMP_STALE)` at :737. |
| radio/xpdr.py:131/134 | `int(value)`, `"%04d"` | XPDRCODE (int) | NOT A FLOAT KEY | |
| radio/xpdr.py:357 | `int(item.value)` | XPDRSPECIAL (int) | NOT A FLOAT KEY | |
| radio/xpdr.py:401, 412 | `int(item.value)` | XPDRMODE (int) | NOT A FLOAT KEY | |
| radio/xpdr.py:446 | `"PA %d" % int(round(float(item.value)))` | XPDRALT (int) | GUARDED | `non_finite(item.value)` check at :442; int key anyway. |

### audio/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| audio/__init__.py:169-174 | `int(round(float(value)))`, `"%d"` | AUDhVOL, AUDhALRTV, AUDhAUXV, AUDSQL (int) | GUARDED | `level_usable` adds `non_finite`; all four keys are int anyway. |
| audio/__init__.py:221 | `int(value)` | `station` option | NOT A KEY VALUE | |
| audio/__init__.py:300 | `int(item.value)` | AUDhMIC (int) | NOT A FLOAT KEY | |
| audio/__init__.py:322, 388 | `int(item.value)` | AUDMODE (int) | NOT A FLOAT KEY | |
| audio/__init__.py:332 | `int(item.value)` | AUDPATH (int) | NOT A FLOAT KEY | |

### autopilot/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| autopilot/__init__.py:283 | `int(round(value)) % 360` (wrap clamp) | HEADBUG (sync from HEAD) | GUARDED | `TargetEditor.value()` needs `drawable()`; `synced_value` needs `_current_fn` valid (non_finite -> False). |
| autopilot/__init__.py:342-343 | `int(round(float(value)))`, `"%+d"` | VSSEL (int) | GUARDED | Callers (:750, vsi/__init__.py:296) pass `TargetEditor.value()` (drawable gate); int key anyway. |
| autopilot/__init__.py:747 | `int(round(ed.binding.value))` | ALTSEL | GUARDED | `ed.binding.drawable()` checked first. |
| autopilot/__init__.py:753-755 | `int(round(float(v)))`, `"%03d"` | HEADBUG, IASSEL | GUARDED | `v = ed.value()` (drawable gate). |
| autopilot/fma.py:102-103, 107, 111 | `format_vs/ias/alt`: `int(round(x))` | VSSEL, IASSEL, ALTSEL targets | GUARDED | `binding.state == STATE_OK` (BugBinding.state). |
| autopilot/state.py:212, 216 | `int(str(current).split()[0])`, `"%d"` | APCMD (str) | NOT A FLOAT KEY | |

### vsi/, wind/, traffic
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| vsi/__init__.py:935, 938 | `str(int(self._vs))` | VS | GUARDED | never stored: `Alt_Trend_Tape.setVs`; `_invalid()` includes `_nonfinite` -> "XXX". |
| wind/__init__.py:176 | `abs(round(value))` | HWIND, XWIND | GUARDED | never stored: slot guard; row fail ORs `_hwind/_xwind_nonfinite` -> "---". |
| traffic.py:134-135 | `int(round(rel_ft / 100.0))`, `"%+03d"` | TFCkALT, PALT | GUARDED | `_float_or_none` returns None on non-finite (both map and svs_traffic paths). |
| traffic.py:218 | `int(tgt.value)` | TFCkTGT (int) | NOT A FLOAT KEY | |
| traffic.py:252-255 | `int(item(...).value or 0)` | TFCkTTYP, NIC, NACP, ALRT (int) | NOT A FLOAT KEY | |
| ai/svs_traffic.py:357-359 | `alt_tag(rel)`, `round(s * 2.0)` | TFCkALT, PALT, TFCkLAT/LON | GUARDED | `tfc.usable` -> `_float_or_none`; target lat/lon rejected on non-finite in `_read_fields`. |

### hsi/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| hsi/__init__.py:1076 | `int(round(-d * 16))` | ROT | GUARDED | never stored: `setRot` `_finite_changed`; `_turn_trend_shown` false too. |
| hsi/__init__.py:1151 | `round(self._heading / step)` | HEAD | GUARDED | never stored: `setHeading` `_finite_changed`. |
| hsi/__init__.py:1296 | `int(round(self._tofrom))` | TOFROM (float) | GUARDED | `setTofrom`: `_finite(..., 0)`. |
| hsi/__init__.py:1495 | `"%03d°" % (int(round(float(v))) % 360)` | HEAD, COURSE, HEADBUG, NAVnCRS (edit item) | CAUGHT | `except Exception` -> "---°" (covers OverflowError). Only `_crs_display`'s raw `_edit_item.value` can be NaN; the rest are stored-finite. |
| hsi/__init__.py:2165 | `int(round(src))` | BRGnSRC (float) | GUARDED | HSI `_finite` on BRGnSRC -> None. |
| hsi/__init__.py:2307 | `int(round(it.value))` | ADF1MODE (int) | GUARDED | `non_finite(it.value)` -> None; int key anyway. |
| hsi/__init__.py:2328-2329 | `round(f * 2.0)`, `"%d" % f` | ADF1FREQ | GUARDED | `_adf_freq_khz` returns None on `non_finite`. |
| hsi/__init__.py:2379, 2385-2389 | `int(round(src))`, `"%d %s"` | BRGnSRC | GUARDED | HSI `_finite` on BRGnSRC -> None. |
| hsi/__init__.py:2545 | `int(round(self._navsrc))` | NAVSRC (float) | GUARDED | HSI `_finite` on NAVSRC -> None. |
| hsi/__init__.py:2557 | `int(self._fplstate)` | FPLSTATE (int) | GUARDED | HSI `_finite` on FPLSTATE; int key anyway. |
| hsi/__init__.py:2559 | `int(round(self._gpssrc))` | GPSSRC (int) | GUARDED | HSI `_finite` on GPSSRC; int key anyway. |
| hsi/__init__.py:2688 | `int(round(float(self._courseSelect)))` | COURSE | GUARDED | never stored: `setCoursePointer` `_finite_changed`. |
| hsi/__init__.py:2716 | `int(self._obs_value)` | (OBS edit value) | NOT A KEY VALUE | Int set at :2688/:2756. |
| hsi/__init__.py:2726 | `int(round(float(item.value)))` | HEADBUG, NAVnCRS (edit item) | GUARDED | `_edit_step` returns on `non_finite(item.value)` at :2721. |
| hsi/__init__.py:2750 | `int(round(float(self._heading)))` | HEAD | GUARDED | `_heading_valid()` + stored-finite. |
| hsi/__init__.py:2756 | `int(round(brg))` | GPSBRG | GUARDED | `_obs_bearing` returns None on `non_finite`. |
| hsi/__init__.py:2762 | `int(round(brg))` | NAVnCRS centre / bearing keys | GUARDED | `_station_bearing` returns None on `non_finite`. |
| hsi/__init__.py:2788 | `"OBS %d" % value` | (OBS edit value) | NOT A KEY VALUE | Int from :2716/:2756. |
| hsi/__init__.py:2805-2812 | `int(str(cmd.value).split()[0])`, `int(ack.value)` | FPLCMD (str), FPLCMDACK (int) | NOT A FLOAT KEY | |
| hsi/__init__.py:2832, 2855 | `int(round(self._navtype))` | NAVTYPE (float) | GUARDED | HSI `_finite` on NAVTYPE -> None. |
| hsi/__init__.py:3073 | `f"{int(value) % 360:03d}°"` | HEAD (HeadingDisplay) | GUARDED | never stored: `HeadingDisplay.setHeading`; paint takes the XXX branch on `_nonfinite`. |

### ai/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| ai/ai_widget.py:1232-1233 | `round(self._svs_lat, 8)` etc. | LAT, LONG, TALT | GUARDED | `_positionValueChanged` / `_finite` never store non-finite (ndigits form returns float anyway). |
| ai/ai_widget.py:1692 | `int(round(deg)) % 360` | (loop mark) | NOT A KEY VALUE | `deg` is the int loop mark `mk`. |
| ai/ai_widget.py:2104 | `round(self.bank_bug_target() / step)` | BANKBUG | GUARDED | `bank_bug_target()` returns 0.0 unless `drawable()` (BugBinding.state). |
| ai/ai_widget.py:2213 | `"BANK %d" % round(t)` | BANKBUG | GUARDED | Same `drawable()` gate. |
| ai/ai_widget.py:130, 881, 1217, 1605-1607 | `int(...)` of options / fps | config | NOT A KEY VALUE | |
| ai/svs.py:508; ai/svs_gl.py:2183-2184 | `int(math.floor(lat))` | LAT, LONG (FramePose) | GUARDED | AI `_positionValueChanged` returns before feeding the pose on non-finite. |
| ai/svs.py:1264; ai/svs_gl.py:1382/1565 | `int(round(width_ft/12.5))`, `round(x, 4)` | runway DB / pose cos | NOT A KEY VALUE | Data / derived from guarded pose. |

### map/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| map/__init__.py:536, 646, 659, 720 | `int(round(1000.0 / hz))` | frame-rate options | NOT A KEY VALUE | |
| map/__init__.py:804 | `round(self._track * 4.0)` | TRACKM | GUARDED | `_set_track` + `_mark_nonfinite` never store non-finite. |
| map/__init__.py:829-834 | `round(self._lat / q)`, `round(view_track()*4)`, `round(self._alt_ft/100)` | LAT, LONG, TRACK/TRACKM, TALT | GUARDED | `_set_value` / `_set_track` never store non-finite. |
| map/__init__.py:969 | `int(round(float(level)))` | MAPDCLTR (int) | NOT A FLOAT KEY | Reached via the enum bind (`options[idx]`, an int) or UI steps. |
| map/__init__.py:1040, 1070, 1117 | `int(n)`, `int(steps)` | encoder / gesture steps | NOT A KEY VALUE | |
| map/__init__.py:2019 | `"DCLTR -%d" % self._declutter` | MAPDCLTR (int) | NOT A FLOAT KEY | Clamped int. |
| map/__init__.py:2109 | `"CTR %ds" % int(math.ceil(rem/1000))` | timer | NOT A KEY VALUE | |
| map/__init__.py:2442 | `_fmt_dm`: `int(v)` | waypoint lat/lon | NOT A KEY VALUE | Map point / DB waypoint. |
| map/__init__.py:2460 | `"%03d°T" % int(round(brg))` | LAT, LONG | GUARDED | `brg` from stored-finite `_lat/_lon` (`_set_value`). |
| map/__init__.py:2462 | `"%03d°" % int(round(brg + var))` | MAGVAR | FIXED (1dbc1228) | `MovingMap._magvar()` reads MAGVAR raw (`float(v or 0.0)`; NaN is truthy). Raises in paintEvent while the pointer banner is open. |
| map/__init__.py:2464 | `"%d" % round(dist)` | LAT, LONG | GUARDED | Stored-finite `_lat/_lon`. |
| map/__init__.py:2467 | `"ELEV %d FT" % int(round(elev))` | terrain sample | NOT A KEY VALUE | |
| map/nd.py:267 (`_fmt_int`) | `"%d" % int(round(v))` | GS, TAS, WINDSPD | GUARDED | `Reader` reports fail on non-finite; `_field` returns XXX before `fmt`. |
| map/nd.py:271 (`_fmt_deg`, via `_field`) | `"%03d" % int(round(v))` | WINDDIR | GUARDED | `Reader` fail. |
| map/nd.py:271 (`_fmt_deg`, via `trk_box` :221) | `"%03d" % int(round(track))` | TRACKM | GUARDED | `widget._track` stored-finite (`_set_track`). |
| map/nd.py:340 | `int(st[0] or 0)` | FPLSTATE (int) | NOT A FLOAT KEY | |
| map/nd.py:364 | `"%d" % round(v)` | WPDIS | GUARDED | `Reader` fail -> `_field` XXX. |
| map/nd.py:479 | `round(arrow)` | WINDDIR | GUARDED | `arrow` set only when both wind fields are good (`Reader` fail). |
| map/nd.py:577 | `"%d" % ((b % 360) // 10)` | via `tick_bearings` | NOT A KEY VALUE | `b` is an int from `range`; the conversion that fails is :678. |
| map/nd.py:678, 681 | `int(math.ceil((up - half) / 5.0))`, `int(math.floor(up + half))` | MAGVAR | FIXED (1dbc1228) | `up = rose_up()` -> `rose_variation()` -> raw `_magvar()`. Raises in paintEvent in any ND mode when the map turns by TRACK or is north up. |
| map/layers/__init__.py:34, 59 | `round(log(range)/...)`, `int(round(nm))` | MAPRANGE (float) | GUARDED | Incidental, not a NANDISP1 guard: `_apply_range_key` snaps any bus value to a ladder rung (NaN/inf -> first rung, so the range jumps). |
| map/layers/terrain.py:208 | `round(self._alt_ft / 500.0)` | TALT | GUARDED | Copied from the map's stored-finite `_alt_ft` (`_set_value`). |
| map/layers/terrain.py:313, 316 | `int(math.floor(lat0))`, `int(round(log2(mpp/native)))` | LAT/LONG centre, MAPRANGE | GUARDED | Stored-finite position; range snapped as above. |
| map/layers/flight_plan.py:198-213, 233, 293, 328-343, 406-407, 498, 543, 891, 1056, 1088 | `int(_engine_val(...) or 0)` | FPLSTATE, FPLAPR, FPLACTLEG, FPLACTSEG, FPLHOLDSLOT (int) | NOT A FLOAT KEY | |
| map/layers/flight_plan.py:453 | `int(item.value) == int(route.seq)` | FPLLDSEQ (int) | NOT A FLOAT KEY | |
| map/layers/flight_plan.py:587, 590, 595 | `int(float(alt))` | FPLfALT (str) | NOT A FLOAT KEY | A str "inf" would raise OverflowError (except catches ValueError only); outside the float-key scope. |

### flight_plan/, nav_status/
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| flight_plan/__init__.py:796, 862, 885, 899, 972, 1106 | `int(...FPLSEQ/FPLLDSEQ.value)` | FPLSEQ, FPLLDSEQ (int) | NOT A FLOAT KEY | |
| flight_plan/__init__.py:1276 | `int(state.value or 0)` | XFSTAT (int) | NOT A FLOAT KEY | |
| flight_plan/__init__.py:1280, 1308, 1332-1333, 1342, 1352, 1357, 2618, 2627, 2636, 2707, 5830 | `int(self._engine_value(...) or 0)` | FPLSTATE, FPLSUSPMAP, FPLACTLEG, FPLAPR (int) | NOT A FLOAT KEY | |
| flight_plan/__init__.py:1390-1391 | `_fmt_ete`: `int(seconds)`, `"%d:%02d"` | FPLREMETE, WPETE (int) | NOT A FLOAT KEY | |
| flight_plan/__init__.py:1864, 3858-3859 | `int(active_leg)` | FPLACTLEG (int) | NOT A FLOAT KEY | |
| flight_plan/__init__.py:1936 | `int(self._mea_text(wp))` | route data | NOT A KEY VALUE | |
| flight_plan/__init__.py:2003 | `"%03d°T" % int(round(brg_true))` | LAT, LONG | FIXED (1dbc1228) | `brg_true` from raw `_aircraft_position()` (waypoint info box :5616, entry list :6431 via `_entry_ref`); no non-finite check. Raises in paintEvent. |
| flight_plan/__init__.py:2004 | `"%03d°" % int(round(brg_true + var))` | MAGVAR, LAT, LONG | FIXED (1dbc1228) | `fixbridge.magvar_or_none()` returns MAGVAR raw; same paint paths (also nearest list :5819). Raises in paintEvent. |
| flight_plan/__init__.py:2641 | `"%d" % int(round(float(FPLCRS)))` | FPLCRS (float) | FIXED (1dbc1228) | NaN: ValueError caught -> sends `OBS 0` (a real command, not a fail look). inf: OverflowError uncaught, raises from the menu tap. |
| flight_plan/__init__.py:3348 | `_fmt_latlon_dm`: `int(value)` | waypoint lat/lon | NOT A KEY VALUE | Only caller passes `wp.lat/wp.lon` (:5619). |
| flight_plan/__init__.py:5825 | `int(rwy)` | runway DB | NOT A KEY VALUE | |
| nav_status/__init__.py:88-89 | `format_ete`: `int(seconds)` | WPETE (int) | NOT A FLOAT KEY | |

### other
| File:line | Expression (short) | Key(s) | Class | Guard / note |
|---|---|---|---|---|
| annunciator/__init__.py:182-183 | `int(f)` | any enum-lamp key | GUARDED | Pre-existing `math.isfinite(f)` check. |
| described/paint.py:156 | `round(start*16)`, `round(-sweep*16)` | described-instrument inputs | GUARDED | Pre-existing: `evaluate._number` maps NaN/inf to None; ops carry `rnd`'d finite numbers. |
| fuel_computer/__init__.py:109 | `int(stat)` | FUELSTAT (int) | NOT A FLOAT KEY | |
| fuel_computer/__init__.py:122, 199, 233 | `int(str(line).split()[0])`, `int(ack.value)`, `int(value)` | FUELCMD (str), FUELCMDACK (int) | NOT A FLOAT KEY | |
| cas/model.py:129, 218, 229-230, 341 | `int(level)`, `int(CASSEQ/CASCNT/CASTOP)` | CASMSGn (str), CASSEQ, CASCNT, CASTOP (int) | NOT A FLOAT KEY | |
| cas/tones.py:73, 77, 84, 100 | `int(round(x * RATE))`, `int(v * scale)` | tone config / waveform | NOT A KEY VALUE | |
| data_status/__init__.py:1219 | `int(bw * pct / 100)` | updater progress event | NOT A KEY VALUE | |
| map/airspace_db.py:106-118 | `"FL%d" % int(round(v))` | airspace DB | NOT A KEY VALUE | |

## The six sites found open, fixed in 1dbc1228

1. `gauges/radio_tuning.py:89` from `ComRadio.detent`: `_standby_report` now returns None on a
   non-finite report, so the knob seeds nothing and sends nothing.
2. `map/__init__.py:2462` and 3. `map/nd.py:678, 681`: `MovingMap._magvar()` reads a non-finite
   MAGVAR as not published.
4. `flight_plan/__init__.py:2003`: `_brg_text` draws `---°` for a non-finite bearing (from a
   raw LAT/LONG).
5. `flight_plan/__init__.py:2004`: `fixbridge.magvar_or_none()` reads a non-finite MAGVAR as
   not published.
6. `flight_plan/__init__.py:2641`: OBS on a non-finite FPLCRS sends nothing (a NaN used to send
   `OBS 0`).

`tests/safety/test_nan_readers.py` holds each; all of its cases fail on dev.

Seen in passing, not integer conversions: `ComRadio.freq_look` drew `0000nan` and nav status
WPDIS `nan NM`; both now show their fail text (same commit). The flight-plan DTK column read
`nan°` under a NaN MAGVAR and now converts with no variation, as when MAGVAR is not
published. A NaN or inf MAPRANGE still moves the map to the ladder's first rung (left out).
