"""
ADF tuning on the panel (ADF3, CAP-216, billmallard/pyEfis#630).

The ADF1 control head (``includes/radio/adf1.yaml``) is a mode button and a
kHz frequency readout. Roadmap 9.1's ADF block makes ``ADF1FREQ`` kHz,
190.0-1799.5, in 0.5 kHz steps. These tests build the shipped include's
options through the real screen path, on ``ADF1FREQ`` and ``ADF1MODE`` as
fix-gateway's own database defines them, and check:

- the digit entry offers exactly the 0.5 kHz steps from 190.0 to 1799.5,
  nothing below, above or between;
- a full entry writes that frequency to the bus;
- the mode button asks for ANT -> ADF -> BFO -> ANT (ADF from OFF), and its
  text follows ``ADF1MODE``.

The database is ``FIXGW_AHRS_DB`` (set in CI), else ``ahrs.yaml`` in the
``FIX_GATEWAY_SRC`` checkout, as in tests/instruments/hsi/test_source_enums.py.
"""
import os
import pathlib

from unittest import mock

import pytest
import yaml
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

import pyefis.hmi as hmi
from pyefis.instruments import button
from pyefis.screens import screenbuilder_preferences
from pyefis.screens.screenbuilder import Screen

_CONFIG = pathlib.Path(__file__).resolve().parents[2] / "src" / "pyefis" / "config"
_INCLUDE = _CONFIG / "includes" / "radio" / "adf1.yaml"
_MODE_BUTTON = _CONFIG / "buttons" / "adf1-mode.yaml"
_RADIO = _CONFIG / "screens" / "radio.yaml"
_PREFERENCES = _CONFIG / "preferences.yaml"


def _ahrs_path():
    env = os.environ.get("FIXGW_AHRS_DB")
    if env:
        return pathlib.Path(env), True
    root = pathlib.Path(os.environ.get("FIX_GATEWAY_SRC") or "/nonexistent")
    return root / "src" / "fixgw" / "config" / "database" / "ahrs.yaml", False


@pytest.fixture(scope="module")
def adf_keys():
    """``{key: database entry}`` for the ADF block, from fix-gateway."""
    path, required = _ahrs_path()
    if not path.is_file():
        if required:
            pytest.fail(f"FIXGW_AHRS_DB={path} does not exist")
        pytest.skip("set FIX_GATEWAY_SRC to a fix-gateway checkout; CI sets "
                    "FIXGW_AHRS_DB")
    items = yaml.safe_load(path.read_text())["items"]
    return {i["key"]: i for i in items if i.get("key") in ("ADF1FREQ", "ADF1MODE")}


def _define(fix, entry, value):
    fix.db.define_item(entry["key"], entry["description"], entry["type"],
                       entry["min"], entry["max"], entry.get("units", ""),
                       entry["tol"], "")
    fix.db.set_value(entry["key"], value)
    item = fix.db.get_item(entry["key"])
    item.bad = item.fail = item.old = False
    return item


@pytest.fixture
def adf_bus(fix, adf_keys):
    return (_define(fix, adf_keys["ADF1FREQ"], 362.0),
            _define(fix, adf_keys["ADF1MODE"], 2))


@pytest.fixture
def hmi_actions(qapp):
    hmi.initialize({})
    yield


def _include_entry(inst_type):
    insts = yaml.safe_load(_INCLUDE.read_text())["instruments"]
    return next(i for i in insts if i["type"] == inst_type)


class _Parent(QWidget):
    """The interface screenbuilder.Screen needs from its parent."""

    def __init__(self, screen_config):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = str(_CONFIG)
        self.nodeID = 1
        self.screenName = "TEST"
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False,
                      "ghost": False},
            "styles": {}, "gauges": {}, "enabled": {}, "includes": {},
            "buttons": {},
        }

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "TEST"


def _shipped_preferences(**style):
    prefs = yaml.safe_load(_PREFERENCES.read_text())
    prefs["style"].update(style)
    return prefs


def _build(qtbot, inst_type, options, preference=None, preferences=None):
    inst = {"type": inst_type, "row": 0, "column": 0,
            "span": {"rows": 4, "columns": 4}, "options": options}
    if preference:
        inst["preferences"] = preference
    parent = _Parent({
        "layout": {"rows": 10, "columns": 10},
        "instruments": [inst],
        "encoder": None, "encoder_button": None, "encoder_timeout": None,
    })
    if preferences is not None:
        parent.preferences = preferences
    screen = Screen(parent)
    qtbot.addWidget(screen)
    screen.resize(800, 480)
    screen.init_screen()
    return screen.instruments[0]


@pytest.fixture(params=[False, True], ids=["no_confirm", "radio_confirm"])
def freq(request, qtbot, adf_bus, hmi_actions):
    """The shipped box, built through the shipped preferences.yaml with the
    radio_confirm style off and on (#766: it applies to the ADF as to COM)."""
    entry = _include_entry("numeric_display")
    w = _build(qtbot, "numeric_display", dict(entry["options"]),
               preference=entry["preferences"],
               preferences=_shipped_preferences(radio_confirm=request.param))
    assert bool(w.encoder_num_require_confirm) is request.param
    return w


def _entries(node, prefix=""):
    """Every full string the digit entry can produce, from its selector tree."""
    if isinstance(node, list):
        return [prefix + d for d in node]
    out = []
    for d, child in node.items():
        out.extend(_entries(child, prefix + d))
    return out


def _sent(fix):
    out = []
    for call in fix.db.clientthread.sendqueue.put.call_args_list:
        parts = call.args[0].decode().rstrip("\n").split(";")
        if len(parts) == 3:                 # a value write, not a request
            out.append((parts[0], parts[1]))
    return out


# --- the key block this control is written against ---------------------------

def test_the_database_block_is_the_ratified_one(adf_keys):
    """Roadmap 9.1: kHz, 190.0-1799.5; modes 0..3. A change there changes
    what the control may offer, so it fails here first."""
    f, m = adf_keys["ADF1FREQ"], adf_keys["ADF1MODE"]
    assert (f["type"], float(f["min"]), float(f["max"]), f["units"]) == (
        "float", 190.0, 1799.5, "kHz")
    assert (m["type"], int(m["min"]), int(m["max"])) == ("int", 0, 3)


# --- frequency: range and step ------------------------------------------------

def test_the_include_tunes_adf1freq_in_half_khz_steps(freq):
    assert freq.encoder_set_key == "ADF1FREQ"
    assert freq.encoder_multiplier == pytest.approx(0.5)
    assert freq.encoder_num_mask == "0000.0"
    assert freq.encoder_num_enforce_multiplier is True
    assert freq.touch_edit is True
    assert (freq.lowRange, freq.highRange) == (190.0, 1799.5)


def test_digit_entry_offers_every_half_khz_from_190_to_1799_5_and_nothing_else(freq):
    assert freq.enc_select() is True                  # push: digit entry
    got = sorted(float(s) for s in _entries(freq.encoder_num_selectors))
    want = [190.0 + 0.5 * k for k in range(int((1799.5 - 190.0) / 0.5) + 1)]
    assert got == want
    assert got[0] == 190.0 and got[-1] == 1799.5 and len(got) == 3220


def test_the_last_digit_is_only_0_or_5(freq):
    freq.enc_select()
    assert {s[-1] for s in _entries(freq.encoder_num_selectors)} == {"0", "5"}


def _enter(w, text):
    """Push, then at each digit the entry stops on, turn the knob to that
    digit of *text* and push; positions with one choice (the point, a
    forced digit) the widget fills itself. With radio_confirm on, the push
    after the last digit is the confirming one. Then the knob times out,
    which commits the value."""
    assert w.enc_select() is True
    for _ in range(len(text) + 1):
        d = w.encoder_num_digit
        assert text[d] in w.encoder_num_digit_options
        for _turn in range(10):             # one detent moves one choice
            if w.encoder_num_string[d] == text[d]:
                break
            w.enc_changed(1)
        assert w.encoder_num_string[d] == text[d]
        if w.enc_clicked() is False:
            break
    else:
        pytest.fail("the entry never finished")
    assert w.encoder_num_string == text
    w.enc_highlight(False)


@pytest.mark.parametrize("text, khz", [("0209.5", 209.5), ("0190.0", 190.0),
                                       ("1799.5", 1799.5), ("1750.0", 1750.0)])
def test_a_full_entry_writes_that_frequency_to_the_bus(freq, fix, text, khz):
    _enter(freq, text)
    assert fix.db.get_item("ADF1FREQ").value == pytest.approx(khz)
    assert ("ADF1FREQ", str(khz)) in _sent(fix)


@pytest.mark.parametrize("confirm", [False, True])
def test_the_last_digit_commits_only_with_the_confirming_push_under_radio_confirm(
        qtbot, adf_bus, hmi_actions, fix, confirm):
    """Every digit pushed, then the knob times out before any further push:
    without radio_confirm that commits; with it the entry is still waiting
    for the confirming push, so the timeout reverts to the start value."""
    entry = _include_entry("numeric_display")
    w = _build(qtbot, "numeric_display", dict(entry["options"]),
               preference=entry["preferences"],
               preferences=_shipped_preferences(radio_confirm=confirm))
    text = "0209.5"
    assert w.enc_select() is True
    last = None
    for _ in range(len(text)):
        d = w.encoder_num_digit
        for _turn in range(10):
            if w.encoder_num_string[d] == text[d]:
                break
            w.enc_changed(1)
        last = w.enc_clicked()
        if last is False or d == len(text) - 1:
            break
    assert w.encoder_num_string == text
    assert last is confirm              # True: still waiting for the push
    w.enc_highlight(False)              # the knob times out
    want = 362.0 if confirm else 209.5
    assert fix.db.get_item("ADF1FREQ").value == pytest.approx(want)
    assert (("ADF1FREQ", "209.5") in _sent(fix)) is not confirm


def test_the_first_digit_after_0_cannot_start_below_190(freq):
    freq.enc_select()
    tree = freq.encoder_num_selectors
    assert sorted(tree) == ["0", "1"]
    assert sorted(tree["0"]) == ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
    assert sorted(tree["0"]["1"]) == ["9"]               # 019x: 190 and up
    assert sorted(tree["1"]) == ["0", "1", "2", "3", "4", "5", "6", "7"]


# --- the mode button ----------------------------------------------------------

@pytest.fixture
def mode_button(qtbot, fix, adf_bus, hmi_actions):
    """The shipped button, built as tests/instruments/button builds one."""
    fix.db.define_item("TSBTN118", "Touch Button", "bool", None, None, "", 50000, "")
    fix.db.set_value("TSBTN118", False)
    # define_item leaves bad and fail set until the gateway's first read
    # answers; a flagged button cannot act (IFLAG10).
    item = fix.db.get_item("TSBTN118")
    item.bad = item.fail = item.old = False
    parent = QWidget()
    parent.screenName = "TEST"
    parent.parent = mock.Mock()
    parent.parent.nodeID = 1
    w = button.Button(parent, config_file=str(_MODE_BUTTON))
    qtbot.addWidget(parent)
    parent.resize(200, 200)
    parent.show()
    w.resize(100, 80)
    w.show()
    qtbot.waitExposed(w)
    return w


def _press(qtbot, w):
    qtbot.mouseClick(w._button, Qt.MouseButton.LeftButton)


@pytest.mark.parametrize("now, asked", [(0, 2), (1, 2), (2, 3), (3, 1)])
def test_a_press_asks_for_the_next_pilot_mode(mode_button, fix, qtbot, now, asked):
    fix.db.set_value("ADF1MODE", now)
    _press(qtbot, mode_button)
    assert fix.db.get_item("ADF1MODE").value == asked
    assert ("ADF1MODE", str(asked)) in _sent(fix)


def test_the_button_never_asks_for_off(mode_button, fix, qtbot):
    seen = []
    for _ in range(6):
        _press(qtbot, mode_button)
        seen.append(fix.db.get_item("ADF1MODE").value)
    assert seen == [3, 1, 2, 3, 1, 2]


@pytest.mark.parametrize("mode, text", [(0, "OFF"), (1, "ANT"), (2, "ADF"),
                                        (3, "BFO")])
def test_the_text_follows_the_receivers_mode(mode_button, fix, mode, text):
    fix.db.set_value("ADF1MODE", mode)      # the receiver's report, no press
    assert mode_button.getTitle() == text


# --- placement ----------------------------------------------------------------

def test_the_radio_screen_carries_the_adf_head():
    insts = yaml.safe_load(_RADIO.read_text())["RADIO"]["instruments"]
    adf = [i for i in insts if i.get("type") == "include,includes/radio/adf1.yaml"]
    assert len(adf) == 1 and not adf[0].get("disabled")


# --- preferences (billmallard/pyEfis#766) -------------------------------------
#
# The frequency box once named the COM active-frequency preference (TEXT1),
# so the 8khz style turned it into an 8.33 kHz COM channel entry. It now has
# its own, TEXT7: no 8khz style, and the radio-wide radio_confirm style as on
# the COM. These resolve the include through the shipped preferences.yaml, as
# the screen builder does, under every combination of the radio styles.


def _resolved(inst_type, **style):
    prefs = _shipped_preferences(**style)
    entry = yaml.safe_load(yaml.safe_dump(_include_entry(inst_type)))
    screenbuilder_preferences.apply_preferences(entry, prefs)
    return entry["options"]


def test_the_frequency_box_does_not_share_a_com_preference():
    pref = _include_entry("numeric_display").get("preferences")
    gauges = yaml.safe_load(_PREFERENCES.read_text())["gauges"]
    assert pref not in ("TEXT1", "TEXT5")
    assert pref is None or pref in gauges


@pytest.mark.parametrize("eight", [False, True])
@pytest.mark.parametrize("confirm", [False, True])
def test_adf1freq_keeps_half_khz_steps_and_follows_radio_confirm(eight, confirm):
    opts = _resolved("numeric_display", **{"8khz": eight,
                                           "radio_confirm": confirm})
    assert opts["dbkey"] == "ADF1FREQ"
    assert opts["encoder_multiplier"] == pytest.approx(0.5)
    assert opts["encoder_num_enforce_multiplier"] is True
    assert opts["encoder_num_mask"] == "0000.0"
    assert bool(opts.get("encoder_num_require_confirm", False)) is confirm
    assert not opts.get("encoder_num_8khz_channels", False)
    assert "encoder_radio_spacing" not in opts


def test_the_ghost_mask_fits_the_adf_readout():
    opts = _resolved("numeric_display", ghost=True)
    assert len(opts["font_ghost_mask"]) == len(opts["font_mask"]) == 6
    assert opts["font_ghost_mask"].index(".") == opts["font_mask"].index(".")


def test_the_com_active_preference_still_carries_the_radio_styles():
    """The split is ADF-only: a COM box naming TEXT1 keeps both styles."""
    prefs = yaml.safe_load(_PREFERENCES.read_text())
    prefs["style"].update({"8khz": True, "radio_confirm": True})
    entry = {"type": "numeric_display", "preferences": "TEXT1",
             "options": {"encoder_multiplier": 0.025}}
    screenbuilder_preferences.apply_preferences(entry, prefs)
    assert entry["options"]["encoder_num_require_confirm"] is True
    assert entry["options"]["encoder_num_8khz_channels"] is True
    assert entry["options"]["encoder_multiplier"] == pytest.approx(0.008333333333)


def test_the_built_widget_tunes_half_khz_with_every_radio_style_on(qtbot, adf_bus,
                                                                    hmi_actions):
    """Through the real screen path, with the shipped preferences file."""
    entry = _include_entry("numeric_display")
    w = _build(qtbot, "numeric_display", dict(entry["options"]),
               preference=entry["preferences"],
               preferences=_shipped_preferences(**{"8khz": True,
                                                   "radio_confirm": True}))
    assert w.encoder_multiplier == pytest.approx(0.5)
    assert w.encoder_num_require_confirm is True
    assert not w.encoder_num_8khz_channels
