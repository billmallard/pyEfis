#  SPDX-License-Identifier: GPL-2.0-or-later
"""The course on each ``nav_radio`` (NAVCRS1, pyEfis #1018).

A CRS box beside the standby frequency shows ``NAVnCRS``, the setting the
HSI's CRS edit writes for that radio, whatever the HSI's source is. A touch
(or the ``focus`` action on ``NAVnCRS``) gives it the knob, as the HSI's CRS:
inner 1 degree, outer 10, push to the bearing to the station, push ending
the edit on a localizer. It and the HSI's CRS show the same number.

The HSI-and-radios tests at the end put an HSI and both radios on one screen
and run each radio with the HSI on GPS, NAV1 and NAV2. The gateway's NAVSRC
select (COURSE from NAV1CRS, NAV2CRS or GPSCRS) is stood in for by
``_select``, as fix-gateway's compute would run it.
"""

from unittest import mock

import pytest
from PyQt6.QtCore import QPoint, QRect, Qt, QTimer
from PyQt6.QtGui import QPaintEvent
from PyQt6.QtWidgets import QWidget

from pyefis.instruments import edit_focus, hsi
from pyefis.instruments.radio import (CRS_DASHES, STANDBY_FREQ, NavRadio,
                                      course_text)
from pyefis.screens.screenbuilder_encoder import EncoderController

from .test_com_radio import _HOSTS, _Clock, _all_sent_keys, _sent

COURSES = {1: 45.0, 2: 200.0}
BEARINGS = {1: 77.4, 2: 301.0}
#: NAVSRC: the HSI's source, and the key the gateway selects into COURSE.
SOURCES = {"NAV1": (0, "NAV1CRS"), "NAV2": (1, "NAV2CRS"),
           "GPS": (2, "GPSCRS")}


@pytest.fixture(autouse=True)
def _clean_registry():
    edit_focus.set_at_rest_hint(False)
    yield
    _HOSTS.clear()
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())


def _define(fix, key, dtype, lo, hi, value, tol=50000):
    fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
    item = fix.db.get_item(key)
    item.value = value
    item.bad = item.fail = item.old = False


@pytest.fixture
def nav(fix, monkeypatch):
    for n in (1, 2):
        _define(fix, "NAV%dFREQ" % n, "float", 0.0, 117.95, 114.9)
        _define(fix, "NAV%dSTDFREQ" % n, "float", 0.0, 117.95, 110.3)
        _define(fix, "NAV%dID" % n, "str", None, None, "RZS")
        _define(fix, "NAV%dTYPE" % n, "float", 0.0, 3.0, 1.0)
        _define(fix, "NAV%dSTDFREQSET" % n, "int", 0, 300000, 0, tol=0)
        _define(fix, "NAVCMD%d" % n, "str", None, None, "", tol=0)
        _define(fix, "NAV%dCRS" % n, "float", 0.0, 359.9, COURSES[n], tol=0)
        _define(fix, "VOR%dBRG" % n, "float", 0.0, 359.9, BEARINGS[n])
    for key, value in (("HEADBUG", 120.0), ("NAVSRC", 2.0), ("NAVTYPE", 1.0),
                       ("GPSCRS", 10.0), ("COURSE", 10.0), ("HEAD", 87.0)):
        _define(fix, key, "float", 0.0, 359.9, value)
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


class _Host(QWidget):
    """Stands in for a Screen: every instrument finds encoder_controller by
    walking up its parents, as on a real screen."""

    def __init__(self):
        super().__init__()
        self.instruments = {}
        self.encoder_list = []
        self.encoder_list_sorted = []
        self.encoder_current_selection = None
        self.encoder_timeout = 10_000
        self.encoder_timestamp = 0
        self.encoder_control = False
        self.encoder_timer = QTimer(self)
        self.encoder = None
        self.encoder_button = None
        self.encoder_controller = EncoderController(self)

    def encoderChanged(self, value=0):
        self.encoder_controller.changed(value)

    def hideEvent(self, event):
        self.encoder_controller.release_focus()
        super().hideEvent(event)


def _screen(qtbot, with_hsi=False, **opts):
    """A host with NAV1 and NAV2 radios, and an HSI when ``with_hsi``."""
    host = _Host()
    radios = {}
    for n in (1, 2):
        w = NavRadio(host)
        w.radio_id = n
        for k, v in opts.items():
            setattr(w, k, v)
        w.setGeometry(0, 200 * (n - 1), 320, 200)
        w._clock = _Clock()
        host.instruments[n - 1] = w
        radios[n] = w
    h = None
    if with_hsi:
        h = hsi.HSI(host, font_percent=0.05, cdi_enabled=True)
        h.readout_layout = "top_panel"
        h.touch_edit = True
        h.setGeometry(320, 0, 432, 425)
        host.instruments[2] = h
    _HOSTS.append(host)
    qtbot.addWidget(host)
    host.resize(760, 430)
    host.show()
    qtbot.waitExposed(host)
    if h is not None:
        _paint_hsi(h)
    return host, radios, h


def _paint_hsi(h):
    # As the HSI tests do: the paint records the HSI's edit targets.
    h.paintEvent(QPaintEvent(QRect(h.rect())))


def _tap_crs(qtbot, w):
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.crs_rect().center().toPoint())


def _floats(fix, key):
    return [float(v) for v in _sent(fix, key)]


# --- what it shows -----------------------------------------------------------

def test_each_radio_shows_its_own_course(nav, qtbot):
    _, radios, _ = _screen(qtbot)
    assert radios[1].crs_text() == "045°"
    assert radios[2].crs_text() == "200°"


@pytest.mark.parametrize("value, want", [
    (0.0, "360°"), (359.6, "360°"), (0.2, "360°"), (359.4, "359°"), (7.5, "008°"),
    (float("nan"), CRS_DASHES), (float("inf"), CRS_DASHES)])
def test_course_text_is_the_hsis_crs_format(value, want):
    assert course_text(value) == want


@pytest.mark.parametrize("flag", ["fail", "bad"])
def test_a_failed_or_bad_course_shows_dashes(nav, qtbot, flag):
    """As the HSI's CRS for a failed or bad COURSE (G66): never the failed
    value as a set course."""
    _, radios, _ = _screen(qtbot)
    setattr(nav.db.get_item("NAV1CRS"), flag, True)
    assert radios[1].crs_text() == CRS_DASHES
    assert radios[2].crs_text() == "200°"


def test_a_gateway_without_the_course_key_builds_and_does_not_edit(
        fix, qtbot, monkeypatch):
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    host, radios, _ = _screen(qtbot)
    w = radios[1]
    assert w.crs_text() == CRS_DASHES
    assert w.crs_editable() is False
    assert host.encoder_controller.focus_key("NAV1CRS") is False
    _tap_crs(qtbot, w)
    assert host.encoder_controller.focused_instrument() is None
    w.grab()
    assert fix.db.queue_out.call_count == 0


def test_the_course_box_sits_beside_standby_inside_the_radio(nav, qtbot):
    _, radios, _ = _screen(qtbot)
    w = radios[1]
    std, crs = w.standby_rect(), w.crs_rect()
    assert w.rect().toRectF().contains(crs)
    assert not std.intersects(crs)
    assert crs.left() > std.right()
    assert abs(crs.top() - std.top()) < 0.5
    assert crs.right() < w.swap_rect().left()


def test_every_course_look_paints(nav, qtbot):
    _, radios, _ = _screen(qtbot)
    w = radios[1]
    before = w.grab().toImage()
    nav.db.get_item("NAV1CRS").value = 90.0
    w.update()
    assert w.grab().toImage() != before
    nav.db.get_item("NAV1CRS").fail = True
    assert not w.grab().toImage().isNull()


# --- the knob ------------------------------------------------------------------

@pytest.mark.parametrize("n", [1, 2])
def test_a_touch_takes_the_knob_and_steps_1_and_10(nav, qtbot, n):
    host, radios, _ = _screen(qtbot)
    w = radios[n]
    ctl = host.encoder_controller
    key = "NAV%dCRS" % n
    _tap_crs(qtbot, w)
    assert ctl.focused_instrument() is w
    assert w.crs_focused and not w.focused
    start = int(COURSES[n])
    ctl.changed(1)
    ctl.outer_changed(1)
    ctl.changed(-3)
    want = [start + 1, start + 11, start + 8]
    assert _floats(nav, key) == [float(v % 360) for v in want]
    assert nav.db.get_item(key).value == float(want[-1] % 360)
    assert _all_sent_keys(nav) == {key}
    assert w.crs_text() == "%03d°" % (want[-1] % 360)


def test_the_course_wraps_through_360(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    nav.db.get_item("NAV1CRS").value = 355.0
    host.encoder_controller.focus_key("NAV1CRS")
    host.encoder_controller.outer_changed(1)
    assert _floats(nav, "NAV1CRS") == [5.0]
    host.encoder_controller.changed(-6)
    assert _floats(nav, "NAV1CRS")[-1] == 359.0


def test_a_step_from_a_value_that_is_not_a_number_writes_nothing(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    nav.db.get_item("NAV1CRS").value = float("nan")
    host.encoder_controller.focus_key("NAV1CRS")
    host.encoder_controller.changed(1)
    assert _sent(nav, "NAV1CRS") == []


@pytest.mark.parametrize("n", [1, 2])
def test_push_sets_the_course_direct_to_the_station(nav, qtbot, n):
    host, radios, _ = _screen(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("NAV%dCRS" % n)
    ctl.button_changed(True)
    ctl.button_changed(False)
    assert _floats(nav, "NAV%dCRS" % n) == [float(round(BEARINGS[n]) % 360)]
    assert ctl.focused_instrument() is radios[n]   # keeps the knob


@pytest.mark.parametrize("navtype", [2.0, 3.0])
def test_a_localizer_stays_settable_but_push_ends_the_edit(nav, qtbot,
                                                           navtype):
    host, radios, _ = _screen(qtbot)
    ctl = host.encoder_controller
    nav.db.get_item("NAV1TYPE").value = navtype
    _tap_crs(qtbot, radios[1])
    ctl.changed(1)
    assert _floats(nav, "NAV1CRS") == [46.0]
    ctl.button_changed(True)
    ctl.button_changed(False)
    assert _floats(nav, "NAV1CRS") == [46.0]
    assert ctl.focused_instrument() is None


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_push_with_no_usable_bearing_ends_the_edit(nav, qtbot, flag):
    host, radios, _ = _screen(qtbot)
    ctl = host.encoder_controller
    setattr(nav.db.get_item("VOR1BRG"), flag, True)
    ctl.focus_key("NAV1CRS")
    ctl.button_changed(True)
    ctl.button_changed(False)
    assert _sent(nav, "NAV1CRS") == []
    assert ctl.focused_instrument() is None


def test_the_course_times_out_and_standby_does_not(nav, qtbot):
    """The course lets go at the edit timeout, as the HSI's CRS; the standby
    frequency keeps the knob until focus moves (TESS6)."""
    host, radios, _ = _screen(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("NAV1CRS")
    assert host.encoder_timer.isActive()
    ctl.release_focus()
    ctl.focus_key("NAV1STDFREQ")
    assert not host.encoder_timer.isActive()


def test_a_touch_moves_the_knob_between_standby_and_course(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    w = radios[1]
    ctl = host.encoder_controller
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert w.focused and not w.crs_focused
    _tap_crs(qtbot, w)
    assert w.crs_focused and not w.focused
    assert ctl.focused_instrument() is w
    ctl.changed(1)
    assert _floats(nav, "NAV1CRS") == [46.0]
    assert _sent(nav, "NAV1STDFREQSET") == []
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert w.focused and not w.crs_focused
    ctl.changed(1)
    assert _sent(nav, "NAV1STDFREQSET") == ["110350"]
    assert _floats(nav, "NAV1CRS") == [46.0]


def test_the_course_holding_the_knob_leaves_standby_its_colour(nav, qtbot):
    """Found on the bench: with CRS holding the knob the standby frequency
    was drawn in the knob walk's orange."""
    host, radios, _ = _screen(qtbot)
    w = radios[1]
    _tap_crs(qtbot, w)
    assert w.crs_focused and w.highlighted
    assert w.walk_highlighted() is False
    w.enc_highlight(False)
    w.enc_highlight(True)           # the knob walk resting on it
    assert w.walk_highlighted() is True


def test_focus_answers_only_for_its_own_course(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    ctl = host.encoder_controller
    assert ctl.focus_key("NAV2CRS") is True
    assert ctl.focused_instrument() is radios[2]
    assert radios[2].crs_focused and not radios[1].crs_focused
    assert ctl.focus_key("NAV1CRS") is True
    assert ctl.focused_instrument() is radios[1]
    ctl.focus_key("NAV1STDFREQ")
    assert radios[1].focused and not radios[1].crs_focused


def test_the_knob_walk_push_still_lands_on_standby(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    w = radios[1]
    w.enc_highlight(True)
    assert w.enc_select() is True
    assert w.focused and not w.crs_focused


def test_touch_edit_off_leaves_the_course_read_only(nav, qtbot):
    host, radios, _ = _screen(qtbot, touch_edit=False)
    assert host.encoder_controller.focus_key("NAV1CRS") is False
    _tap_crs(qtbot, radios[1])
    assert host.encoder_controller.focused_instrument() is None
    assert radios[1].crs_text() == "045°"


# --- with the HSI on GPS, NAV1 and NAV2 ------------------------------------------

def _select(fix):
    """Stand-in for fix-gateway's NAVSRC select: COURSE from the selected
    source's course key."""
    src = int(fix.db.get_item("NAVSRC").value)
    key = {v[0]: v[1] for v in SOURCES.values()}[src]
    fix.db.get_item("COURSE").value = fix.db.get_item(key).value


def _hsi_crs_text(h):
    return course_text(h._crs_display())


@pytest.mark.parametrize("source", sorted(SOURCES))
@pytest.mark.parametrize("n", [1, 2])
def test_a_course_set_on_the_radio_reaches_the_hsi(nav, qtbot, source, n):
    """Each radio, with the HSI on GPS, NAV1 and NAV2: the radio sets its own
    course whatever the source; the HSI's CRS shows it when the HSI is on
    that radio, and keeps the source's course otherwise."""
    navsrc, course_key = SOURCES[source]
    nav.db.get_item("NAVSRC").value = float(navsrc)
    _select(nav)
    host, radios, h = _screen(qtbot, with_hsi=True)
    w, other = radios[n], radios[3 - n]
    key = "NAV%dCRS" % n
    before = _hsi_crs_text(h)
    _tap_crs(qtbot, w)
    assert host.encoder_controller.focused_instrument() is w
    host.encoder_controller.outer_changed(3)
    _select(nav)
    want = "%03d°" % ((int(COURSES[n]) + 30) % 360)
    assert w.crs_text() == want
    assert _floats(nav, key) == [float((int(COURSES[n]) + 30) % 360)]
    assert _all_sent_keys(nav) == {key}
    assert other.crs_text() == "%03d°" % int(COURSES[3 - n])
    if course_key == key:
        assert _hsi_crs_text(h) == want
    else:
        assert _hsi_crs_text(h) == before


@pytest.mark.parametrize("n", [1, 2])
def test_a_course_set_on_the_hsi_shows_on_its_radio(nav, qtbot, n):
    """The other way: the HSI's CRS edit on NAVn, and the radio shows the
    same number while the HSI is still turning."""
    nav.db.get_item("NAVSRC").value = float(n - 1)
    _select(nav)
    host, radios, h = _screen(qtbot, with_hsi=True)
    qtbot.mouseClick(h.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(h._edit_rects["crs"][0].center().toPoint()))
    assert h._edit_field == "crs"
    host.encoder_controller.changed(4)
    assert _hsi_crs_text(h) == radios[n].crs_text()
    assert radios[n].crs_text() == "%03d°" % (int(COURSES[n]) + 4)
    _select(nav)
    host.encoder_controller.release_focus()
    assert _hsi_crs_text(h) == radios[n].crs_text()


def test_a_touch_on_the_radio_takes_the_knob_from_the_hsi(nav, qtbot):
    nav.db.get_item("NAVSRC").value = 0.0
    _select(nav)
    host, radios, h = _screen(qtbot, with_hsi=True)
    ctl = host.encoder_controller
    qtbot.mouseClick(h.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(h._edit_rects["crs"][0].center().toPoint()))
    assert ctl.focused_instrument() is h
    _tap_crs(qtbot, radios[2])
    assert ctl.focused_instrument() is radios[2]
    assert h._edit_field is None
    ctl.changed(1)
    assert _all_sent_keys(nav) == {"NAV2CRS"}


def test_standby_tuning_is_unchanged_by_the_course(nav, qtbot):
    host, radios, _ = _screen(qtbot)
    host.encoder_controller.focus_key("NAV1STDFREQ")
    host.encoder_controller.changed(1)
    assert _sent(nav, "NAV1STDFREQSET") == ["110350"]
    assert radios[1].freq_look(STANDBY_FREQ)[0] == "110.35"
    assert _sent(nav, "NAV1CRS") == []


# --- TOUCHADJ1: a finger held still is not the push (FHA TCH-1 (c)) ---------

@pytest.mark.parametrize("opted_in", [False, True])
def test_a_held_finger_never_sets_the_course_direct(nav, qtbot, monkeypatch,
                                                    opted_in):
    """A finger resting on the focused NAV CRS box must not set the course
    direct to the station. The opted-in run is the control."""
    from pyefis.instruments import touch_adjust
    if opted_in:
        monkeypatch.setattr(NavRadio, "touch_hold_push", True, raising=False)
    host, radios, _ = _screen(qtbot)
    w = radios[1]
    pos = w.crs_rect().center().toPoint()
    _tap_crs(qtbot, w)
    assert host.encoder_controller.focused_instrument() is w
    qtbot.mousePress(w, Qt.MouseButton.LeftButton, pos=pos)
    qtbot.wait(touch_adjust.HOLD_MS + 250)
    qtbot.mouseRelease(w, Qt.MouseButton.LeftButton, pos=pos)
    if opted_in:
        assert _floats(nav, "NAV1CRS") != []
    else:
        assert _floats(nav, "NAV1CRS") == []
