#  SPDX-License-Identifier: GPL-2.0-or-later
"""The autopilot mode annunciation strip (AFC4, docs/ap_annunciator_widget_spec.md).

Each test names the requirement it verifies. The model is asserted directly
(what the strip shows), the widget for what it paints and what it writes;
writes are asserted on the bytes queued to fix-gateway.
"""

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QRegion
from PyQt6.QtWidgets import QWidget

from pyefis.instruments.autopilot import fma, state
from tests.instruments.autopilot.conftest import Clock, sent


def _flying(set_):
    """AP engaged, HDG with GPS armed, VS +500 with ALT armed."""
    set_("APENG", True)
    set_("YDENG", True)
    set_("APLAT", "HDG")
    set_("APLATARM", "GPS")
    set_("APVERT", "VS")
    set_("APVERTARM", "ALT")
    set_("VSSEL", 500)


def _strip(qtbot, clock=None, w=640, h=40):
    widget = fma.ModeAnnunciator(clock=clock or Clock())
    qtbot.addWidget(widget)
    widget.resize(w, h)
    widget.show()
    qtbot.waitExposed(widget)
    return widget


def _texts(cells):
    return {slot: (c.text, c.role) for slot, c in cells.items()}


# -- AP-SRC-001 / AP-ANN-001 / AP-COLOR-001 / AP-ENG-001 ---------------------

def test_strip_shows_reported_state(ap_db, qtbot):
    """AP-SRC-001, AP-ANN-001, AP-COLOR-001, AP-ENG-001: every cell is a
    reported key, active green and armed white in their own places."""
    _flying(ap_db)
    w = _strip(qtbot)
    assert _texts(w.model.cells()) == {
        "ap": ("AP", fma.ROLE_ACTIVE),
        "yd": ("YD", fma.ROLE_ACTIVE),
        "lat": ("HDG", fma.ROLE_ACTIVE),
        "lat_arm": ("GPS", fma.ROLE_ARMED),
        "vert": ("VS +500", fma.ROLE_ACTIVE),
        "vert_arm": ("ALT", fma.ROLE_ARMED),
    }
    assert w._color(fma.ROLE_ACTIVE) == QColor("#00ff00")
    assert w._color(fma.ROLE_ARMED) == QColor("#ffffff")


def test_a_request_alone_shows_nothing(ap_db, qtbot):
    """AP-SRC-001: a press writes APCMD/APCMDSEQ; until the source reports a
    state change the strip does not change. A request is never annunciated."""
    w = _strip(qtbot)
    before = _texts(w.model.cells())
    assert state.send_request("AP")
    assert state.send_request("HDG")
    assert _texts(w.model.cells()) == before == {}
    ap_db("APENG", True)
    assert _texts(w.model.cells()) == {"ap": ("AP", fma.ROLE_ACTIVE)}


def test_refused_request_never_lights_the_mode(ap_db, qtbot):
    """AP-SRC-001 (brief section 8, the NAV-with-no-nav-source case): NAV is
    requested, the source refuses and keeps HDG; the strip keeps HDG."""
    _flying(ap_db)
    w = _strip(qtbot)
    state.send_request("NAV")
    ap_db("APLAT", "HDG")  # the source rewrites its state unchanged
    assert w.model.cells()["lat"].text == "HDG"
    assert "lat_arm" in w.model.cells()
    assert all(c.text not in ("NAV", "GPS") or slot == "lat_arm"
               for slot, c in w.model.cells().items())


def test_armed_list_in_source_order(ap_db, qtbot):
    """AP-ANN-001: an armed list shows every name in the order given."""
    _flying(ap_db)
    ap_db("APVERTARM", "GS,ALT")
    ap_db("APLATARM", " LOC , ")
    w = _strip(qtbot)
    cells = w.model.cells()
    assert cells["vert_arm"].text == "GS ALT"
    assert cells["lat_arm"].text == "LOC"


def test_nothing_engaged_is_an_empty_strip(ap_db, qtbot):
    """AP-SRC-001: fresh, AP off, no modes: the strip shows nothing."""
    w = _strip(qtbot)
    assert w.model.cells() == {}


# -- AP-ANN-002: targets ------------------------------------------------------

@pytest.mark.parametrize("mode,key,value,text", [
    ("VS", "VSSEL", 500, "VS +500"),
    ("VS", "VSSEL", -700, "VS -700"),
    ("VS", "VSSEL", 0, "VS 0"),
    ("IAS", "IASSEL", 92.4, "IAS 92"),
])
def test_vertical_target_from_its_key(ap_db, qtbot, mode, key, value, text):
    """AP-ANN-002: the active vertical mode carries the target its contract
    key reports."""
    ap_db("APENG", True)
    ap_db("APVERT", mode)
    ap_db(key, value)
    w = _strip(qtbot)
    assert w.model.cells()["vert"].text == text


def test_target_follows_the_key(ap_db, qtbot):
    """AP-ANN-002: a target edit shows at once."""
    ap_db("APENG", True)
    ap_db("APVERT", "VS")
    ap_db("VSSEL", 500)
    w = _strip(qtbot)
    ap_db("VSSEL", 1200)
    assert w.model.cells()["vert"].text == "VS +1200"


def test_target_without_a_usable_value_is_the_mode_alone(ap_db, qtbot):
    """AP-ANN-002: a failed or stale target key shows the mode alone, never a
    number that may not be the target."""
    ap_db("APENG", True)
    ap_db("APVERT", "VS")
    ap_db("VSSEL", 500, fail=True)
    w = _strip(qtbot)
    assert w.model.cells()["vert"].text == "VS"
    ap_db("VSSEL", 500, old=True)
    assert w.model.cells()["vert"].text == "VS"


def test_alt_hold_shows_the_held_altitude(ap_db, qtbot):
    """AP-ANN-002: ALT carries APALTREF, the altitude the source reports it
    is holding (Bill, AER-5808), and follows it."""
    ap_db("APENG", True)
    ap_db("APVERT", "ALT")
    ap_db("APALTREF", 8500)
    w = _strip(qtbot)
    assert w.model.cells()["vert"].text == "ALT 8500"
    ap_db("APALTREF", 9000)
    assert w.model.cells()["vert"].text == "ALT 9000"


def test_alt_hold_is_never_the_preselect(ap_db, qtbot):
    """AP-ANN-002: holding 8,500 with 10,500 dialled reads ALT 8500, and with
    no usable APALTREF it reads ALT alone: never ALTSEL (Bill, AER-5808)."""
    fix = ap_db.fix
    fix.db.define_item("ALTSEL", "ALTSEL", "int", -1000, 60000, "ft", 0, "")
    altsel = fix.db.get_item("ALTSEL")
    altsel.value = 10500
    altsel.old = altsel.bad = altsel.fail = False
    ap_db("APENG", True)
    ap_db("APVERT", "ALT")
    ap_db("APALTREF", 8500)
    w = _strip(qtbot)
    assert w.model.cells()["vert"].text == "ALT 8500"
    for flag in ("old", "bad", "fail"):
        ap_db("APALTREF", 8500, **{flag: True})
        assert w.model.cells()["vert"].text == "ALT", flag


def test_alt_hold_reference_is_optional(ap_db, qtbot):
    """AP-ANN-002, AP-STALE-003: a source that never writes APALTREF (it goes
    old) leaves the strip live with ALT alone; the reference never blanks the
    strip to NO AP DATA the way a state key does."""
    ap_db("APENG", True)
    ap_db("APVERT", "ALT")
    ap_db("APALTREF", old=True)
    w = _strip(qtbot)
    assert w.ap.fresh
    assert w.model.cells()["vert"].text == "ALT"
    assert "APALTREF" not in state.STATE_KEYS


def test_alt_ref_shown_only_with_alt_active(ap_db, qtbot):
    """AP-ANN-002: the reference belongs to ALT hold; armed ALT and other
    active modes never carry it."""
    ap_db("APENG", True)
    ap_db("APVERT", "PIT")
    ap_db("APVERTARM", "ALT")
    ap_db("APALTREF", 8500)
    w = _strip(qtbot)
    cells = w.model.cells()
    assert cells["vert"].text == "PIT"
    assert cells["vert_arm"].text == "ALT"


# -- AP-ANN-003 / AP-ANN-004: mode changes ------------------------------------

def test_mode_change_flashes_for_the_flash_time(ap_db, qtbot):
    """AP-ANN-003: armed to active boxes and flashes the new mode for
    mode_flash_s (default 10 s, AC 25.1329-1C 44.d(2)), then steady."""
    clock = Clock()
    _flying(ap_db)
    w = _strip(qtbot, clock)
    assert not w.model.cells()["lat"].boxed      # the baseline is no change
    ap_db("APLAT", "GPS")
    ap_db("APLATARM", "")
    cell = w.model.cells()["lat"]
    assert (cell.text, cell.boxed, cell.blink) == ("GPS", True, True)
    assert w._timer.isActive()
    clock.t += 9.9
    assert w.model.cells()["lat"].boxed
    clock.t += 0.2
    assert not w.model.cells()["lat"].boxed
    w._tick()
    assert not w._timer.isActive()


def test_flash_time_is_configurable(ap_db, qtbot):
    """AP-ANN-003: mode_flash_s, applied after construction as apply_options
    does."""
    clock = Clock()
    _flying(ap_db)
    w = _strip(qtbot, clock)
    w.mode_flash_s = 3
    ap_db("APVERT", "ALT")
    clock.t += 2.9
    assert w.model.cells()["vert"].boxed
    clock.t += 0.2
    assert not w.model.cells()["vert"].boxed


def test_reversion_flashes_too(ap_db, qtbot):
    """AP-ANN-003: a reversion (GPS to ROL, the source's choice) is a mode
    change like any other."""
    clock = Clock()
    _flying(ap_db)
    ap_db("APLAT", "GPS")
    w = _strip(qtbot, clock)
    ap_db("APLAT", "ROL")
    assert w.model.cells()["lat"].boxed


def test_first_reading_is_a_baseline(ap_db, qtbot):
    """AP-ANN-003: the modes already active when the strip starts are not a
    change."""
    _flying(ap_db)
    w = _strip(qtbot)
    assert not w.model.cells()["lat"].boxed
    assert not w.model.cells()["vert"].boxed


def test_recovery_flashes_only_what_changed_while_blank(ap_db, qtbot):
    """AP-ANN-003: back from no data, a mode that changed while the strip was
    blank flashes; one that did not change does not."""
    clock = Clock()
    _flying(ap_db)
    w = _strip(qtbot, clock)
    ap_db("APLAT", old=True)
    ap_db("APLAT", "GPS")            # changes while stale
    ap_db("APLAT", old=False)
    cells = w.model.cells()
    assert cells["lat"].boxed        # HDG -> GPS happened unseen
    assert not cells["vert"].boxed   # VS throughout


def test_capture_is_annunciated(ap_db, qtbot):
    """AP-ANN-004: altitude capture (APALTCAP) shows ALT CAP and flashes."""
    clock = Clock()
    _flying(ap_db)
    w = _strip(qtbot, clock)
    ap_db("APALTCAP", True)
    cell = w.model.cells()["vert"]
    assert (cell.text, cell.boxed) == (fma.CAPTURE_TEXT, True)
    clock.t += 11
    ap_db("APALTCAP", False)
    ap_db("APALTREF", 8500)
    ap_db("APVERT", "ALT")
    cell = w.model.cells()["vert"]
    assert (cell.text, cell.boxed) == ("ALT 8500", True)


def test_blink_hides_text_on_the_off_phase(ap_db, qtbot):
    """AP-ANN-003: the flash is the text on and off at 1 Hz inside a steady
    box. The off phase paints the box and no text."""
    clock = Clock(1000.0)
    _flying(ap_db)
    w = _strip(qtbot, clock)
    ap_db("APLAT", "GPS")
    rect = w.slot_rects()["lat"]

    def green_in_cell():
        img = w.grab().toImage()
        n = 0
        for x in range(int(rect.left()) + 2, int(rect.right()) - 2):
            for y in range(4, w.height() - 4):
                c = img.pixelColor(x, y)
                n += c.green() > 200 and c.red() < 80
        return n

    on = green_in_cell()
    clock.t += fma.BLINK_HALF_S
    off = green_in_cell()
    assert on > off > 0       # off phase: the box alone


# -- AP-DISC-001 / AP-DISC-002: disconnect -----------------------------------

def test_disconnect_flashes_red_ap_until_the_source_clears_it(ap_db, qtbot):
    """AP-DISC-001: APDISC shows a red, boxed, flashing AP, held with no time
    limit while the source holds the flag, and gone when it clears."""
    clock = Clock()
    _flying(ap_db)
    w = _strip(qtbot, clock)
    ap_db("APENG", False)
    ap_db("APDISC", True)
    for _ in range(5):
        clock.t += 60.0
        cell = w.model.cells()["ap"]
        assert (cell.text, cell.role, cell.boxed, cell.blink) == (
            "AP", fma.ROLE_WARNING, True, True)
        assert w.model.animating()
    assert w._color(fma.ROLE_WARNING) == QColor("#ff0000")
    ap_db("APDISC", False)
    assert "ap" not in w.model.cells()


def test_disconnect_latch_is_the_sources(ap_db, qtbot):
    """AP-DISC-001: a tap acknowledges by request; the alert stays until the
    source reports the flag cleared."""
    _flying(ap_db)
    ap_db("APENG", False)
    ap_db("APDISC", True)
    w = _strip(qtbot)
    assert w.acknowledge()
    assert w.model.cells()["ap"].role == fma.ROLE_WARNING


def test_tap_acknowledges_with_disc(ap_db, qtbot):
    """AP-DISC-002: a tap sends APCMD DISC, then bumps APCMDSEQ."""
    _flying(ap_db)
    ap_db("APENG", False)
    ap_db("APDISC", True)
    ap_db("APCMDSEQ", 41)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    w = _strip(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton)
    assert sent(fix) == [("APCMD", "DISC"), ("APCMDSEQ", "42")]


@pytest.mark.parametrize("setup", ["no_alert", "engaged", "stale", "off"])
def test_tap_never_sends_disc_otherwise(ap_db, qtbot, setup):
    """AP-DISC-002: with no alert, with the autopilot engaged (DISC would
    disconnect it), on stale data, or with touch_ack off, a tap writes
    nothing."""
    _flying(ap_db)
    ap_db("APENG", setup == "engaged")
    ap_db("APDISC", setup != "no_alert")
    if setup == "stale":
        ap_db("APDISC", True, old=True)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    w = _strip(qtbot)
    if setup == "off":
        w.touch_ack = False
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton)
    assert sent(fix) == []


def test_seq_wraps_at_its_max(ap_db, qtbot):
    """AP-DISC-002: the counter wraps to 0 at its max (AFC1: the source acts on
    any change, not only an increase)."""
    ap_db("APCMDSEQ", 2147483647)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    assert state.send_request("DISC")
    assert sent(fix)[-1] == ("APCMDSEQ", "0")


# -- AP-DISC-004..006: the disconnect by cause (BRF16) ----------------------

def _cause(ap_db, value, **flags):
    """Define APDISCSRC as fix-gateway APDISC1 does (str, tol 2000) and set
    it. Without this call the gateway is older than APDISC1."""
    fix = ap_db.fix
    try:
        item = fix.db.get_item(state.CAUSE_KEY)
    except KeyError:
        fix.db.define_item(state.CAUSE_KEY, state.CAUSE_KEY, "str", None,
                           None, "", 2000, "")
        item = fix.db.get_item(state.CAUSE_KEY)
    item.value = value
    item.old = flags.get("old", False)
    item.bad = flags.get("bad", False)
    item.fail = flags.get("fail", False)
    return item


def _disconnect(ap_db):
    _flying(ap_db)
    ap_db("APENG", False)


def _ap(w):
    cell = w.model.cells()["ap"]
    return (cell.text, cell.role, cell.boxed, cell.blink)


def test_pilot_disconnect_is_a_caution_that_needs_no_acknowledge(ap_db, qtbot):
    """AP-DISC-004: APDISCSRC PILOT shows a caution-coloured, boxed, flashing
    AP while APDISC holds, and the cell goes when the source drops the latch
    by itself (about 5 s later): nothing is written, no tap is needed."""
    clock = Clock()
    _disconnect(ap_db)
    _cause(ap_db, "PILOT")
    w = _strip(qtbot, clock)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    ap_db("APDISC", True)
    for _ in range(5):
        clock.t += 1.0
        assert _ap(w) == ("AP", fma.ROLE_CAUTION, True, True)
        assert w.model.animating()
    assert w._color(fma.ROLE_CAUTION) == QColor("#ffaa00")
    # The source's self-clear, in its write order (APDISC first on clear).
    ap_db("APDISC", False)
    _cause(ap_db, "")
    assert "ap" not in w.model.cells()
    assert not w.model.animating()
    assert sent(fix) == []


def test_pilot_disconnect_paints_in_the_caution_colour(ap_db, qtbot):
    """AP-DISC-004: the painted box is the caution colour, not red."""
    clock = Clock(1000.0)
    _disconnect(ap_db)
    _cause(ap_db, "PILOT")
    ap_db("APDISC", True)
    w = _strip(qtbot, clock)
    w.caution_color = "#ffaa00"
    rect = w.slot_rects()["ap"]
    img = w.grab().toImage()
    amber = red = 0
    for x in range(int(rect.left()), int(rect.right())):
        for y in range(w.height()):
            c = img.pixelColor(x, y)
            amber += c.red() > 200 and 130 < c.green() < 200 and c.blue() < 60
            red += c.red() > 200 and c.green() < 60 and c.blue() < 60
    assert amber > 0 and red == 0


@pytest.mark.parametrize("cause", ["AUTO", "", None, "SERVO", "stale"])
def test_automatic_or_unknown_disconnect_is_todays_red_latch(ap_db, qtbot,
                                                             cause):
    """AP-DISC-005: APDISCSRC AUTO, empty, absent (a gateway older than
    APDISC1), an unknown name or a stale cause: the red, boxed, flashing AP,
    held with no display time limit until the source clears it. Unknown means
    AUTO."""
    clock = Clock()
    _disconnect(ap_db)
    if cause == "stale":
        _cause(ap_db, "PILOT", old=True)
    elif cause is not None:
        _cause(ap_db, cause)
    w = _strip(qtbot, clock)
    ap_db("APDISC", True)
    for _ in range(5):
        clock.t += 60.0
        assert _ap(w) == ("AP", fma.ROLE_WARNING, True, True)
    assert w.model.can_acknowledge()
    ap_db("APDISC", False)
    assert "ap" not in w.model.cells()


def test_a_stale_cause_never_blanks_the_strip(ap_db, qtbot):
    """AP-DISC-005, AP-STALE-001: APDISCSRC is not a state key. Old, bad or
    failed, it makes the alert AUTO; the reading stays on the strip."""
    _disconnect(ap_db)
    _cause(ap_db, "PILOT", fail=True)
    ap_db("APDISC", True)
    w = _strip(qtbot)
    cells = w.model.cells()
    assert "nodata" not in cells
    assert cells["ap"].role == fma.ROLE_WARNING
    assert cells["lat"].text == "HDG"


def test_cause_change_repaints(ap_db, qtbot):
    """AP-DISC-004: the strip follows APDISCSRC as it changes: a pilot alert
    the source re-labels AUTO turns red without any other key moving."""
    _disconnect(ap_db)
    _cause(ap_db, "PILOT")
    ap_db("APDISC", True)
    w = _strip(qtbot)
    seen = []
    w.ap.changed.connect(lambda: seen.append(1))
    assert w.model.cells()["ap"].role == fma.ROLE_CAUTION
    _cause(ap_db, "AUTO")
    assert seen
    assert w.model.cells()["ap"].role == fma.ROLE_WARNING


def test_tap_during_a_pilot_flash_only_clears_it_early(ap_db, qtbot):
    """AP-DISC-002, AP-DISC-004: a tap during a PILOT flash sends DISC, which
    the source takes as an early clear (APDISC1); engaged, it sends
    nothing."""
    _disconnect(ap_db)
    _cause(ap_db, "PILOT")
    ap_db("APDISC", True)
    ap_db("APCMDSEQ", 7)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    w = _strip(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton)
    assert sent(fix) == [("APCMD", "DISC"), ("APCMDSEQ", "8")]
    fix.db.clientthread.sendqueue.put.reset_mock()
    ap_db("APENG", True)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton)
    assert sent(fix) == []


def test_a_cas_acknowledge_never_writes_apcmd(ap_db, qtbot):
    """AP-DISC-006 (Bill, 2026-12-15, ruling 3): no coupling between the CAS
    acknowledge and the autopilot. Acknowledging a CAS list with an AUTO
    disconnect latched writes CASACK only: no APCMD, no APCMDSEQ, and the red
    AP stays."""
    from pyefis.instruments.cas import model as cm
    from tests.instruments.cas.test_model import Bus, Clock as CASClock, make
    _disconnect(ap_db)
    _cause(ap_db, "AUTO")
    ap_db("APDISC", True)
    w = _strip(qtbot)
    fix = ap_db.fix
    fix.db.clientthread.sendqueue.put.reset_mock()
    cas_clock = CASClock()
    bus = Bus(cas_clock)
    bus.publish(["3|0|APDISC|AP DISCONNECT|"])
    m = make(bus, cas_clock)
    assert m.acknowledge()
    assert bus.items[cm.ACK_KEY].sent
    assert sent(fix, keys=("APCMD", "APCMDSEQ")) == []
    assert w.model.cells()["ap"].role == fma.ROLE_WARNING


def test_cas_package_has_no_autopilot_writer():
    """AP-DISC-006: nothing under instruments/cas can write an autopilot
    request; the tone player only reads APState."""
    import pathlib
    root = pathlib.Path(fma.__file__).resolve().parents[1] / "cas"
    for path in root.rglob("*.py"):
        text = path.read_text()
        for word in ("send_request", "APCMD", "output_value(\"DISC"):
            assert word not in text, (path.name, word)


def test_causes_match_the_gateway_declaration():
    """AP-DISC-005: the cause names are fix-gateway's
    ``autopilot_names.DISC_SOURCES`` (CI sets FIXGW_AUTOPILOT_NAMES)."""
    import os
    import pathlib
    from tests.instruments.autopilot.test_mode_enums import string_tuples
    env = os.environ.get("FIXGW_AUTOPILOT_NAMES")
    if not env:
        pytest.skip("FIXGW_AUTOPILOT_NAMES not set (CI sets it)")
    declared = string_tuples(pathlib.Path(env).read_text())
    assert set(declared["DISC_SOURCES"]) == {state.CAUSE_PILOT,
                                             state.CAUSE_AUTO}


# -- AP-STALE-001..003 --------------------------------------------------------

@pytest.mark.parametrize("key", state.STATE_KEYS)
@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_any_stale_key_blanks_to_no_data(ap_db, qtbot, key, flag):
    """AP-STALE-001: one state key old, bad or failed and the strip shows NO
    AP DATA and none of the last reading."""
    _flying(ap_db)
    w = _strip(qtbot)
    ap_db(key, **{flag: True})
    cells = w.model.cells()
    assert list(cells) == ["nodata"]
    assert cells["nodata"].text == fma.NO_DATA_TEXT


def test_no_data_paints_no_mode_text(ap_db, qtbot):
    """AP-STALE-001: the painted strip carries no green or white mode text
    once stale (pixel check, not just the model)."""
    _flying(ap_db)
    w = _strip(qtbot)
    ap_db("APLAT", old=True)
    img = w.grab().toImage()
    greens = sum(img.pixelColor(x, y).green() > 200
                 and img.pixelColor(x, y).red() < 80
                 for x in range(0, w.width(), 2) for y in range(w.height()))
    assert greens == 0


def test_no_data_is_amber_after_engaged_grey_otherwise(ap_db, qtbot):
    """AP-STALE-002: data lost while the autopilot was engaged is a caution
    (amber); lost while it was off, grey."""
    _flying(ap_db)
    w = _strip(qtbot)
    ap_db("APENG", old=True)
    assert w.model.cells()["nodata"].role == fma.ROLE_NODATA_CAUTION
    ap_db("APENG", False, old=False)
    ap_db("APENG", old=True)
    assert w.model.cells()["nodata"].role == fma.ROLE_NODATA


def test_never_seen_source_draws_nothing(ap_db, qtbot):
    """AP-STALE-003: keys defined but never fresh (no autopilot installed):
    no permanent caption."""
    ap_db("APENG", old=True)
    w = _strip(qtbot)
    assert w.model.cells() == {}
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    w.render(img, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    assert all(img.pixelColor(x, y).alpha() == 0
               for x in range(0, w.width(), 4) for y in range(w.height()))


def test_missing_keys_build_and_draw_nothing(fix, qtbot):
    """AP-STALE-003: a gateway older than AFC1 (no autopilot keys): the strip
    builds, logs, and shows nothing; a tap writes nothing."""
    w = _strip(qtbot)
    assert not w.ap.available
    assert w.model.cells() == {}
    assert not w.acknowledge()


def test_recovery_restores_the_reading(ap_db, qtbot):
    """AP-STALE-001: data back, the strip shows the new reading."""
    _flying(ap_db)
    w = _strip(qtbot)
    ap_db("APLAT", old=True)
    ap_db("APLAT", "LOC", old=False)
    assert w.model.cells()["lat"].text == "LOC"


# -- AP-LAYOUT-001 ------------------------------------------------------------

def test_groups_put_ap_yd_first_by_default(ap_db, qtbot):
    """AP-LAYOUT-001: AP YD | lateral | vertical by default (Bill, AER-5808);
    ap_position center gives the AFC3 head's order. Active and armed apart."""
    w = _strip(qtbot)
    assert w.ap_position == "left"
    r = w.slot_rects()
    assert r["ap"].left() < r["yd"].left() < r["lat"].left() \
        < r["lat_arm"].left() < r["vert"].left() < r["vert_arm"].left()
    assert w.group_dividers()[0] == r["lat"].left()
    w.ap_position = "center"
    r = w.slot_rects()
    assert r["lat"].left() < r["lat_arm"].left() < r["ap"].left() \
        < r["yd"].left() < r["vert"].left() < r["vert_arm"].left()
    assert w.group_dividers()[0] == r["ap"].left()


def test_template_fits_every_slot(ap_db, qtbot):
    """AP-LAYOUT-001: at a typical strip size the worst-case text of every
    slot fits its cell without shrinking below the common size."""
    w = _strip(qtbot, w=640, h=36)
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    p = QPainter(img)
    rects = w.slot_rects()
    px = 36 * 0.6
    for slot, text in fma.TEMPLATES.items():
        fitted = w._fit_px(p.device(), text, rects[slot].width(), px)
        assert fitted >= 8.0, (slot, fitted)
    p.end()
