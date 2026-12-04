#  SPDX-License-Identifier: GPL-2.0-or-later
"""The shipped `8khz` preference reaches the COM standby knob (TESS6,
AER-7228).

The MGL V16 standby display tunes live at 25 kHz (`encoder_radio_spacing:
"25"`).  Its preference block, TEXT5, already carried an `8khz` style for the
old digit entry; the style now also sets the live knob's spacing, so a builder
who turns `8khz` on gets 8.33 kHz channel names on the knob too.
"""

import copy

import yaml

from pyefis.screens.screenbuilder_preferences import apply_preferences

CONFIG = "src/pyefis/config"


def _standby_display():
    with open(CONFIG + "/includes/mgl/v16/square-standby-radio-display.yaml") as f:
        cfg = yaml.safe_load(f)
    return next(i for i in cfg["instruments"] if i.get("type") == "numeric_display")


def _preferences(eight_khz):
    with open(CONFIG + "/preferences.yaml") as f:
        prefs = yaml.safe_load(f)
    prefs["style"]["8khz"] = eight_khz
    return prefs


def test_the_shipped_default_is_25_khz():
    inst = copy.deepcopy(_standby_display())
    apply_preferences(inst, _preferences(False))
    assert str(inst["options"]["encoder_radio_spacing"]) == "25"


def test_the_8khz_preference_makes_the_knob_step_833_channels():
    inst = copy.deepcopy(_standby_display())
    apply_preferences(inst, _preferences(True))
    assert str(inst["options"]["encoder_radio_spacing"]) == "8.33"
