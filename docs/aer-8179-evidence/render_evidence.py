"""Render the fuel computer strip and the fuel-load panel on the stock EMS2
page (FUELC4, pyEfis#814), one frame per fuel state.

Run from the repo root:

    GENERATE_SCREENSHOTS=1 QT_QPA_PLATFORM=offscreen PYTHONPATH=src \\
        python -m pytest docs/aer-8179-evidence/render_evidence.py --no-cov -q

Each frame is the real EMS2 screen from src/pyefis/config, built by the
screen builder at 1280x720 the way tests/screenshots/generate_screenshots.py
builds its preset screens (button bars stripped). The fuel keys are defined
with fix-gateway's types and seeded with what its `fuel` plugin publishes in
each state; the caption of each frame in README.md says which. The panel
frames press the real panel's touch targets. Output: this directory.
"""

import os

import pytest

from tests.screenshots import generate_screenshots as gs
from tests.screenshots import gui

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 720

# fix-gateway database/fuel.yaml: key -> (type, min, max, units).
KEYS = {
    "FUELFT": ("float", 0.0, 200.0, "gal/hr"),
    "FUELUSED": ("float", 0.0, 999.9, "gal"),
    "FUELREM": ("float", 0.0, 999.9, "gal"),
    "ENDUR": ("int", 0, 86400, "s"),
    "FUELDIFF": ("float", -999.9, 999.9, "gal"),
    "FUELSTAT": ("int", 0, 7, ""),
    "FUELCMD": ("str", None, None, ""),
    "FUELCMDACK": ("int", -2147483647, 2147483647, ""),
    "FUELMSG": ("str", None, None, ""),
}

# One hour into the brief's two-hour leg: FULL (48 gal) before start, about
# 9.5 gal/hr (doc/fuel_computer.md, "What the pilot gets").
STATES = {
    "set": {"FUELUSED": (9.6,), "FUELREM": (38.4,), "ENDUR": (14520,),
            "FUELSTAT": (1,)},
    "no_load": {"FUELUSED": (0.4,), "FUELREM": (0.0, "fail"),
                "ENDUR": (0, "fail"), "FUELSTAT": (0,)},
    "restored": {"FUELUSED": (9.6,), "FUELREM": (38.4, "bad"),
                 "ENDUR": (14520, "bad"), "FUELSTAT": (3,)},
}


def _define(fix):
    for key, (dtype, lo, hi, units) in KEYS.items():
        fix.db.define_item(key, key, dtype, lo, hi, units, 0, "")
        item = fix.db.get_item(key)
        item.bad = item.fail = item.old = False
    fix.db.set_value("FUELCMD", "")
    fix.db.set_value("FUELMSG", "")


def _seed(fix, state):
    for key, spec in STATES[state].items():
        item = fix.db.get_item(key)
        item.value = spec[0]
        item.bad = "bad" in spec[1:]
        item.fail = "fail" in spec[1:]


def _screen(fix, qtbot):
    gs._load_fonts()
    gs._seed_extra(fix)
    gs._auto_define_missing(fix)
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})
    config, prefs = gs._assemble_real_config()
    prefs.setdefault("enabled", {})["BUTTONS"] = False
    cfg = dict(config["screens"]["EMS2"])
    cfg["instruments"] = [i for i in cfg["instruments"]
                          if not gs._is_button_chrome(i)]
    test_config = {"main": dict(config["main"], screenWidth=W, screenHeight=H),
                   "screens": {"TEST": cfg}}
    gui.initialize(test_config, gs.REAL_CONFIG, prefs, fullscreen=False)
    win = gui.mainWindow
    win.resize(W, H)
    win.scr.object.resize(W, H)
    qtbot.wait(400)
    return win


def _tile(win):
    from pyefis.instruments.fuel_computer import FuelLoad
    tiles = win.findChildren(FuelLoad)
    assert len(tiles) == 1
    return tiles[0]


def _press(panel, kind, value=None):
    for k, v, rect in panel.regions():
        if k == kind and (value is None or v == value):
            assert panel.press_at(rect.center().x(), rect.center().y()) == kind
            return
    raise AssertionError((kind, value))


def _save(win, qtbot, name):
    qtbot.wait(150)
    path = os.path.join(OUT, name + ".png")
    assert win.grab().save(path)
    print("wrote", path)


@pytest.mark.qt_no_exception_capture
@pytest.mark.skipif(not gs.GENERATE, reason="set GENERATE_SCREENSHOTS=1 to render")
@pytest.mark.parametrize("state", list(STATES))
def test_strip(state, fix, qtbot):
    _define(fix)
    _seed(fix, state)
    win = _screen(fix, qtbot)
    _save(win, qtbot, "ems2_" + state)
    win.close()


@pytest.mark.qt_no_exception_capture
@pytest.mark.skipif(not gs.GENERATE, reason="set GENERATE_SCREENSHOTS=1 to render")
def test_panel(fix, qtbot):
    _define(fix)
    _seed(fix, "set")
    win = _screen(fix, qtbot)
    tile = _tile(win)
    panel = tile.panel or None
    assert tile.press() == "panel"
    panel = tile.panel
    _save(win, qtbot, "panel_open")

    # SET 30 as of start: typed on the keypad, sent, and refused by the
    # gateway (the burn since start is above 30 gal in this frame's story).
    _press(panel, "verb", "SET")
    _press(panel, "key", "3")
    _press(panel, "key", "0")
    _save(win, qtbot, "panel_set_30")
    _press(panel, "send")
    _save(win, qtbot, "panel_sent")
    seq = tile.command.seq
    fix.db.get_item("FUELMSG").value = "BURN > LOAD"
    fix.db.get_item("FUELCMDACK").value = -seq
    _save(win, qtbot, "panel_refused")

    # FULL as of start, accepted.
    _press(panel, "verb", "FULL")
    _press(panel, "send")
    seq = tile.command.seq
    fix.db.get_item("FUELMSG").value = "FULL 48.0 @START"
    fix.db.get_item("FUELCMDACK").value = seq
    _save(win, qtbot, "panel_accepted")
    _press(panel, "close")
    _save(win, qtbot, "ems2_after_full")
    win.close()
