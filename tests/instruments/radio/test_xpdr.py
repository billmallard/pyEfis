#  SPDX-License-Identifier: GPL-2.0-or-later
"""The ``xpdr`` instrument (XPDR3, pyEfis #919).

It reads only the XPDR1 keys (fix-gateway ``doc/transponder_keys.md``) and
writes only ``XPDRCMD`` (``"<seq> CODE dddd"``, ``VFR``, ``MODE ...``,
``IDENT``).  Every code, mode and lamp is the transponder's report; a code
being entered is the head's own edit state (fix-gateway
``doc/transponder_control_spec.md`` sections 5.2-5.4 and 11).
"""

from unittest import mock

import pytest
from PyQt6.QtCore import Qt

from pyefis.instruments import edit_focus
from pyefis.instruments.radio import LAMP_OFF, LAMP_ON, LAMP_STALE
from pyefis.instruments.radio import xpdr
from pyefis.instruments.radio.xpdr import CodeEntry, Transponder
from pyefis.screens import screenbuilder_factory as factory

from .test_com_radio import _HOSTS, _Clock, _Host, _all_sent_keys, _sent

XPDR_KEYS = {
    # key: (dtype, min, max, tol, value)
    "XPDRCODE": ("int", 0, 7777, 200, 1200),
    "XPDRMODE": ("int", 0, 5, 200, 3),
    "XPDRREPLY": ("bool", None, None, 200, True),
    "XPDRIDENT": ("bool", None, None, 200, False),
    "XPDRALT": ("int", -1000, 126700, 200, 4500),
    "XPDRADSB": ("bool", None, None, 200, True),
    "XPDRFLTID": ("str", None, None, 200, "N827MP"),
    "XPDRSPECIAL": ("int", 0, 4, 200, 0),
    "XPDRCMD": ("str", None, None, 0, ""),
}
READ = ("XPDRCODE", "XPDRMODE", "XPDRREPLY", "XPDRIDENT", "XPDRALT",
        "XPDRADSB", "XPDRFLTID", "XPDRSPECIAL")


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    _HOSTS.clear()
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())


def _define(fix, skip=()):
    for key, (dtype, lo, hi, tol, value) in XPDR_KEYS.items():
        if key in skip:
            continue
        fix.db.define_item(key, key, dtype, lo, hi, "", 50000 if tol else 0, "")
        item = fix.db.get_item(key)
        item.value = value
        item.bad = item.fail = item.old = False


@pytest.fixture
def box(fix, monkeypatch):
    _define(fix)
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    return fix


def _xpdr(qtbot, **opts):
    host = _Host()
    w = Transponder(host)
    for k, v in opts.items():
        setattr(w, k, v)
    w.setGeometry(0, 0, 400, 240)
    w._clock = clock = _Clock()
    host.instruments[0] = w
    _HOSTS.append(host)
    qtbot.addWidget(host)
    host.resize(440, 280)
    host.show()
    qtbot.waitExposed(host)
    return host, w, clock


def _click(qtbot, w, rect):
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton,
                     pos=rect.center().toPoint())


def _key(w, label):
    return dict(w.key_rects())[label]


def _type(qtbot, w, digits):
    for d in digits:
        _click(qtbot, w, _key(w, d))


def _report(fix, code):
    fix.db.get_item("XPDRCODE").value = code


# --- reads ----------------------------------------------------------------

def test_it_shows_the_transponders_report(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    text, color, cursor = w.code_look()
    assert (text, color.name(), cursor) == ("1200", w.active_color, None)
    assert w.mode_look()[0] == "ALT"
    assert w.lamp_state("XPDRREPLY") == LAMP_ON
    assert w.lamp_state("XPDRADSB") == LAMP_ON
    assert w.altitude_text()[0] == "PA 4500"
    assert w.flight_id_text()[0] == "N827MP"
    assert w.special_look() == ("", None)


def test_it_reads_only_the_xpdr1_keys(box, qtbot):
    """PALT is never bound: the altitude shown is the box's own report."""
    _, w, _ = _xpdr(qtbot)
    assert {b.key for b in w._bindings.values()} == set(READ)
    assert w._cmd_item.key == "XPDRCMD"


@pytest.mark.parametrize("value, name", sorted(xpdr.MODES.items()))
def test_the_mode_follows_xpdrmode(box, qtbot, value, name):
    _, w, _ = _xpdr(qtbot)
    box.db.get_item("XPDRMODE").value = value
    assert w.mode_look()[0] == name
    for key in xpdr.MODE_KEYS:
        assert w.key_state(key) == (LAMP_ON if key == name else LAMP_OFF)


def test_the_ident_key_lights_from_xpdrident_not_the_press(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, _key(w, "IDENT"))
    assert w.key_state("IDENT") == LAMP_OFF     # asked, not yet reported
    box.db.get_item("XPDRIDENT").value = True
    assert w.key_state("IDENT") == LAMP_ON


def test_a_code_set_in_the_sim_redraws_from_the_report(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    _report(box, 4521)
    assert w.code_look()[0] == "4521"


# --- special codes (spec 5.3) ---------------------------------------------

@pytest.mark.parametrize("code, series, word, warn", [
    (7500, 1, "HIJACK", True),
    (7600, 2, "RADIO", True),
    (7700, 3, "EMERG", True),
    (7777, 4, "RESERVED", False),
])
def test_a_special_code_is_annunciated_from_xpdrspecial(box, qtbot, code,
                                                        series, word, warn):
    _, w, _ = _xpdr(qtbot)
    _report(box, code)
    box.db.get_item("XPDRSPECIAL").value = series
    text, color, _ = w.code_look()
    want = w.warning_color if warn else w.caution_color
    assert text == "%04d" % code and color.name() == want
    assert w.special_look() == (word, LAMP_ON)


def test_the_head_annunciates_the_key_and_never_reads_the_code(box, qtbot):
    """Roadmap section 9's governing rule: the series is compute's, so a
    code of 7700 with XPDRSPECIAL 0 shows no word and no warning colour."""
    _, w, _ = _xpdr(qtbot)
    _report(box, 7700)
    text, color, _ = w.code_look()
    assert color.name() == w.active_color
    assert w.special_look() == ("", None)


@pytest.mark.parametrize("flag", ["fail", "old", "bad"])
def test_a_stale_special_is_neither_emergency_nor_none(box, qtbot, flag):
    _, w, _ = _xpdr(qtbot)
    _report(box, 7700)
    item = box.db.get_item("XPDRSPECIAL")
    item.value = 3
    setattr(item, flag, True)
    assert w.special_look() == ("", LAMP_STALE)
    assert w.code_look()[1].name() == w.active_color


def test_a_missing_special_key_draws_the_stale_tile(fix, monkeypatch, qtbot):
    _define(fix, skip=("XPDRSPECIAL",))
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    _, w, _ = _xpdr(qtbot)
    assert w.special_look() == ("", LAMP_STALE)


# --- the quality looks (IFLAG) --------------------------------------------

@pytest.mark.parametrize("flag", ["fail", "old"])
def test_a_failed_or_old_code_is_removed(box, qtbot, flag):
    _, w, _ = _xpdr(qtbot)
    setattr(box.db.get_item("XPDRCODE"), flag, True)
    text, color, _ = w.code_look()
    assert text == "XXXX" and color.name() == w.warning_color


def test_a_bad_code_stays_in_amber(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    box.db.get_item("XPDRCODE").bad = True
    text, color, _ = w.code_look()
    assert text == "1200" and color.name() == w.caution_color


@pytest.mark.parametrize("flag", ["fail", "old"])
def test_a_failed_or_old_mode_is_removed_and_lights_no_key(box, qtbot, flag):
    _, w, _ = _xpdr(qtbot)
    setattr(box.db.get_item("XPDRMODE"), flag, True)
    text, color = w.mode_look()
    assert text == "XXX" and color.name() == w.warning_color
    assert {w.key_state(k) for k in xpdr.MODE_KEYS} == {LAMP_STALE}


@pytest.mark.parametrize("flag", ["fail", "old", "bad"])
def test_a_lamp_never_shows_its_last_state(box, qtbot, flag):
    _, w, _ = _xpdr(qtbot)
    for key in ("XPDRREPLY", "XPDRADSB", "XPDRIDENT"):
        setattr(box.db.get_item(key), flag, True)
    assert w.lamp_state("XPDRREPLY") == LAMP_STALE
    assert w.lamp_state("XPDRADSB") == LAMP_STALE
    assert w.key_state("IDENT") == LAMP_STALE


def test_no_altitude_writer_shows_nothing(box, qtbot):
    """The X-Plane bench: XPDRALT has no writer and goes old by its tol. The
    head shows nothing for it, never PALT."""
    box.db.define_item("PALT", "PALT", "float", -1000, 60000, "ft", 50000, "")
    box.db.get_item("PALT").value = 4480.0
    _, w, _ = _xpdr(qtbot)
    box.db.get_item("XPDRALT").old = True
    assert w.altitude_text() == ("", None)


@pytest.mark.parametrize("flag", ["fail", "old"])
def test_a_failed_or_old_flight_id_is_blank(box, qtbot, flag):
    _, w, _ = _xpdr(qtbot)
    setattr(box.db.get_item("XPDRFLTID"), flag, True)
    assert w.flight_id_text() == ("", None)


def test_the_stale_looks_paint_differently_from_the_report(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    fresh = w.grab().toImage()
    for key in READ:
        box.db.get_item(key).old = True
    w.update()
    assert w.grab().toImage() != fresh


def test_no_command_key_greys_the_keys_and_sends_nothing(fix, monkeypatch,
                                                         qtbot):
    _define(fix, skip=("XPDRCMD",))
    monkeypatch.setattr(fix.db, "queue_out", mock.Mock())
    _, w, _ = _xpdr(qtbot)
    assert w.code_editable() is False
    _click(qtbot, w, _key(w, "IDENT"))
    _click(qtbot, w, w.code_rect())
    assert w.keypad_open is False
    assert _all_sent_keys(fix) == set()


# --- entering a code (spec 5.2) -------------------------------------------

def test_a_touch_on_the_code_opens_the_keypad_and_asks_nothing(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    assert w.keypad_open is True
    assert [k for k, _ in w.key_rects()] == [
        "0", "1", "2", "3", "4", "5", "6", "7", "CLR", "BKSP"]
    assert host.encoder_controller.focused_instrument() is w
    assert _all_sent_keys(box) == set()


def test_entry_sends_one_code_on_the_fourth_digit(box, qtbot):
    """AIM 4-1-20.e.1: a code is sent whole, never digit by digit, so a
    routine change never passes through 7500, 7600 or 7700."""
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "770")
    assert _all_sent_keys(box) == set()
    assert w.code_look()[0] == "770-"
    _type(qtbot, w, "0")
    assert _sent(box, "XPDRCMD") == ["1 CODE 7700"]
    assert w.keypad_open is False


def test_a_special_code_is_never_refused(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    for code in ("7500", "7600", "7700", "7777"):
        _click(qtbot, w, w.code_rect())
        _type(qtbot, w, code)
    assert _sent(box, "XPDRCMD") == ["1 CODE 7500", "2 CODE 7600",
                                     "3 CODE 7700", "4 CODE 7777"]


def test_the_pending_code_is_drawn_in_the_edit_colour(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "45")
    text, color, _ = w.code_look()
    assert text == "45--" and color.name() == w.edit_color


def test_the_sent_code_yields_to_the_report(box, qtbot):
    _, w, clock = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "4521")
    text, color, _ = w.code_look()
    assert text == "4521" and color.name() == w.edit_color
    _report(box, 4521)                       # the transponder took it
    text, color, _ = w.code_look()
    assert text == "4521" and color.name() == w.active_color


def test_a_refused_code_shows_the_old_report_after_the_settle(box, qtbot):
    _, w, clock = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "4521")
    clock.t += xpdr.SETTLE_S - 0.1
    assert w.code_look()[0] == "4521"
    clock.t += 0.2                           # never reported: the report wins
    text, color, _ = w.code_look()
    assert text == "1200" and color.name() == w.active_color


def test_clear_and_backspace_edit_the_pending_code(box, qtbot):
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "12")
    _click(qtbot, w, _key(w, "BKSP"))
    assert w.code_look()[0] == "1---"
    _click(qtbot, w, _key(w, "CLR"))
    assert w.code_look()[0] == "1200"        # nothing pending: the report
    assert w.keypad_open is True
    _click(qtbot, w, _key(w, "CLR"))         # CLR on nothing closes
    assert w.keypad_open is False
    assert _all_sent_keys(box) == set()


def test_ten_seconds_without_a_digit_drops_the_pending_code(box, qtbot):
    host, w, clock = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "77")
    clock.t += xpdr.ENTRY_TIMEOUT_S - 0.1
    w._tick()
    assert w.code_look()[0] == "77--"
    clock.t += 0.2
    w._tick()
    assert w.keypad_open is False
    assert w.code_look()[0] == "1200"
    assert host.encoder_controller.focused_instrument() is None
    assert _all_sent_keys(box) == set()


def test_a_touch_elsewhere_drops_the_pending_code(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "77")
    assert host.encoder_controller.focused_instrument() is w
    host.encoder_controller.release_focus()
    assert w.keypad_open is False
    assert w.code_look()[0] == "1200"


def test_leaving_the_page_drops_the_pending_code(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    _type(qtbot, w, "77")
    host.hide()
    assert w.keypad_open is False
    assert w.entry.editing() is False


def test_a_keypad_press_keeps_the_knob(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    pos = w.mapToGlobal(_key(w, "5").center().toPoint())
    assert w.edit_focus_hit(pos.toPointF()) is True


# --- the knob -------------------------------------------------------------

def test_the_knob_edits_the_digits_and_the_push_sends(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    ctl = host.encoder_controller
    w.enc_has_outer = True
    assert ctl.focus_key("XPDRCODE") is True
    ctl.changed(6)                           # 1 -> 7
    ctl.outer_changed(1)
    ctl.changed(7)                           # 2 -> 9, wraps to 1
    assert w.code_look()[:3:2] == ("7100", 1)
    ctl.changed(-2)                          # 1 -> -1, wraps to 7
    assert w.code_look()[:3:2] == ("7700", 1)
    assert _all_sent_keys(box) == set()
    ctl.button_changed(True)
    assert _sent(box, "XPDRCMD") == ["1 CODE 7700"]
    assert ctl.focused_instrument() is None


def test_one_knob_pushes_step_through_the_digits(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    ctl = host.encoder_controller
    ctl.focus_key("XPDRCODE")
    ctl.changed(1)                           # 2200
    for _ in range(3):
        ctl.button_changed(True)             # to digits 2, 3, 4
    assert _all_sent_keys(box) == set()
    ctl.button_changed(True)
    assert _sent(box, "XPDRCMD") == ["1 CODE 2200"]


def test_the_knob_seeds_0000_with_no_usable_report(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    box.db.get_item("XPDRCODE").fail = True
    host.encoder_controller.focus_key("XPDRCODE")
    host.encoder_controller.changed(1)
    assert w.code_look()[0] == "1000"


def test_a_push_with_nothing_turned_sends_nothing(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    w.enc_has_outer = True
    host.encoder_controller.focus_key("XPDRCODE")
    host.encoder_controller.button_changed(True)
    assert _all_sent_keys(box) == set()


def _walk_push(host):
    """A knob walk onto the code and a push, as on a screen."""
    host.encoder_list_sorted = [0]
    host.encoder_current_selection = 0
    ctl = host.encoder_controller
    ctl.changed(1)                           # the walk highlights the code
    ctl.button_changed(True)                 # the push takes the knob
    return ctl


def test_a_walk_push_with_no_turn_lets_go_after_ten_seconds(box, qtbot):
    """pyEfis #948: the push takes the knob with no entry; with no digit
    for ENTRY_TIMEOUT_S it gives the knob back on its own."""
    host, w, clock = _xpdr(qtbot)
    ctl = _walk_push(host)
    assert w.focused is True
    assert ctl.focused_instrument() is w
    assert w.entry.editing() is False
    clock.t += xpdr.ENTRY_TIMEOUT_S - 0.1
    w._tick()
    assert ctl.focused_instrument() is w
    clock.t += 0.2
    w._tick()
    assert w.focused is False
    assert ctl.focused_instrument() is None
    assert _all_sent_keys(box) == set()


def test_a_walk_push_arms_the_timer(box, qtbot):
    """The release needs no other event: the push starts the wake."""
    host, w, _ = _xpdr(qtbot)
    _walk_push(host)
    assert w._timer.isActive()
    assert w.entry.next_wake(w._clock(), idle=w.focused) == \
        pytest.approx(xpdr.ENTRY_TIMEOUT_S)


def test_a_turn_after_the_walk_push_restarts_the_ten_seconds(box, qtbot):
    host, w, clock = _xpdr(qtbot)
    ctl = _walk_push(host)
    clock.t += xpdr.ENTRY_TIMEOUT_S - 1.0
    ctl.changed(1)
    clock.t += 2.0
    w._tick()
    assert ctl.focused_instrument() is w
    assert w.code_look()[0] == "2200"


def test_a_focus_action_with_no_turn_lets_go_after_ten_seconds(box, qtbot):
    host, w, clock = _xpdr(qtbot)
    ctl = host.encoder_controller
    assert ctl.focus_key("XPDRCODE") is True
    clock.t += xpdr.ENTRY_TIMEOUT_S + 0.1
    w._tick()
    assert ctl.focused_instrument() is None


def test_backspace_over_a_knob_edit_keeps_the_keypad_timer(box, qtbot):
    """BKSP drops a knob edit whole; the open keypad still times out."""
    host, w, clock = _xpdr(qtbot)
    _click(qtbot, w, w.code_rect())
    host.encoder_controller.changed(1)       # a knob edit in the keypad
    clock.t += 5.0
    _click(qtbot, w, _key(w, xpdr.BACKSPACE))
    assert w.keypad_open is True
    clock.t += xpdr.ENTRY_TIMEOUT_S + 0.1
    w._tick()
    assert w.keypad_open is False
    assert host.encoder_controller.focused_instrument() is None


def test_focus_answers_for_the_code_and_the_command_key(box, qtbot):
    host, w, _ = _xpdr(qtbot)
    ctl = host.encoder_controller
    assert ctl.focus_key("XPDRMODE") is False
    assert ctl.focus_key("XPDRCMD") is True
    ctl.release_focus()
    w.touch_edit = False
    assert ctl.focus_key("XPDRCODE") is False


# --- IDENT, VFR and the modes (spec 5.4) ----------------------------------

def test_ident_is_one_write_per_press(box, qtbot):
    """AIM 4-1-20.d: IDENT only when ATC asks; the head does not limit
    presses, and two presses are two IDENTs."""
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, _key(w, "IDENT"))
    assert _sent(box, "XPDRCMD") == ["1 IDENT"]
    _click(qtbot, w, _key(w, "IDENT"))
    _click(qtbot, w, _key(w, "IDENT"))
    assert _sent(box, "XPDRCMD") == ["1 IDENT", "2 IDENT", "3 IDENT"]
    assert _all_sent_keys(box) == {"XPDRCMD"}


def test_vfr_asks_for_the_configured_code(box, qtbot):
    """The VFR code is the transponder's configuration: the head sends the
    verb, never 1200."""
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, _key(w, "VFR"))
    assert _sent(box, "XPDRCMD") == ["1 VFR"]


@pytest.mark.parametrize("name", xpdr.MODE_KEYS)
def test_a_mode_key_asks_for_its_mode(box, qtbot, name):
    _, w, _ = _xpdr(qtbot)
    _click(qtbot, w, _key(w, name))
    assert _sent(box, "XPDRCMD") == ["1 MODE %s" % name]
    assert w.mode_look()[0] == "ALT"         # the report, not the press


def test_the_seq_follows_the_last_command_on_the_bus(box, qtbot):
    """Another head (the Tessera page) wrote 41; this one writes 42."""
    _, w, _ = _xpdr(qtbot)
    box.db.get_item("XPDRCMD").value = "41 MODE STBY"
    _click(qtbot, w, _key(w, "IDENT"))
    assert _sent(box, "XPDRCMD") == ["42 IDENT"]


# --- the entry state, without Qt ------------------------------------------

def test_code_text_rejects_a_digit_8_or_9():
    assert xpdr.code_text(1200) == "1200"
    assert xpdr.code_text(0) == "0000"
    assert xpdr.code_text(1280) is None
    assert xpdr.code_text(17777) is None
    assert xpdr.code_text("x") is None


def test_typing_after_a_knob_edit_starts_over():
    e = CodeEntry()
    e.knob(0.0, "1200", inner=1)
    assert e.type_digit(4, 0.1) is None
    assert e.shown(0.1, "1200") == ("4---", None)


# --- the registry ---------------------------------------------------------

def test_the_registry_builds_it(box, qtbot):
    spec = factory.REGISTRY["xpdr"]
    assert spec.encoder.outer_ring is True
    assert "XPDRCMD" in spec.dbkeys and "PALT" not in spec.dbkeys
    w = factory.create_instrument(None, {"type": "xpdr"})
    assert isinstance(w, Transponder)


def test_registry_options_reach_the_widget(box, qtbot):
    from pyefis.screens.screenbuilder_options import apply_options

    class _S:
        instruments = {}

    _S.instruments[0] = factory.create_instrument(None, {"type": "xpdr"})
    apply_options(_S, 0, {"type": "xpdr", "options": {
        "show_altitude": False, "show_flight_id": False, "touch_edit": False}})
    w = _S.instruments[0]
    assert w.show_altitude is False and w.code_editable() is False
    assert w.altitude_text() == ("", None)
    assert w.flight_id_text() == ("", None)
