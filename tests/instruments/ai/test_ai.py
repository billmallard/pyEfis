from unittest import mock

import pytest
from PyQt6.QtCore import QPointF, QSize
from PyQt6.QtGui import QPaintEvent, QResizeEvent
from PyQt6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView

from pyefis.instruments import ai


@pytest.fixture
def app(qtbot):
    test_app = QApplication.instance()
    if test_app is None:
        test_app = QApplication([])
    return test_app


def _reset_ai_items(fix, old=False, bad=False, fail=False):
    for key in ["PITCH", "ROLL", "ALAT", "TAS"]:
        item = fix.db.get_item(key)
        item.old = old
        item.bad = bad
        item.fail = fail


def _show_ai(qtbot, widget, width=240, height=220):
    qtbot.addWidget(widget)
    widget.resize(width, height)
    widget.show()
    qtbot.waitExposed(widget)
    return QPaintEvent(widget.viewport().rect())


def test_ai_horizon_position(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget, width=300, height=300)

    # Default: centred -> zero offset, so the plain AI is unchanged.
    assert widget.horizon_position == 50
    assert widget._horizon_offset_px() == 0.0

    # Raised to two-thirds up: a positive screen offset (fraction of height).
    widget.horizon_position = 67
    assert round(widget._horizon_offset_px(), 3) == round(0.17 * widget.height(), 3)
    # redraw applies it without error at a banked, raised attitude.
    widget._rollAngle = 25
    widget._pitchAngle = 5
    widget.redraw()


def test_ai_resize_paint_and_input_events(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI(font_percent=0.2)
    event = _show_ai(qtbot, widget)

    assert widget.fontSize == 48
    assert widget.bankAngleRadius == pytest.approx(220 / 3)
    assert widget.getPitchAngle() == 0
    assert widget.getRollAngle() == 0
    assert widget.getAIOld() is False
    assert widget.getAIBad() is False
    assert widget.getAIFail() is False

    widget.paintEvent(event)

    widget.drawBankMarkers = False
    widget.paintEvent(event)

    widget.keyPressEvent(None)
    widget.wheelEvent(None)
    widget.showEvent(None)


def test_ai_symbology_can_be_fully_hidden(fix, qtbot):
    """SVS-as-background mode: aircraft_symbol 'none' draws nothing, and
    bankOpacity / horizonOpacity 0 hide the bank cluster and the
    zero-pitch reference line. Defaults leave everything solid."""
    _reset_ai_items(fix)
    widget = ai.AI()
    # Defaults keep today's look (and match the schema-gate Props).
    assert widget.bankOpacity == 1.0
    assert widget.horizonOpacity == 1.0

    widget.aircraft_symbol = "none"
    widget.bankOpacity = 0.0
    widget.horizonOpacity = 0.0
    event = _show_ai(qtbot, widget)

    # "none" short-circuits before touching the painter at all.
    painter = mock.Mock()
    widget._draw_aircraft_symbol(painter, 240, 220)
    assert painter.method_calls == []

    # The zero-pitch line is invisible, paint runs clean, and the
    # caution states are still computed with the cluster hidden.
    assert widget._horizon_line.opacity() == 0.0
    widget._rollAngle = 70.0
    widget.paintEvent(event)
    assert widget._excessive_bank is True

    # Partial transparency paints clean too.
    widget.bankOpacity = 0.5
    widget._rollAngle = 0.0
    widget.paintEvent(event)


def test_ai_symbol_scale_and_bank_placement(fix, qtbot):
    """symbol_scale multiplies the reference symbol; bank_position /
    bank_radius move and size the bank cluster. Defaults reproduce the
    classic geometry exactly."""
    _reset_ai_items(fix)
    widget = ai.AI()
    assert widget.symbol_scale == 1.0
    assert widget.bank_position == 50
    assert widget.bank_radius == pytest.approx(100.0 / 3.0)

    widget.bank_radius = 20.0
    widget.bank_position = 25
    widget.symbol_scale = 2.0
    event = _show_ai(qtbot, widget, width=300, height=300)

    # bank_radius drives the default arc radius (explicit
    # bankAngleRadius px would win instead).
    assert widget.bankAngleRadius == pytest.approx(300 * 0.20)
    # anchor: 25% up from the bottom of a 300px widget
    assert widget._bank_anchor_y(300) == pytest.approx(225.0)
    widget.paintEvent(event)

    # An explicit pixel radius still wins over the percent.
    widget2 = ai.AI()
    widget2.bankAngleRadius = 77
    widget2.bank_radius = 20.0
    _show_ai(qtbot, widget2, width=300, height=300)
    assert widget2.bankAngleRadius == 77


def test_ai_resize_with_gray_quality_and_custom_bank_radius(fix, qtbot):
    _reset_ai_items(fix, old=True, bad=True)
    widget = ai.AI()
    widget.bankAngleRadius = 42
    _show_ai(qtbot, widget)

    assert widget.bankAngleRadius == 42
    assert widget.getAIOld() is True
    assert widget.getAIBad() is True


def test_ai_bank_angle_radius_tracks_latest_resize(fix, qtbot):
    """AER-1785: the auto-calculated bankAngleRadius must track the
    CURRENT height on every resizeEvent, not freeze at whatever height the
    FIRST resizeEvent happened to see. A windowed top-level on eglfs gets
    exactly two resizeEvents before it settles -- one at the requested
    --width/--height, a second when the (window-manager-less) platform
    forces the window fullscreen -- and the previous `if self.
    bankAngleRadius is None` guard latched the radius from the first,
    leaving the bank cluster sized as if the output were still that
    earlier, usually smaller, height. An explicit config/YAML override
    (test_ai_resize_with_gray_quality_and_custom_bank_radius, above) must
    still stick across resizes; only the unset default must keep tracking."""
    _reset_ai_items(fix)
    widget = ai.AI()
    qtbot.addWidget(widget)

    widget.resize(800, 600)
    widget.resizeEvent(QResizeEvent(QSize(800, 600), QSize(0, 0)))
    assert widget.bankAngleRadius == pytest.approx(600 / 3)

    widget.resize(1920, 1200)
    widget.resizeEvent(QResizeEvent(QSize(1920, 1200), QSize(800, 600)))
    assert widget.bankAngleRadius == pytest.approx(1200 / 3)


def test_ai_resize_can_skip_unmatched_minor_ticks(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    widget.minorDiv = 7
    _show_ai(qtbot, widget)

    assert widget.pitchItems


def test_ai_setters_bound_values_and_skip_unchanged_or_failed(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    widget.redraw = mock.Mock()
    widget.update = mock.Mock()

    # P4 frame clock: setters STORE state and mark the frame dirty;
    # the repaint happens on the next frame tick, not in the slot.
    widget._frame_dirty = False
    widget.rollAngle = 999
    assert widget.rollAngle == 180
    assert widget._frame_dirty is True
    widget.redraw.assert_not_called()

    widget._frame_dirty = False
    widget.rollAngle = 180          # unchanged -> not dirtied
    assert widget._frame_dirty is False

    widget.setLateralAcceleration(9)
    assert widget._latAccel == 0.3
    assert widget._frame_dirty is True

    widget._frame_dirty = False
    widget.setLateralAcceleration(0.3)
    assert widget._frame_dirty is False

    widget.setTrueAirspeed(400)
    assert widget._tas == 400
    assert widget._frame_dirty is True

    widget._frame_dirty = False
    widget.setTrueAirspeed(400)
    assert widget._frame_dirty is False

    widget.pitchAngle = -999
    assert widget.pitchAngle == -90
    assert widget._frame_dirty is True

    widget._frame_dirty = False
    widget.pitchAngle = -90
    assert widget._frame_dirty is False

    # The frame tick applies pending changes exactly once...
    widget._frame_dirty = True
    widget._frame_tick()
    widget.redraw.assert_called_once_with()
    widget.update.assert_called_once_with()
    # ...and a clean tick with nothing changed repaints nothing.
    widget._frame_tick()
    assert widget.redraw.call_count == 1

    widget.setAIFailRoll(True)
    widget.setRollAngle(0)
    widget.setPitchAngle(0)
    assert widget.rollAngle == 180
    assert widget.pitchAngle == -90


def test_ai_hidden_setters_update_without_redraw_or_repaint(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    qtbot.addWidget(widget)
    widget.resize(240, 220)
    widget.redraw = mock.Mock()
    widget.update = mock.Mock()

    widget.setRollAngle(15)
    widget.setPitchAngle(12)
    widget.setLateralAcceleration(-9)
    widget.setTrueAirspeed(120)

    assert widget.rollAngle == 15
    assert widget.pitchAngle == 12
    assert widget._latAccel == -0.3
    assert widget._tas == 120
    widget.redraw.assert_not_called()
    widget.update.assert_not_called()


def test_ai_quality_flag_helpers_before_and_after_resize(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()

    widget.setFail(True, "ROLL")
    widget.setFail(True, "ROLL")
    assert widget.getAIFail() is True

    widget.setOld(True, "PITCH")
    widget.setOld(True, "PITCH")
    assert widget.getAIOld() is True

    widget.setBad(True, "ALAT")
    widget.setBad(True, "ALAT")
    assert widget.getAIBad() is True

    _show_ai(qtbot, widget)
    widget.redraw = mock.Mock()

    widget.setAIFailRoll(False)
    # PITCH is still old: the attitude stays removed (IFLAG7).
    assert QGraphicsView.scene(widget) == widget.fail_scene
    widget.setAIOldPitch(False)
    assert QGraphicsView.scene(widget) == widget.scene

    widget.setAIFailPitch(True)
    assert QGraphicsView.scene(widget) == widget.fail_scene
    widget.setAIFailLAcc(True)
    widget.setAIFailTAS(True)
    assert widget.getAIFail() is True

    widget.setAIFailPitch(False)
    widget.setAIFailLAcc(False)
    widget.setAIFailTAS(False)
    assert widget.getAIFail() is False
    assert QGraphicsView.scene(widget) == widget.scene
    assert widget.redraw.called

    widget.setAIOldRoll(True)
    widget.setAIOldPitch(False)
    widget.setAIOldLAcc(False)
    widget.setAIOldTAS(False)
    assert widget.getAIOld() is True

    widget.setAIOldRoll(False)
    assert widget.getAIOld() is False

    widget.setAIBadRoll(True)
    widget.setAIBadPitch(False)
    widget.setAIBadLAcc(False)
    widget.setAIBadTAS(False)
    assert widget.getAIBad() is True

    widget.setAIBadRoll(False)
    assert widget.getAIBad() is False


def test_ai_failure_recovery_keeps_gray_when_old_or_bad_remain(fix, qtbot):
    _reset_ai_items(fix, bad=True)
    widget = ai.AI()
    _show_ai(qtbot, widget)

    widget.setAIFailRoll(True)
    widget.setAIFailRoll(False)
    assert QGraphicsView.scene(widget) == widget.scene
    assert widget.sky_rect.brush() == widget.gray_sky


def test_ai_failure_recovery_while_old_remains_keeps_the_attitude_removed(
        fix, qtbot):
    """IFLAG7: clearing a fail with a key still old leaves the fail scene."""
    _reset_ai_items(fix, old=True)
    widget = ai.AI()
    _show_ai(qtbot, widget)

    widget.setAIFailRoll(True)
    widget.setAIFailRoll(False)
    assert QGraphicsView.scene(widget) == widget.fail_scene


def test_ai_failure_recovery_restores_color_when_quality_is_good(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)

    widget.setAIFailRoll(True)
    widget.setAIFailRoll(False)

    assert QGraphicsView.scene(widget) == widget.scene


def test_ai_failure_recovery_before_sky_rect_exists(fix):
    _reset_ai_items(fix)
    widget = ai.AI()
    widget.fail_scene = QGraphicsScene()
    widget.scene = QGraphicsScene()
    widget.redraw = mock.Mock()

    widget.setAIFailRoll(True)
    widget.setAIFailRoll(False)

    assert QGraphicsView.scene(widget) == widget.scene
    widget.redraw.assert_called_once_with()


def test_ai_paint_caps_standard_rate_bank_marker_angle(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)

    widget.setTrueAirspeed(10000)
    widget.paintEvent(event)

    assert widget._tas == 10000


@pytest.mark.parametrize("tas, expected", [
    (90, 13.888),    # trainer cruise: well under the cap
    (120, 18.246),
    (169, 24.905),   # just under 25: standard rate reaches 25 at ~170 KTAS
    (171, 25.0),     # just over: held at the cap
    (400, 25.0),
])
def test_ai_standard_rate_bank_follows_tas_then_caps_at_25(fix, qtbot, tas, expected):
    # AER-5149 / ATT1: the diamonds sit at atan(TAS/364), the 3 deg/s bank,
    # until that passes bankAngleMaximum (AIM 5-3-8 holding bank), then hold.
    _reset_ai_items(fix)
    widget = ai.AI()
    widget.setTrueAirspeed(tas)

    assert widget.standard_rate_bank_deg() == pytest.approx(expected, abs=0.01)


def test_ai_standard_rate_cap_moves_with_max_indicated_bank(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    widget.setTrueAirspeed(400)
    widget.bankAngleMaximum = 30

    assert widget.standard_rate_bank_deg() == pytest.approx(30.0)
    widget.setTrueAirspeed(150)
    assert widget.standard_rate_bank_deg() == pytest.approx(22.396, abs=0.01)


def test_ai_paint_places_standard_rate_marks_from_the_capped_bank(fix, qtbot):
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.setTrueAirspeed(400)

    with mock.patch.object(widget, "standard_rate_bank_deg",
                           wraps=widget.standard_rate_bank_deg) as srb:
        widget.paintEvent(event)

    srb.assert_called()


def test_fd_target_resize_and_update(qtbot):
    center = QPointF(100, 120)
    widget = ai.FDTarget(center, pixelsPerDeg=5)
    qtbot.addWidget(widget)
    widget.resize(80, 40)
    widget.show()
    qtbot.waitExposed(widget)

    assert widget.w == 80
    assert widget.h == 40
    assert center.x() == 60
    assert center.y() == 100

    widget.update(3, 30)

    assert widget.x() == 60
    assert widget.y() == 85
    assert widget.poly.polygon().count() == 4


# --- Flight Path Marker low-speed gating (issue #70) -------------------------

def _fpm_inputs_ok(widget):
    for k in ('VS', 'GS', 'TRACK', 'HEAD'):
        widget._fpm_fail[k] = False


def test_fpm_hidden_below_min_groundspeed(fix, qtbot):
    """Stationary/taxiing, the GPS track is noise so the FPM darts around --
    hide it until groundspeed gives a real solution."""
    widget = ai.AI()
    _fpm_inputs_ok(widget)
    widget._fpm_gs = 0.0
    assert widget._fpm_solution_valid() is False          # idle on the runway
    widget._fpm_gs = widget._FPM_MIN_GS_KT - 0.5
    assert widget._fpm_solution_valid() is False          # slow taxi
    widget._fpm_gs = widget._FPM_MIN_GS_KT + 5.0
    assert widget._fpm_solution_valid() is True           # moving -> solution


def test_fpm_hidden_when_required_input_failed(fix, qtbot):
    """A failed GPS input (e.g. no TRACK) also has no solution, regardless of
    speed."""
    widget = ai.AI()
    _fpm_inputs_ok(widget)
    widget._fpm_gs = 120.0
    assert widget._fpm_solution_valid() is True
    widget._fpm_fail['TRACK'] = True
    assert widget._fpm_solution_valid() is False


def test_fpm_solution_independent_of_optional_vpath(fix, qtbot):
    """VPATH is optional (real GPS won't publish it) -- it must not gate the
    FPM."""
    widget = ai.AI()
    _fpm_inputs_ok(widget)
    widget._fpm_gs = 120.0
    widget._fpm_fail['VPATH'] = True
    assert widget._fpm_solution_valid() is True


def _fpm_fix_inputs(fix, vpath, vpath_old):
    """Drive the FPM keys through the FIX database, so the widget's own
    init and signal wiring decide whether VPATH is used."""
    fix.db.define_item("VPATH", "Vertical flight path angle", "float",
                       -90.0, 90.0, "deg", 50000, "")
    fix.db.set_value("VPATH", vpath)
    item = fix.db.get_item("VPATH")
    item.bad = item.fail = False
    item.old = vpath_old
    fix.db.set_value("VS", -500.0)
    fix.db.set_value("GS", 120.0)
    for k in ('VS', 'GS', 'TRACK', 'HEAD'):
        fix.db.get_item(k).old = False


def test_fpm_old_vpath_falls_back_to_vs_over_gs(fix, qtbot):
    """AER-5799: a VPATH nothing publishes is old at 0.0, not failed. It
    pinned the marker to the horizon in a descent; the FPM must fall back to
    atan2(VS, GS): -500 fpm at 120 kt is -2.36 deg."""
    _reset_ai_items(fix)
    _fpm_fix_inputs(fix, vpath=0.0, vpath_old=True)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    widget._drawFPM(mock.MagicMock(), widget.width(), widget.height())
    assert widget._fpm_fpa_deg == pytest.approx(-2.356, abs=0.01)


def test_fpm_fresh_vpath_used_as_is(fix, qtbot):
    """A fresh VPATH is the source's own flight path angle and wins over the
    VS/GS estimate."""
    _reset_ai_items(fix)
    _fpm_fix_inputs(fix, vpath=-3.0, vpath_old=False)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    widget._drawFPM(mock.MagicMock(), widget.width(), widget.height())
    assert widget._fpm_fpa_deg == pytest.approx(-3.0)


def test_fpm_vpath_going_old_in_flight_falls_back(fix, qtbot):
    """VPATH that stops updating after the widget is built: oldChanged must
    move the marker to the fallback, and a fresh VPATH must take it back."""
    _reset_ai_items(fix)
    _fpm_fix_inputs(fix, vpath=-3.0, vpath_old=False)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    item = fix.db.get_item("VPATH")
    item.old = True
    widget._drawFPM(mock.MagicMock(), widget.width(), widget.height())
    assert widget._fpm_fpa_deg == pytest.approx(-2.356, abs=0.01)
    item.old = False
    widget._drawFPM(mock.MagicMock(), widget.width(), widget.height())
    assert widget._fpm_fpa_deg == pytest.approx(-3.0)


def test_fpm_bad_vpath_falls_back(fix, qtbot):
    """A bad VPATH is not trusted either."""
    _reset_ai_items(fix)
    _fpm_fix_inputs(fix, vpath=-3.0, vpath_old=False)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    fix.db.get_item("VPATH").bad = True
    widget._drawFPM(mock.MagicMock(), widget.width(), widget.height())
    assert widget._fpm_fpa_deg == pytest.approx(-2.356, abs=0.01)


# =============================================================================
# AI requirements test catalog -- keyed to ai_widget_spec.md sec 4 (Flags,
# Alerts & Recovery Annunciation) and avionics_reference.md.
#
# Docstrings: AI-TC-NNN | requirement ID | intent.
# Passing tests verify shipped behaviour. The xfail(strict) tests are the
# executable gap tracker for the unimplemented recovery/envelope alerts: they
# fail today and flip the run red when the alert is implemented, forcing removal
# of the marker. Spec sec 5 carries the case<->requirement map.
# =============================================================================


def test_ai_cat_attitude_fail_shows_fail_scene(fix, qtbot):
    """AI-TC-001 | AI-ANN-001 | On PITCH/ROLL fail the AI removes the attitude and shows
    the fail display (XXX / fail_scene). AC 25-11B Table 4-1 p.27 -- loss of all
    attitude displays, including the standby, is Catastrophic."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    assert QGraphicsView.scene(widget) == widget.scene        # valid -> attitude shown
    widget.setAIFailPitch(True)
    assert widget.getAIFail() is True
    assert QGraphicsView.scene(widget) == widget.fail_scene   # failed -> XXX


def test_ai_cat_degraded_attitude_stays_greyed(fix, qtbot):
    """AI-TC-002 | AI-FAIL-001 | A bad (suspect) attitude greys the display but
    keeps showing it -- degraded, not removed (that is the fail and old case)."""
    _reset_ai_items(fix, bad=True)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    assert widget.getAIBad() is True
    assert widget.getAIRemoved() is False
    assert QGraphicsView.scene(widget) == widget.scene        # greyed, still shown
    assert widget.sky_rect.brush() == widget.gray_sky


def test_ai_cat_old_attitude_is_removed(fix, qtbot):
    """AI-TC-006 | AI-FAIL-001 | An old (stale) attitude is removed as a failed one is:
    the source stopped, so the attitude is frozen (IFLAG7, FHA A8)."""
    _reset_ai_items(fix, old=True)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    assert widget.getAIOld() is True and widget.getAIFail() is False
    assert widget.getAIRemoved() is True
    assert QGraphicsView.scene(widget) == widget.fail_scene   # XXX


def test_ai_cat_slip_ball_tracks_lateral_accel(fix, qtbot):
    """AI-TC-003 | AI-SLIP-001 | The slip/skid ball deflects with lateral acceleration
    (ALAT). AC 25-11B App A A.2.6."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    widget.setLateralAcceleration(9)
    assert widget._latAccel == pytest.approx(0.3)             # slip right
    widget.setLateralAcceleration(-9)
    assert widget._latAccel == pytest.approx(-0.3)            # slip left
    widget.setLateralAcceleration(0)
    assert widget._latAccel == pytest.approx(0.0)             # coordinated


def test_ai_cat_recovery_chevrons_at_extreme_pitch(fix, qtbot):
    """AI-TC-101 | AI-CHEV-001 | Beyond the unusual-attitude pitch threshold the AI must
    show recovery chevrons pointing to the nearest horizon (recognize + recover < 1 s).
    AC 25-11B App A A.2.2 (p.70). Contract: paintEvent sets w._show_recovery_chevrons."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)

    widget.pitchAngle = 10           # normal climb -> no chevrons
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is False

    widget.pitchAngle = 45           # nose-high unusual attitude
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is True

    widget.pitchAngle = -30          # nose-low unusual attitude (lower threshold)
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is True


def test_ai_cat_recovery_chevrons_at_horizon_off_scale(fix, qtbot):
    """AER-1805: the chevron trigger must track where the horizon line
    actually leaves the glass, not just the fixed AC 25-11B constants. At
    the shipped bench config (pitchDegreesShown=50, horizon_position=68 --
    AER-1973 moved pitchDegreesShown 30 -> 50, see
    tests/instruments/ai/test_horizon_off_scale.py) the horizon is
    off-scale by -16.0 deg -- well inside the old -20 deg constant -- and
    the chevrons must already be up."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.horizon_position = 68

    widget.pitchAngle = -16.0         # horizon just off the top edge
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is True

    widget.pitchAngle = -18           # deep in the constant-only gap
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is True

    widget.pitchAngle = -5            # horizon still on-glass, no cue due
    widget.paintEvent(event)
    assert widget._show_recovery_chevrons is False


def test_ai_cat_excessive_bank_annunciation(fix, qtbot):
    """AI-TC-102 | AI-BANK-001 | Beyond the excessive-bank threshold (before stall buffet)
    the AI annunciates excessive bank (amber bank scale). AC 25-11B App A A.2.5 (p.70)."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.rollAngle = 20            # normal bank -> no caution
    widget.paintEvent(event)
    assert widget._excessive_bank is False
    widget.rollAngle = 62            # past the 60 deg default -> caution
    widget.paintEvent(event)
    assert widget._excessive_bank is True


@pytest.mark.parametrize("roll", [-60, -55, -50, -45, -40, 40, 45, 50, 55, 60])
def test_excessive_bank_default_clears_training_steep_turns(fix, qtbot, roll):
    """AER-5149 | AI-BANK-001 | The default excessive-bank threshold is 60 deg
    (Bill, 2026-11-07), so a Private (45 +/-5) or Commercial (50 +/-5) steep
    turn, either direction, never lights the caution. At the old default (45)
    every roll here past 45 cautioned."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    assert widget.excessiveBankDeg == 60
    widget.rollAngle = roll
    widget.paintEvent(event)
    assert widget._excessive_bank is False


@pytest.mark.parametrize("roll", [-61, 61])
def test_excessive_bank_default_cautions_past_60(fix, qtbot, roll):
    """AER-5149 | AI-BANK-001 | Past the 60 deg default the caution engages,
    either direction."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.rollAngle = roll
    widget.paintEvent(event)
    assert widget._excessive_bank is True


def test_excessive_bank_threshold_is_a_config_setting(fix, qtbot):
    """AER-5149 | The threshold is an aircraft setting: a configured value --
    including a quoted string, as the configurator writes scalars -- moves
    the caution, and stays an int (the attribute type the coercion keys on)."""
    from pyefis.screens.screenbuilder_options import _coerce_to_attr_type
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.excessiveBankDeg = _coerce_to_attr_type(
        widget, "excessiveBankDeg", "50")
    assert widget.excessiveBankDeg == 50
    assert type(widget.excessiveBankDeg) is int
    widget.rollAngle = 49
    widget.paintEvent(event)
    assert widget._excessive_bank is False
    widget.rollAngle = 51
    widget.paintEvent(event)
    assert widget._excessive_bank is True


def test_excessive_bank_prop_matches_widget_and_sits_below_declutter():
    """AER-5149 | The configurator Prop exists on both attitude types with the
    widget's default, and its range cannot put the caution past the 65 deg
    unusual-attitude de-clutter (the caution must come first)."""
    from pyefis.screens.screenbuilder_factory import REGISTRY
    for t in ("atitude_indicator", "virtual_vfr"):
        props = {p.name: p for p in REGISTRY[t].properties}
        prop = props["excessiveBankDeg"]
        assert prop.default == 60
        assert prop.maximum <= 65
        assert prop.minimum >= 30


def test_ai_cat_declutter_at_unusual_attitude(fix, qtbot):
    """AI-TC-103 | AI-DCL-001 | At an unusual attitude the AI must de-clutter -- remove
    non-essential overlays, keep recovery info. AC 25-11B p.47, App A. Contract:
    paintEvent sets w._decluttered."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)

    widget.pitchAngle = 5            # normal attitude, gentle bank -> no de-clutter
    widget.rollAngle = 20
    widget.paintEvent(event)
    assert widget._decluttered is False

    widget.pitchAngle = 45           # unusual pitch -> de-clutter
    widget.rollAngle = 0
    widget.paintEvent(event)
    assert widget._decluttered is True

    widget.pitchAngle = 0            # steep bank alone (past unusualBankDeg) -> de-clutter
    widget.rollAngle = 70
    widget.paintEvent(event)
    assert widget._decluttered is True

    # A bank past the excessive-bank caution (60 default) is NOT yet the
    # unusual-attitude regime (65) -- the display stays fully cluttered so
    # the pilot keeps all cues.
    widget.rollAngle = 62
    widget.paintEvent(event)
    assert widget._excessive_bank is True
    assert widget._decluttered is False


def test_ai_cat_excessive_sideslip_annunciation(fix, qtbot):
    """AI-TC-104 | AI-SLIP-002 | Beyond the excessive-sideslip threshold the AI gives a
    salient (amber) slip alert. AC 25-11B App A A.2.6 (p.70)."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.setLateralAcceleration(0.1)   # small slip (in scale) -> no caution
    widget.paintEvent(event)
    assert widget._excessive_slip is False
    widget.setLateralAcceleration(0.3)   # ball pegged -> caution
    widget.paintEvent(event)
    assert widget._excessive_slip is True


def _define_aoa(fix, aoa=4.0, warn=13.5, old=False, bad=False, fail=False):
    """AOA as fix-gateway's ahrs.yaml defines it (aux Warn = the stall-warning
    AOA, published by the onspeed plugin). The fixture does not define it."""
    fix.db.define_item("AOA", "Angle of attack", "float", -180.0, 180.0, "deg",
                       300, "Min,Max,0g,Warn,Stall")
    item = fix.db.get_item("AOA")
    item.value = aoa
    item.set_aux_value("Warn", warn)
    item.old = old
    item.bad = bad
    item.fail = fail
    return item


def test_ai_cat_pitch_limit_indication(fix, qtbot):
    """AI-TC-105 | AI-LIM-001 | Approaching stall AOA the AI must show a pitch-limit
    indication. AC 25-11B App A A.2.4 (p.70). Margin = AOA.Warn - AOA (fix-gateway
    onspeed plugin); the marker shows once the margin is inside
    pitchLimitShowMarginDeg. Contract: w._show_pitch_limit."""
    _reset_ai_items(fix)
    aoa = _define_aoa(fix, aoa=3.0, warn=13.5)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)

    widget.paintEvent(event)                 # cruise: 10.5 deg of margin -> no cue
    assert widget._pitch_limit_margin == pytest.approx(10.5)
    assert widget._show_pitch_limit is False

    aoa.value = 9.0                          # approach: 4.5 deg of margin -> cue
    widget.paintEvent(event)
    assert widget._pitch_limit_margin == pytest.approx(4.5)
    assert widget._show_pitch_limit is True

    aoa.value = 14.0                         # past the warning AOA -> still shown
    widget.paintEvent(event)
    assert widget._pitch_limit_margin == pytest.approx(-0.5)
    assert widget._show_pitch_limit is True

    aoa.set_aux_value("Warn", 11.5)          # flaps out: lower warning AOA moves it
    aoa.value = 9.0
    widget.paintEvent(event)
    assert widget._pitch_limit_margin == pytest.approx(2.5)


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_ai_pitch_limit_hidden_on_degraded_aoa(fix, qtbot, flag):
    """AI-LIM-001: no marker from an AOA that is old, bad or failed -- a stall
    margin from a stale or untrusted AOA is misleading. The onspeed plugin
    publishes AOA bad below its mute airspeed, so this is also the taxi case.
    The marker returns when the flag clears."""
    _reset_ai_items(fix)
    aoa = _define_aoa(fix, aoa=10.0, warn=13.5)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.paintEvent(event)
    assert widget._show_pitch_limit is True

    setattr(aoa, flag, True)
    widget.paintEvent(event)
    assert widget._show_pitch_limit is False
    assert widget._pitch_limit_margin is None

    setattr(aoa, flag, False)
    widget.paintEvent(event)
    assert widget._show_pitch_limit is True


def test_ai_pitch_limit_hidden_without_warn_setpoint(fix, qtbot):
    """AI-LIM-001: AOA.Warn None (the plugin clears it when the box's setpoints
    are out of order) means there is no warning AOA to measure to -- no marker,
    even with a good AOA."""
    _reset_ai_items(fix)
    aoa = _define_aoa(fix, aoa=10.0, warn=13.5)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    aoa.set_aux_value("Warn", "None")        # as the client applies a cleared aux
    widget.paintEvent(event)
    assert widget._show_pitch_limit is False
    assert widget._pitch_limit_margin is None


def test_ai_pitch_limit_disabled_without_aoa_key(fix, qtbot):
    """Graceful FIX-key init: no AOA key in the database leaves the indicator
    off rather than raising."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.paintEvent(event)
    assert widget._show_pitch_limit is False


def test_ai_pitch_limit_survives_declutter(fix, qtbot):
    """Stall margin is recovery information: at an unusual attitude the
    de-clutter keeps the pitch-limit marker (AI-DCL-001 scope)."""
    _reset_ai_items(fix)
    _define_aoa(fix, aoa=12.0, warn=13.5)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.pitchAngle = 45
    widget.paintEvent(event)
    assert widget._decluttered is True
    assert widget._show_pitch_limit is True


def test_pitch_slot_stores_only_frame_path_applies_items(fix, qtbot):
    """#127: the FIX pitch slot stores the value and marks the frame
    dirty; the pitch-ladder visibility walk (setPitchItems) runs in
    redraw -- the frame-clock path -- at most once per changed frame,
    for every config (not only pitch_ladder_avoid_bank). Previously the
    slot walked the whole ladder again on every FIX attitude burst."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    calls = []
    orig = widget.setPitchItems
    widget.setPitchItems = lambda: (calls.append(True), orig())[1]
    widget.setPitchAngle(30.0)
    assert widget.pitchAngle == 30.0
    assert widget._frame_dirty is True
    assert calls == []               # slot no longer walks the ladder
    widget.redraw()
    assert len(calls) == 1           # the frame path does, exactly once


# IFLAG6 (pyEfis #705): a fail already set when the screen is built, and the
# per-key quality misses the IFLAG1 inventory found.


@pytest.mark.parametrize("key", ["PITCH", "ROLL"])
def test_ai_fail_set_before_build_shows_fail_scene(fix, qtbot, key):
    """AI-ANN-001 | A source that boots failed (or the watchdog's mark_all_fail) must
    show the XXX scene, not a live-looking attitude frozen at the initial pose."""
    _reset_ai_items(fix)
    fix.db.get_item(key).fail = True
    widget = ai.AI()
    _show_ai(qtbot, widget)
    assert widget.getAIFail() is True
    assert QGraphicsView.scene(widget) == widget.fail_scene
    assert widget.transform().isIdentity()   # level, as setFail shows it
    # Clearing the fail restores the attitude, as for a fail set in flight.
    fix.db.get_item(key).fail = False
    assert QGraphicsView.scene(widget) == widget.scene


def test_ai_resize_while_failed_keeps_fail_scene(fix, qtbot):
    """AI-ANN-001 | A resize rebuilds both scenes; a fail set in flight must survive it."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    fix.db.get_item("PITCH").fail = True
    assert QGraphicsView.scene(widget) == widget.fail_scene
    widget.resize(300, 260)
    widget.resizeEvent(QResizeEvent(QSize(300, 260), QSize(240, 220)))
    assert QGraphicsView.scene(widget) == widget.fail_scene


def test_ai_fail_scene_not_tilted_by_a_later_frame(fix, qtbot):
    """AI-ANN-001 | The XXX scene stays level when another input (TAS here) dirties a
    frame while the attitude is failed at a bank."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    widget.setRollAngle(20)
    widget.redraw()
    assert not widget.transform().isIdentity()
    fix.db.get_item("ROLL").fail = True
    assert widget.transform().isIdentity()
    widget.setTrueAirspeed(widget._tas + 10)
    widget._frame_tick()
    assert QGraphicsView.scene(widget) == widget.fail_scene
    assert widget.transform().isIdentity()


@pytest.mark.parametrize("held, cleared", [("bad", "old"), ("old", "bad")])
def test_ai_sky_stays_grey_while_other_flag_held(fix, qtbot, held, cleared):
    """Clearing old while bad is still set (or the reverse) keeps the sky
    grey, as the land already is (AI-FAIL-001)."""
    _reset_ai_items(fix)
    widget = ai.AI()
    _show_ai(qtbot, widget)
    pitch = fix.db.get_item("PITCH")
    setattr(pitch, held, True)
    setattr(pitch, cleared, True)
    setattr(pitch, cleared, False)
    assert widget.sky_rect.brush() == widget.gray_sky
    assert widget.land_rect.brush() == widget.gray_land
    setattr(pitch, held, False)
    assert widget.sky_rect.brush() == widget.gblue_brush


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_ai_no_excessive_slip_caution_from_degraded_alat(fix, qtbot, flag):
    """AI-SLIP-002 is withheld while ALAT is old or bad, as the turn
    coordinator withholds it, so the two ALAT indications agree."""
    _reset_ai_items(fix)
    widget = ai.AI()
    event = _show_ai(qtbot, widget)
    widget.setLateralAcceleration(0.3)   # ball pegged
    widget.paintEvent(event)
    assert widget._excessive_slip is True
    setattr(fix.db.get_item("ALAT"), flag, True)
    widget.paintEvent(event)
    assert widget._excessive_slip is False
    setattr(fix.db.get_item("ALAT"), flag, False)
    widget.paintEvent(event)
    assert widget._excessive_slip is True
