"""
CHT/EGT bar groups sized to the configured cylinder count (CYL2,
billmallard/pyEfis#635).

The stock engine screens drew four CHT and four EGT bars whatever the engine,
so on the shipped six-cylinder config cylinders 5 and 6 had no gauge. A group
with a ``cylinders:`` block now gets one bar per CHT1c/EGT1c key the FIX
database defines. Past six (Bill's ruling, 2026-11-24, AER-6409) it shows the
six hottest plus CHTMAX1 / EGTSPAN1.

The pyavtools.fix mock from conftest.py is used so no FIX server is needed.
"""
import copy
import os

import pytest
import yaml
from PyQt6.QtWidgets import QWidget

import pyefis.hmi as hmi
from pyefis.screens import screenbuilder_cylinders as cyl
from pyefis.screens import screenbuilder_options
from pyefis.screens import screenbuilder_preferences
from pyefis.screens.screenbuilder import Screen


CONFIG_DIR = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "src", "pyefis", "config"))
BARS = os.path.join(CONFIG_DIR, "includes", "bars", "vertical")


def _load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def _prefs():
    return _load(os.path.join(CONFIG_DIR, "preferences.yaml"))


def _stock_group(name):
    """The first group of a shipped cylinder include."""
    inst = _load(os.path.join(BARS, name))["instruments"][0]
    return copy.deepcopy(inst["groups"][0])


@pytest.fixture(autouse=True)
def hmi_actions(qapp):
    hmi.initialize({})
    yield


def _define(fix, key, value, **flags):
    fix.db.define_item(key, key, "float", 0.0, 1000.0, "degC", 50000,
                       "Min,Max,lowWarn,highWarn,lowAlarm,highAlarm")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.bad = flags.get("bad", False)
    item.fail = flags.get("fail", False)
    item.old = flags.get("old", False)
    return item


# -- counting ----------------------------------------------------------------

class _DB:
    def __init__(self, keys):
        self.keys = set(keys)

    def get_item(self, key):
        if key not in self.keys:
            raise KeyError(key)
        return key


def test_count_is_the_run_of_defined_keys():
    assert cyl.configured_cylinders(
        _DB({"CHT11", "CHT12", "CHT13"}), "CHT1{c}") == 3
    # Engine 1 cylinder 12 is CHT112: fix-gateway substitutes e, then c.
    keys = {"CHT1%d" % c for c in range(1, 25)}
    assert cyl.configured_cylinders(_DB(keys), "CHT1{c}") == 24


def test_count_stops_at_the_first_missing_key():
    assert cyl.configured_cylinders(
        _DB({"CHT11", "CHT12", "CHT14"}), "CHT1{c}") == 2
    assert cyl.configured_cylinders(_DB(set()), "CHT1{c}") == 0


# -- expansion ---------------------------------------------------------------

def test_four_cylinders_expand_to_the_old_hand_written_include():
    """At c = 4 the generated group is entry for entry the 4_CHT.yaml /
    4_EGT.yaml group it replaces on the stock screens."""
    prefs = _prefs()
    for new, old in (("cylinders_CHT.yaml", "4_CHT.yaml"),
                     ("cylinders_EGT.yaml", "4_EGT.yaml")):
        group = cyl.expand_group(_stock_group(new), 4, prefs)
        legacy = _load(os.path.join(BARS, old))["instruments"][0]["groups"][0]
        assert group["instruments"] == legacy["instruments"]
        assert "slots" not in group and "hottest" not in group


def test_six_cylinders_add_bars_five_and_six_from_the_template():
    group = cyl.expand_group(_stock_group("cylinders_CHT.yaml"), 6, _prefs())
    entries = group["instruments"]
    assert len(entries) == 6 and "slots" not in group
    assert [e.get("preferences") for e in entries] == [
        "BAR15", "BAR16", "BAR17", "BAR18", "BAR15", "BAR15"]
    assert entries[4]["cylinder"] == {"dbkey": "CHT15", "name": "5"}
    assert entries[5]["cylinder"] == {"dbkey": "CHT16", "name": "6"}
    # CYLINDER_1..4 still switch bars off; 5 and 6 have no switch to name.
    assert [e["options"].get("disabled") for e in entries] == [
        "CYLINDER_1", "CYLINDER_2", "CYLINDER_3", "CYLINDER_4", None, None]


def test_past_the_cap_the_group_gets_six_slots_plus_the_summary():
    group = cyl.expand_group(_stock_group("cylinders_EGT.yaml"), 9, _prefs())
    assert len(group["instruments"]) == 10      # nine cylinders + SPAN
    assert group["hottest"] == 9
    assert group["slots"] == 7
    summary = group["instruments"][-1]["cylinder"]
    assert summary["dbkey"] == "EGTSPAN1" and summary["name"] == "SPAN"
    assert "cylinders" not in group


def test_no_keys_falls_back_to_one_bar_per_preference_block():
    group = cyl.expand_group(_stock_group("cylinders_CHT.yaml"), 0, _prefs())
    assert len(group["instruments"]) == 4


def test_cylinder_key_and_name_win_over_the_template_block():
    """A preferences block wins over ``options``, so the template's CHT11
    would otherwise land on cylinder 5's bar."""
    config = {"type": "vertical_bar_gauge", "preferences": "BAR15",
              "options": {}, "cylinder": {"dbkey": "CHT15", "name": "5"}}
    screenbuilder_preferences.apply_preferences(config, _prefs())
    assert config["options"]["dbkey"] == "CHT15"
    assert config["options"]["name"] == "5"
    assert config["options"]["highlight_key"] == "CHTMAX1"


def test_temperature_difference_scales_without_the_offset():
    """EGT SPAN is a difference: 50 degC of span is 90 degF, not 122."""
    unit = screenbuilder_options.UNIT_SWITCHES["temperature_difference"]
    assert unit[0] == "Temperature"       # switches with the other temps
    assert unit[3](50.0) == pytest.approx(90.0)
    assert unit[4](50.0) == pytest.approx(50.0)


# -- the hottest-six selector ------------------------------------------------

class _Gauge(QWidget):
    def __init__(self, key):
        super().__init__()
        self.dbkey = key
        self.name = key


def _selector(fix, values, cap=3, hysteresis=5.0, flags=None):
    gauges = []
    for n, value in enumerate(values, start=1):
        _define(fix, "CHT1%d" % n, value, **((flags or {}).get(n, {})))
        gauges.append(_Gauge("CHT1%d" % n))
    summary = _Gauge("CHTMAX1")
    sel = cyl.HottestCylinders(gauges, summary, cap, hysteresis, db=fix.db)
    sel.set_slots([(i * 10, 0, 10, 50) for i in range(cap + 1)])
    return sel, gauges, summary


def _visible(gauges):
    return [g.dbkey for g in gauges if not g.isHidden()]


def test_shows_the_hottest_in_cylinder_order(fix, qtbot):
    sel, gauges, summary = _selector(fix, [150, 190, 170, 200, 160])
    assert _visible(gauges) == ["CHT12", "CHT13", "CHT14"]
    assert [g.x() for g in gauges if not g.isHidden()] == [0, 10, 20]
    assert not summary.isHidden() and summary.x() == 30


def test_a_cylinder_takes_a_slot_only_past_the_hysteresis(fix, qtbot):
    sel, gauges, _ = _selector(fix, [150, 190, 170, 200, 160])
    fix.db.set_value("CHT11", 174.0)        # 4 over the coolest shown (170)
    assert _visible(gauges) == ["CHT12", "CHT13", "CHT14"]
    fix.db.set_value("CHT11", 176.0)        # 6 over: takes cylinder 3's slot
    assert _visible(gauges) == ["CHT11", "CHT12", "CHT14"]
    assert [g.x() for g in gauges if not g.isHidden()] == [0, 10, 20]


def test_a_lost_probe_is_shown_not_dropped(fix, qtbot):
    """A failed, bad or old cylinder outranks every good one: its xxx is
    shown instead of the cylinder silently leaving the slots."""
    sel, gauges, _ = _selector(fix, [150, 190, 170, 200, 160])
    fix.db.get_item("CHT15").fail = True
    assert "CHT15" in _visible(gauges)
    sel2, gauges2, _ = _selector(fix, [150, 190, 170, 200, 160],
                                 flags={1: {"old": True}})
    assert "CHT11" in _visible(gauges2)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_a_non_finite_cylinder_is_shown_as_failed(fix, qtbot, bad):
    """NANDISP1: a NaN or inf CHT is a failed value, so it takes a slot
    like a failed probe; on dev a NaN score stopped the swap loop and the
    cylinder stayed off screen."""
    sel, gauges, _ = _selector(fix, [150, 190, 170, 200, 160])
    item = fix.db.get_item("CHT15")
    item._value = bad                       # past the client's clamp
    item.valueChanged[float].emit(bad)
    assert "CHT15" in _visible(gauges)


# -- a whole screen ----------------------------------------------------------

class _Parent(QWidget):
    def __init__(self, screen_config, preferences):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = CONFIG_DIR
        self.nodeID = 1
        self.preferences = preferences

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "TEST"


def _screen(fix, qtbot, c, include="cylinders_CHT.yaml", prefs=None):
    for n in range(1, c + 1):
        _define(fix, "CHT1%d" % n, 150.0 + n)
    _define(fix, "CHTMAX1", 150.0 + c)
    config = {
        "layout": {"rows": 10, "columns": 10},
        "instruments": [{
            "type": "include,includes/bars/vertical/" + include,
            "row": 0, "column": 0, "span": {"rows": 10, "columns": 10}}],
    }
    screen = Screen(_Parent(config, prefs or _prefs()))
    qtbot.addWidget(screen)
    screen.resize(800, 300)
    screen.init_screen()
    return screen


def _bars(screen):
    return [w for w in screen.instruments.values()
            if type(w).__name__ == "VerticalBar"]


def test_screen_with_six_cylinders_draws_six_bars(fix, qtbot):
    screen = _screen(fix, qtbot, 6)
    bars = _bars(screen)
    assert [(b.dbkey, b.name) for b in bars if not b.isHidden()] == [
        ("CHT1%d" % n, str(n)) for n in range(1, 7)]
    assert screen.cylinder_selectors == {}


def test_screen_with_nine_cylinders_draws_the_six_hottest_and_max(fix, qtbot):
    screen = _screen(fix, qtbot, 9)
    shown = [b for b in _bars(screen) if not b.isHidden()]
    assert [b.dbkey for b in shown] == [
        "CHT14", "CHT15", "CHT16", "CHT17", "CHT18", "CHT19", "CHTMAX1"]
    assert shown[-1].name == "MAX"
    xs = [b.x() for b in shown]
    assert xs == sorted(xs) and len(set(xs)) == 7
    # Seven slots across the 800 px group, not ten: the summary sits in the
    # last seventh (x 713 with the 0.2 ratio box), not the seventh tenth.
    assert shown[-1].x() > 650
    # Set up after layout like any other bar: degF, as the stock bars start.
    assert shown[-2].value == pytest.approx(159.0 * 1.8 + 32.0)
    # A cool cylinder that heats up takes a slot, in cylinder order.
    fix.db.set_value("CHT11", 300.0)
    shown = [b.dbkey for b in _bars(screen) if not b.isHidden()]
    assert shown[0] == "CHT11" and "CHT14" not in shown


def test_cylinder_switch_still_hides_a_bar(fix, qtbot):
    prefs = _prefs()
    prefs["enabled"]["CYLINDER_2"] = False
    screen = _screen(fix, qtbot, 9, prefs=prefs)
    _define(fix, "CHT12", 999.0)        # hottest, but switched off
    selector = next(iter(screen.cylinder_selectors.values()))
    selector.update()
    assert "CHT12" not in [b.dbkey for b in _bars(screen) if not b.isHidden()]


@pytest.mark.parametrize("screen_file", [
    "ems.yaml", "ems-portrait.yaml", "ems-left-buttons.yaml"])
def test_stock_engine_screens_use_the_cylinder_groups(screen_file):
    with open(os.path.join(CONFIG_DIR, "screens", screen_file)) as f:
        text = f.read()
    assert "includes/bars/vertical/cylinders_CHT.yaml" in text
    assert "includes/bars/vertical/cylinders_EGT.yaml" in text
    assert "4_CHT.yaml" not in text and "4_EGT.yaml" not in text
