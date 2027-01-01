#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ``com_radio`` instrument (TESS6c, pyEfis #750).

It reads only the COM contract (fix-gateway ``database/com_radio.yaml``) for
its ``radio_id`` and writes only ``COMSTDFREQSETd`` (the knob, int kHz) and
``COMCMDd`` (``"<seq> SWAP"``, the flip-flop and the knob's push).  Every
frequency, name and lamp is the radio's report, never the press.  The
tuning rules themselves are tests/instruments/test_radio_tuning.py's; here
they are pinned through this instrument.
"""

from unittest import mock

import pytest
from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtWidgets import QWidget

from pyefis.instruments import edit_focus
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments.radio import (ComRadio, FAIL_TEXT, LAMP_OFF, LAMP_ON,
                                      LAMP_STALE, resolve_spacing)
from pyefis.screens import screenbuilder_factory as factory
from pyefis.screens.screenbuilder_encoder import EncoderController

COM_KEYS = {
    # key: (dtype, min, max, tol, value)
    "COMACTFREQ{}": ("float", 118.0, 137.0, 200, 121.5),
    "COMACTNAME{}": ("str", None, None, 0, "GUARD"),
    "COMSTDFREQ{}": ("float", 118.0, 137.0, 200, 122.8),
    "COMSTDNAME{}": ("str", None, None, 0, "UNICOM"),
    "COMACTTX{}": ("bool", None, None, 300, False),
    "COMACTRX{}": ("bool", None, None, 300, True),
    "COMSTDRX{}": ("bool", None, None, 300, False),
    "COMRXVOL{}": ("float", 0, 12, 300, 6.0),
    "COMSQUELCH{}": ("float", 0, 10, 0, 2.0),
    "COMSTDFREQSET{}": ("int", 0, 300000, 0, 0),
    "COMCMD{}": ("str", None, None, 0, ""),
}


# Every host built in a test, held until its teardown: pytest-qt keeps only
# a weak reference, and a test that unpacks the host into ``_`` would let Qt
# delete it, and the radio with it, in the middle of a paint.
_HOSTS = []


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    _HOSTS.clear()
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())


def _define(fix, radio_id, skip=()):
    for pattern, (dtype, lo, hi, tol, value) in COM_KEYS.items():
        key = pattern.format(radio_id)
        if key in skip:
            continue
        fix.db.define_item(key, key, dtype, lo, hi, "", 50000 if tol else 0, "")
        item = fix.db.get_item(key)
        item.value = value
        item.bad = item.fail = item.old = False


@pytest.fixture
def radio(fix, monkeypatch):
    _define(fix, 1)
    _define(fix, 2)
    fix.db.get_item("COMACTFREQ2").value = 119.1
    fix.db.get_item("COMSTDFREQ2").value = 135.0
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


class _Host(QWidget):
    """Stands in for a Screen, as in test_com_standby_knob."""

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


class _Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def _radio(qtbot, radio_id=1, spacing="auto", pref=False, **opts):
    host = _Host()
    w = ComRadio(host, preference_8khz=pref)
    w.radio_id = radio_id
    w.channel_spacing = spacing
    for k, v in opts.items():
        setattr(w, k, v)
    w.setGeometry(0, 0, 320, 200)
    w._clock = clock = _Clock()
    host.instruments[0] = w
    _HOSTS.append(host)
    qtbot.addWidget(host)
    host.resize(400, 240)
    host.show()
    qtbot.waitExposed(host)
    return host, w, clock


def _sent(fix, key):
    """Every value sent to the gateway for `key`, in order."""
    return [
        c.args[0].decode().split(";")[1]
        for c in fix.db.queue_out.call_args_list
        if c.args[0].decode().startswith(key + ";")
    ]


def _all_sent_keys(fix):
    return {c.args[0].decode().split(";")[0]
            for c in fix.db.queue_out.call_args_list}


# --- reads ----------------------------------------------------------------

def test_it_shows_the_radios_report_for_its_radio_id(radio, qtbot):
    _, w, _ = _radio(qtbot)
    assert w.freq_look("COMACTFREQ")[0] == "121.500"
    assert w.freq_look("COMSTDFREQ")[0] == "122.800"
    assert w.name_look("COMACTNAME")[0] == "GUARD"
    assert w.name_look("COMSTDNAME")[0] == "UNICOM"
    assert w.lamp_state("COMACTTX") == LAMP_OFF
    assert w.lamp_state("COMACTRX") == LAMP_ON
    assert w.lamp_state("COMSTDRX") == LAMP_OFF
    assert w.level_look("COMRXVOL")[0] == "6"
    assert w.level_look("COMSQUELCH")[0] == "2"
    _, w2, _ = _radio(qtbot, radio_id=2)
    assert w2.freq_look("COMACTFREQ")[0] == "119.100"
    assert w2.freq_look("COMSTDFREQ")[0] == "135.000"


def test_a_report_change_redraws_from_the_report(radio, qtbot):
    """A frequency changed in the sim reaches the glass: the instrument
    follows the report, it holds no copy."""
    _, w, _ = _radio(qtbot)
    radio.db.get_item("COMACTFREQ1").value = 118.3
    radio.db.get_item("COMACTTX1").value = True
    assert w.freq_look("COMACTFREQ")[0] == "118.300"
    assert w.lamp_state("COMACTTX") == LAMP_ON


def test_it_reads_only_the_com_contract(radio, qtbot):
    _, w, _ = _radio(qtbot, radio_id=2)
    keys = {b.key for b in w._bindings.values()}
    assert keys == {p.format(2) for p in COM_KEYS
                    if not p.startswith(("COMSTDFREQSET", "COMCMD"))}


# --- the quality looks (IFLAG) --------------------------------------------

@pytest.mark.parametrize("flag", ["fail", "old"])
def test_a_failed_or_old_frequency_is_removed(radio, qtbot, flag):
    _, w, _ = _radio(qtbot)
    setattr(radio.db.get_item("COMACTFREQ1"), flag, True)
    text, color = w.freq_look("COMACTFREQ")
    assert text == FAIL_TEXT and color.name() == w.warning_color
    setattr(radio.db.get_item("COMSTDNAME1"), flag, True)
    assert w.name_look("COMSTDNAME") == ("", None)


def test_a_bad_frequency_stays_in_amber(radio, qtbot):
    _, w, _ = _radio(qtbot)
    radio.db.get_item("COMSTDFREQ1").bad = True
    text, color = w.freq_look("COMSTDFREQ")
    assert text == "122.800" and color.name() == w.caution_color


@pytest.mark.parametrize("flag", ["fail", "old", "bad"])
def test_a_lamp_never_shows_its_last_state_when_not_fresh(radio, qtbot, flag):
    _, w, _ = _radio(qtbot)
    assert w.lamp_state("COMACTRX") == LAMP_ON
    setattr(radio.db.get_item("COMACTRX1"), flag, True)
    assert w.lamp_state("COMACTRX") == LAMP_STALE


def test_missing_keys_build_and_draw_the_fail_look(fix, qtbot, monkeypatch):
    """A gateway with no COM3 keys: the instrument builds, every frequency is
    removed, every lamp stale, and nothing is writable."""
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    host, w, _ = _radio(qtbot, radio_id=3)
    assert w.freq_look("COMACTFREQ")[0] == FAIL_TEXT
    assert w.freq_look("COMSTDFREQ")[0] == FAIL_TEXT
    assert w.lamp_state("COMACTTX") == LAMP_STALE
    assert w.swap() is False
    assert w.enc_selectable() is False
    assert host.encoder_controller.focus_key("COMSTDFREQ3") is False
    w.grab()   # paints without raising
    assert fix.db.queue_out.call_count == 0


# --- writes: the flip-flop ------------------------------------------------

def test_the_flip_flop_sends_swap_and_writes_no_frequency(radio, qtbot):
    _, w, _ = _radio(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.swap_rect().center().toPoint())
    assert _sent(radio, "COMCMD1") == ["1 SWAP"]
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.swap_rect().center().toPoint())
    assert _sent(radio, "COMCMD1") == ["1 SWAP", "2 SWAP"]
    assert _all_sent_keys(radio) == {"COMCMD1"}
    # The display is still the report: nothing swapped locally.
    assert w.freq_look("COMACTFREQ")[0] == "121.500"
    assert w.freq_look("COMSTDFREQ")[0] == "122.800"


def test_radio_two_swaps_radio_two(radio, qtbot):
    _, w, _ = _radio(qtbot, radio_id=2)
    w.swap()
    assert _sent(radio, "COMCMD2") == ["1 SWAP"]
    assert _sent(radio, "COMCMD1") == []


# --- writes: the knob -----------------------------------------------------

def test_a_touch_on_standby_takes_the_knob(radio, qtbot):
    host, w, _ = _radio(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert host.encoder_controller.focused_instrument() is w
    assert w.focused is True
    assert _all_sent_keys(radio) == set()       # a touch asks nothing


def test_focus_by_the_shown_key_or_the_set_key(radio, qtbot):
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    assert ctl.focus_key("COMACTFREQ1") is False
    assert ctl.focus_key("COMSTDFREQ1") is True
    ctl.release_focus()
    assert ctl.focus_key("COMSTDFREQSET1") is True
    ctl.release_focus()
    w.touch_edit = False
    assert ctl.focus_key("COMSTDFREQ1") is False


def test_every_detent_tunes_standby_live_at_25(radio, qtbot):
    host, w, clock = _radio(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("COMSTDFREQ1")
    ctl.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["122825"]
    clock.t += 0.2
    ctl.outer_changed(1)
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "123825"
    clock.t += 0.2
    ctl.outer_changed(-6)                            # 117 wraps to 136
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "136825"
    assert _all_sent_keys(radio) == {"COMSTDFREQSET1"}


def test_833_spacing_steps_channel_names(radio, qtbot):
    host, w, _ = _radio(qtbot, spacing="8.33")
    radio.db.get_item("COMSTDFREQ1").value = 118.015
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["118025"]


def test_the_display_shows_the_target_then_the_report(radio, qtbot):
    host, w, clock = _radio(qtbot)
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(2)
    assert w.freq_look("COMSTDFREQ")[0] == "122.850"
    clock.t += radio_tuning.SETTLE_S + 0.01
    # The radio refused (its report stayed 122.800): the report wins.
    assert w.freq_look("COMSTDFREQ")[0] == "122.800"


def test_a_fast_spin_coalesces_and_the_last_detent_lands(radio, qtbot):
    host, w, clock = _radio(qtbot)
    ctl = host.encoder_controller
    radio.db.get_item("COMSTDFREQ1").value = 122.0
    ctl.focus_key("COMSTDFREQ1")
    for _ in range(20):
        ctl.changed(1)
        clock.t += 0.005
    assert len(_sent(radio, "COMSTDFREQSET1")) == 1
    clock.t += radio_tuning.SEND_INTERVAL_S
    w._tick()                            # what the timer runs
    assert _sent(radio, "COMSTDFREQSET1")[-1] == "122500"


def test_the_push_swaps_and_keeps_the_knob_with_no_timeout(radio, qtbot):
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("COMSTDFREQ1")
    ctl.changed(1)
    assert not host.encoder_timer.isActive()
    host.encoder_timestamp -= 60_000
    ctl.changed(0)                       # what the timeout would run
    assert ctl.focused_instrument() is w
    ctl.button_changed(True)
    assert _sent(radio, "COMCMD1") == ["1 SWAP"]
    assert ctl.focused_instrument() is w


def test_no_usable_report_means_the_knob_sends_nothing(radio, qtbot):
    host, w, _ = _radio(qtbot)
    radio.db.get_item("COMSTDFREQ1").fail = True
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == []


# --- channel spacing and the 8khz preference ------------------------------

@pytest.mark.parametrize("option, pref, want", [
    ("auto", False, radio_tuning.SPACING_25),
    ("auto", True, radio_tuning.SPACING_833),
    ("25", True, radio_tuning.SPACING_25),       # the option wins
    ("8.33", False, radio_tuning.SPACING_833),   # the option wins
    ("", True, radio_tuning.SPACING_833),
    ("garbage", False, radio_tuning.SPACING_25),
])
def test_an_explicit_spacing_wins_and_auto_follows_8khz(option, pref, want):
    assert resolve_spacing(option, pref) == want


def test_auto_follows_the_8khz_preference_on_the_knob(radio, qtbot):
    host, w, _ = _radio(qtbot, spacing="auto", pref=True)
    radio.db.get_item("COMSTDFREQ1").value = 118.015
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["118025"]


def test_an_explicit_25_overrides_an_8khz_panel(radio, qtbot):
    host, w, _ = _radio(qtbot, spacing="25", pref=True)
    radio.db.get_item("COMSTDFREQ1").value = 118.0
    host.encoder_controller.focus_key("COMSTDFREQ1")
    host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["118025"]
    radio.db.queue_out.reset_mock()
    w2_host, w2, _ = _radio(qtbot, spacing="auto", pref=True)
    w2_host.encoder_controller.focus_key("COMSTDFREQ1")
    w2_host.encoder_controller.changed(1)
    assert _sent(radio, "COMSTDFREQSET1") == ["118005"]


class _Prefs:
    def __init__(self, on):
        self.preferences = {"style": {"8khz": on}}


class _Screen(QWidget):
    """A screen whose ``parent`` attribute is the main window, as
    screenbuilder.Screen's is."""

    def __init__(self, on):
        super().__init__()
        self.parent = _Prefs(on)


@pytest.mark.parametrize("on", [False, True])
def test_the_builder_hands_the_8khz_preference_to_the_radio(radio, qtbot, on):
    screen = _Screen(on)
    qtbot.addWidget(screen)
    w = factory.create_instrument(screen, {"type": "com_radio"})
    assert w.preference_8khz is on
    assert w.spacing() == (radio_tuning.SPACING_833 if on
                           else radio_tuning.SPACING_25)


def test_the_builder_without_preferences_is_25(radio, qtbot):
    w = factory.create_instrument(None, {"type": "com_radio"})
    assert w.preference_8khz is False
    assert w.spacing() == radio_tuning.SPACING_25


def test_the_shipped_8khz_preference_is_off():
    import yaml
    with open("src/pyefis/config/preferences.yaml") as f:
        prefs = yaml.safe_load(f)
    assert prefs["style"]["8khz"] is False


# --- options --------------------------------------------------------------

def test_the_volume_row_draws_only_when_asked(radio, qtbot):
    _, w, _ = _radio(qtbot)
    plain = w.grab().toImage()
    w.show_volume = True
    w.update()
    with_row = w.grab().toImage()
    assert plain != with_row


def test_registry_options_reach_the_widget(radio, qtbot):
    from pyefis.screens.screenbuilder_options import apply_options

    class _S:
        instruments = {}

    _S.instruments[0] = factory.create_instrument(None, {"type": "com_radio"})
    apply_options(_S, 0, {"type": "com_radio", "options": {
        "radio_id": 2, "channel_spacing": "8.33", "show_volume": True,
        "show_squelch": True}})
    w = _S.instruments[0]
    assert w.radio_id == 2
    assert w.key("COMSTDFREQSET") == "COMSTDFREQSET2"
    assert w.spacing() == radio_tuning.SPACING_833
    assert w.show_volume is True and w.show_squelch is True


def test_the_flip_flop_keeps_the_knob_on_standby(radio, qtbot):
    """As on a real radio, the knob stays on standby through a flip-flop:
    a press on this radio's flip-flop key is not a press away."""
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert ctl.focused_instrument() is w
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.swap_rect().center().toPoint())
    assert _sent(radio, "COMCMD1") == ["1 SWAP"]
    assert ctl.focused_instrument() is w
    ctl.button_changed(True)             # and the knob's push still swaps
    assert _sent(radio, "COMCMD1") == ["1 SWAP", "2 SWAP"]


def test_a_press_elsewhere_on_the_radio_releases_the_knob(radio, qtbot):
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert ctl.focused_instrument() is w
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.rect().topLeft()
                     + w.rect().center() * 0.05)
    assert ctl.focused_instrument() is None


# --- TOUCHADJ1: a finger held still is not the push (FHA TCH-1 (c)) ---------

@pytest.mark.parametrize("opted_in", [False, True])
def test_a_held_finger_never_swaps(radio, qtbot, monkeypatch, opted_in):
    """A finger resting on the focused standby frequency must not swap it
    onto the active receiver; the flip-flop button is the touch path for
    that. The opted-in run is the control."""
    from pyefis.instruments import touch_adjust
    if opted_in:
        monkeypatch.setattr(ComRadio, "touch_hold_push", True, raising=False)
    host, w, _ = _radio(qtbot)
    pos = w.standby_rect().center().toPoint()
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton, pos=pos)
    assert host.encoder_controller.focused_instrument() is w
    qtbot.mousePress(w, Qt.MouseButton.LeftButton, pos=pos)
    qtbot.wait(touch_adjust.HOLD_MS + 250)
    qtbot.mouseRelease(w, Qt.MouseButton.LeftButton, pos=pos)
    if opted_in:
        assert _sent(radio, "COMCMD1") == ["1 SWAP"]
    else:
        assert _all_sent_keys(radio) == set()
