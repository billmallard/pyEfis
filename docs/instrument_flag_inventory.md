# Instrument flag inventory (IFLAG1)

What every instrument type in `screenbuilder_factory.REGISTRY` draws when the FIX keys it
reads were never written, go old, go bad, fail, or do not exist on the gateway. It is the
first item of the IFLAG epic (pyEfis #632): every instrument annunciates its own bad data,
CAS or not. Each later IFLAG item is sized from the gaps listed here.

Written 2026-11-29 against pyEfis `dev` `ed62732f` and fix-gateway `dev` `42a9719`
(AER-6952, pyEfis #633). `tests/safety/test_instrument_flag_inventory.py` holds this table
to the registry and to the renders, so a new instrument type, or a render that changes
whether a state draws anything, fails CI until the table is updated.

The Missing column was re-rendered on 2026-12-03 for IFLAG5 (AER-7226, pyEfis #704): no
type loses its screen to a missing key any more. Each draws the fail look it already had,
and `tests/safety/test_missing_key_fail_look.py` holds every one of the 21 to a
pixel-identical match with the same widget failed.

The generic gauges and `value_text` were re-rendered on 2026-12-23 for IFLAG2 (AER-8756,
pyEfis #703): old and never written now draw the fail look, and bad keeps the number in
amber.

The six primary types IFLAG7 names (`atitude_indicator`, `turn_coordinator`, `vsi_dial`,
`heading_tape`, `heading_display`, `airspeed_box`) were re-rendered on 2026-12-25 (AER-8925,
pyEfis #706): old and never written now draw each one's fail look, by Bill's ruling of
2026-12-25 on #706. Bad is unchanged.

A key that is missing at start and defined later (the gateway restarts with more keys)
binds without a pyEfis restart for the generic gauges and for anything subscribed through
`BugBinding` (KEYLATE1, AER-8209, pyEfis #877; `instruments/helpers/late_keys.py`). The
types that read their key through `item_or_failed` keep the failed stand-in until a
restart; they move onto `BugBinding` under INS6. A screen sized from the key count (the
`cylinders:` group) is not rebuilt.

## The reference

The rule each cell is judged against is the one the tapes set and the FHA records
(`docs/safety/fha_avionics_stack.md`, A8 and section 4 note 3):

- **fail or old: the value is removed.** Red XXX (or red X), no number. A value the source
  stopped updating is as suspect as one it failed (INS5, AER-6588).
- **bad: a suspect display.** The value stays, in amber, with an amber frame where the
  instrument has one (AS-ANN-001, AL-ANN-001, VSI-ANN-001).
- **The HSI** flags per function: a red HDG flag for heading, NAV for the course deviation,
  GS for the glideslope (HSI-ANN-001..003).

The turn coordinator, heading widgets and attitude indicator used to grey on old
(TC-ANN-001, HDG-ANN-001, AI-FAIL-001); since IFLAG7 their specs remove an old value too,
and grey only on bad. The wind display draws an amber X (EFIS-WIND-009), as its spec sets.

## What each state is on the bus

| State | What the display receives | Source |
|---|---|---|
| never written, `tol` > 0 | The initial value (usually 0) with **old set**, once the key's `tol` has run out (about 2 s for the flight keys). The gateway's `update()` expires every item older than its `tol` whether or not anyone wrote it; it keeps `written = False` internally and does not send it. | fix-gateway `database.py:612-616`, `:390-394`; checked on `42a9719`: a never-written `tol: 2000` key reads `old` after 2.2 s, `written` still False |
| never written, `tol` 0 | The initial value with **clean flags, forever**. Nothing expires it. | as above, `tol != 0` guard |
| old | `old` set: the writer stopped (expiry) or flagged it | `db_item.old` |
| bad / fail | the writer's quality flags | `db_item.bad`, `.fail` |
| missing | `fix.db.get_item(key)` raises `KeyError`: the gateway's database does not define the key | pyavtools |
| built from a missing input | A compute output (`FUELQT`) sums only the inputs written so far, with **clean flags**: a fitted tank whose sender never reports leaves a total that reads low and valid | fix-gateway `plugins/compute.py:288-333`; FHA GW-4; `briefs/crew_alerting.md` 9.1-9.2 |

So "never written" is not one state on the glass. For a key with a `tol` it is the old
state with a value of 0; the display cannot tell it from a source that stopped. For a
`tol` 0 key it is a healthy-looking 0. The `tol` 0 keys pyEfis instruments read are pilot
or engine settings: `COURSE`, `BRG1SRC`, `BRG2SRC`, `HEADBUG`, `ALTSEL`, `BARO`, `VSSEL`,
`IASSEL`, `FPLCOUNT`, `FPLNAME`, `FPLSEQ`, `FPLAPRTYPE`, `FPLDBCYC`, `APCMD`, `APCMDSEQ`
(fix-gateway `database/*.yaml` on `42a9719`), plus the compute outputs `EGTAVGe` and
`EGTSPANe`. On the Beelink's running gateway (fix-gateway `3210e06`) a raw netfix read
returned `FUELQ1..3` as `01000` (old) and `HEADBUG` as `00000` (clean).

## How the evidence was made

`tools/render_flag_states.py` renders each type through `tools/render_instrument.py` (the
real widget, offscreen, over the in-memory mock FIX db), once per state, in its own
subprocess, and counts the pixels that differ from the state's baseline. The state is
forced on **every key the instrument reads at once**, a dead source:

- the record's `dbkeys`, or for the generic types the demo key `render_instrument` binds
  them to (`DEMOGAUGE`, with warning and alarm bands; the demo annunciator block; the demo
  CAS list);
- `old` / `bad` / `fail` set after the screen is built (a source that dies in flight), and
  again before it is built (`*_boot`, a source already dead when the screen comes up);
- `zero` (every key at 0, flags clean: a never-written `tol` 0 key) and `never` (`zero`
  plus old, set before the build: a never-written key whose `tol` ran out), compared with
  each other;
- `missing`: `get_item` raises `KeyError` for the keys (a `get_item(key, True)` call gets a
  freshly created item, as pyavtools gives it).

Commands, and what the harness cannot show, are in
[`images/aer6952_iflag/README.md`](images/aer6952_iflag/README.md). Per type, the contact
sheet shows normal, old, bad, fail, zero, never written and missing key side by side;
`summary.json` beside them holds every state's pixel count, including the boot variants.
A cell starting **none** means the render is pixel-identical to its baseline: no cue. A
cell starting **n/a** means the state cannot be shown that way (no FIX value read, a GL
or config-driven widget, a cue that needs motion or time); the cell then says what the
code does, with the line. **screen lost** means the widget's constructor raises: on the
flight screen the process stops, on any other screen that screen is dropped
(`gui.py:150-173`, AER-6106).

Limits: GL widgets (`virtual_vfr`) and `weston` do not render offscreen, and `button` /
`listbox`-style config-driven widgets render a placeholder; those rows are from the code.
A static render cannot show a trend (no rate), a flash, or a time-based alert (the CAS
window's 5 s boot grace). Values were the demo pose (`IAS` 110, `ALT` 3500, `VS` -350,
`HEAD` 75, roll 4); the cells describe the look, not the pose.

## The table

<!-- iflag-table:start -->
| Type | Keys forced | Never written | Old | Bad | Fail | Missing | Gap | Sheet |
|---|---|---|---|---|---|---|---|---|
| `about` | none (reads no FIX value) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/about.png) |
|  `airspeed_box` | IAS, GS, TAS | white `XXX`, as fail (IFLAG7) | white `XXX`, as fail (IFLAG7, `airspeed/__init__.py` `setASData`); in TAS mode an old IAS under a healthy TAS gives `---` (CERT1d) | value blanked, no amber | white `XXX` | white `XXX`, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`) | yes: IFLAG11 (bad only: the value is blanked, where the reference keeps it in amber) | [sheet](images/aer6952_iflag/airspeed_box.png)  |
|  `airspeed_dial` | IAS | red XXX, no needle (as old) | red XXX, no needle (`airspeed/__init__.py:102`, `:177-185`) | amber needle and marks (`:103-104`) | red XXX, no needle | red XXX, no needle, as fail, with no V-speed bands: a missing IAS has none (stand-in key, `helpers/bugs.py` `item_or_failed`, `airspeed/__init__.py:61`, `:85`) | no | [sheet](images/aer6952_iflag/airspeed_dial.png)  |
|  `airspeed_tape` | IAS | red X, readout XXX, TAS `---` (as old) | red X, readout XXX, TAS `---`, no scale (`airspeed/__init__.py:498-520`, `:819-822`) | amber frame, amber readout, scale kept (`:517-518`, `:824-826`) | as old (`:828-831`) | red X, readout XXX, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `airspeed/__init__.py:267`) | no | [sheet](images/aer6952_iflag/airspeed_tape.png)  |
|  `airspeed_trend_tape` | IAS | none in a static render | none in a static render (no rate, no bar in any state); code: bar removed, no annunciation of its own (`vsi/__init__.py:428-429`); the airspeed tape beside it carries the cue | none in a static render; code as old | none in a static render; code as old | as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `vsi/__init__.py:392`) | no | [sheet](images/aer6952_iflag/airspeed_trend_tape.png)  |
|  `altimeter_dial` | ALT | red XXX, no needles (as old) | red XXX, no needles (`altimeter/__init__.py:100`, `:144-151`) | amber marks and needles (`:101-102`) | red XXX, no needles | red XXX, no needles, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `altimeter/__init__.py:66`) | no | [sheet](images/aer6952_iflag/altimeter_dial.png)  |
|  `altimeter_tape` | ALT | red X, readout XXX (as old) | red X, readout XXX, no scale, bug or trend (`altimeter/__init__.py:526-546`, `:910-914`) | amber frame and readout (`:548-550`, `:916-919`) | as old (`:921-925`) | red X, readout XXX, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `altimeter/__init__.py:285`) | no | [sheet](images/aer6952_iflag/altimeter_tape.png)  |
|  `altimeter_trend_tape` | VS | red X, header XXX (as old) | red X, header XXX, scale and bar removed; the VSSEL box above the header stays (`vsi/__init__.py:899-901`, `:951-959`, `:973-974`) | amber value and frame, bar stays white (`:902-905`, `:975-976`) | as old | red X, header XXX, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `vsi/__init__.py:733`) | no | [sheet](images/aer6952_iflag/altimeter_trend_tape.png)  |
| `annunciator` | DEMOANN1..6 | nothing drawn: a tile never fresh is empty (ANN-EMPTY-001, `annunciator/__init__.py:282-283`) | every tile grey with a dashed outline, never the last state (ANN-STALE-001, `tile.py:123-125`, `:163-164`); at boot, nothing drawn | as old | as old | nothing drawn (ANN-EMPTY-001, `:353-357`) | no (per spec; the never-written ambiguity is IFLAG4) | [sheet](images/aer6952_iflag/annunciator.png) |
| `ap_annunciator` | APENG, YDENG, APLAT, APLATARM, APVERT, APVERTARM, APALTCAP, APALTREF, APDISC, VSSEL, IASSEL | nothing drawn: no fresh reading yet (AP-STALE-003, `fma.py:180-181`) | grey `NO AP DATA` (amber if the AP was engaged at the last fresh reading) (`fma.py:182-183`, `:330-339`); **at boot, nothing drawn** | as old | as old | nothing drawn (`fma.py:177-178`) | yes: IFLAG4 (a dead AP at boot looks like no AP) | [sheet](images/aer6952_iflag/ap_annunciator.png) |
|  `arc_gauge` | DEMOGAUGE | as old: grey arc, pointer at 0, dark red `xxx` (IFLAG2) | the fail look: grey arc, pointer at 0, the number removed (`gauges/abstract.py:205-210`, `:213`, `:520-527`; IFLAG2) | the number kept in amber over the grey arc (`:497-500`; IFLAG2) | grey arc, pointer at 0, dark red `xxx` | grey arc, pointer at 0, grey `xxx`, no bands: the unbound look, the fail look of a key with no limits (`gauges/abstract.py` `setDbkey`) | no | [sheet](images/aer6952_iflag/arc_gauge.png)  |
|  `atitude_indicator` | PITCH, ROLL, ALAT, TAS | red XXX over a grey scene, as fail (IFLAG7) | red XXX over a grey scene, as fail: `getAIRemoved()` (fail or old) picks the fail scene (IFLAG7, AI-FAIL-001, `ai_widget.py`) | sky and ground grey, attitude still drawn (AI-FAIL-001) | red XXX over a grey scene, bank scale and slip ball still drawn; the same at boot (IFLAG6, pyEfis #705) | red XXX over a grey scene, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`; drawn at build since IFLAG6) | no (old built, IFLAG7) | [sheet](images/aer6952_iflag/atitude_indicator.png)  |
| `audio_panel` | AUD1MIC, AUD1COM1, AUD1COM2, AUD1NAV1, AUD1NAV2, AUD1ADF1, AUD1MKR, AUD1ALRT, AUD1ISO, AUD1AUX, AUD1VOL, AUD1ALRTV, AUD1AUXV, AUDMODE, AUDSQL, AUDPATH, AUDCMD | every control NO DATA (as old): `AUDPATH` is the only key with a tol, so its expiry is the audio plugin stopping | every lamp, MODE and the crew's ALERTS read NO DATA, greyed with a dashed outline, and take no press; levels `--`, their - and + dashed and dead; AUDIO PATH NO DATA in amber (`audio/__init__.py` `look`, `level_look`, `path_look`: `AUDPATH` not fresh greys every control, as on the Tessera page). SEAT still steps | as old for the lamps, MODE and AUDIO PATH; a level whose own key is bad (with `AUDPATH` fresh) stays, in amber, and still steps | as old | as old (construct never raises; `BugBinding`, bound late when the gateway defines the keys) | no | [sheet](images/aer6952_iflag/audio_panel.png) |
| `autopilot_panel` | APCMD, APENG, FDENG, YDENG, APLAT, APLATARM, APVERT, APVERTARM, APALTCAP, APCAPS, APMSG, HEADBUG, VSSEL, IASSEL, ALTSEL, HEAD, VS, IAS, ALT | as old | amber `NO AUTOPILOT DATA`, key faces muted, box values grey (`autopilot/__init__.py:443-447`, `:664-665`, `bugs.py:143-149`) | as old | as old, box values `---` (`:733-747`) | as fail | no | [sheet](images/aer6952_iflag/autopilot_panel.png) |
|  `button` | n/a (config-driven placeholder) | n/a | n/a in a render; code since IFLAG10: old on its own key greys a `toggle` (`FLAGGED_BG`/`FLAGGED_FG`), drops its checked state and disables it, so a press reaches nothing; cleared, it takes up the key's value again (`button/__init__.py` `_flagged`, `dbkeyFlagChanged`). A `simple` or `repeat` button shows no state and keeps working (a lost gateway fails every key) | n/a in a render; code: a bad dbkey stops value updates, no look change | n/a in a render; code since IFLAG10: as old | n/a in a render; code: built, disabled, a press reaches nothing; since IFLAG10 a `toggle`'s failed stand-in draws the flagged look (`button/__init__.py:72-81`) | no (IFLAG10, AER-8927) | [sheet](images/aer6952_iflag/button.png)  |
| `cas_marker` | CASMSG1..12, CASCNT, CASTOP, CASSEQ, CASACK | nothing drawn (an empty list) | n/a in a render (inside the 5 s boot grace); code: the local `CAS FAIL` caution after the grace, the gateway list cleared (CASW-LOC-002, `cas/model.py:199-212`, `:281-288`) | as old (the render shows the flash phase changing, not a quality cue) | as old | code: `CAS FAIL` (`model.py:189-195`) | no (CAS is out of IFLAG's scope) | [sheet](images/aer6952_iflag/cas_marker.png) |
| `cas_window` | CASMSG1..12, CASCNT, CASTOP, CASSEQ, CASACK | nothing drawn (an empty list) | as `cas_marker` (the render shows the flash phase changing, not a quality cue) | as `cas_marker` | n/a in a render (5 s boot grace); code as `cas_marker` | code: `CAS FAIL` | no (CAS is out of IFLAG's scope) | [sheet](images/aer6952_iflag/cas_window.png) |
| `com_radio` | COMACTFREQ1, COMACTNAME1, COMSTDFREQ1, COMSTDNAME1, COMACTTX1, COMACTRX1, COMSTDRX1, COMRXVOL1, COMSQUELCH1, COMSTDFREQSET1, COMCMD1 | frequencies red `XXX.XXX`, names blank, lamps stale (as old) | frequencies red `XXX.XXX` and names blank (`radio/__init__.py` `freq_look`, `name_look`); TX and RX lamps a muted dashed outline, never the last state (`lamp_state`, the annunciator's ANN-STALE-001 look) | frequencies and names kept in amber, the standby box framed amber; lamps stale | as old | as fail, and the flip-flop key greyed: no COMCMD1 to write (`BugBinding` with no item, `_paint_swap`) | no | [sheet](images/aer6952_iflag/com_radio.png) |
| `checklist` | none (reads no FIX value) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/checklist.png) |
| `data_annunciation` | none (reads updater status.json) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/data_annunciation.png) |
| `data_status` | none (reads updater status.json) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/data_status.png) |
| `flight_plan` | FPLCOUNT, FPLNAME, FPLSEQ, FPLSTATE, FPLACTLEG, FPLAPR, FPLINTEG, WPNAME, WPETE, FPLREMDIS, FPLREMETE, FPLCRS; rendered flying a plan (IFLAG8) | no plan, the remaining readout grey `0 NM 0:00`, DTK `---` (as old) | the state badge, the remaining distance and ETE and the active row's ETE grey; DTK `---` (IFLAG8: `_badge_color`, `_remaining_runs`, `_ete_look` in `flight_plan/__init__.py`; `_nav_readout` for DTK). The list's active row stays magenta: FPLACTLEG is read for its value only | as old, the ETEs `--:--` | badge, remaining distance and both ETEs a red `XXX`; DTK `---`; `DIRECT XXX` when WPNAME fails in a direct | red `FPL: GATEWAY KEYS MISSING`, page read-only (`_paint_header`) | no (IFLAG8, pyEfis #707) | [sheet](images/aer6952_iflag/flight_plan.png) |
| `fuel_load` | FUELCMD, FUELCMDACK, FUELMSG, FUELSTAT | `NO FUEL COMPUTER` in place of the status words (FUELSTAT old; `stat_usable`, `fuel_computer/__init__.py:169`) | `NO FUEL COMPUTER` (`status_words`, `:105`) | as old | as old | tile greyed and `NO FUEL COMPUTER`; touch does nothing, nothing is sent | no | [sheet](images/aer6952_iflag/fuel_load.png) |
|  `heading_display` | HEAD | red XXX, as fail (IFLAG7) | red XXX, as fail (IFLAG7, HDG-ANN-001, `hsi/__init__.py` `HeadingDisplay.paintEvent`) | blank box: no number and no cue colour; the amber pen is set but draws nothing | red XXX | red XXX, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`) | yes: IFLAG11 (bad only: blank, where the reference keeps the number in amber) | [sheet](images/aer6952_iflag/heading_display.png)  |
| `heading_tape` | HEAD | red XXX box, as fail (IFLAG7) | red XXX box, as fail (IFLAG7, HDG-ANN-001, `hsi/__init__.py` `DG_Tape.paintEvent`) | grey wash and an amber boxed `HDG` (HDG-ANN-001) | red XXX box | red XXX: `get_item("HEAD", True)` creates the key, born bad and failed | no (old built, IFLAG7) | [sheet](images/aer6952_iflag/heading_tape.png) |
|  `horizontal_bar_gauge` | DEMOGAUGE | as old: grey bar, pointer at 0, dark red `xxx` (IFLAG2) | the fail look: grey bar, pointer at 0, the number removed (`gauges/abstract.py:205-210`, `:213`, `:520-527`; IFLAG2) | the number kept in amber over the grey bar (`:497-500`; IFLAG2) | grey bar, pointer at 0, dark red `xxx` | grey bar, pointer at 0, grey `xxx`, no bands: the unbound look, the fail look of a key with no limits (`gauges/abstract.py` `setDbkey`) | no | [sheet](images/aer6952_iflag/horizontal_bar_gauge.png)  |
|  `horizontal_situation_indicator` | COURSE, CDI, GSI, HEAD, BRG1, BRG2, BRG1SRC, BRG2SRC | red HDG and NAV flags, card numerals, bearings and bug hidden, MAG `XXX` (as old) | red HDG flag, card items hidden, MAG red `XXX`; NAV flag, CDI removed (HSI-ANN-001/002, `hsi/__init__.py:2022`, `:1373-1375`, `:1507-1508`, `:2028-2030`); COURSE old IGNORED (`:2002`, `:3017-3018`) | HDG and NAV flags, MAG blank with an amber label, CRS `---` (`:1509-1510`, `:2719`) | as old, plus CRS `---` | red HDG and NAV flags, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `hsi/__init__.py:227-266`) | yes: IFLAG9 | [sheet](images/aer6952_iflag/horizontal_situation_indicator.png)  |
|  `listbox` | none forced (reads LAT, LONG) | n/a | n/a in a render; code: old, bad or fail on LAT/LONG drops the "Sort by: Nearest" row, and since IFLAG10 a nearest sort already chosen waits for a good position, the list keeping its other order meanwhile (`listbox/__init__.py:82-83`, `:212`, `loadList`) | n/a in a render; code as old | n/a in a render; code as old | n/a in a render; code: as fail, the "Sort by: Nearest" row dropped (stand-in key, `helpers/bugs.py` `item_or_failed`, `listbox/__init__.py:58-59`) | no (IFLAG10, AER-8927) | [sheet](images/aer6952_iflag/listbox.png)  |
| `moving_map` | LAT, LONG, TRACKM, TRACK | ownship grey, `NO POS` in the status chip (as old) | ownship grey, `NO POS`; the map keeps drawing at the last position (INS5, `map/__init__.py:452-462`, `:1586-1588`, `:1559-1560`) | as old | as old | ownship grey, `NO POS` (a missing key is permanently stale, `:446-450`) | no (INS5's rule) | [sheet](images/aer6952_iflag/moving_map.png) |
| `nav_radio` | NAV1FREQ, NAV1STDFREQ, NAV1ID, NAV1TYPE, NAV1STDFREQSET, NAVCMD1 | frequencies red `XXX.XX`, ident blank, tag stale (as old) | frequencies red `XXX.XX` and the ident blank (`radio/__init__.py` `freq_look`, `name_look`, shared with `com_radio`); the VOR/LOC tag a muted dashed outline, never the last tag (`NavRadio.type_look`, the annunciator's ANN-STALE-001 look) | frequencies, ident and tag kept in amber, the standby box framed amber | as old | as fail, and the flip-flop key greyed: no NAVCMD1 to write | no | [sheet](images/aer6952_iflag/nav_radio.png) |
| `leg_line` | FPLSTATE, FPLACTLEG, FPLSUSPMAP, FPLCRS, WPNAME, FPLTURN, FPLSEQ, FPLLDSEQ and the slot block; rendered flying a plan (GOMISS4) | none: blank, no plan to word | whole line grey when any key or slot field its words came from is old (`LegLine.model`) | whole line grey, as old | a red `XXX` when FPLSTATE, FPLACTLEG, a slot field it worded or the FPLCRS it used has failed, or FPLCRS is not finite | none: blank (construct never raises) | no (GOMISS4, pyEfis #1157) | [sheet](images/aer6952_iflag/leg_line.png) |
| `nav_status` | FPLSTATE, FPLPHASE, WPFROM, WPNAME, WPNEXT, WPDIS, WPETE, FPLAPRTYPE, FPLDBCYC, FPLTURN; rendered flying a plan (IFLAG8) | underscores, grey (as old) | whole chip grey (FPLSTATE old); each field also greys on its own key's old (IFLAG8, `NavStatus.fields`) | whole chip grey (FPLSTATE bad), WPETE `--:--` | a red `XXX` badge, the idents underscores, no distance or time (FPLSTATE failed is no state); a failed ident, phase, distance, time, procedure or turn is a red `XXX` in its field | none: idents `____`, no distance (construct never raises) | no (IFLAG8, pyEfis #707) | [sheet](images/aer6952_iflag/nav_status.png) |
|  `numeric_display` | DEMOGAUGE | as old: dark red `xxx` (IFLAG2) | the fail look, the number removed (`gauges/abstract.py:205-210`, `:213`; IFLAG2) | the number kept in amber (`:497-500`; IFLAG2) | dark red `xxx` | grey `xxx`: the unbound look, the fail look of a key with no limits (`gauges/abstract.py` `setDbkey`) | no | [sheet](images/aer6952_iflag/numeric_display.png)  |
| `static_text` | none (reads no FIX value) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/static_text.png) |
| `tab_section` | none (hosts child screens) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/tab_section.png) |
|  `turn_coordinator` | ROT, ALAT | red XXX in the ball box and in place of the airplane, as fail (IFLAG7) | red XXX in the ball box and in place of the airplane, as fail (IFLAG7, TC-ANN-001, `tc/__init__.py`) | airplane and ball grey (TC-ANN-001) | red XXX in the ball box and in place of the airplane | red XXX in the ball box and in place of the airplane, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`) | no (old built, IFLAG7) | [sheet](images/aer6952_iflag/turn_coordinator.png)  |
|  `value_text` | DEMOGAUGE | as old: grey `xxx` (IFLAG2) | the fail look, grey `xxx` (`misc/__init__.py:281`, `:299-306`, `:410-417`; IFLAG2); the prefix is not greyed | the number kept in amber (`:387-390`; IFLAG2) | grey `xxx` | grey `xxx`, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`) | no | [sheet](images/aer6952_iflag/value_text.png)  |
|  `vertical_bar_gauge` | DEMOGAUGE | as old: grey bar, pointer at 0, dark red `xxx` (IFLAG2) | the fail look: grey bar, pointer at 0, the number removed, and no peak-mode delta (`gauges/abstract.py:205-210`, `verticalBar.py:194`; IFLAG2) | the number kept in amber over the grey bar (`abstract.py:497-500`; IFLAG2) | grey bar, pointer at 0, dark red `xxx`; in peak mode a magenta delta can replace it (`verticalBar.py:194-200`) | grey bar, pointer at 0, grey `xxx`, no bands: the unbound look, the fail look of a key with no limits (`gauges/abstract.py` `setDbkey`) | no | [sheet](images/aer6952_iflag/vertical_bar_gauge.png)  |
|  `virtual_vfr` | n/a (GL, not offscreen-renderable) | n/a in a render; code: as `atitude_indicator`, plus LAT/LONG/TALT old, bad, fail or missing: terrain removed, amber `SVS UNAVAIL` (AI-SVS-001, `ai_widget.py:1080-1092`) | n/a in a render; code as never written | n/a in a render; code as never written | n/a in a render; code: as `atitude_indicator` (the fail-at-boot fix, IFLAG6, is in the shared class) | n/a in a render; code: PITCH/ROLL/ALAT/TAS missing draw the `atitude_indicator` fail look, LAT/LONG/TALT missing give SVS UNAVAIL | no | [sheet](images/aer6952_iflag/virtual_vfr.png)  |
|  `vsi_dial` | VS | red XXX, no needle, as fail (IFLAG7) | red XXX, no needle, as fail (IFLAG7, VSI-ANN-001, `vsi/__init__.py`) | needle grey, ticks white | red XXX, no needle | red XXX, no needle, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`) | no (old built, IFLAG7) | [sheet](images/aer6952_iflag/vsi_dial.png)  |
|  `vsi_pfd` | VS | red X (as old) | red X over the scale, no scale, dot or bug; the VSSEL box above stays (`vsi/__init__.py:371-375`) | amber frame and amber dot (`:379-383`) | red X | red X, as fail (stand-in key, `helpers/bugs.py` `item_or_failed`, `vsi/__init__.py:217`) | no | [sheet](images/aer6952_iflag/vsi_pfd.png)  |
| `weather_page` | LAT, LONG, FPLCOUNT, FPLSEQ | none in a render (offscreen the page only waits on the gateway's `@xweather` answer, in every state); code: NRST shows `NO POSITION`, as old | none in a render; code: NRST shows `NO POSITION` when LAT or LONG is old (`weather/__init__.py` `_valid_position`); a stale page is drawn old by its own rule (WX-PAGE-014) | none in a render; code since IFLAG10: `NO POSITION`, as old (INS5: bad is not current) | none in a render; code: `NO POSITION`, as old | none in a render; code: `KeyError` caught, `NO POSITION` | no (IFLAG10, AER-8927) | [sheet](images/aer6952_iflag/weather_page.png) |
| `weston` | n/a (compositor, not offscreen-renderable) | n/a | n/a | n/a | n/a | n/a | no | [sheet](images/aer6952_iflag/weston.png) |
| `wind_display` | HWIND, XWIND | amber label and amber `X` per row (as old) | amber label and amber `X` (EFIS-WIND-009, INS5, `wind/__init__.py:98-104`, `:136-137`) | as old | grey `---`, label forced to HW/RX (`:82-88`, `:134-135`) | grey `---` (EFIS-WIND-011, `:45-50`) | no | [sheet](images/aer6952_iflag/wind_display.png) |
| `xpdr` | XPDRCODE, XPDRMODE, XPDRREPLY, XPDRIDENT, XPDRALT, XPDRADSB, XPDRFLTID, XPDRSPECIAL, XPDRCMD | as old once each tol runs out; with flags clean (a `tol: 0` stand-in) code `0000`, mode OFF and `PA 0` | code red `XXXX`, mode red `XXX` (`radio/xpdr.py` `code_look`, `mode_look`); the special word a muted dashed tile, never an emergency and never "none" (`special_look`); REPLY and ADS-B lamps, the IDENT key and the mode keys a dashed outline, never the last state (`lamp_state`, `key_state`, the annunciator's ANN-STALE-001 look); altitude and flight ID blank (`altitude_text`, `flight_id_text`): with no `XPDRALT` writer (the X-Plane bench) this is what shows, never `PALT` | code, mode, altitude and flight ID kept in amber, the code box framed amber; lamps, keys and the special word stale | as old | as old, and every key greyed: no XPDRCMD to write, no keypad (`code_editable`) | no | [sheet](images/aer6952_iflag/xpdr.png) |
<!-- iflag-table:end -->

Where the state was also forced before the screen was built (`*_boot` in `summary.json`),
the render matched the live one except in these rows, which the test holds to the
renders:

<!-- iflag-boot:start -->
| Type | States | At boot |
|---|---|---|
| `annunciator` | old, bad, fail | nothing drawn (never fresh), by ANN-EMPTY-001 |
| `ap_annunciator` | old, bad, fail | nothing drawn (never fresh), by AP-STALE-003 |
| `altimeter_trend_tape` | bad | the same amber look; the bar moved by the value re-delivery, not a different cue |
| `cas_marker` | old, bad, fail | the boot-grace and polling timing differs; not a quality cue |
| `cas_window` | old, bad, fail | as `cas_marker` |
<!-- iflag-boot:end -->

## Per-key findings the whole-source renders do not separate

The renders fail every key of an instrument at once. Reading the code per key adds these
(each in the gap it belongs to):

- **Attitude indicator.** ALAT or TAS failing alone puts the whole display into the XXX
  scene; ALAT or TAS old or bad alone greys it (`ai_widget.py:2198`, `:2232`, `:2261`). The
  flight path marker, flight director and pitch-limit cue follow their own inputs correctly
  (INS5). Fixed by IFLAG6 (pyEfis #705): the excessive-slip caution was raised from an old
  or bad ALAT, which the turn coordinator withholds; clearing old while bad was still set
  (or the reverse) turned the sky blue again. The ball itself still deflects with an old or
  bad ALAT under the greyed sky (AI-FAIL-001).
- **HSI.** `setGsiFail` never calls `update()` (`hsi/__init__.py:3086-3091`), so the GS
  flag waits for the next repaint. A missing `HEADBUG` draws a cyan bug at 000 and a `000°`
  HDG readout (`:271-273`, `:717-721`). `NAVSRC`, `NAVTYPE`, `GSV`, `CDIV`, `TOFROM` and
  `BRGnSRC` are read for their value only.
- **Moving map ND overlay.** `WPETE` old, `FPLSTATE` bad/fail, `WPNAME`, `FPLPHASE` and
  `GSV` flags were not drawn. **IFLAG8 (pyEfis #707)** draws all but `GSV`
  (`nd.top_right`; renders in `images/aer8926_iflag8/`): WPETE old greys the ETA, WPNAME old
  or bad greys the ident and fail is a red `XXX`, FPLSTATE bad greys the block and fail is
  the block as a red `XXX` alone, a failed FPLPHASE is not taken as VECTORS. `GSV` is left
  as it was: the vertical scale is ruled to agree with the HSI, which reads GSV for its
  value only (the HSI note above), and GSV goes old on any panel whose selected source
  never writes it, so flagging it on the map alone would put a red GS flag there and not
  on the HSI.
- **Altimeter tape.** `BARO` old or bad greys the baro box; fail shows red XXX
  (`altimeter/__init__.py:621-625`). It reconnects its ALT signals on every resize
  (`:479-482`): no look change, noted for whoever touches it.
- **Autopilot panel.** The sync keys (HEAD, VS, IAS, ALT) are never drawn; fail or bad
  disables push-sync, old is ignored (`autopilot/__init__.py:610-616`).

## The CAS cross-check

The configurator's per-layout advisory (makerplane-data #248, `layout_advisory.js`
`CAS_ALERTS`) lists the alerts fix-gateway ships and the instruments that give each its
own cue. Checked against the renders:

| CAS alert | Instrument cue the advisory credits | What the renders show | Row here |
|---|---|---|---|
| `AP LINK LOST` | `autopilot_panel`, `ap_annunciator` | `NO AUTOPILOT DATA` / `NO AP DATA` when the keys go old in flight; the annunciator strip is **blank** if the AP keys were already old when the screen came up | `ap_annunciator` (IFLAG4) |
| `HDG FAIL` | `horizontal_situation_indicator`, `heading_display`, `heading_tape` | HSI red HDG flag; heading tape and heading display red XXX on fail or old (IFLAG7), amber `HDG` box and a **blank box** on bad | `heading_display` (bad) |
| `NAV FAIL` | `horizontal_situation_indicator` | NAV flag, CDI removed | none |
| `FUEL QTY <n> NO DATA` | **none** (the tank's gauge, since IFLAG2) | since IFLAG2 a never-reporting tank's gauge draws the fail look, the number removed (`xxx`); before, it greyed and showed `0.0` in dark red, an empty tank at its alarm limit. `FUELQT` still reads low with clean flags | IFLAG3 |

## INS5 (AER-6588) state

INS5 (pyEfis #592, merged 2026-11-25) made the wind display, the HSI, the attitude
indicator and the moving map honour their inputs' quality flags under one rule: old,
bad, fail or absent is not current (`map/__init__.py:452-456`, `wind/__init__.py:15-25`).
Its rows here (`wind_display`, `moving_map`, the HSI's HDG/NAV/GS flags and bearing
pointers, the AI's flight path marker, flight director and SVS) show that rule working and
are not reopened. The AI fail-at-boot miss (IFLAG6, fixed in pyEfis #705) and the HSI
repaint misses (IFLAG9) are outside what INS5 changed.

## Gaps, and the BACKLOG drafts that carry them

Each is drafted `needs-Bill` in `makerplane/BACKLOG.md` (maos-workspace), fuel quantity
first. None is built here.

| Item | Gap | Size |
|---|---|---|
| IFLAG2 | **Built (AER-8756, pyEfis #703).** Bill's ruling (2026-12-23, on #703): old or never received is removed and shown as failed; bad keeps its number, in amber. `tests/safety/test_old_as_failed_look.py` holds each type's old and never-written grabs pixel-identical to its fail grab. The gap was: fuel quantity first: the generic gauges (`arc_gauge`, `horizontal_bar_gauge`, `vertical_bar_gauge`, `numeric_display`) and `value_text` draw old the same as bad, a grey palette with the number kept; a never-reporting tank shows `0.0` in dark red, like an empty tank at alarm. The reference removes the value on old. | S |
| IFLAG3 | `FUELQT` built from a missing input: the sum publishes the tanks written so far with clean flags (crew_alerting 9.2 option B, FHA GW-4). fix-gateway. | M |
| IFLAG4 | The bus half: a "never written" signal a display can see, as a roadmap 9.1 record (drafted, not built). Covers a never-written `tol` 0 key (a healthy-looking 0) and the blank-at-boot strips (`ap_annunciator`, `annunciator`). | S |
| IFLAG5 | **Built (AER-7226, pyEfis #704).** A missing FIX key lost the whole screen for 21 types: 18 by render (every dial, tape and generic gauge, `value_text`, the airspeed box, the HSI, TC, AI and heading display), and `button`, `listbox` and `virtual_vfr` by the code. The graceful-init pattern (`wind_display`, `annunciator`) draws the fail look instead. | M |
| IFLAG6 | Attitude indicator: a fail already set when the screen is built is never drawn (the healthy attitude shows), and the per-key misses above (sky colour, slip ball). **Fixed, pyEfis #705.** | S |
| IFLAG7 | **Built (AER-8925, pyEfis #706).** Bill's ruling (2026-12-25, on #706): no exception for these instruments; old or never received is removed. `tests/safety/test_old_removed_primary.py` holds each type's old and never-written grabs pixel-identical to its fail grab. Left: bad still blanks the heading display and the airspeed box, where the reference keeps the number in amber; not ruled here, drafted as IFLAG11. The gap was: one look for old across the primary instruments: the AI, TC, VSI dial and heading tape grey on old, the heading display and airspeed box blank, where the tapes remove the value. The specs (AI-FAIL-001, TC-ANN-001, HDG-ANN-001) and the FHA reference disagree, so this is Bill's ruling. | M |
| IFLAG8 | **Built (AER-8926, pyEfis #707).** Each field draws its own key's flags: grey on old or bad, a red `XXX` on fail, `--:--` for a bad ETE; a state that is not current greys what it governs, a failed state is no state. `flight_plan` and `nav_status` are re-rendered flying a plan. Not done: GSV on the ND (see the per-key note), FPLACTLEG's magenta row, FPLAPR and FPLINTEG on the FPL header. The gap was: navigation text ignores quality flags: `flight_plan` never reads the engine outputs' flags; `nav_status` ignores FPLSTATE bad/fail and the idents' flags; the ND overlay's WPETE old and WPNAME/FPLPHASE/GSV. | M |
| IFLAG9 | HSI: COURSE old ignored and not repainted, `setGsiFail` not repainted, a missing HEADBUG draws a live bug at 000. | S |
| IFLAG10 | **Built (AER-8927).** a `toggle` button greys, shows no state and cannot act while its own key is old or failed (a `simple` or `repeat` button keeps working, so screen changes survive a lost gateway) (the look agreed by Bill, 2026-12-25; evidence `images/aer8927_iflag10/`); `listbox`'s nearest sort waits for a good position; `weather_page`'s NRST treats a bad position as no position. The gap was: `button` ignored old and fail on its key; `listbox` kept sorting by a flagged position; `weather_page` found the nearest station from a bad position. | S |
| IFLAG11 | Bad blanks the heading display and the airspeed box (no number, no amber), where the reference keeps a bad value in amber. Left by IFLAG7, which ruled only old; drafted `needs-Bill` for the look. | S |
