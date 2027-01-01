"""IFLAG5 (AER-7226, pyEfis #704): a FIX key the gateway does not define
draws the instrument's own fail look instead of losing the screen.

IFLAG1's missing-key renders (``docs/instrument_flag_inventory.md``) found 21
instrument types whose constructor raised ``KeyError`` when one of their keys
was not in the database: on the flight screen the process stopped, on any
other screen the whole screen was dropped (``gui.py``, AER-6106). A gateway
whose ``database.yaml`` lacks one key -- a custom install, an older gateway --
cost a whole screen.

Each type here is built on a real ``screenbuilder.Screen`` twice:

- **missing**: its keys removed from the FIX database, as a gateway that never
  defined them;
- **failed**: the same keys present as bare items (value 0, no aux, the shape a
  missing key's stand-in has), flags clear while the screen is built, then
  ``fail`` set: the widget's existing fail look.

The two grabs must be pixel-identical. That is the guardrail: the missing key
shows the fail look the widget already has, and nothing new. The failed grab
must also differ from the same screen before ``fail`` was set, so a reference
that never drew its fail look cannot pass. ``button`` has no fail look of its
own (IFLAG10), so it is held to "builds, disabled, and cannot act".
"""
import time

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

import pyefis.hmi as hmi
from pyefis.screens.screenbuilder import Screen

# type -> (options, the keys it is built without, size)
CASES = {
    "airspeed_box": ({}, ["IAS", "GS", "TAS"], (200, 120)),
    "airspeed_dial": ({}, ["IAS"], (320, 320)),
    "airspeed_tape": ({}, ["IAS"], (120, 400)),
    "airspeed_trend_tape": ({}, ["IAS"], (60, 400)),
    "altimeter_dial": ({}, ["ALT"], (320, 320)),
    "altimeter_tape": ({}, ["ALT"], (140, 400)),
    "altimeter_trend_tape": ({}, ["VS"], (60, 400)),
    "arc_gauge": ({"dbkey": "NUMOK"}, ["NUMOK"], (320, 320)),
    "atitude_indicator": ({}, ["PITCH", "ROLL", "ALAT", "TAS"], (320, 320)),
    "heading_display": ({}, ["HEAD"], (160, 80)),
    "horizontal_bar_gauge": ({"dbkey": "NUMOK"}, ["NUMOK"], (300, 80)),
    "horizontal_situation_indicator": (
        {}, ["COURSE", "CDI", "GSI", "HEAD"], (320, 320)),
    "listbox": ({"lists": [{"name": "List 1", "file": "list1.yaml"}]},
                ["LAT", "LONG"], (400, 300)),
    "numeric_display": ({"dbkey": "NUMOK"}, ["NUMOK"], (200, 80)),
    "turn_coordinator": ({}, ["ROT", "ALAT"], (320, 320)),
    "value_text": ({"dbkey": "NUMOK"}, ["NUMOK"], (200, 80)),
    "vertical_bar_gauge": ({"dbkey": "NUMOK"}, ["NUMOK"], (80, 300)),
    "virtual_vfr": ({}, ["PITCH", "ROLL", "ALAT", "TAS"], (320, 320)),
    "vsi_dial": ({}, ["VS"], (320, 320)),
    "vsi_pfd": ({}, ["VS"], (80, 400)),
}


# A missing IAS has no V-speeds, so the dial draws no bands (a bare IAS would
# take the unset defaults, a caution arc round the whole dial). Its reference
# is the failed dial with its bands off: the fail look less the bands.
REFERENCE_BANDS_OFF = {"airspeed_dial"}

# IFLAG1: the trend tape draws no bar from a constant value, so a failed one
# renders the same as a healthy one at 0 (its fail removes a bar not drawn).
NO_STATIC_FAIL_CUE = {"airspeed_trend_tape"}


@pytest.fixture(autouse=True)
def hmi_actions():
    hmi.initialize({})
    yield


class _Parent(QWidget):
    """The interface screenbuilder.Screen needs from its parent."""

    def __init__(self, screen_config):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = "tests/data/listbox/"
        self.nodeID = 1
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


def _items(fix):
    return fix.db._Database__items


def _remove(fix, keys):
    for key in keys:
        _items(fix).pop(key, None)


def _bare(fix, keys):
    """Each key as a fresh item (value 0, no aux), flags clear."""
    _remove(fix, keys)
    for key in keys:
        item = fix.db.get_item(key, True)
        item.bad = False
        item.fail = False


def _settle():
    app = QApplication.instance()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.01)


def _build(qtbot, type_, options, size):
    instrument = {"type": type_, "row": 0, "column": 0,
                  "span": {"rows": 10, "columns": 10}}
    if options:
        instrument["options"] = dict(options)
    parent = _Parent({
        "layout": {"rows": 10, "columns": 10},
        "instruments": [instrument],
        "encoder": None, "encoder_button": None, "encoder_timeout": None,
    })
    qtbot.addWidget(parent)
    # pytest-qt holds its widgets weakly, and the parent and its Screen refer
    # to each other, so a closed screen is a garbage cycle the collector frees
    # at any allocation: once from inside its own gauge's flag slot, which
    # then drew on a deleted widget (CIFLAKE2, pyEfis #1024). Hold every
    # screen until the test ends; pytest-qt's teardown deletes them.
    qtbot.__dict__.setdefault("_held_screens", []).append(parent)
    screen = Screen(parent)
    screen.screenName = "TEST"
    parent.resize(*size)
    screen.resize(*size)
    screen.init_screen()
    # Shown, as on the glass: a hidden widget gets no resizeEvent, and some
    # connect their flag signals there.
    parent.show()
    screen.show()
    qtbot.waitExposed(parent)
    _settle()
    assert all(w.isVisible() for w in screen.instruments.values())
    return screen


def _pixels(screen):
    image = screen.grab().toImage()
    return image.size(), bytes(image.constBits().asarray(image.sizeInBytes()))


def _differing(a, b):
    """The number of 4-byte pixels that differ (both grabs are ARGB32)."""
    assert a[0] == b[0], (a[0], b[0])
    return sum(a[1][i:i + 4] != b[1][i:i + 4] for i in range(0, len(a[1]), 4))


def _a_missing_key_draws_the_fail_look(type_, fix, qtbot, caplog):
    options, keys, size = CASES[type_]

    _bare(fix, keys)
    failed = _build(qtbot, type_, options, size)
    if type_ in REFERENCE_BANDS_OFF:
        failed.instruments[0].draw_bands = False
    healthy = _pixels(failed)
    for key in keys:
        fix.db.get_item(key).fail = True
    _settle()
    want = _pixels(failed)
    failed.parent.close()  # Screen keeps its parent as an attribute
    if type_ not in NO_STATIC_FAIL_CUE:
        # The reference is only a fail look if failing changed the render.
        assert _differing(want, healthy) > 0, f"{type_}: no fail look drawn"

    _remove(fix, keys)
    missing = _build(qtbot, type_, options, size)
    assert missing.instruments, "the instrument was not built"
    got = _pixels(missing)

    # Counted, not compared in the assert: pytest's diff of two whole images
    # runs for minutes.
    differing = _differing(got, want)
    assert differing == 0, (
        f"{type_}: the missing-key look is not the fail look "
        f"({differing} pixels differ)")
    # A missing key is named in the log, so an install can find it.
    assert any(k in caplog.text for k in keys), caplog.text



# numeric_display is the PFD's numeric VS readout, so its case cites
# VSI-ANN-002 and runs apart from the other types.
VS_READOUT = "numeric_display"


@pytest.mark.parametrize("type_", sorted(set(CASES) - {VS_READOUT}))
def test_a_missing_key_draws_the_fail_look(type_, fix, qtbot, caplog):
    _a_missing_key_draws_the_fail_look(type_, fix, qtbot, caplog)


def test_vs_readout_on_a_missing_key_draws_the_fail_look(fix, qtbot, caplog):
    """VSI-TC-010 | VSI-ANN-002 | The numeric VS readout built on a key the
    database does not define shows the fail look, and the log names the key."""
    _a_missing_key_draws_the_fail_look(VS_READOUT, fix, qtbot, caplog)


def test_a_button_on_a_missing_key_builds_and_cannot_act(fix, qtbot, caplog):
    """A button has no fail look of its own (it ignores its key's flags,
    IFLAG10). With its key undefined it still builds, so the screen around it
    survives, and is disabled, so a press cannot appear to do something."""
    _remove(fix, ["TSBTN112"])
    screen = _build(qtbot, "button", {
        "dbkey": "TSBTN{id}12", "text": "TEST", "type": "toggle"}, (200, 80))
    button = screen.instruments[0]
    assert not button._button.isEnabled()
    button._button.click()
    button.buttonToggled()
    assert button._dbkey.value is False
    assert not button._button.isChecked()
    with pytest.raises(KeyError):
        fix.db.get_item("TSBTN112")
    assert "TSBTN112" in caplog.text
