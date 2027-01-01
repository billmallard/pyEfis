#  SPDX-License-Identifier: GPL-2.0-or-later
"""The IASSEL box at the top of the airspeed tape with no autopilot (APTGT1,
Bill 2026-12-17): shown whenever IASSEL exists, as the ALTSEL box is, and
editable by touch, knob and the Tessera IAS SEL key. The bug on the scale
still waits for IAS to be an autopilot mode (tests/instruments/autopilot/
test_tape_cues.py covers it with the autopilot keys defined)."""

import pytest
from PyQt6.QtCore import Qt

from pyefis.instruments import airspeed, edit_focus
from tests.instruments.altimeter.test_altsel import _Host
from tests.instruments.autopilot.conftest import sent


@pytest.fixture
def iassel_db(fix):
    """IASSEL as fix-gateway's autopilot.yaml defines it, and no other
    autopilot key: a gateway with no autopilot plugin."""
    fix.db.define_item("IASSEL", "IASSEL", "float", 0.0, 999.9, "", 0, "")
    item = fix.db.get_item("IASSEL")
    item.value = 0.0
    item.old = item.bad = item.fail = False
    for key in ("APVERT", "APVERTARM", "APENG"):
        with pytest.raises(KeyError):
            fix.db.get_item(key)
    fix.db.clientthread.sendqueue.put.reset_mock()
    return fix


def _tape(qtbot, fix, host=None):
    item = fix.db.get_item("IAS")
    item.set_aux_value("Vne", 160)
    item.value = 90.4
    item.old = item.bad = item.fail = False
    w = airspeed.Airspeed_Tape(host)
    if host is None:
        qtbot.addWidget(w)
        w.resize(80, 400)
        w.show()
        qtbot.waitExposed(w)
    else:
        host.instruments[0] = w
        host.resize(80, 400)
        w.resize(80, 400)
        host.show()
        qtbot.waitExposed(host)
        host.encoder_controller.configure_inputs(None)
    return w


def _writes(fix):
    return [float(v) for _k, v in sent(fix, keys=("IASSEL",))]


def test_box_shown_with_no_autopilot(iassel_db, qtbot):
    iassel_db.db.get_item("IASSEL").value = 85.0
    w = _tape(qtbot, iassel_db)
    assert w.ias_box_shown()
    assert w.ias_box_text() == "85"
    assert not w.ias_target_active()
    assert w.ias_box_editable()


def test_box_painted_with_no_autopilot(iassel_db, qtbot):
    """The box is on the glass, not just reported: its opaque panel and the
    cyan "85" are there, and both go with ias_bug off."""
    iassel_db.db.get_item("IASSEL").value = 85.0
    w = _tape(qtbot, iassel_db)
    r = w.ias_box_rect().toRect()

    def counts():
        img = w.grab().toImage()
        black = cyan = 0
        for x in range(r.left() + 3, r.right() - 2):
            for y in range(r.top() + 3, r.bottom() - 2):
                c = img.pixelColor(x, y)
                black += max(c.red(), c.green(), c.blue()) < 8
                cyan += c.red() < 80 and c.green() > 200 and c.blue() > 200
        return black, cyan

    black, cyan = counts()
    assert black > r.width() * r.height() // 3
    assert cyan > 0
    w.ias_bug = False
    assert counts() == (0, 0)


def test_dashes_when_unset(iassel_db, qtbot):
    w = _tape(qtbot, iassel_db)
    assert w.ias_box_shown()
    assert w.ias_box_text() == "---"
    assert w.ias_bug_y() is None


def test_bug_hidden_outside_ias(iassel_db, qtbot):
    iassel_db.db.get_item("IASSEL").value = 90.0
    w = _tape(qtbot, iassel_db)
    assert not w.ias_target_shown()
    assert w.ias_bug_y() is None


def test_no_iassel_key_no_box(fix, qtbot):
    w = _tape(qtbot, fix)
    assert not w.ias_box_shown()
    assert not w.ias_box_editable()
    assert w.edit_focus_key("IASSEL") is False


def test_touch_and_knob_write_iassel(iassel_db, qtbot):
    """From "not set" the first step starts at the synced airspeed (90.4 ->
    90), the outer ring steps 10 kt, a push syncs and ends the edit."""
    host = _Host()
    qtbot.addWidget(host)
    t = _tape(qtbot, iassel_db, host)
    ctl = host.encoder_controller
    qtbot.mouseClick(t.viewport(), Qt.MouseButton.LeftButton,
                     pos=t.ias_box_zone().center().toPoint())
    assert ctl.focused_instrument() is t
    assert edit_focus.owner() is ctl
    ctl.changed(1)
    ctl.outer_changed(1)
    ctl.button_changed(True)
    assert _writes(iassel_db) == [91.0, 101.0, 90.0]
    assert ctl.focused_instrument() is None


def test_tessera_ias_sel_key_gives_the_box_the_knob(iassel_db, qtbot):
    """The ``focus: IASSEL`` action (ias-target-focus.yaml, TSBTN{id}43)
    reaches the tape's box on a screen with no autopilot panel."""
    iassel_db.db.get_item("IASSEL").value = 85.0
    host = _Host()
    qtbot.addWidget(host)
    t = _tape(qtbot, iassel_db, host)
    ctl = host.encoder_controller
    assert ctl.focus_key("ALTSEL") is False
    assert ctl.focus_key("IASSEL") is True
    assert ctl.focused_instrument() is t
    ctl.changed(-5)
    assert _writes(iassel_db) == [80.0]


def test_tessera_key_ignored_with_touch_edit_off(iassel_db, qtbot):
    host = _Host()
    qtbot.addWidget(host)
    t = _tape(qtbot, iassel_db, host)
    t.touch_edit = False
    assert host.encoder_controller.focus_key("IASSEL") is False
    assert host.encoder_controller.focused_instrument() is None
