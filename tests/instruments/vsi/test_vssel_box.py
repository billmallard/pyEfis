#  SPDX-License-Identifier: GPL-2.0-or-later
"""The VSSEL target box at the top of the vertical-speed tapes (APTGT2,
pyEfis #915): the PFD VSI (``vsi_pfd``) and the trend tape
(``altimeter_trend_tape``), the VSI on the deployed panels. Every test runs on
both.

Bill, 2026-12-17: "add a Vertical Speed text box at the top of the VSI tape";
2026-12-18: "Perhaps build it on both?".
Always shown, as the ALT SEL box is, with dashes while VSSEL is not usable;
touch and knob editable like the airspeed tape's IASSEL box, with the
autopilot panel's VS box rules: inner knob 100 fpm, outer ring 500 fpm, push
syncs to the vertical speed rounded to 100 fpm."""

import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt

from pyefis.instruments import autopilot, edit_focus, vsi
from pyefis.screens import screenbuilder_factory as factory
from pyefis.screens import screenbuilder_options as opts
from tests.instruments.altimeter.test_altsel import _Host
from tests.instruments.autopilot.conftest import ap_db, sent  # noqa: F401

W, H = 50, 420
KINDS = {"vsi_pfd": vsi.VSI_PFD, "altimeter_trend_tape": vsi.Alt_Trend_Tape}


class _Screen(_Host):
    """The screen stand-in, with the config lookup the trend tape reads."""

    def get_config_item(self, _name):
        return None


@pytest.fixture(params=sorted(KINDS))
def kind(request):
    return request.param


# pytest-qt holds widgets weakly: a screen stand-in nothing else references
# is collected mid-test and deletes its tape with it. Keep each test's hosts.
_HOSTS = []


@pytest.fixture(autouse=True)
def _keep_hosts():
    yield
    _HOSTS.clear()


def _vs(fix, value=0.0):
    fix.db.define_item("VS", "VS", "float", -10000, 10000, "ft/min", 2000, "")
    item = fix.db.get_item("VS")
    item.value = value
    item.old = item.bad = item.fail = False
    return item


def _vsi(qtbot, kind, host=None):
    """The tape on a screen stand-in with a real EncoderController."""
    if host is None:
        host = _Screen()
        qtbot.addWidget(host)
    _HOSTS.append(host)
    w = KINDS[kind](host)
    host.instruments[0] = w
    host.resize(W, H)
    w.resize(W, H)
    host.show()
    qtbot.waitExposed(host)
    host.encoder_controller.configure_inputs(None)
    return w


def _on_host(qtbot, kind):
    host = _Screen()
    qtbot.addWidget(host)
    return host, _vsi(qtbot, kind, host)


def _writes(fix):
    return [float(v) for _k, v in sent(fix, keys=("VSSEL",))]


def _box_pixels(w, pred):
    img = w._vs_surface().grab().toImage()
    r = w.vs_box_rect()
    return sum(pred(img.pixelColor(x, y))
               for x in range(int(r.left()), int(r.right()))
               for y in range(int(r.top()), int(r.bottom())))


def _green(c):
    return c.green() > 200 and c.red() < 80 and c.blue() < 80


def _cyan(c):
    return c.green() > 200 and c.blue() > 200 and c.red() < 80


# -- display -----------------------------------------------------------------

@pytest.mark.parametrize("value,text", [
    (500, "+500"), (-1200, "-1200"), (0, "0"), (30000, "+30000")])
def test_box_shows_vssel_signed(ap_db, qtbot, kind, value, text):
    _vs(ap_db.fix)
    ap_db("VSSEL", value)
    w = _vsi(qtbot, kind)
    assert w.vs_box_text() == text


@pytest.mark.parametrize("vert", ["VS", "ALT", "PIT", ""])
def test_box_is_shown_whatever_the_mode(ap_db, qtbot, kind, vert):
    """Shown as the ALT SEL box is, not only while VS is the mode; the box
    value is painted in the bug colour."""
    _vs(ap_db.fix)
    ap_db("APVERT", vert)
    ap_db("VSSEL", 700)
    w = _vsi(qtbot, kind)
    assert w.vs_box and w.vs_box_zone().height() > 0
    assert _box_pixels(w, _cyan) > 0


def test_failed_vssel_shows_dashes(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    ap_db("VSSEL", 700)
    w = _vsi(qtbot, kind)
    ap_db("VSSEL", fail=True)
    assert w.vs_box_text() == "---"


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_degraded_vssel_keeps_its_value_in_the_degraded_colour(
        ap_db, qtbot, kind, flag):
    """Old or bad is degraded, not absent (helpers.bugs): the value stays, in
    the bug's degraded colour, as on the autopilot panel's VS box."""
    _vs(ap_db.fix)
    ap_db("VSSEL", 700)
    w = _vsi(qtbot, kind)
    ap_db("VSSEL", **{flag: True})
    assert w.vs_box_text() == "+700"
    assert _box_pixels(w, _cyan) == 0


def test_missing_vssel_key_shows_dashes_and_is_read_only(fix, qtbot, kind):
    """A gateway with no autopilot keys: the box draws dashes and takes no
    focus (construct-never-raises)."""
    _vs(fix)
    w = _vsi(qtbot, kind)
    assert w.vs_box_text() == "---"
    assert w.vs_box_editable() is False
    assert w.enc_select() is False
    w.grab()


def test_border_is_green_only_while_vs_is_active(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    ap_db("APVERT", "VS")
    ap_db("VSSEL", 500)
    w = _vsi(qtbot, kind)
    assert _box_pixels(w, _green) > 0
    ap_db("APVERT", "ALT")
    assert _box_pixels(w, _green) == 0


def test_scale_clears_the_box_and_zero_stays_mid_height(ap_db, qtbot):
    """vsi_pfd: the scale makes room for the box but keeps zero at
    mid-height, in line with the altimeter tape; a climb beyond full scale
    pegs below the box."""
    _vs(ap_db.fix)
    w = _vsi(qtbot, "vsi_pfd")
    assert w.scale_y(0) == pytest.approx(H / 2)
    assert w.scale_y(5000) == pytest.approx(w.scale_top())
    assert w.scale_y(w.max) > w.vs_box_zone().bottom()
    w.vs_box = False
    assert w.scale_top() == 0
    assert w.scale_y(0) == pytest.approx(H / 2)
    assert w.scale_y(w.max) < w.vs_box_zone().bottom()   # the range grew back


def test_trend_tape_header_moves_below_the_box(ap_db, qtbot):
    """altimeter_trend_tape: the "VSI" label, the VS readout and the scale
    start below the box, and move back up with vs_box off."""
    _vs(ap_db.fix, 300.0)
    w = _vsi(qtbot, "altimeter_trend_tape")
    zone = w.vs_box_zone()
    assert w.vstext.y() >= zone.bottom()
    assert w.top_margin > zone.bottom()
    on_zero = w.zero_y
    w.vs_box = False
    assert w.vstext.y() < zone.bottom()
    assert w.zero_y < on_zero
    w.vs_box = True
    assert w.zero_y == pytest.approx(on_zero)
    w._redraw_now()                       # the VS bar is in the new scene
    assert w.indicator_line is not None and w.indicator_line.scene() is w.scene


# -- editing -----------------------------------------------------------------

def test_touch_focuses_and_knob_edits(ap_db, qtbot, kind):
    """A touch on the box takes the edit focus through the real
    EncoderController; inner 100 fpm, outer 500 fpm, every step written; push
    syncs to the vertical speed rounded to 100 fpm and ends the edit."""
    vs = _vs(ap_db.fix, 1260.0)
    ap_db("VSSEL", 500)
    host, w = _on_host(qtbot, kind)
    ctl = host.encoder_controller
    assert w in ctl._touch_instruments()
    ap_db.fix.db.clientthread.sendqueue.put.reset_mock()
    qtbot.mouseClick(w._vs_surface(), Qt.MouseButton.LeftButton,
                     pos=w.vs_box_zone().center().toPoint())
    assert ctl.focused_instrument() is w
    assert edit_focus.owner() is ctl
    ctl.changed(2)
    assert ap_db.fix.db.get_item("VSSEL").value == 700
    ctl.outer_changed(-1)
    assert ap_db.fix.db.get_item("VSSEL").value == 200
    ctl.button_changed(True)                   # push: sync, end the edit
    assert ap_db.fix.db.get_item("VSSEL").value == 1300
    assert _writes(ap_db.fix) == [700.0, 200.0, 1300.0]
    assert ctl.focused_instrument() is None
    assert edit_focus.owner() is None
    assert vs.value == 1260.0


def test_focus_action_on_vssel_takes_the_knob(ap_db, qtbot, kind):
    """``focus: VSSEL`` (the Tessera VS SEL key) gives the box the knob, as a
    touch would; another key does not."""
    _vs(ap_db.fix, 300.0)
    ap_db("VSSEL", -500)
    host, w = _on_host(qtbot, kind)
    ctl = host.encoder_controller
    assert ctl.focus_key("IASSEL") is False
    assert ctl.focused_instrument() is None
    assert ctl.focus_key("VSSEL") is True
    assert ctl.focused_instrument() is w
    ctl.changed(-1)
    assert ap_db.fix.db.get_item("VSSEL").value == -600


def test_press_outside_the_box_is_not_the_focused_value(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    host, w = _on_host(qtbot, kind)
    assert host.encoder_controller.touch_focus(w) is True
    surface = w._vs_surface()
    box_pt = surface.mapToGlobal(w.vs_box_zone().center().toPoint())
    mid_pt = surface.mapToGlobal(QPoint(W // 2, H // 2))
    assert w.edit_focus_hit(QPointF(box_pt)) is True
    assert w.edit_focus_hit(QPointF(mid_pt)) is False


@pytest.mark.parametrize("vs,expected", [
    (-1249.0, -1200), (-1251.0, -1300), (49.0, 0), (151.0, 200)])
def test_push_rounds_to_100_fpm(ap_db, qtbot, kind, vs, expected):
    _vs(ap_db.fix, vs)
    ap_db("VSSEL", 900)
    w = _vsi(qtbot, kind)
    assert w.enc_select() is True
    assert w.enc_clicked() is False            # synced: the edit ends
    assert ap_db.fix.db.get_item("VSSEL").value == expected


@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_push_with_no_usable_vs_writes_nothing(ap_db, qtbot, kind, flag):
    vs = _vs(ap_db.fix, 800.0)
    ap_db("VSSEL", 900)
    w = _vsi(qtbot, kind)
    setattr(vs, flag, True)
    ap_db.fix.db.clientthread.sendqueue.put.reset_mock()
    assert w.enc_select() is True
    assert w.enc_clicked() is True             # keeps focus
    assert _writes(ap_db.fix) == []
    assert w.enc_changed(1) is True            # a step from a set target works
    assert ap_db.fix.db.get_item("VSSEL").value == 1000


def test_knob_clamps_to_the_key_range(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    ap_db("VSSEL", 29800)
    w = _vsi(qtbot, kind)
    w.enc_outer_changed(1)
    assert ap_db.fix.db.get_item("VSSEL").value == 30000


def test_rules_match_the_autopilot_panel_vs_box(ap_db, qtbot, kind):
    """The box reuses the panel's VS rules, not a copy: drive both the same
    way and they write and show the same values."""
    _vs(ap_db.fix, 640.0)
    ap_db("VSSEL", 0)
    w = _vsi(qtbot, kind)
    panel = autopilot.AutopilotPanel()
    qtbot.addWidget(panel)
    ed = panel._editors[autopilot.BOX_VS]
    fine, coarse = autopilot.BOX_STEPS[autopilot.BOX_VS]
    assert (fine, coarse) == (100, 500)
    for start, steps, outer in ((0, 1, False), (-300, -2, True),
                                (29900, 3, False), (-29900, -1, True)):
        ap_db("VSSEL", start)
        w._step(steps, outer)
        mine = ap_db.fix.db.get_item("VSSEL").value
        ap_db("VSSEL", start)
        ed.step((coarse if outer else fine) * steps)
        assert ap_db.fix.db.get_item("VSSEL").value == mine
        assert w.vs_box_text() == panel.box_text(autopilot.BOX_VS)
    w.enc_clicked()
    mine = ap_db.fix.db.get_item("VSSEL").value
    ap_db("VSSEL", 0)
    ed.sync()
    assert ap_db.fix.db.get_item("VSSEL").value == mine == 600


# -- options -----------------------------------------------------------------

def test_vs_box_off_hides_the_box_and_the_edit(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    ap_db("VSSEL", 500)
    host, w = _on_host(qtbot, kind)
    ctl = host.encoder_controller
    assert ctl.focus_key("VSSEL") is True
    w.vs_box = False                           # releases the held focus
    assert ctl.focused_instrument() is None
    assert edit_focus.owner() is None
    assert w.vs_box_editable() is False
    assert ctl.focus_key("VSSEL") is False
    assert _box_pixels(w, _cyan) == 0


def test_touch_edit_off_leaves_the_box_display_only(ap_db, qtbot, kind):
    _vs(ap_db.fix)
    ap_db("VSSEL", 500)
    host, w = _on_host(qtbot, kind)
    opts.apply_options(host, 0, {"type": kind,
                                 "options": {"touch_edit": False}})
    assert w.touch_edit is False
    assert w.vs_box_text() == "+500"
    assert w.vs_box_editable() is False
    assert host.encoder_controller.focus_key("VSSEL") is False


def test_registry_defaults_match_the_widget(ap_db, qtbot, kind):
    """The configurator's defaults for the new options are the widget's, and
    vs_box written false through the real option path turns the box off."""
    _vs(ap_db.fix)
    spec = factory.REGISTRY[kind]
    props = {p.name: p for p in spec.properties}
    w = _vsi(qtbot, kind)
    assert props["vs_box"].default is True and w.vs_box is True
    assert props["touch_edit"].default is True and w.touch_edit is True
    assert spec.encoder.editable and spec.encoder.outer_ring
    host, w2 = _on_host(qtbot, kind)
    opts.apply_options(host, 0, {"type": kind,
                                 "options": {"vs_box": False}})
    assert w2.vs_box is False
