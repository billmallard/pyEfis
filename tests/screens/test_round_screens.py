"""RND1a (CAP-124): the round 480x480 gauge configs.

Each round gauge is its own pyEfis process: a top-level config
(round_att.yaml, round_hsi.yaml, round_eng.yaml) that loads main/round.yaml
and one screen from screens/round/. These tests load each config the way
pyefis.main does, then build its screen at 480x480 and check
that it holds only its own instruments, and that every instrument that does
not draw its own round face sits inside the inscribed circle (the corners are
behind the bezel).
"""
import glob
import math
import os
import sys

import pytest
import yaml
from PyQt6.QtWidgets import QWidget

import pyefis
import pyefis.cfg as cfg
from pyefis.main import add_stock_bindings_layer, merge_dict
from pyefis.screens.screenbuilder import Screen
from pyefis.screens.screenbuilder_config import InstrumentExpander

CONFIG = os.path.join(os.path.dirname(pyefis.__file__), "config")
TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "tools")
SIZE = 480

ROUND = {
    "round_att.yaml": ("ROUND_ATT", {"virtual_vfr", "ap_annunciator"}),
    "round_hsi.yaml": ("ROUND_HSI", {"horizontal_situation_indicator"}),
    "round_eng.yaml": ("ROUND_ENG", {"arc_gauge"}),
}
# Instruments that fill the square and draw their own round face; everything
# else must keep its whole rectangle inside the circle.
FULL_FACE = {"virtual_vfr", "horizontal_situation_indicator"}
# CAP-124, Bill 2026-12-21: never on a round format.
NEVER_ROUND = {"flight_plan", "autopilot_panel"}


def _preferences():
    with open(os.path.join(CONFIG, "preferences.yaml")) as f:
        prefs = yaml.safe_load(f)
    custom = os.path.join(CONFIG, "preferences.yaml.custom")
    if os.path.exists(custom):
        with open(custom) as f:
            merge_dict(prefs, yaml.safe_load(f) or {})
    return prefs


def _load(fname):
    prefs = _preferences()
    config = cfg.from_yaml(os.path.join(CONFIG, fname), preferences=prefs)
    add_stock_bindings_layer(config, CONFIG, prefs)
    return config, prefs


def _expanded_types(screen_config, prefs):
    sizes = InstrumentExpander(CONFIG, prefs, 1, None)
    expander = InstrumentExpander(CONFIG, prefs, 1, sizes.calc_includes)
    types = []
    for inst in screen_config.get("instruments") or []:
        for expanded, _repl, _state in expander.expand(inst):
            types.append(expanded.get("type"))
    return types


class _Parent(QWidget):
    def __init__(self, screen_config, preferences):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = CONFIG
        self.nodeID = 2
        self.preferences = preferences

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "TEST"


@pytest.mark.parametrize("fname", sorted(ROUND))
def test_round_main_config_is_a_480_window_that_writes_nothing(fname):
    config, _prefs = _load(fname)
    name, _types = ROUND[fname]
    main = config["main"]
    assert main["screenFullSize"] is False
    assert (main["screenWidth"], main["screenHeight"]) == (SIZE, SIZE)
    assert main["defaultScreen"] == name
    # The same gateway the main display uses.
    assert (main["FixServer"], main["FixPort"]) == ("127.0.0.1", 3490)
    # The main display plays the tones; a second player doubles them.
    assert main["AuralEnabled"] is False
    # One screen, no menu chrome, and nothing that writes to the bus: no
    # bindings (the stock layer is not pulled in either), no key bindings,
    # no outputs.
    assert list(config["screens"]) == [name]
    for key in ("menu", "databindings", "keybindings", "outputs", "FMS"):
        assert key not in config, key


@pytest.mark.parametrize("fname", sorted(ROUND))
def test_round_screen_builds_at_480_with_only_its_instruments(fname, qtbot):
    sys.path.insert(0, TOOLS)
    try:
        import render_instrument as ri
    finally:
        sys.path.remove(TOOLS)
    ri._setup_fix()  # every key the instruments ask for, defined on demand

    config, prefs = _load(fname)
    name, expected = ROUND[fname]
    sc = config["screens"][name]
    parent = _Parent(sc, prefs)
    qtbot.addWidget(parent)
    parent.resize(SIZE, SIZE)
    screen = Screen(parent)
    # Laid out from the screen's own size, never shown: a shown tree gets
    # paint and hide events during pytest-qt's teardown, and on CI a worker
    # segfaulted in ArcGauge.paintEvent there, after Screen.hideEvent ran
    # on a half-destroyed Screen (pyEfis #953).
    screen.resize(SIZE, SIZE)
    screen.init_screen()

    built = {screen.instrument_config[i]["type"] for i in screen.instruments}
    assert built == expected

    centre = SIZE / 2.0
    for i, widget in screen.instruments.items():
        kind = screen.instrument_config[i]["type"]
        g = widget.geometry()
        assert g.width() > 0 and g.height() > 0, kind
        if kind in FULL_FACE:
            # Fills the face: the square the circle is inscribed in.
            assert (g.x(), g.y()) == (0, 0), kind
            assert min(g.width(), g.height()) == SIZE, kind
            continue
        for x, y in ((g.left(), g.top()), (g.right() + 1, g.top()),
                     (g.left(), g.bottom() + 1), (g.right() + 1, g.bottom() + 1)):
            assert math.hypot(x - centre, y - centre) <= centre, (kind, x, y)


def test_no_round_screen_places_the_flight_plan_or_autopilot_head():
    """CAP-124: the flight plan engine and the autopilot head never take a
    round format. Every file under screens/round/ is checked, through its
    includes, so a later round screen is held to it too."""
    prefs = _preferences()
    files = sorted(glob.glob(os.path.join(CONFIG, "screens", "round", "*.yaml")))
    assert len(files) >= 3, files
    for path in files:
        loaded = cfg.from_yaml(path, bpath=CONFIG, preferences=prefs) or {}
        for sc in loaded.values():
            if isinstance(sc, dict):
                types = set(_expanded_types(sc, prefs))
                assert not types & NEVER_ROUND, (path, types & NEVER_ROUND)
