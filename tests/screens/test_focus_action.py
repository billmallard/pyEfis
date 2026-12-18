#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ``focus`` HMI action: a panel key picks what the knob turns (TESS2b,
AER-6630).

A Tessera key pulses ``TSBTN{id}32``; the stock binding runs ``focus:
HEADBUG``, and the visible screen gives knob control to the value that edits
HEADBUG, as a touch on it would. The screens here are real ``Screen`` objects
built from config, and the pulse arrives the way fix-gateway writes it.
"""

import logging
import os
import threading

import pytest
import yaml
from PyQt6.QtCore import QRect, QThread, QTimer
from PyQt6.QtGui import QPaintEvent
from PyQt6.QtWidgets import QApplication, QWidget

import pyefis.hmi as hmi
from pyefis.hmi import data
from pyefis.instruments import edit_focus
from pyefis.instruments.altimeter import Altimeter_Tape
from pyefis.instruments.autopilot import AutopilotPanel
from pyefis.instruments.flight_plan import FlightPlan
from pyefis.instruments.hsi import HSI
from pyefis.instruments.map import MovingMap
from pyefis.screens.screenbuilder import Screen

BINDINGS = "src/pyefis/config/databindings/stock.yaml"


# Screens built by _screen in this test, kept alive until teardown.
_BUILT = []


@pytest.fixture(autouse=True)
def _clean_registry(qtbot):
    # qtbot first, so its widget teardown runs after ours.
    edit_focus.set_at_rest_hint(False)
    yield
    # A moving map repaints from its own frame clock. Stop every timer and
    # hide each screen while its Python objects are still referenced, or the
    # clock paints a map whose screen is half collected during qtbot's
    # teardown (a segfault in CI, AER-6622).
    while _BUILT:
        screen = _BUILT.pop()
        for timer in screen.findChildren(QTimer):
            timer.stop()
        screen.hide()
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())
    edit_focus.set_at_rest_hint(True)


@pytest.fixture
def keys(fix, monkeypatch):
    for key, val in (("HEADBUG", 120.0), ("NAVSRC", 0.0), ("NAVTYPE", 1.0),
                     ("NAV1CRS", 45.0), ("NAV2CRS", 200.0), ("GPSCRS", 10.0)):
        fix.db.define_item(key, key, "float", 0.0, 359.9, "deg", 50000, "")
        fix.db.set_value(key, val)
        it = fix.db.get_item(key)
        it.old = it.bad = it.fail = False
    fix.db.set_value("HEAD", 87.0)
    fix.db.set_value("COURSE", 45.0)
    # Every key a stock binding names, so the bindings load.
    panel = [("TSBTN1%d" % n, "bool", None, None)
             for n in list(range(1, 12)) + list(range(27, 34))
             + list(range(36, 50))]
    for key, dtype, lo, hi in [("ENC1", "int", -32768, 32767),
                               ("BTN1", "bool", None, None),
                               ("MAPRANGE", "float", 0.0, 5000.0)] + panel:
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
        fix.db.set_value(key, {"int": 0, "float": 10.0}.get(dtype, False))
        it = fix.db.get_item(key)
        it.old = it.bad = it.fail = False
    sent = []
    monkeypatch.setattr(fix.db, "queue_out", lambda b: sent.append(b.decode()))
    fix.sent = sent
    with open(BINDINGS) as f:
        bindings = yaml.safe_load(f)["items"]
    # As main.py does: the actions exist before any screen is built.
    hmi.initialize({"databindings": bindings, "main": {"nodeID": 1}})
    return fix


class _Main(QWidget):
    """The slice of gui.Main a Screen reads."""

    def __init__(self, config):
        super().__init__()
        self._config = config
        self.config_path = "."
        self.nodeID = 1
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False,
                      "ghost": False},
            "styles": {}, "gauges": {}, "enabled": {}, "includes": {},
            "buttons": {},
        }

    def get_config_item(self, child, key):
        return self._config.get(key)

    def getRunningScreen(self):
        return "PFD"


def _screen(qtbot, instruments, show=True):
    config = {
        "layout": {"rows": 10, "columns": 20},
        "instruments": instruments,
        "encoder": "ENC1",
        "encoder_button": "BTN1",
        "encoder_timeout": None,
    }
    main = _Main(config)
    screen = Screen(main)
    screen.screenName = "PFD"
    qtbot.addWidget(main)
    main.resize(1000, 500)
    screen.resize(1000, 500)
    screen.init_screen()
    if show:
        main.show()
        screen.show()
        qtbot.waitExposed(screen)
        for inst in screen.instruments.values():
            if isinstance(inst, HSI):
                # Direct, as the HSI tests do: the paint records the readouts.
                inst.paintEvent(QPaintEvent(QRect(inst.rect())))
    _BUILT.append(screen)
    return screen


HSI_CFG = {"type": "horizontal_situation_indicator", "row": 0, "column": 0,
           "span": {"rows": 10, "columns": 10},
           "options": {"cdi_enabled": True}}
AP_CFG = {"type": "autopilot_panel", "row": 0, "column": 10,
          "span": {"rows": 4, "columns": 10}}


def _pulse(key):
    # fix-gateway's {pulse: KEY}: True, then False.
    data.fix.db.set_value(key, True)
    data.fix.db.set_value(key, False)


def _turn(fix, steps):
    # The knob, as fix-gateway writes it.
    fix.db.set_value("ENC1", steps)


def _sent(fix, key):
    return [float(m.split(";")[1]) for m in fix.sent if m.startswith(key + ";")]


def _of(screen, cls):
    (inst,) = [i for i in screen.instruments.values() if isinstance(i, cls)]
    return inst


def test_a_tsbtn_pulse_gives_the_knob_to_the_hsi_heading_bug(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    hsi = _of(screen, HSI)
    _pulse("TSBTN132")
    assert hsi._edit_field == "hdg"
    assert screen.encoder_controller.focused_instrument() is hsi
    assert edit_focus.owner() is screen.encoder_controller
    _turn(keys, 3)
    assert _sent(keys, "HEADBUG")[-1] == pytest.approx(123.0)


def test_a_pulse_from_the_fix_client_thread_focuses_on_the_gui_thread(
        keys, qtbot, monkeypatch):
    # On a display the pulse arrives on pyavtools' client thread. Focus
    # moves widgets, so it must run on the GUI thread: PyQt's proxy for the
    # binding's plain-function slot lives there and queues the call.
    screen = _screen(qtbot, [HSI_CFG])
    hsi = _of(screen, HSI)
    ran_on = []
    real = type(screen.encoder_controller).touch_focus

    def recording(ctl, inst):
        ran_on.append(QThread.currentThread())
        return real(ctl, inst)

    monkeypatch.setattr(type(screen.encoder_controller), "touch_focus", recording)
    t = threading.Thread(target=_pulse, args=("TSBTN132",))
    t.start()
    t.join()
    qtbot.waitUntil(lambda: hsi._edit_field == "hdg", timeout=2000)
    assert ran_on == [QApplication.instance().thread()]


def test_the_pulse_focuses_the_autopilot_hdg_box(keys, qtbot):
    screen = _screen(qtbot, [AP_CFG])
    ap = _of(screen, AutopilotPanel)
    _pulse("TSBTN132")
    assert ap._edit_box == "hdg"
    assert ap.boxes["hdg"].focused
    assert screen.encoder_controller.focused_instrument() is ap
    _turn(keys, -2)
    assert _sent(keys, "HEADBUG")[-1] == pytest.approx(118.0)


def test_the_first_instrument_in_the_file_wins(keys, qtbot):
    screen = _screen(qtbot, [AP_CFG, HSI_CFG])
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is \
        _of(screen, AutopilotPanel)
    assert _of(screen, HSI)._edit_field is None


def test_an_instrument_not_showing_is_passed_over(keys, qtbot):
    # As on a tab_section's other tab: the HSI painted once, so it still
    # holds its readout boxes, but it is not on the glass.
    screen = _screen(qtbot, [HSI_CFG, AP_CFG])
    _of(screen, HSI).hide()
    _pulse("TSBTN132")
    assert _of(screen, HSI)._edit_field is None
    assert screen.encoder_controller.focused_instrument() is \
        _of(screen, AutopilotPanel)


def test_a_readout_that_is_not_drawn_cannot_be_named(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    hsi = _of(screen, HSI)
    hsi.readout_layout = "none"
    hsi.paintEvent(QPaintEvent(QRect(hsi.rect())))
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is None


def _no_touch(cfg):
    return dict(cfg, options=dict(cfg.get("options", {}), touch_edit=False))


@pytest.mark.parametrize("first, other", [(HSI_CFG, AutopilotPanel),
                                          (AP_CFG, HSI)],
                         ids=["hsi", "autopilot"])
def test_touch_edit_off_means_the_action_cannot_focus_it_either(
        keys, qtbot, first, other):
    # First in the file, so it would win if it answered.
    screen = _screen(qtbot, [_no_touch(first), dict(HSI_CFG if other is HSI
                                                     else AP_CFG)])
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is _of(screen, other)


def test_touch_edit_off_alone_does_nothing(keys, qtbot):
    screen = _screen(qtbot, [_no_touch(HSI_CFG)])
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is None
    assert edit_focus.owner() is None


def test_a_key_no_shown_value_can_take_leaves_the_focus_alone(keys, qtbot):
    keys.db.define_item("ALTSEL", "ALTSEL", "int", -1000, 60000, "", 0, "")
    keys.db.set_value("ALTSEL", 5000)
    screen = _screen(qtbot, [_no_touch(HSI_CFG), AP_CFG])
    ap = _of(screen, AutopilotPanel)
    hmi.actions.trigger("focus", "ALTSEL")
    assert ap._edit_box == "altsel"
    hmi.actions.trigger("focus", "NAV1CRS")   # only the untouchable HSI edits it
    assert screen.encoder_controller.focused_instrument() is ap
    assert ap._edit_box == "altsel"


def test_the_autopilot_answers_for_each_box_by_its_key(keys, qtbot):
    keys.db.define_item("ALTSEL", "ALTSEL", "int", -1000, 60000, "", 0, "")
    keys.db.set_value("ALTSEL", 5000)
    screen = _screen(qtbot, [AP_CFG])
    ap = _of(screen, AutopilotPanel)
    hmi.actions.trigger("focus", "NAV1CRS")     # no box edits it
    assert screen.encoder_controller.focused_instrument() is None
    hmi.actions.trigger("focus", "ALTSEL")
    assert ap._edit_box == "altsel"
    _pulse("TSBTN132")                          # the other box: focus moves
    assert ap._edit_box == "hdg"


def test_the_tessera_target_keys_focus_the_autopilot_boxes(keys, qtbot):
    """TESS5: the Tessera autopilot page's ALT SEL, VS and IAS keys pulse
    TSBTN141 to 143, and the autopilot panel's box for each takes the knob."""
    for key, lo, hi, val in (("ALTSEL", -1000, 60000, 5000),
                             ("VSSEL", -30000, 30000, 0)):
        keys.db.define_item(key, key, "int", lo, hi, "", 0, "")
        keys.db.set_value(key, val)
    keys.db.define_item("IASSEL", "IASSEL", "float", 0.0, 999.9, "", 0, "")
    keys.db.set_value("IASSEL", 100.0)
    for key in ("ALTSEL", "VSSEL", "IASSEL"):
        it = keys.db.get_item(key)
        it.old = it.bad = it.fail = False
    screen = _screen(qtbot, [AP_CFG])
    ap = _of(screen, AutopilotPanel)
    for pulse, box in (("TSBTN141", "altsel"), ("TSBTN142", "vs"),
                       ("TSBTN143", "ias"), ("TSBTN132", "hdg")):
        _pulse(pulse)
        assert ap._edit_box == box, pulse
        assert screen.encoder_controller.focused_instrument() is ap


def test_a_hidden_screen_does_not_take_focus(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG], show=False)
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is None
    assert edit_focus.owner() is None
    assert _of(screen, HSI)._edit_field is None


def test_only_the_visible_screen_answers(keys, qtbot):
    shown = _screen(qtbot, [HSI_CFG])
    hidden = _screen(qtbot, [HSI_CFG], show=False)
    _pulse("TSBTN132")
    assert edit_focus.owner() is shown.encoder_controller
    assert hidden.encoder_controller.focused_instrument() is None


def test_a_key_nothing_on_screen_edits_does_nothing(keys, qtbot, caplog):
    caplog.set_level(logging.INFO)
    screen = _screen(qtbot, [HSI_CFG])
    hmi.actions.trigger("focus", "ALTSEL")
    assert edit_focus.owner() is None
    assert "focus ALTSEL: no value on screen PFD edits it" in caplog.text
    # The heading readout is still there to take it.
    hmi.actions.trigger("focus", "HEADBUG")
    assert screen.encoder_controller.focused_instrument() is _of(screen, HSI)


@pytest.fixture
def baro(keys):
    keys.db.define_item("BARO", "Altimeter Setting", "float", 0.0, 35.0,
                        "inHg", 50000, "")
    keys.db.set_value("BARO", 29.92)
    keys.db.define_item("ALT", "ALT", "float", -1000.0, 60000.0, "ft",
                        50000, "")
    keys.db.define_item("ALTSEL", "ALTSEL", "int", -1000, 60000, "", 0, "")
    keys.db.set_value("ALTSEL", 5000)
    for key in ("BARO", "ALT", "ALTSEL"):
        it = keys.db.get_item(key)
        it.old = it.bad = it.fail = False
    return keys


ALT_CFG = {"type": "altimeter_tape", "row": 0, "column": 10,
           "span": {"rows": 10, "columns": 3},
           "options": {"dbkey": "ALT", "altsel_box": True}}


def test_a_tsbtn136_pulse_gives_the_knob_to_the_baro_box(baro, qtbot):
    # TESS2 on the bench: the panel's BARO key flashed red and the knob kept
    # whatever it had until the altitude box on the glass was touched.
    screen = _screen(qtbot, [HSI_CFG, ALT_CFG])
    tape = _of(screen, Altimeter_Tape)
    _pulse("TSBTN136")
    assert tape._edit_box == "baro"
    assert screen.encoder_controller.focused_instrument() is tape
    assert edit_focus.owner() is screen.encoder_controller
    _turn(baro, 2)
    assert _sent(baro, "BARO")[-1] == pytest.approx(29.94)


def test_the_altimeter_answers_for_each_box_by_its_key(baro, qtbot):
    screen = _screen(qtbot, [ALT_CFG])
    tape = _of(screen, Altimeter_Tape)
    hmi.actions.trigger("focus", "ALTSEL")
    assert tape._edit_box == "altsel"
    _pulse("TSBTN136")                          # the other box: focus moves
    assert tape._edit_box == "baro"
    assert screen.encoder_controller.focused_instrument() is tape


def test_a_tsbtn141_pulse_gives_the_knob_to_the_altsel_box(baro, qtbot):
    # TESS5: the Tessera autopilot page's ALT SEL key, with no autopilot
    # panel on the screen.
    screen = _screen(qtbot, [ALT_CFG])
    tape = _of(screen, Altimeter_Tape)
    _pulse("TSBTN141")
    assert tape._edit_box == "altsel"
    assert screen.encoder_controller.focused_instrument() is tape


def test_heading_then_baro_moves_focus_between_instruments(baro, qtbot):
    screen = _screen(qtbot, [HSI_CFG, ALT_CFG])
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is _of(screen, HSI)
    _pulse("TSBTN136")
    assert screen.encoder_controller.focused_instrument() is \
        _of(screen, Altimeter_Tape)
    assert _of(screen, HSI)._edit_field is None


def test_touch_edit_off_means_the_baro_box_cannot_be_named(baro, qtbot):
    screen = _screen(qtbot, [_no_touch(ALT_CFG)])
    _pulse("TSBTN136")
    assert screen.encoder_controller.focused_instrument() is None


MAP_CFG = {"type": "moving_map", "row": 0, "column": 10,
           "span": {"rows": 10, "columns": 10},
           "options": {"range_key": "MAPRANGE",
                       "range_ladder": "2,10,50,200,500,2000"}}


def _map_screen(qtbot, cfg=MAP_CFG):
    data.fix.db.set_value("MAPRANGE", 10.0)     # fix-gateway's initial, NM
    screen = _screen(qtbot, [cfg])
    m = _of(screen, MovingMap)
    # The map wires its range_key after its first paint.
    m.repaint()
    qtbot.waitUntil(lambda: bool(getattr(m, "_live_binds", None)), timeout=2000)
    assert m.range_nm == pytest.approx(10.0)
    return screen, m


def _outer(screen, steps):
    screen.encoder_controller.outer_changed(steps)


def _push(screen):
    screen.encoder_controller.button_changed(True)
    screen.encoder_controller.button_changed(False)


def test_a_tsbtn139_pulse_gives_the_knob_to_the_map_range(keys, qtbot):
    # TESS2 (AER-6622), Bill: zoom the map with the Knobster to any range,
    # not only the ladder's.
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    assert screen.encoder_controller.focused_instrument() is m
    assert m._knob_focus
    assert edit_focus.owner() is screen.encoder_controller


def test_the_inner_knob_zooms_smoothly_clockwise_wider(keys, qtbot):
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    _turn(keys, 1)
    assert m.range_nm == pytest.approx(12.5)
    _turn(keys, -2)
    assert m.range_nm == pytest.approx(8.0)
    # Clamped to the ladder's span, as a pinch is.
    _turn(keys, -40)
    assert m.range_nm == pytest.approx(2.0)


def test_the_outer_ring_steps_the_ladder(keys, qtbot):
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    _turn(keys, 1)                               # 12.5, between rungs
    _outer(screen, 1)
    assert m.range_nm == pytest.approx(50.0)
    _outer(screen, -2)
    assert m.range_nm == pytest.approx(2.0)


def test_the_push_snaps_to_the_nearest_rung_and_keeps_the_knob(keys, qtbot):
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    _turn(keys, 1)                               # 12.5
    _push(screen)
    assert m.range_nm == pytest.approx(10.0)
    assert screen.encoder_controller.focused_instrument() is m


def test_a_knob_zoom_publishes_its_free_range(keys, qtbot):
    # MAPNM1 (AER-6954): MAPRANGE is the range in NM, so the panel's MAP
    # RANGE key reads what the glass shows, between rungs included.
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    _turn(keys, 8)                               # 10 x 1.25^8 = 59.6 NM
    assert keys.db.get_item("MAPRANGE").value == pytest.approx(10 * 1.25 ** 8)
    assert m.range_nm == pytest.approx(10 * 1.25 ** 8)


# --- RANGE - and + step the showing map's ladder (MAPNM1, AER-6954) --------

def test_the_gateway_initial_boots_a_non_default_ladder_at_10_nm(keys, qtbot):
    # The Beelink, AER-6622: with MAPRANGE a rung index, the gateway's
    # initial 2 put this ladder (2,10,50,...) at 50 NM once the map was
    # bound. In NM it is 10 on any ladder that has a 10.
    screen, m = _map_screen(qtbot)
    keys.db.set_value("MAPRANGE", 5.0)
    keys.db.set_value("MAPRANGE", 10.0)          # the initial, arriving late
    assert m.range_nm == pytest.approx(10.0)


def test_range_keys_step_the_showing_maps_rungs(keys, qtbot):
    # A fixed delta on the key cannot step 10 -> 50 -> 200; the map can.
    screen, m = _map_screen(qtbot)
    item = keys.db.get_item("MAPRANGE")
    seen = []
    for _ in range(5):
        _pulse("TSBTN138")                       # RANGE +
        seen.append((m.range_nm, item.value))
    assert seen == [(50, 50), (200, 200), (500, 500), (2000, 2000),
                    (2000, 2000)]               # stops at the end
    for _ in range(6):
        _pulse("TSBTN137")                       # RANGE -
    assert (m.range_nm, item.value) == (2, 2)


def test_range_keys_step_from_a_free_knob_range(keys, qtbot):
    screen, m = _map_screen(qtbot)
    _pulse("TSBTN139")
    _turn(keys, 1)                               # 12.5, between rungs
    _pulse("TSBTN138")
    assert m.range_nm == pytest.approx(50.0)
    _pulse("TSBTN137")
    _pulse("TSBTN137")
    assert m.range_nm == pytest.approx(2.0)


def test_a_write_from_outside_lands_on_the_maps_rung(keys, qtbot):
    # A kiosk reset or a second map on the key: this map shows a rung.
    screen, m = _map_screen(qtbot)
    keys.db.set_value("MAPRANGE", 40.0)
    assert m.range_nm == pytest.approx(50.0)
    keys.db.set_value("MAPRANGE", 4000.0)
    assert m.range_nm == pytest.approx(2000.0)


def test_range_keys_do_nothing_with_no_map_showing(keys, qtbot):
    screen, m = _map_screen(qtbot)
    screen.hide()
    _pulse("TSBTN138")
    assert m.range_nm == pytest.approx(10.0)
    assert keys.db.get_item("MAPRANGE").value == pytest.approx(10.0)


def test_a_map_bound_to_another_key_does_not_step_for_maprange(keys, qtbot):
    cfg = dict(MAP_CFG, options=dict(MAP_CFG["options"], range_key="OTHER"))
    screen = _screen(qtbot, [cfg])
    m = _of(screen, MovingMap)
    before = m.range_nm
    hmi.actions.trigger("step value", "MAPRANGE, 1")
    assert m.range_nm == before


def test_the_map_knob_times_out_like_a_touch(keys, qtbot):
    screen, m = _map_screen(qtbot)
    screen.encoder_timeout = 100
    _pulse("TSBTN139")
    qtbot.waitUntil(
        lambda: screen.encoder_controller.focused_instrument() is None,
        timeout=2000)
    assert not m._knob_focus


def test_a_map_bound_to_another_key_does_not_answer_maprange(keys, qtbot):
    cfg = dict(MAP_CFG, options=dict(MAP_CFG["options"], range_key="OTHER"))
    screen = _screen(qtbot, [cfg])
    hmi.actions.trigger("focus", "MAPRANGE")
    assert screen.encoder_controller.focused_instrument() is None


def test_a_baro_pulse_takes_the_knob_from_the_map(baro, qtbot):
    screen = _screen(qtbot, [ALT_CFG, dict(MAP_CFG, column=0)])
    _pulse("TSBTN139")
    assert screen.encoder_controller.focused_instrument() is \
        _of(screen, MovingMap)
    _pulse("TSBTN136")
    assert screen.encoder_controller.focused_instrument() is \
        _of(screen, Altimeter_Tape)
    assert not _of(screen, MovingMap)._knob_focus


def test_crs_answers_for_the_key_it_edits_now_and_hdg_takes_over(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    hsi = _of(screen, HSI)
    hmi.actions.trigger("focus", "NAV2CRS")      # NAVSRC 0: CRS edits NAV1CRS
    assert hsi._edit_field is None
    hmi.actions.trigger("focus", "NAV1CRS")
    assert hsi._edit_field == "crs"
    # The same instrument, the other readout: focus moves, not just the
    # timeout restarting on CRS.
    _pulse("TSBTN132")
    assert hsi._edit_field == "hdg"
    _turn(keys, 1)
    assert _sent(keys, "HEADBUG")[-1] == pytest.approx(121.0)
    assert _sent(keys, "NAV1CRS") == []


def test_focus_times_out_like_a_touch(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    screen.encoder_timeout = 100
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is not None
    qtbot.waitUntil(
        lambda: screen.encoder_controller.focused_instrument() is None,
        timeout=2000)
    assert _of(screen, HSI)._edit_field is None


# ---- release focus (TESS7, AER-7035) -------------------------------------
# The Tessera flight plan page scrolls its plan with the knob's own key, and
# pulses TSBTN{id}40 as it opens, so the knob stops turning a value here.


def test_a_tsbtn140_pulse_releases_the_knob(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    hsi = _of(screen, HSI)
    _pulse("TSBTN132")
    assert edit_focus.owner() is screen.encoder_controller
    _pulse("TSBTN140")
    assert edit_focus.owner() is None
    assert screen.encoder_controller.focused_instrument() is None
    assert hsi._edit_field is None
    before = len(_sent(keys, "HEADBUG"))
    _turn(keys, 3)
    assert len(_sent(keys, "HEADBUG")) == before


def test_a_release_with_nothing_focused_does_nothing(keys, qtbot):
    screen = _screen(qtbot, [HSI_CFG])
    _pulse("TSBTN140")
    assert edit_focus.owner() is None
    # And the next focus still works.
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is _of(screen, HSI)


def test_a_release_from_the_fix_client_thread_runs_on_the_gui_thread(
        keys, qtbot, monkeypatch):
    screen = _screen(qtbot, [HSI_CFG])
    _pulse("TSBTN132")
    ran_on = []
    real = type(screen.encoder_controller).release_focus

    def recording(ctl):
        ran_on.append(QThread.currentThread())
        return real(ctl)

    monkeypatch.setattr(type(screen.encoder_controller), "release_focus", recording)
    t = threading.Thread(target=_pulse, args=("TSBTN140",))
    t.start()
    t.join()
    qtbot.waitUntil(lambda: edit_focus.owner() is None, timeout=2000)
    assert ran_on and set(ran_on) == {QApplication.instance().thread()}


FPL_CFG = {"type": "flight_plan", "row": 0, "column": 10,
           "span": {"rows": 10, "columns": 10}}


@pytest.mark.parametrize("pulse, page, menu", [
    ("TSBTN144", "fpl", False), ("TSBTN145", "dto", False),
    ("TSBTN146", "proc", False), ("TSBTN147", "catalog", False),
    ("TSBTN148", "entry", False), ("TSBTN149", "menu", True),
])
def test_a_flight_plan_launcher_key_opens_its_page_and_takes_the_knob(
        keys, qtbot, pulse, page, menu):
    """TESS7: the Tessera flight plan page's keys pulse TSBTN144 to 149. The
    stock bindings open that page of the flight plan instrument, and the knob
    then works the page: the heading bug that held it before is not turned."""
    from tests.instruments.flight_plan.test_flight_plan import _define_all_fp1_keys
    _define_all_fp1_keys(keys)
    screen = _screen(qtbot, [HSI_CFG, FPL_CFG])
    fpl = _of(screen, FlightPlan)
    _pulse("TSBTN132")
    assert screen.encoder_controller.focused_instrument() is _of(screen, HSI)
    _pulse(pulse)
    assert fpl._page == ("fpl" if menu else page)
    assert fpl._menu_open is menu
    assert screen.encoder_controller.focused_instrument() is fpl
    # The turn works the page: it moves the page's focus, or, where the page
    # opens on an ident field (DIRECT TO, ADD WPT), spells its first letter.
    before = (fpl._enc_focus, fpl._entry_field)
    _turn(keys, 1)
    assert (fpl._enc_focus, fpl._entry_field) != before
    assert _sent(keys, "HEADBUG") == []


def _tabbed_fpl_screen(keys, qtbot):
    """Bill's panel (FPLTAB1): the flight plan sits on the second tab of a
    tab_section, beside the screen's other instruments."""
    from tests.instruments.flight_plan.test_flight_plan import _define_all_fp1_keys
    _define_all_fp1_keys(keys)
    tabs = {"type": "tab_section", "row": 0, "column": 10,
            "span": {"rows": 10, "columns": 10},
            "tabs": [{"label": "Map", "layout": {"rows": 1, "columns": 1},
                      "instruments": []},
                     {"label": "Flight Plan",
                      "layout": {"rows": 10, "columns": 10},
                      "instruments": [dict(FPL_CFG, column=0)]}]}
    screen = _screen(qtbot, [HSI_CFG, tabs])
    section = next(i for i in screen.instruments.values()
                   if type(i).__name__ == "TabSection")
    fpl = screen.findChildren(FlightPlan)[0]
    assert section.stack.currentIndex() == 0 and not fpl.isVisible()
    return screen, section, fpl


@pytest.mark.parametrize("pulse, page, menu", [
    ("TSBTN144", "fpl", False), ("TSBTN145", "dto", False),
    ("TSBTN146", "proc", False), ("TSBTN147", "catalog", False),
    ("TSBTN148", "entry", False), ("TSBTN149", "menu", True),
])
def test_a_launcher_key_brings_the_flight_plan_tab_forward(
        keys, qtbot, pulse, page, menu):
    """FPLTAB1: on a screen whose flight plan is on a tab not showing, the
    key switches to that tab, opens the page there, and the knob works it."""
    screen, section, fpl = _tabbed_fpl_screen(keys, qtbot)
    _pulse(pulse)
    assert section.stack.currentIndex() == 1
    assert fpl.isVisible()
    assert fpl._page == ("fpl" if menu else page)
    assert fpl._menu_open is menu
    assert edit_focus.owner() is not None
    assert edit_focus.owner().focused_instrument() is fpl


def test_a_flight_plan_on_a_screen_not_showing_does_not_take_the_page(
        keys, qtbot):
    """FPLTAB1: with the panel's Flight Plan tab and the stock FLIGHTPLAN
    screen both built, only the one on the showing screen answers."""
    screen, section, fpl = _tabbed_fpl_screen(keys, qtbot)
    hidden = _screen(qtbot, [FPL_CFG])
    other = _of(hidden, FlightPlan)
    hidden.hide()
    other._page = "fpl"
    _pulse("TSBTN145")
    assert fpl._page == "dto" and section.stack.currentIndex() == 1
    assert other._page == "fpl"
    assert edit_focus.owner().focused_instrument() is fpl


@pytest.mark.parametrize("name, dbkey, page", [
    ("fpl-launch-fpl.yaml", "TSBTN{id}44", "fpl"),
    ("fpl-launch-dto.yaml", "TSBTN{id}45", "dto"),
    ("fpl-launch-proc.yaml", "TSBTN{id}46", "proc"),
    ("fpl-launch-catalog.yaml", "TSBTN{id}47", "catalog"),
    ("fpl-launch-entry.yaml", "TSBTN{id}48", "entry"),
    ("fpl-launch-menu.yaml", "TSBTN{id}49", "menu"),
])
def test_the_launcher_button_file_runs_the_same_actions(name, dbkey, page):
    with open(os.path.join("src/pyefis/config/buttons", name)) as f:
        cfg = yaml.safe_load(f)
    assert cfg["dbkey"] == dbkey
    (cond,) = cfg["conditions"]
    assert cond["actions"] == [{"show screen for": "flight_plan, FLIGHTPLAN"},
                               {"flightplan page": page}]
    with open(BINDINGS) as f:
        bound = [(b["action"], b["args"]) for b in yaml.safe_load(f)["items"]
                 if b["key"] == dbkey]
    assert bound == [("show screen for", "flight_plan, FLIGHTPLAN"),
                     ("flightplan page", page)]


def test_the_release_button_file_runs_the_same_action():
    with open("src/pyefis/config/buttons/release-focus.yaml") as f:
        cfg = yaml.safe_load(f)
    assert cfg["dbkey"] == "TSBTN{id}40"
    (cond,) = cfg["conditions"]
    assert cond["actions"] == [{"release focus": ""}]


@pytest.mark.parametrize("name, dbkey, key", [
    ("heading-bug-focus.yaml", "TSBTN{id}32", "HEADBUG"),
    ("baro-focus.yaml", "TSBTN{id}36", "BARO"),
    ("map-range-focus.yaml", "TSBTN{id}39", "MAPRANGE"),
    ("altsel-focus.yaml", "TSBTN{id}41", "ALTSEL"),
    ("vs-target-focus.yaml", "TSBTN{id}42", "VSSEL"),
    ("ias-target-focus.yaml", "TSBTN{id}43", "IASSEL"),
])
def test_the_button_file_runs_the_same_action(name, dbkey, key):
    path = os.path.join("src/pyefis/config/buttons", name)
    with open(path) as f:
        cfg = yaml.safe_load(f)
    assert cfg["dbkey"] == dbkey
    (cond,) = cfg["conditions"]
    assert cond["actions"] == [{"focus": key}]


# ---- a value on a tab not showing (FOCUS1, AER-8360) ----------------------
# On the Tessera bench VS SEL did nothing unless the PFD's autopilot tab was
# showing: the autopilot panel is the only value that edits VSSEL, and focus
# passed over it on a hidden tab.


@pytest.fixture
def targets(keys):
    for key, dtype, lo, hi, val in (("VSSEL", "int", -30000, 30000, 0),
                                    ("IASSEL", "float", 0.0, 999.9, 100.0),
                                    ("ALTSEL", "int", -1000, 60000, 5000)):
        keys.db.define_item(key, key, dtype, lo, hi, "", 0, "")
        keys.db.set_value(key, val)
        it = keys.db.get_item(key)
        it.old = it.bad = it.fail = False
    return keys


def _tabs(*pages, row=0, column=10):
    """A tab_section; each page is (label, [instrument configs])."""
    return {"type": "tab_section", "row": row, "column": column,
            "span": {"rows": 10, "columns": 10},
            "tabs": [{"label": label, "layout": {"rows": 10, "columns": 20},
                      "instruments": insts} for label, insts in pages]}


def _section(screen):
    return next(i for i in screen.instruments.values()
                if type(i).__name__ == "TabSection")


AP_ON_TAB = dict(AP_CFG, row=0, column=0)
HSI_ON_TAB = dict(HSI_CFG, row=0, column=0)


@pytest.mark.parametrize("pulse, key, box, turned", [
    ("TSBTN142", "VSSEL", "vs", -100.0), ("TSBTN143", "IASSEL", "ias", 99.0)],
    ids=["vs-sel", "ias-sel"])
def test_a_key_only_a_hidden_tab_edits_shows_that_tab_and_takes_the_knob(
        targets, qtbot, pulse, key, box, turned):
    screen = _screen(qtbot, [_tabs(("Map", []), ("Autopilot", [AP_ON_TAB]))])
    section = _section(screen)
    ap = screen.findChildren(AutopilotPanel)[0]
    assert section.stack.currentIndex() == 0 and not ap.isVisible()
    _pulse(pulse)
    assert section.stack.currentIndex() == 1
    assert ap.isVisible()
    assert ap._edit_box == box
    assert edit_focus.owner().focused_instrument() is ap
    _turn(targets, -1)
    assert _sent(targets, key)[-1] == pytest.approx(turned)


def test_a_showing_value_wins_and_the_tab_stays(targets, qtbot):
    # The HSI on the screen edits HEADBUG too: no tab changes.
    screen = _screen(qtbot, [dict(HSI_CFG, column=0),
                             _tabs(("Map", []), ("Autopilot", [AP_ON_TAB]))])
    section = _section(screen)
    _pulse("TSBTN132")
    assert section.stack.currentIndex() == 0
    assert screen.encoder_controller.focused_instrument() is _of(screen, HSI)
    assert screen.findChildren(AutopilotPanel)[0]._edit_box is None


def test_the_showing_tab_beats_a_hidden_tab_earlier_in_the_file(
        targets, qtbot):
    screen = _screen(qtbot, [_tabs(("Autopilot", [AP_ON_TAB]),
                                   ("HSI", [HSI_ON_TAB]))])
    section = _section(screen)
    section.show_tab_labelled("HSI")
    hsi = screen.findChildren(HSI)[0]
    hsi.paintEvent(QPaintEvent(QRect(hsi.rect())))   # draws its readouts
    _pulse("TSBTN132")
    assert section.stack.currentIndex() == 1
    assert edit_focus.owner().focused_instrument() is hsi
    assert screen.findChildren(AutopilotPanel)[0]._edit_box is None


def test_the_first_hidden_editor_in_the_file_wins(targets, qtbot):
    screen = _screen(qtbot, [_tabs(("Map", []), ("Autopilot", [AP_ON_TAB]),
                                   ("Again", [AP_ON_TAB]))])
    section = _section(screen)
    first, second = (page.findChildren(AutopilotPanel)[0]
                     for page in section.pages[1:])
    _pulse("TSBTN142")
    assert section.stack.currentIndex() == 1
    assert edit_focus.owner().focused_instrument() is first
    assert second._edit_box is None


def test_a_showing_tabs_value_is_offered_the_key_once(
        targets, qtbot, monkeypatch):
    # The screen holding the section answers for its pages; the page's own
    # controller does not answer as well, or every press touched it twice.
    screen = _screen(qtbot, [_tabs(("Autopilot", [AP_ON_TAB]))])
    offered = []
    real = AutopilotPanel.edit_focus_key

    def counting(inst, key):
        offered.append(key)
        return real(inst, key)

    monkeypatch.setattr(AutopilotPanel, "edit_focus_key", counting)
    _pulse("TSBTN142")
    assert offered == ["VSSEL"]
    assert screen.findChildren(AutopilotPanel)[0]._edit_box == "vs"


def test_a_hidden_tab_nested_in_a_hidden_tab_is_shown(targets, qtbot):
    inner = _tabs(("Empty", []), ("Autopilot", [AP_ON_TAB]), column=0)
    screen = _screen(qtbot, [_tabs(("Map", []), ("Nested", [inner]))])
    outer = _section(screen)
    ap = screen.findChildren(AutopilotPanel)[0]
    _pulse("TSBTN142")
    assert outer.stack.currentIndex() == 1
    assert ap.isVisible() and ap._edit_box == "vs"


def test_no_editor_anywhere_logs_and_leaves_the_tabs(targets, qtbot, caplog):
    caplog.set_level(logging.INFO)
    screen = _screen(qtbot, [_tabs(("Map", []), ("Autopilot", [AP_ON_TAB]))])
    section = _section(screen)
    # The hidden autopilot is offered the key and has no box for it.
    assert screen.encoder_controller.focus_key("NAV1CRS") is False
    assert section.stack.currentIndex() == 0
    assert edit_focus.owner() is None
    assert "focus NAV1CRS: no value on screen PFD edits it" in caplog.text


def test_a_hidden_tab_on_a_screen_not_showing_stays_put(targets, qtbot):
    # Switching whole screens is out of scope.
    screen = _screen(qtbot, [_tabs(("Map", []), ("Autopilot", [AP_ON_TAB]))],
                     show=False)
    _pulse("TSBTN142")
    assert _section(screen).stack.currentIndex() == 0
    assert edit_focus.owner() is None
