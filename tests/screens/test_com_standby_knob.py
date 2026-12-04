#  SPDX-License-Identifier: GPL-2.0-or-later
"""The knob tunes a COM radio's standby frequency live (TESS6, AER-7228;
Bill's rulings on AER-7241 and AER-7243).

The standby display shows COMSTDFREQd, the radio's report.  Its knob writes
COMSTDFREQSETd (int kHz) on every detent, coalesced to one request per
send interval with the last always sent: outer ring 1 MHz, inner knob one
channel.  The gauge keeps the knob (no edit timeout), and the push writes
"<seq> SWAP" to COMCMDd.  The ``focus`` action (a Tessera tap on STANDBY,
or the com-standby-focus button) gives it the knob.  The tuning rules
themselves are tests/instruments/test_radio_tuning.py's.
"""

from unittest import mock

import pytest
import yaml
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QWidget

from pyefis.instruments import edit_focus
from pyefis.instruments.gauges import radio_tuning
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
def radio(fix, monkeypatch):
    fix.db.define_item("COMSTDFREQ1", "Standby", "float", 118.0, 137.0, "", 50000, "")
    fix.db.define_item("COMSTDFREQSET1", "Standby set", "int", 0, 300000, "", 0, "")
    fix.db.define_item("COMCMD1", "Radio command", "str", None, None, "", 0, "")
    fix.db.get_item("COMSTDFREQ1").value = 122.8
    fix.db.get_item("COMSTDFREQSET1").value = 0
    fix.db.get_item("COMCMD1").value = ""
    for key in ("COMSTDFREQ1", "COMSTDFREQSET1", "COMCMD1"):
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
        fix.db.get_item(key).old = False
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


class _Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def _standby(qtbot, spacing="25", push=True):
    host = _Host()
    g = numeric.NumericDisplay(host)
    g.setDbkey("COMSTDFREQ1")
    g.decimal_places = 3
    g.font_mask = "100.000"
    g.lowRange, g.highRange = 118.0, 137.0
    g.encoder_set_key = "COMSTDFREQSET1"
    g.encoder_set_scale = 1000
    g.encoder_radio_spacing = spacing
    g.encoder_push_command = "COMCMD1" if push else None
    g.touch_edit = True
    g.setupGauge()
    g.setGeometry(0, 0, 160, 60)
    g._radio_clock = clock = _Clock()
    host.instruments[0] = g
    qtbot.addWidget(host)
    host.resize(400, 200)
    host.show()
    qtbot.waitExposed(host)
    return host, g, clock


def _sent(fix, key):
    """Every value sent to the gateway for `key`, in order."""
    return [
        c.args[0].decode().split(";")[1]
        for c in fix.db.queue_out.call_args_list
        if c.args[0].decode().startswith(key + ";")
    ]


def test_focus_by_the_shown_key_or_the_set_key_takes_the_knob(radio, qtbot):
    host, g, _ = _standby(qtbot)
    assert host.encoder_controller.focus_key("COMSTDFREQ1") is True
    assert g.encoder_selected is True
    host.encoder_controller.release_focus()
    assert host.encoder_controller.focus_key("COMSTDFREQSET1") is True


def test_focus_on_another_key_or_without_touch_edit_is_not_taken(radio, qtbot):
    host, g, _ = _standby(qtbot)
    assert host.encoder_controller.focus_key("COMACTFREQ1") is False
    g.touch_edit = False
    assert host.encoder_controller.focus_key("COMSTDFREQ1") is False


def test_every_detent_tunes_live(radio, qtbot):
    """Inner knob one channel, outer ring 1 MHz, each sent as it turns."""
    host, g, clock = _standby(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("COMSTDFREQ1")
    assert _sent(radio, "COMSTDFREQSET1") == []      # focus alone asks nothing
    ctl.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["122825"]
    clock.t += 0.2
    ctl.outer_changed(1)
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "123825"
    clock.t += 0.2
    ctl.outer_changed(-6)                            # 117 wraps to 136
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "136825"
    # The report is never written by the knob.
    assert _sent(radio, "COMSTDFREQ1") == []


def test_a_fast_spin_coalesces_and_the_last_detent_lands(radio, qtbot):
    host, g, clock = _standby(qtbot)
    ctl = host.encoder_controller
    radio.db.get_item("COMSTDFREQ1").value = 122.0
    ctl.focus_key("COMSTDFREQ1")
    for _ in range(20):                  # 20 detents in 0.1 s; the report lags
        ctl.changed(1)
        clock.t += 0.005
    sent = _sent(radio, "COMSTDFREQSET1")
    assert len(sent) == 1                # held back inside the send interval
    clock.t += radio_tuning.SEND_INTERVAL_S
    g._radio_tick()                      # what the gauge's timer runs
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "122500"   # 20 channels on
    assert g._tune_timer.isActive()      # still due: the display's settle


def test_the_display_shows_the_target_then_the_report(radio, qtbot):
    host, g, clock = _standby(qtbot)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(2)
    assert g.valueText.strip() == "122.850"
    clock.t += radio_tuning.SETTLE_S + 0.01
    # The radio refused (its report stayed 122.800): the report wins.
    assert g.valueText.strip() == "122.800"


def test_833_spacing_steps_channel_names(radio, qtbot):
    host, g, clock = _standby(qtbot, spacing="8.33")
    radio.db.get_item("COMSTDFREQ1").value = 118.015
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["118025"]


def test_the_gauge_keeps_the_knob_with_no_timeout(radio, qtbot):
    host, g, clock = _standby(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("COMSTDFREQ1")
    ctl.changed(1)
    assert not host.encoder_timer.isActive()
    host.encoder_timestamp -= 60_000     # a minute with no turn
    ctl.changed(0)                       # what the timeout would run
    assert host.encoder_control is True and g.encoder_selected is True
    # And the push still reaches it.
    ctl.button_changed(True)
    assert _sent(radio, "COMCMD1") == ["1 SWAP"]


def test_the_push_asks_the_radio_to_swap_and_keeps_the_knob(radio, qtbot):
    host, g, clock = _standby(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("COMSTDFREQ1")
    ctl.button_changed(True)
    ctl.button_changed(True)
    assert _sent(radio, "COMCMD1") == ["1 SWAP", "2 SWAP"]
    assert host.encoder_control is True
    assert _sent(radio, "COMSTDFREQSET1") == []      # a push tunes nothing


def test_with_no_push_command_the_push_does_nothing(radio, qtbot):
    host, g, clock = _standby(qtbot, push=False)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.button_changed(True)
    assert _sent(radio, "COMCMD1") == []
    assert host.encoder_control is True


def test_losing_focus_writes_nothing(radio, qtbot):
    host, g, clock = _standby(qtbot)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    before = list(radio.db.queue_out.call_args_list)
    host.encoder_controller.release_focus()
    assert g.encoder_selected is False
    assert radio.db.queue_out.call_args_list == before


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
    assert host.encoder_timer.isActive()           # this one does time out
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


def test_shipped_standby_display_tunes_live_and_swaps_on_push():
    path = "%s/includes/mgl/v16/square-standby-radio-display.yaml" % CONFIG
    with open(path) as f:
        cfg = yaml.safe_load(f)
    opts = next(i["options"] for i in cfg["instruments"]
                if i.get("type") == "numeric_display")
    assert opts["dbkey"] == "COMSTDFREQ{radio_id}"
    assert opts["encoder_set_key"] == "COMSTDFREQSET{radio_id}"
    assert opts["encoder_set_scale"] == 1000
    assert str(opts["encoder_radio_spacing"]) == "25"
    assert opts["encoder_push_command"] == "COMCMD{radio_id}"
    assert opts["encoder_push_verb"] == "SWAP"
    assert opts["touch_edit"] is True
    assert "encoder_num_mask" not in opts
