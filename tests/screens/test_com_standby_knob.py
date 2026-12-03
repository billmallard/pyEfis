#  SPDX-License-Identifier: GPL-2.0-or-later
"""The knob tunes a COM radio's standby frequency (TESS6, AER-7228).

The standby display shows COMSTDFREQd, the radio's report, and its knob
writes COMSTDFREQSETd, the request (int kHz): outer ring MHz, inner knob
kHz, wrapping inside the MHz as a radio's does.  The ``focus`` action (a
Tessera tap on STANDBY, or the com-standby-focus button) gives it the knob.
"""

from unittest import mock

import pytest
import yaml
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QWidget

from pyefis.instruments import edit_focus
from pyefis.instruments.gauges import numeric
from pyefis.screens.screenbuilder_encoder import EncoderController

CONFIG = "src/pyefis/config"


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())


class _Host(QWidget):
    """Stands in for a Screen, as in test_touch_edit_focus."""

    def __init__(self):
        super().__init__()
        self.instruments = {}
        self.encoder_list = []
        self.encoder_list_sorted = []
        self.encoder_current_selection = None
        self.encoder_timeout = 10_000
        self.encoder_timestamp = 0
        self.encoder_control = False
        self.encoder_timer = QTimer(self)
        self.encoder = None
        self.encoder_button = None
        self.encoder_controller = EncoderController(self)

    def encoderChanged(self, value=0):
        self.encoder_controller.changed(value)


@pytest.fixture
def radio(fix):
    fix.db.define_item("COMSTDFREQ1", "Standby", "float", 118.0, 137.0, "", 50000, "")
    fix.db.define_item("COMSTDFREQSET1", "Standby set", "int", 0, 300000, "", 0, "")
    fix.db.get_item("COMSTDFREQ1").value = 122.8
    fix.db.get_item("COMSTDFREQSET1").value = 0
    for key in ("COMSTDFREQ1", "COMSTDFREQSET1"):
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
        fix.db.get_item(key).old = False
    return fix


def _standby(qtbot, fix, wrap=True):
    host = _Host()
    g = numeric.NumericDisplay(host)
    g.setDbkey("COMSTDFREQ1")
    g.decimal_places = 3
    g.lowRange, g.highRange = 118.0, 137.0
    g.clipping = True
    g.encoder_set_key = "COMSTDFREQSET1"
    g.encoder_set_scale = 1000
    g.encoder_multiplier = 0.025
    g.encoder_coarse_multiplier = 40
    g.encoder_wrap_inner = wrap
    g.touch_edit = True
    g.setupGauge()
    g.setGeometry(0, 0, 160, 60)
    host.instruments[0] = g
    qtbot.addWidget(host)
    host.resize(400, 200)
    host.show()
    qtbot.waitExposed(host)
    return host, g


def _writes(fix):
    """Every value sent to the gateway for COMSTDFREQSET1."""
    return [
        c.args[0].decode().split(";")[1]
        for c in fix.db.queue_out.call_args_list
        if c.args[0].decode().startswith("COMSTDFREQSET1;")
    ]


@pytest.fixture
def sent(radio, monkeypatch):
    monkeypatch.setattr(radio.db, "queue_out", mock.Mock())
    return radio


def test_focus_by_the_shown_key_or_the_set_key_takes_the_knob(radio, qtbot):
    host, g = _standby(qtbot, radio)
    assert host.encoder_controller.focus_key("COMSTDFREQ1") is True
    assert g.encoder_selected is True
    host.encoder_controller.release_focus()
    assert host.encoder_controller.focus_key("COMSTDFREQSET1") is True
    assert g.encoder_selected is True


def test_focus_on_another_key_is_not_taken(radio, qtbot):
    host, g = _standby(qtbot, radio)
    assert host.encoder_controller.focus_key("COMACTFREQ1") is False
    assert g.encoder_selected is False


def test_a_gauge_without_touch_edit_does_not_take_focus(radio, qtbot):
    host, g = _standby(qtbot, radio)
    g.touch_edit = False
    assert host.encoder_controller.focus_key("COMSTDFREQ1") is False


def test_outer_ring_is_mhz_inner_knob_is_khz(radio, qtbot):
    host, g = _standby(qtbot, radio)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    ctl = host.encoder_controller
    ctl.outer_changed(1)
    assert g.encoder_set_value == pytest.approx(123.8)
    ctl.changed(2)
    assert g.encoder_set_value == pytest.approx(123.85)
    ctl.outer_changed(-2)
    assert g.encoder_set_value == pytest.approx(121.85)


def test_the_inner_knob_wraps_inside_the_mhz(radio, qtbot):
    host, g = _standby(qtbot, radio)
    radio.db.get_item("COMSTDFREQ1").value = 122.975
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert g.encoder_set_value == pytest.approx(122.0)
    host.encoder_controller.changed(-1)
    assert g.encoder_set_value == pytest.approx(122.975)
    # Many detents stay on the 25 kHz grid.
    host.encoder_controller.changed(40 * 3 + 1)
    assert g.encoder_set_value == pytest.approx(122.0)


def test_without_wrap_the_inner_knob_carries(radio, qtbot):
    host, g = _standby(qtbot, radio, wrap=False)
    radio.db.get_item("COMSTDFREQ1").value = 122.975
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert g.encoder_set_value == pytest.approx(123.0)


def test_the_push_sends_the_request_in_khz(sent, qtbot):
    host, g = _standby(qtbot, sent)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.outer_changed(5)        # 127.800
    host.encoder_controller.changed(2)              # 127.850
    host.encoder_controller.button_changed(True)    # push: accept
    assert g.encoder_selected is False
    assert _writes(sent)[-1] == "127850"
    # The display is the radio's report, not the request.
    assert sent.db.get_item("COMSTDFREQ1").value == pytest.approx(122.8)


def test_a_timeout_sends_nothing(sent, qtbot):
    """Nothing was asked of the radio, so a timeout has nothing to undo;
    writing the start value back would be a request of its own."""
    host, g = _standby(qtbot, sent)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(3)
    g.enc_highlight(False)                          # what the timeout calls
    assert g.encoder_selected is False
    assert _writes(sent) == []


def test_the_same_frequency_twice_is_sent_twice(sent, qtbot):
    host, g = _standby(qtbot, sent)
    for _ in range(2):
        host.encoder_controller.focus_key("COMSTDFREQ1")
        host.encoder_controller.changed(1)
        host.encoder_controller.button_changed(True)
    assert _writes(sent) == ["122825", "122825"]


def test_a_gauge_on_its_own_key_still_reverts_on_a_timeout(fix, qtbot):
    """Unchanged for every other gauge: the knob writes the key shown, and a
    timeout puts the start value back."""
    host = _Host()
    g = numeric.NumericDisplay(host)
    g.setDbkey("NUMOK")
    g.decimal_places = 2
    g.encoder_multiplier = 0.01
    g.encoder_set_real_time = True
    g.touch_edit = True
    g.setupGauge()
    host.instruments[0] = g
    qtbot.addWidget(host)
    host.show()
    qtbot.waitExposed(host)
    start = fix.db.get_item("NUMOK").value
    assert host.encoder_controller.focus_key("NUMOK") is True
    host.encoder_controller.changed(3)
    assert fix.db.get_item("NUMOK").value == pytest.approx(start + 0.03)
    g.enc_highlight(False)
    assert fix.db.get_item("NUMOK").value == pytest.approx(start)


@pytest.mark.parametrize("n", [1, 2])
def test_shipped_focus_buttons_focus_the_standby_frequency(n):
    path = "%s/buttons/com%d-standby-focus.yaml" % (CONFIG, n)
    with open(path) as f:
        cfg = yaml.safe_load(f)
    assert cfg["dbkey"] == "TSBTN{id}5%d" % n
    actions = [a for c in cfg["conditions"] if c["when"] == "CLICKED eq true"
               for a in c["actions"]]
    assert actions == [{"focus": "COMSTDFREQ%d" % n}]


def test_shipped_standby_display_writes_the_set_key():
    path = "%s/includes/mgl/v16/square-standby-radio-display.yaml" % CONFIG
    with open(path) as f:
        cfg = yaml.safe_load(f)
    opts = next(i["options"] for i in cfg["instruments"]
                if i.get("type") == "numeric_display")
    assert opts["dbkey"] == "COMSTDFREQ{radio_id}"
    assert opts["encoder_set_key"] == "COMSTDFREQSET{radio_id}"
    assert opts["encoder_set_scale"] == 1000
    assert opts["encoder_multiplier"] == 0.025
    assert opts["encoder_coarse_multiplier"] == 40
    assert opts["encoder_wrap_inner"] is True
    assert opts["touch_edit"] is True
    assert "encoder_num_mask" not in opts
