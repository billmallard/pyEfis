"""
An external fuel computer's remaining, FUELREMX, under the stock fuel bars
(FUELC9, billmallard/pyEfis#815).

A Shadin FC-10 writes its integrated remaining to FUELREMX (fix-gateway
FUELC8), not to FUELQT, the "Total" bar's key. The stock fuel bars include
shows it below the bars when the FUEL_COMPUTER preference is on, as the
key's value and nothing else: the display does no fuel arithmetic
(fix-gateway doc/fuel_computer.md section 1, frozen decision (a)).

With the preference off, the default, the screens are what they were.
"""
import copy
import os

import yaml

import pyefis
from pyefis.screens.screenbuilder_config import InstrumentExpander, is_disabled

CONFIG = os.path.join(os.path.dirname(pyefis.__file__), "config")
FUEL_BARS = {"type": "include,includes/bars/vertical/six_wide_preferences_BAR1-6.yaml",
             "row": 70, "column": 155}


def _preferences(**enabled):
    with open(os.path.join(CONFIG, "preferences.yaml")) as f:
        prefs = yaml.safe_load(f)
    prefs["enabled"].update(enabled)
    return prefs


def _expand(prefs):
    expander = InstrumentExpander(CONFIG, prefs, 1, None)
    expander.include_size_calculator = expander.calc_includes
    return [e for e, _r, _s in expander.expand(copy.deepcopy(FUEL_BARS))]


def _readouts(insts):
    return [i for i in insts if i.get("options", {}).get("dbkey") == "FUELREMX"]


def test_the_preference_ships_off():
    assert _preferences()["enabled"]["FUEL_COMPUTER"] is False


def test_off_the_fuel_bars_are_unchanged():
    insts = _expand(_preferences(FUEL_COMPUTER=False))
    assert [i["type"] for i in insts] == ["ganged_vertical_bar_gauge"]
    assert insts[0]["span"] == {"rows": 40, "columns": 45}
    assert not _readouts(insts)


def test_on_a_readout_bound_to_fuelremx_sits_under_the_bars():
    insts = _expand(_preferences(FUEL_COMPUTER=True))
    bars = [i for i in insts if i["type"] == "ganged_vertical_bar_gauge"]
    readouts = _readouts(insts)
    assert len(bars) == 1 and len(readouts) == 1
    readout = readouts[0]
    assert readout["type"] == "numeric_display"
    # Beside the bars, not over them: it starts below the bars' last row and
    # stays inside the include's own 40-row footprint.
    bar_bottom = bars[0]["row"] + bars[0]["span"]["rows"]
    assert readout["row"] >= bar_bottom
    assert readout["row"] + readout["span"]["rows"] <= FUEL_BARS["row"] + 40
    # The key's value as published: no scaling, offset or second key.
    assert set(readout["options"]) <= {"dbkey", "decimal_places", "font_mask",
                                       "units_font_mask",
                                       "show_units"}
    labels = [i for i in insts if i["type"] == "static_text"]
    assert [l["options"]["text"] for l in labels] == ["FC REM:"]
    assert labels[0]["row"] == readout["row"]


def test_a_flag_missing_from_an_older_preferences_file_reads_off():
    """An installed preferences.yaml predating a flag must not break a newer
    include: the readout stays hidden and the stock bars show."""
    prefs = _preferences()
    del prefs["enabled"]["FUEL_COMPUTER"]
    assert is_disabled({"disabled": "FUEL_COMPUTER"}, prefs) is True
    assert is_disabled({"disabled": "not FUEL_COMPUTER"}, prefs) is False
    insts = _expand(prefs)
    assert [i["type"] for i in insts] == ["ganged_vertical_bar_gauge"]
