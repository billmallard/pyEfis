#  SPDX-License-Identifier: GPL-2.0-or-later
"""A gauges slot missing from an edited preferences.yaml falls back to the
shipped slot, and says so (pyEfis#867, AER-8176).

An edited preferences.yaml is kept on upgrade, the new one written beside it
as .dist, so it lacks any slot added since. The ADF frequency box names TEXT7,
added for #766: without the fallback it silently lost radio_confirm while the
COM boxes kept it.
"""

import copy
import logging

import pytest
import yaml

from pyefis.screens import screenbuilder_preferences as prefs_mod
from pyefis.screens.screenbuilder_preferences import apply_preferences

CONFIG = "src/pyefis/config"


@pytest.fixture(autouse=True)
def _fresh_warnings():
    prefs_mod._warn_missing_slot.cache_clear()
    yield
    prefs_mod._warn_missing_slot.cache_clear()


def _adf_freq_box():
    with open(CONFIG + "/includes/radio/adf1.yaml") as f:
        cfg = yaml.safe_load(f)
    return next(i for i in cfg["instruments"] if i.get("preferences") == "TEXT7")


def _preferences(drop=None):
    with open(CONFIG + "/preferences.yaml") as f:
        prefs = yaml.safe_load(f)
    prefs["style"]["radio_confirm"] = True
    if drop:
        del prefs["gauges"][drop]
    return prefs


def test_an_install_with_the_slot_gets_radio_confirm():
    inst = copy.deepcopy(_adf_freq_box())
    apply_preferences(inst, _preferences())
    assert inst["options"]["encoder_num_require_confirm"] is True


def test_an_edited_file_without_the_slot_falls_back_to_the_shipped_one(caplog):
    inst = copy.deepcopy(_adf_freq_box())
    with caplog.at_level(logging.WARNING, logger=prefs_mod.__name__):
        apply_preferences(inst, _preferences(drop="TEXT7"))
    assert inst["options"]["encoder_num_require_confirm"] is True
    assert "has no gauges slot TEXT7" in caplog.text


def test_the_fallback_still_honours_the_installs_style_switches():
    inst = copy.deepcopy(_adf_freq_box())
    prefs = _preferences(drop="TEXT7")
    prefs["style"]["radio_confirm"] = False
    apply_preferences(inst, prefs)
    assert "encoder_num_require_confirm" not in inst.get("options", {})


def test_the_installs_own_slot_wins_over_the_shipped_one():
    inst = copy.deepcopy(_adf_freq_box())
    prefs = _preferences()
    prefs["gauges"]["TEXT7"] = {}
    apply_preferences(inst, prefs)
    assert "encoder_num_require_confirm" not in inst.get("options", {})


def test_an_empty_slot_clears_the_shipped_one():
    # `TEXT7:` with nothing under it loads as None.
    inst = copy.deepcopy(_adf_freq_box())
    prefs = _preferences()
    prefs["gauges"]["TEXT7"] = None
    apply_preferences(inst, prefs)
    assert "encoder_num_require_confirm" not in inst.get("options", {})


def test_a_slot_nobody_defines_is_logged_once(caplog):
    prefs = _preferences()
    with caplog.at_level(logging.WARNING, logger=prefs_mod.__name__):
        for _ in range(3):
            apply_preferences({"type": "numeric_display",
                               "preferences": "NOSUCHSLOT9"}, prefs)
    hits = [r for r in caplog.records
            if "preferences slot NOSUCHSLOT9" in r.getMessage()]
    assert len(hits) == 1
