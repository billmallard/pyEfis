#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ``nav_radio`` instrument (NAVR3, pyEfis #763).

It reads only the NAVR1 keys (fix-gateway ``doc/nav_radio_keys.md``) for its
``radio_id`` -- ``NAVnFREQ``, ``NAVnSTDFREQ``, ``NAVnID``, ``NAVnTYPE`` --
and writes only ``NAVnSTDFREQSET`` (the knob, int kHz, 50 kHz channels on
108.00-117.95) and ``NAVCMDn`` (``"<seq> SWAP"``, the flip-flop and the
knob's push).  Every frequency, ident and tag is the radio's report, never
the press.  The band rules themselves are test_radio_tuning.py's; here they
are pinned through this instrument.
"""

from unittest import mock

import pytest
from PyQt6.QtCore import Qt

from pyefis.instruments import edit_focus
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments.radio import (ACTIVE_FREQ, IDENT, LAMP_OFF, LAMP_ON,
                                      LAMP_STALE, NAV_TYPE, STANDBY_FREQ,
                                      NavRadio)
from pyefis.screens import screenbuilder_factory as factory

from .test_com_radio import _HOSTS, _Clock, _Host, _all_sent_keys, _sent

NAV_KEYS = {
    # key: (dtype, min, max, tol, value)
    "NAV{}FREQ": ("float", 0.0, 117.95, 200, 114.9),
    "NAV{}STDFREQ": ("float", 0.0, 117.95, 200, 110.3),
    "NAV{}ID": ("str", None, None, 200, "RZS"),
    "NAV{}TYPE": ("float", 0.0, 3.0, 200, 1.0),
    "NAV{}STDFREQSET": ("int", 0, 300000, 0, 0),
    "NAVCMD{}": ("str", None, None, 0, ""),
}
READ = ("NAV{}FREQ", "NAV{}STDFREQ", "NAV{}ID", "NAV{}TYPE")


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    _HOSTS.clear()
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())


def _define(fix, radio_id):
    for pattern, (dtype, lo, hi, tol, value) in NAV_KEYS.items():
        key = pattern.format(radio_id)
        fix.db.define_item(key, key, dtype, lo, hi, "", 50000 if tol else 0, "")
        item = fix.db.get_item(key)
        item.value = value
        item.bad = item.fail = item.old = False


@pytest.fixture
def radio(fix, monkeypatch):
    _define(fix, 1)
    _define(fix, 2)
    fix.db.get_item("NAV2FREQ").value = 109.5
    fix.db.get_item("NAV2STDFREQ").value = 117.95
    fix.db.get_item("NAV2ID").value = "ISBA"
    fix.db.get_item("NAV2TYPE").value = 2.0
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


def _radio(qtbot, radio_id=1, **opts):
    host = _Host()
    w = NavRadio(host)
    w.radio_id = radio_id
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


# --- reads ----------------------------------------------------------------

def test_it_shows_the_radios_report_for_its_radio_id(radio, qtbot):
    _, w, _ = _radio(qtbot)
    assert w.freq_look(ACTIVE_FREQ)[0] == "114.90"
    assert w.freq_look(STANDBY_FREQ)[0] == "110.30"
    assert w.name_look(IDENT)[0] == "RZS"
    assert w.type_look() == ("VOR", LAMP_ON)
    _, w2, _ = _radio(qtbot, radio_id=2)
    assert w2.freq_look(ACTIVE_FREQ)[0] == "109.50"
    assert w2.freq_look(STANDBY_FREQ)[0] == "117.95"
    assert w2.name_look(IDENT)[0] == "ISBA"
    assert w2.type_look() == ("LOC", LAMP_ON)


@pytest.mark.parametrize("value, want", [
    (0.0, ("", None)),          # none or unknown: no tag
    (1.0, ("VOR", LAMP_ON)),
    (2.0, ("LOC", LAMP_ON)),
    (3.0, ("LOC", LAMP_ON)),    # a back course is a localizer, as the HSI
])
def test_the_tag_follows_navtype(radio, qtbot, value, want):
    _, w, _ = _radio(qtbot)
    radio.db.get_item("NAV1TYPE").value = value
    assert w.type_look() == want


def test_a_tune_made_in_the_sim_redraws_from_the_report(radio, qtbot):
    """The instrument follows the report, it holds no copy."""
    _, w, _ = _radio(qtbot)
    radio.db.get_item("NAV1FREQ").value = 108.1
    radio.db.get_item("NAV1ID").value = "IKFO"
    radio.db.get_item("NAV1TYPE").value = 2.0
    assert w.freq_look(ACTIVE_FREQ)[0] == "108.10"
    assert w.name_look(IDENT)[0] == "IKFO"
    assert w.type_look() == ("LOC", LAMP_ON)


def test_it_reads_only_the_navr1_keys_and_its_course(radio, qtbot):
    _, w, _ = _radio(qtbot, radio_id=2)
    assert {b.key for b in w._bindings.values()} == (
        {p.format(2) for p in READ} | {"NAV2CRS"})   # NAVCRS1
    assert w._set_item.key == "NAV2STDFREQSET"
    assert w._cmd_item.key == "NAVCMD2"


# --- the quality looks (IFLAG) --------------------------------------------

@pytest.mark.parametrize("flag", ["fail", "old"])
def test_a_failed_or_old_report_is_removed(radio, qtbot, flag):
    _, w, _ = _radio(qtbot)
    setattr(radio.db.get_item("NAV1FREQ"), flag, True)
    text, color = w.freq_look(ACTIVE_FREQ)
    assert text == "XXX.XX" and color.name() == w.warning_color
    setattr(radio.db.get_item("NAV1ID"), flag, True)
    assert w.name_look(IDENT) == ("", None)
    setattr(radio.db.get_item("NAV1TYPE"), flag, True)
    assert w.type_look() == ("", LAMP_STALE)   # never the last tag


def test_a_bad_report_stays_in_amber(radio, qtbot):
    _, w, _ = _radio(qtbot)
    radio.db.get_item("NAV1STDFREQ").bad = True
    text, color = w.freq_look(STANDBY_FREQ)
    assert text == "110.30" and color.name() == w.caution_color
    radio.db.get_item("NAV1TYPE").bad = True
    assert w.type_look() == ("VOR", LAMP_OFF)


def test_no_station_shows_no_ident(radio, qtbot):
    """NAVnID is empty and bad while no station is received."""
    _, w, _ = _radio(qtbot)
    item = radio.db.get_item("NAV1ID")
    item.value = ""
    item.bad = True
    assert w.name_look(IDENT)[0] == ""


def test_missing_keys_build_and_draw_the_fail_look(fix, qtbot, monkeypatch):
    """A gateway with none of the NAVR1 keys (before NAVR1): the instrument
    builds, every frequency is removed, the tag stale, nothing writable."""
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    host, w, _ = _radio(qtbot, radio_id=1)
    assert w.freq_look(ACTIVE_FREQ)[0] == "XXX.XX"
    assert w.freq_look(STANDBY_FREQ)[0] == "XXX.XX"
    assert w.type_look() == ("", LAMP_STALE)
    assert w.swap() is False
    assert w.enc_selectable() is False
    assert host.encoder_controller.focus_key("NAV1STDFREQ") is False
    w.grab()   # paints without raising
    assert fix.db.queue_out.call_count == 0


@pytest.mark.parametrize("flag", ["none", "fail", "old", "bad"])
def test_every_look_paints(radio, qtbot, flag):
    _, w, _ = _radio(qtbot)
    if flag != "none":
        for pattern in READ:
            setattr(radio.db.get_item(pattern.format(1)), flag, True)
    assert not w.grab().toImage().isNull()


def test_the_tag_draws_only_from_a_vor_or_loc(radio, qtbot):
    _, w, _ = _radio(qtbot)
    with_tag = w.grab().toImage()
    radio.db.get_item("NAV1TYPE").value = 0.0
    w.update()
    assert w.grab().toImage() != with_tag


# --- writes: the flip-flop ------------------------------------------------

def test_the_flip_flop_sends_swap_and_writes_no_frequency(radio, qtbot):
    _, w, _ = _radio(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.swap_rect().center().toPoint())
    assert _sent(radio, "NAVCMD1") == ["1 SWAP"]
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.swap_rect().center().toPoint())
    assert _sent(radio, "NAVCMD1") == ["1 SWAP", "2 SWAP"]
    assert _all_sent_keys(radio) == {"NAVCMD1"}
    assert w.freq_look(ACTIVE_FREQ)[0] == "114.90"
    assert w.freq_look(STANDBY_FREQ)[0] == "110.30"


def test_radio_two_swaps_radio_two(radio, qtbot):
    _, w, _ = _radio(qtbot, radio_id=2)
    w.swap()
    assert _sent(radio, "NAVCMD2") == ["1 SWAP"]
    assert _all_sent_keys(radio) == {"NAVCMD2"}


# --- writes: the knob -----------------------------------------------------

def test_a_touch_on_standby_takes_the_knob(radio, qtbot):
    host, w, _ = _radio(qtbot)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=w.standby_rect().center().toPoint())
    assert host.encoder_controller.focused_instrument() is w
    assert w.focused is True
    assert _all_sent_keys(radio) == set()


def test_focus_by_the_shown_key_or_the_set_key(radio, qtbot):
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    assert ctl.focus_key("NAV1FREQ") is False
    assert ctl.focus_key("NAV1STDFREQ") is True
    ctl.release_focus()
    assert ctl.focus_key("NAV1STDFREQSET") is True
    ctl.release_focus()
    assert ctl.focus_key("COMSTDFREQ1") is False


def test_every_detent_tunes_standby_live_at_50(radio, qtbot):
    host, w, clock = _radio(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("NAV1STDFREQ")
    ctl.changed(1)
    assert _sent(radio, "NAV1STDFREQSET") == ["110350"]
    clock.t += 0.2
    ctl.changed(-2)
    assert _sent(radio, "NAV1STDFREQSET")[-1] == "110250"
    clock.t += 0.2
    ctl.outer_changed(1)
    assert _sent(radio, "NAV1STDFREQSET")[-1] == "111250"
    clock.t += 0.2
    ctl.outer_changed(7)                             # 118 wraps to 108
    assert _sent(radio, "NAV1STDFREQSET")[-1] == "108250"
    assert _all_sent_keys(radio) == {"NAV1STDFREQSET"}


@pytest.mark.parametrize("report, inner, outer, want", [
    (117.95, 1, 0, "117000"),      # the inner knob wraps inside the MHz
    (108.00, -1, 0, "108950"),
    (117.50, 0, 1, "108500"),      # the outer ring wraps at the band edges
    (108.50, 0, -1, "117500"),
    (0.0, 1, 0, "108050"),         # no frequency: from the band's start
])
def test_the_knob_stays_on_the_nav_band(radio, qtbot, report, inner, outer,
                                        want):
    host, w, _ = _radio(qtbot)
    radio.db.get_item("NAV1STDFREQ").value = report
    host.encoder_controller.focus_key("NAV1STDFREQ")
    w.detent(inner=inner, outer=outer)
    assert _sent(radio, "NAV1STDFREQSET") == [want]


def test_every_send_is_a_50_khz_channel_in_the_band(radio, qtbot):
    """A long spin both ways on both rings never asks for a frequency the
    radio would refuse (NAVR1: a 50 kHz channel in 108000-117950)."""
    host, w, clock = _radio(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("NAV1STDFREQ")
    for step in [1] * 25 + [-1] * 60 + [3] * 10:
        ctl.changed(step)
        clock.t += 0.2
    for step in [1] * 12 + [-1] * 25:
        ctl.outer_changed(step)
        clock.t += 0.2
    sent = [int(v) for v in _sent(radio, "NAV1STDFREQSET")]
    assert len(sent) == 132
    assert all(108000 <= k <= 117950 and k % 50 == 0 for k in sent)


def test_the_display_shows_the_target_then_the_report(radio, qtbot):
    host, w, clock = _radio(qtbot)
    host.encoder_controller.focus_key("NAV1STDFREQ")
    host.encoder_controller.changed(2)
    assert w.freq_look(STANDBY_FREQ)[0] == "110.40"
    clock.t += radio_tuning.SETTLE_S + 0.01
    assert w.freq_look(STANDBY_FREQ)[0] == "110.30"


def test_the_push_swaps_and_keeps_the_knob(radio, qtbot):
    host, w, _ = _radio(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("NAV1STDFREQ")
    ctl.button_changed(True)
    assert _sent(radio, "NAVCMD1") == ["1 SWAP"]
    assert ctl.focused_instrument() is w


def test_no_usable_report_means_the_knob_sends_nothing(radio, qtbot):
    host, w, _ = _radio(qtbot)
    radio.db.get_item("NAV1STDFREQ").old = True
    host.encoder_controller.focus_key("NAV1STDFREQ")
    host.encoder_controller.changed(1)
    assert _sent(radio, "NAV1STDFREQSET") == []


# --- the registry ---------------------------------------------------------

def test_the_record_builds_a_nav_radio(radio, qtbot):
    w = factory.create_instrument(None, {"type": "nav_radio"})
    assert isinstance(w, NavRadio)
    assert w.spacing() == radio_tuning.SPACING_50


def test_registry_options_reach_the_widget(radio, qtbot):
    from pyefis.screens.screenbuilder_options import apply_options

    class _S:
        instruments = {}

    _S.instruments[0] = factory.create_instrument(None, {"type": "nav_radio"})
    apply_options(_S, 0, {"type": "nav_radio", "options": {
        "radio_id": 2, "tag_color": "#00ee00", "touch_edit": False}})
    w = _S.instruments[0]
    assert w.radio_id == 2
    assert w.key(STANDBY_FREQ) == "NAV2STDFREQ"
    assert w.key(NAV_TYPE) == "NAV2TYPE"
    assert w.tag_color == "#00ee00"
    assert w.enc_selectable() is False


def test_the_record_carries_no_com_only_option():
    spec = factory.REGISTRY["nav_radio"]
    names = {p.name for p in spec.properties}
    assert not names & {"channel_spacing", "show_volume", "show_squelch",
                        "lamp_color"}
    assert {"radio_id", "touch_edit", "tag_color"} <= names
