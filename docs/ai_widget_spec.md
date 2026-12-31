# AI (Attitude Indicator) Widget Specification

Standards-grounded spec for the attitude indicator, focused on **flags, alerts, and
unusual-attitude recovery annunciation**. Companion to
[`avionics_reference.md`](avionics_reference.md) (the standards basis) and
[`hsi_widget_spec.md`](hsi_widget_spec.md) (the sibling instrument). Scope is the
**attitude/alerting layer**; the SVS terrain renderer that shares this widget is
specified separately (`svs_rendering.md`, `svs_structural_plan.md`).

## 1. Purpose

The AI is primary flight information — AC 25-11B ranks *loss of all attitude
displays, including the standby,* as **Catastrophic**, and loss of the primary
displays alone as Major to Hazardous (Table 4-1, p.27). Beyond showing pitch/roll, a modern AI must
actively support **recovery from unusual attitudes** (recognize + initiate recovery
within one second — AC 25-11B §A.2.2) and give **envelope-awareness** cues (stall
margin, excessive bank/sideslip). This spec holds it to that bar and tracks the gaps.

## 2. Current state (implemented)

`instruments/ai/__init__.py` (a `QGraphicsView`; SVS rides at low z under the pitch
ladder). Already present:

- **Attitude** — pitch ladder + roll from `PITCH`/`ROLL`; `pitchDegreesShown` FOV;
  raised-horizon option (`horizon_position`) for the SVS. With SVS configured the
  ladder scale is the terrain camera's tangent, `ppd * deg(tan(e))` for a rung `e`
  degrees off the boresight, so the zero-pitch line, every rung, the FPM, the horizon
  heading ticks and the pitch-limit cue register with the terrain at any pitch
  (AC 23-26 3.c, AC 20-167B 4.3.2.5.3; AER-5125). Without SVS the ladder is linear.
- **Bank** — a moving bank scale + standard-rate-turn markers at
  `standard_rate_bank_deg()`: atan(TAS/364), the 3°/s bank, clamped at
  `bankAngleMaximum` (25°). The clamp is the bank to fly (AIM 5-3-8: 3°/s,
  30°, or 25° with a flight director, whichever is least), reached at about
  170 KTAS; pinned by `test_ai_standard_rate_*` (AER-5149).
- **Slip/skid ball** — from `ALAT` (lateral acceleration).
- **Aircraft symbol** + **Flight Path Marker** (FPM, gated below `_FPM_MIN_GS_KT`, #70).
- **Failure annunciation** — `setFail(fail, item)` swaps to a `fail_scene` that shows
  **"XXX"** (attitude removed), on `fail` and on `old` alike (IFLAG7); `bad` greys the
  sky/land; **SVS UNAVAIL**
  annunciates when GL is absent, or when `LAT`/`LONG` is old, bad or failed (the
  terrain is removed, AER-4243).
- **P4 frame clock** — setters store state + mark `_frame_dirty`; `_frame_tick`
  repaints.

## 3. Data contract

| Key | Use | Source |
|-----|-----|--------|
| `PITCH`, `ROLL` | attitude | AHRS |
| `ALAT` | slip/skid ball (lateral accel) | AHRS |
| `TAS` | standard-rate bank marker | ADC |
| `BANKBUG` | target-bank bug (AI-BUG-001); 0 = off, missing = no bug and no touch edit | the pilot, through pyEfis (touch + knob) |
| `VS`,`GS`,`TRACK`,`HEAD`,`VPATH` | FPM solution | GPS/AHRS |
| `LAT`,`LONG`,`TALT` | SVS camera position; `TALT` is the GPS/EKF MSL height, never the baro-corrected `ALT` (AI-SVS-002); quality of all three gates the terrain (AI-SVS-001) | GPS |
| `AOA` + aux `AOA.Warn` | pitch-limit (AI-LIM-001): margin = `AOA.Warn - AOA`; `AOA` old/bad/fail or `AOA.Warn` None removes the marker | fix-gateway `onspeed` plugin ([`fixgw_onspeed_in_spec.md`](fixgw_onspeed_in_spec.md)) |
| `MAGVAR` | true heading for the SVS and the FPM drift (`HEAD - MAGVAR`); missing = 0; bad/fail gates the terrain (AI-SVS-003) | GPS / sim |

Quality is tracked per key in `_AIOld`/`_AIBad`/`_AIFail` (`PITCH`/`ROLL`/`ALAT`/`TAS`);
`getAIFail()`/`getAIOld()`/`getAIBad()` aggregate; `getAIRemoved()` (fail or old) picks
the fail scene. `AOA` quality is tracked separately
(`_aoa_flags`) and gates only the pitch-limit marker. The FPM keys carry their own
(`_fpm_fail`/`_fpm_bad`/`_fpm_old`, AI-FAIL-002), and `MAGVAR` its bad/fail
(`_magvar_flags`, AI-SVS-003).

## 4. Flags, alerts, and recovery annunciation (requirements)

Standards basis: AC 25-11B **Appendix A** §A.2.2–A.2.6 (p.70), **Table 4-1** (p.27),
the unusual-attitude **de-clutter** guidance (p.47), §4.6.4–4.6.5 (detecting and indicating
lost or erroneous primary flight information, p.25), §6.2.1.7 (failure flags, p.51), and
**§25.1301** as AC 25-11B §A.3 applies it (continued function in unusual attitudes /
rapid maneuvers; the current rule, revised in 2024, has no paragraph on continued
function, and its (a) reads "of a kind and design appropriate to its intended function";
the current §25.1309(a)(1) requires that equipment "perform as intended under the airplane
operating and environmental conditions");
`avionics_reference.md` §2.

**Governing rule.** Primary attitude must never present misleading information and must
*actively aid recovery* — the pilot should recognize an unusual attitude and initiate
recovery within one second (§A.2.2). IDs (`AI-<CLASS>-<NNN>`) are stable and anchor the
test catalog (§5). **Status** is the widget as of this writing.

| ID | Requirement | Trigger | Required response | Cite | Status |
|----|-------------|---------|-------------------|------|--------|
| **AI-ANN-001** | Attitude-fail annunciation | `PITCH`/`ROLL` fail | Remove attitude; show a clear fail display ("XXX"), level and centred, including a fail already set when the screen is built | §4.6.4 p.25; Table 4-1 p.27; §6.2.1.7 p.51 | **DONE** — `fail_scene`; at boot, IFLAG6 (pyEfis #705) |
| **AI-FAIL-001** | A stale attitude removed, a suspect one greyed | `PITCH`/`ROLL`/`ALAT`/`TAS` old or bad | Old (expired TOL, or never written): the fail scene, red **XXX**, as AI-ANN-001, since a source that stopped leaves the attitude frozen. Bad: grey sky/land, attitude still drawn | FHA A8; Bill's ruling on pyEfis #706 (IFLAG7, 2026-12-25: old is removed, no exception); AC 25-11B §4.2 | **DONE** — `getAIRemoved()` |
| **AI-SVS-001** | No synthetic terrain without a valid position | `LAT`/`LONG`/`TALT` old, bad, fail or undefined | Remove the terrain, brown attitude ground, amber **SVS UNAVAIL**; restore when all three are valid | widget convention (same state as a GL failure); `svs_rendering.md` failure policy | **DONE** — `_svs_position_valid` |
| **AI-SVS-002** | SVS camera height is geometric, not indicated | always | The camera height is `TALT`; `ALT` and the baro setting never move the terrain, and there is no `ALT` fallback (an install with no `TALT` writer gets AI-SVS-001's **SVS UNAVAIL**) | Bill's ruling SVSALT1 (AER-6409); a baro setting 1 inHg off moves indicated altitude about 900 ft | **DONE** — `_positionValueChanged` |
| **AI-SLIP-001** | Sideslip shown (slip/skid ball) | `ALAT` | Ball deflects with lateral accel | App A §A.2.6 p.70 | **DONE** |
| **AI-CHEV-001** | Unusual-attitude **recovery chevrons** | pitch beyond the unusual-attitude threshold, OR the true horizon line off-scale | Large chevrons pointing to the nearest horizon, enabling recovery < 1 s | App A §A.2.2 p.70; AC 23.1311-1C 8.5(b) | **DONE** — amber chevrons, `_draw_recovery_chevrons` |
| **AI-BANK-001** | **Excessive-bank** annunciation | roll beyond threshold (before stall buffet) | Salient bank alert (amber/red) | App A §A.2.5 p.70 | **DONE** — amber bank scale |
| **AI-DCL-001** | **De-clutter** at unusual attitude | unusual attitude | Remove non-essential overlays, retain recovery info | AC 25-11B p.47; §A.2 | **DONE** — `_decluttered` suppresses FPM / standard-rate diamonds / horizon heading scale |
| **AI-SLIP-002** | **Excessive-sideslip** indication | `ALAT` beyond threshold | Salient slip alert; withheld while `ALAT` is old, bad or failed, as the turn coordinator withholds it | App A §A.2.6 p.70 | **DONE** — amber ball |
| **AI-LIM-001** | **Pitch-limit / stall-margin** indication | approaching stall AOA | Pitch-limit marker `AOA.Warn - AOA` deg above the aircraft symbol | App A §A.2.4 p.70 | **DONE** — `_draw_pitch_limit` (AER-5086); look pending Bill's call on the PR renders |
| **AI-BUG-001** | **Target-bank bug** (ATT1, AER-5149) | `BANKBUG` > 0 | Cyan arrow at ±`BANKBUG` outside the bank scale and a ±`bankBugTolerance` band over it, rolling with the scale, so on target the fixed pointer sits inside the band; hidden by the de-clutter; greyed when old/bad, absent when failed. Touch the scale + knob: 5° detents, 0 to 60 or `excessiveBankDeg` if lower | ACS steep turns (Private 45° ±5°, Commercial 50° ±5°) | **DONE** — `_draw_bank_bug`, `bank_bug_step` |
| **AI-FAIL-002** | FPM never drawn from a stale or invalid solution (INS5, AER-6588) | `VS`/`GS`/`TRACK`/`HEAD` fail; old or bad; `MAGVAR` bad or fail | fail: no marker. Old or bad, or a bad/failed `MAGVAR`: the marker in its degraded amber. `HEAD` old, bad or fail also removes the horizon heading marks | `adding_an_instrument.md` fail/old/bad convention (Bill, packet AER-6493); old drawn as the widget's own bad look | **DONE** — `_drawFPM`, `_draw_horizon_heading` |
| **AI-SVS-003** | No synthetic terrain turned by an invalid variation (INS5, AER-6588) | `MAGVAR` bad or fail | As AI-SVS-001: remove the terrain, brown ground, amber **SVS UNAVAIL**. `MAGVAR` old changes nothing: variation moves about 1 deg per 60 NM, and a `MAGVAR` nothing writes ages to old at 0.0, the documented "not published" case | `svs_rendering.md` failure policy | **DONE** — `_svs_geometry_valid` |
| **AI-SVS-004** | The SVS camera never goes below the drawn surface (SVSFLOOR1) | camera height below the terrain, or below the runway polygon when the point is on one and it is higher | Lift the camera to that surface plus a 5 ft eye height (`SVS_EYE_HEIGHT_FT`). Silent up to 30 ft below (`SVS_FLOOR_BAND_FT`); past that, still lift and show amber **SVS HGT** where SVS UNAVAIL shows, clearing 5 ft back inside the band. Camera only: no FIX key is written, a camera above the floor is never moved, and the terrain stays drawn | Bill's ruling SVSFLOOR1 (AER-6595): an aircraft cannot be under the ground, so a large lift means the height input is wrong; annunciate, never restrict (AER-6245) | **DONE** — `SVSRenderer.floor_camera_alt`; tag text and placement pending Bill's look on the bench |

**Thresholds.** "Unusual attitude" follows common EFIS/Part 25 convention — all
configurable attributes:
- **Recovery chevrons + de-clutter** engage on pitch **> +30° / < −20°**
  (`unusualPitchHighDeg` / `unusualPitchLowDeg`) **OR** the pitch=0 horizon line having
  scrolled fully off the top/bottom of the viewport (`_horizon_off_glass`,
  AC 23.1311-1C 8.5(b), AER-1805). The two are independent and both earn their place: the
  constants are a regime cue (an extreme attitude in its own right, whatever the display
  shows), and the geometric term is derived live from `horizon_position` /
  `pitchDegreesShown` (`_horizon_exit_pitch`) so a raised horizon can't lose the horizon
  reference well inside the fixed constants without a cue — the defect this closed. De-
  clutter *also* engages on a steep bank **> 65°** (`unusualBankDeg`), past the
  excessive-bank caution — the unusual-attitude regime, not a normal steep turn.
- **Excessive-bank caution** (amber bank scale) engages earlier, at bank **> 60°** by
  default (`excessiveBankDeg`, a per-aircraft configurator setting, 30 to 65). The 60°
  default (Bill, 2026-11-07, AER-5149) clears the ACS steep turns -- Private 45° ±5°,
  Commercial 50° ±5° -- so the manoeuvre being practised is not cautioned, and sits at
  the 14 CFR 91.307 aerobatic-flight bank. It was 45°, which lit the caution through a
  Private steep turn. A 60–65° bank shows the caution but stays fully cluttered so the
  pilot keeps all cues.
- **Pitch-limit marker** (AI-LIM-001): the margin to the stall-warning AOA is
  `AOA.Warn - AOA` deg. Because AOA and pitch move together at a constant flight path, the
  marker is drawn that far above the aircraft symbol at the ladder scale, which is
  `PITCH + margin` on the ladder wings level. AOA is measured in the aircraft's plane of
  symmetry, the screen vertical, so the marker stays upright in a bank rather than rolling
  with the ladder. It is two bars either side of the symbol, each with three ticks rising
  outboard. It is amber while there is margin left and red at or past the warning AOA
  (margin <= 0, the marker then on or below the symbol). It shows only once the margin is
  inside **8°** (`pitchLimitShowMarginDeg`), so cruise carries no cue. It is clamped to the
  glass. It survives the de-clutter, because stall margin is recovery information. There is
  no marker when `AOA` is old, bad or failed (the onspeed plugin publishes AOA bad below its
  mute airspeed), when `AOA.Warn` is None, or when the `AOA` key is missing.

The thresholds are pinned here and in the test catalog (AI-TC-101/103), and the pure
horizon-exit geometry is pinned closed-form in
[`tests/instruments/ai/test_horizon_off_scale.py`](../tests/instruments/ai/test_horizon_off_scale.py)
(no rendering — `(pitchDegreesShown, horizon_position, pitch) -> (horizon on/off glass,
chevrons on/off)`).

## 5. Test cases

The executable catalog is in
[`tests/instruments/ai/test_ai.py`](../tests/instruments/ai/test_ai.py), keyed to the §4
IDs. Passing tests verify shipped behaviour; `xfail(strict)` tests are the **gap
tracker** — each flips the run red when its alert is implemented, forcing the marker's
removal. No `xfail` remains: `AI-LIM-001` left it with AER-5086.

| AI-TC | Requirement | Test (`test_ai_cat_…`) | Status |
|-------|-------------|------------------------|--------|
| 001 | AI-ANN-001 | `attitude_fail_shows_fail_scene`; `test_ai_fail_set_before_build_shows_fail_scene`, `_resize_while_failed_keeps_fail_scene`, `_fail_scene_not_tilted_by_a_later_frame` | pass |
| 002 | AI-FAIL-001 | `degraded_attitude_stays_greyed` (bad); `test_ai_sky_stays_grey_while_other_flag_held` | pass |
| 003 | AI-SLIP-001 | `slip_ball_tracks_lateral_accel` | pass |
| 004 | AI-SVS-001 | `test_svs_position_quality.py` (drives LAT/LONG/TALT old/bad/fail through the fix item; TALT undefined) | pass |
| 005 | AI-SVS-002 | `test_svs_position_quality.py::test_svs_camera_height_is_talt_not_alt` (TALT and ALT 900 ft apart; a baro-driven ALT change leaves the pose alone) | pass |
| 006 | AI-FAIL-001 | `old_attitude_is_removed`; `tests/safety/test_old_removed_primary.py` (old in flight and never written pixel-identical to the fail scene) | pass |
| 101 | **AI-CHEV-001** | `recovery_chevrons_at_extreme_pitch`, `recovery_chevrons_at_horizon_off_scale` | pass |
| 102 | **AI-BANK-001** | `excessive_bank_annunciation` | pass |
| 103 | **AI-DCL-001** | `declutter_at_unusual_attitude` | pass |
| 104 | **AI-SLIP-002** | `excessive_sideslip_annunciation`; `test_ai_no_excessive_slip_caution_from_degraded_alat` | pass |
| 105 | **AI-LIM-001** | `pitch_limit_indication`; `test_ai_pitch_limit_hidden_on_degraded_aoa`, `_hidden_without_warn_setpoint`, `_disabled_without_aoa_key`, `_survives_declutter` | pass |
| 106 | **AI-BUG-001** | `test_bank_bug.py` (band under the pointer inside tolerance, outside it off target, de-clutter, knob detents and cap, touch focus, missing key) | pass |
| 107 | AI-FAIL-002 | `test_ai_input_quality.py` (VS/GS/TRACK/HEAD old through the fix item; horizon marks on old HEAD) | pass |
| 108 | AI-SVS-003 | `test_ai_input_quality.py` (MAGVAR bad/fail removes the terrain and annunciates; old keeps it) | pass |
| 109 | AI-SVS-004 | `test_svs_floor.py` (40 ft under the threshold lands the camera on the runway plus eye height; past the band under terrain lifts and shows SVS HGT; silent inside the band; tag hysteresis; a camera above the floor is not moved; no FIX key written; runway slope and drawn width) | pass |

## 6. Conventions and standards basis

Symbology is industry convention grounded in open references (not vendor-proprietary):
**AC 25-11B** (Electronic Flight Displays) Appendix A + ch. 4 — attitude symbology,
unusual-attitude recovery, failure objectives; **14 CFR §25.1301** — continued function;
**FAA-H-8083-15B** (IFH) — attitude-indicator fundamentals; consolidated + page-cited in
[`avionics_reference.md`](avionics_reference.md). Match the *conventions* (unprotected,
a safety benefit); never copy a vendor's *expression*.

## 7. Open items

- **Pitch-limit look (Bill's call, AER-5086).** Shape, colours, the 8 deg show threshold
  and the upright-in-a-bank choice are proposals shown in `docs/aer-5086-evidence/`.
- **De-clutter scope (decided):** AI-DCL-001 suppresses the AI's own non-essential 2D
  symbology (FPM, standard-rate turn diamonds, horizon heading scale) and retains all
  recovery-critical symbology (attitude, pitch ladder, bank scale + pointer, slip/skid
  ball, recovery chevrons). It deliberately **keeps the SVS terrain** on — at an unusual
  attitude the terrain is the primary attitude reference (all-sky / all-ground) rather
  than clutter, and suppressing the GL layer is the far more invasive change. Revisit
  SVS-layer de-clutter only if flight testing shows the terrain competing with the
  recovery cues.
