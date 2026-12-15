#  SPDX-License-Identifier: GPL-2.0-or-later
"""PSET2 (pyEfis#761): the AHRS pitch offset PITCHSET, set from the system
menu's Setup page -- stepped, confirmed, written once and read back from the
gateway; discarded by every way out of the menu."""

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QApplication

import pyefis.pitch_offset as po
import pyefis.system_menu as sm
from tests.test_system_menu import H, PPM, W, _FakeScreen, _Window


def _define(fix, value=0.0, lo=-10.0, hi=10.0, bad=False, fail=False):
    fix.db.define_item(po.KEY, "Pitch angle setting", "float", lo, hi, "deg",
                       0, "")
    item = fix.db.get_item(po.KEY)
    item.value = value
    item.bad, item.fail = bad, fail
    _sent(fix).reset_mock()
    return item


def _sent(fix):
    return fix.db.clientthread.sendqueue.put


def _lines(fix):
    return [c.args[0].decode() for c in _sent(fix).call_args_list]


def _writes(fix):
    """Value writes of PITCHSET sent to the gateway (not reads)."""
    return [ln for ln in _lines(fix) if ln.startswith(po.KEY + ";")]


def _reads(fix):
    return [ln for ln in _lines(fix) if ln == "@r%s\n" % po.KEY]


def _reply(item, value, bad=False, fail=False):
    """The gateway's answer, applied as pyavtools' client applies one:
    flags first, then the value."""
    item.bad, item.fail = bad, fail
    item.value = str(value)


@pytest.fixture
def win(qtbot):
    screens = [_FakeScreen("PFD")]
    w = _Window(screens)
    qtbot.addWidget(w)
    w.resize(W, H)
    w.show()
    qtbot.waitExposed(w)
    return w


def _menu(win, fix, idle_s=sm.IDLE_TIMEOUT_S, readback_s=po.READBACK_TIMEOUT_S):
    menu = sm.SystemMenu(win, win.screens, idle_s=idle_s, px_per_mm=PPM)
    menu.attach_pitch(po.PitchOffset(readback_timeout_s=readback_s,
                                     parent=menu))
    return menu


def _open_pitch_page(menu):
    menu.open_menu()
    menu.buttons["Setup"].click()
    menu.buttons[sm.SystemMenu.PITCH_ENTRY].click()
    assert menu.page == sm.SystemMenu.PITCH


def _text(menu, name):
    return menu.labels[name].text()


# ---------------------------------------------------------------------------
# where the entry is
# ---------------------------------------------------------------------------

def test_the_entry_is_on_the_second_level_only(win, fix):
    _define(fix, 1.5)
    menu = _menu(win, fix)
    menu.open_menu()
    top = set(menu.buttons)
    assert sm.SystemMenu.PITCH_ENTRY not in top
    assert not top & {sm.SystemMenu.PITCH_UP, sm.SystemMenu.PITCH_DOWN,
                      sm.SystemMenu.PITCH_CONFIRM}
    menu.buttons["Setup"].click()
    assert menu.page == sm.SystemMenu.SETUP
    assert menu.buttons[sm.SystemMenu.PITCH_ENTRY].isEnabled()
    menu.buttons[sm.SystemMenu.PITCH_ENTRY].click()
    assert menu.page == sm.SystemMenu.PITCH
    # Back goes to Setup, then to the top
    menu.buttons["Back"].click()
    assert menu.page == sm.SystemMenu.SETUP
    menu.buttons["Back"].click()
    assert menu.page == sm.SystemMenu.MAIN


def test_the_page_shows_the_offset_zero_included_and_the_bound(win, fix):
    _define(fix, 0.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    assert _text(menu, "pitch_current") == "Gateway holds +0.0° (limit ±10.0°)"
    assert _text(menu, "pitch_new") == ""
    assert not menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()


def test_the_page_follows_a_change_from_the_gateway(win, fix):
    item = _define(fix, 0.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    item.value = -2.3              # state_persist restoring it, say
    assert "-2.3°" in _text(menu, "pitch_current")


# ---------------------------------------------------------------------------
# the deliberate sequence
# ---------------------------------------------------------------------------

def test_steps_write_nothing_before_confirm(win, fix):
    item = _define(fix, 1.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    for _ in range(3):
        menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_DOWN].click()
    assert menu.pitch.pending == pytest.approx(1.2)
    assert _text(menu, "pitch_new") == "New: +1.2°"
    assert _text(menu, "pitch_status") == "Not set until Confirm"
    assert item.value == 1.0
    assert _lines(fix) == []


def test_confirm_writes_once_and_asks_the_gateway(win, fix):
    item = _define(fix, 1.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    assert _writes(fix) == ["PITCHSET;1.2;0000\n"]
    assert _reads(fix) == ["@rPITCHSET\n"]
    # the write is followed by the read, never the other way round
    assert _lines(fix) == ["PITCHSET;1.2;0000\n", "@rPITCHSET\n"]
    assert _text(menu, "pitch_status") == "Sent; waiting for the gateway..."
    # a second press while the read is out does nothing
    assert not menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()
    menu.pitch.confirm()
    assert len(_writes(fix)) == 1
    assert item.value == pytest.approx(1.2)


def test_an_item_configured_as_an_output_is_still_written_once(win, fix):
    item = _define(fix, 1.0)
    item.output = True             # an `outputs: PITCHSET: onchange` config
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    assert len(_writes(fix)) == 1


def test_the_value_shown_after_confirm_is_the_gateways_read_back(win, fix):
    item = _define(fix, 9.8)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    # the gateway clamps or refuses: its reply is what the page shows
    _reply(item, 9.5)
    assert menu.pitch.status == po.READ_BACK
    assert _text(menu, "pitch_status") == "Gateway now holds +9.5°"
    assert "+9.5°" in _text(menu, "pitch_current")


def test_a_read_back_flagged_failed_says_so(win, fix):
    item = _define(fix, 0.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    _reply(item, 0.1, fail=True)
    assert _text(menu, "pitch_status") == "Gateway now holds +0.1°, flagged failed"
    assert "Unavailable" in _text(menu, "pitch_current")


def test_no_reply_is_reported_never_as_success(win, fix, qtbot):
    _define(fix, 0.0)
    menu = _menu(win, fix, readback_s=0.1)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    qtbot.waitUntil(lambda: menu.pitch.status == po.NO_REPLY, timeout=2000)
    assert _text(menu, "pitch_status") == (
        "No reply from the gateway: the offset is not confirmed")


# ---------------------------------------------------------------------------
# every way out discards
# ---------------------------------------------------------------------------

def _pend(menu):
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    assert menu.pitch.pending is not None


def _reopened_clean(menu, fix, item, before):
    assert menu.pitch.pending is None
    assert item.value == before
    assert _lines(fix) == []
    _open_pitch_page(menu)
    assert _text(menu, "pitch_new") == ""
    assert not menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()


def test_close_discards(win, fix):
    item = _define(fix, 2.0)
    menu = _menu(win, fix)
    _pend(menu)
    menu.close_menu()
    _reopened_clean(menu, fix, item, 2.0)


def test_a_tap_outside_the_card_discards(win, fix, qtbot):
    item = _define(fix, 2.0)
    menu = _menu(win, fix)
    _pend(menu)
    qtbot.mouseClick(win.windowHandle(), Qt.MouseButton.LeftButton,
                     pos=QPoint(10, menu.height() - 10))
    assert not menu.isVisible()
    _reopened_clean(menu, fix, item, 2.0)


def test_the_idle_timeout_discards(win, fix, qtbot):
    item = _define(fix, 2.0)
    menu = _menu(win, fix, idle_s=0.15)
    _pend(menu)
    qtbot.waitUntil(lambda: not menu.isVisible(), timeout=2000)
    _reopened_clean(menu, fix, item, 2.0)


def test_back_discards(win, fix):
    item = _define(fix, 2.0)
    menu = _menu(win, fix)
    _pend(menu)
    menu.buttons["Back"].click()
    assert menu.page == sm.SystemMenu.SETUP
    _reopened_clean(menu, fix, item, 2.0)


def test_steps_keep_the_menu_open(win, fix, qtbot):
    _define(fix, 0.0)
    menu = _menu(win, fix, idle_s=0.3)
    _open_pitch_page(menu)
    for _ in range(4):
        qtbot.wait(150)
        menu.buttons[sm.SystemMenu.PITCH_UP].click()
        assert menu.isVisible()


# ---------------------------------------------------------------------------
# the bound
# ---------------------------------------------------------------------------

def test_a_step_stops_at_the_bound(win, fix):
    _define(fix, 9.9)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    up = menu.buttons[sm.SystemMenu.PITCH_UP]
    up.click()
    assert menu.pitch.pending == pytest.approx(10.0)
    assert not up.isEnabled()
    up.click()
    assert menu.pitch.pending == pytest.approx(10.0)
    assert menu.pitch.can_confirm()


def test_a_value_outside_the_bound_cannot_be_confirmed(win, fix):
    # A custom database with a wider key, holding 12.0: the page may step
    # back toward zero, but nothing past +/-10 confirms.
    item = _define(fix, 12.0, lo=-180.0, hi=180.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    assert not menu.buttons[sm.SystemMenu.PITCH_UP].isEnabled()
    menu.buttons[sm.SystemMenu.PITCH_DOWN].click()
    assert menu.pitch.pending == pytest.approx(11.9)
    assert not menu.pitch.can_confirm()
    assert not menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()
    assert menu.pitch.confirm() is False
    for _ in range(19):
        menu.buttons[sm.SystemMenu.PITCH_DOWN].click()
    assert menu.pitch.pending == pytest.approx(10.0)
    assert menu.pitch.can_confirm()
    assert _lines(fix) == []
    assert item.value == 12.0


def test_a_pending_value_forced_outside_the_bound_is_refused(win, fix):
    _define(fix, 0.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    for value in (10.1, -10.1, 45.0):
        menu.pitch.pending = value
        assert menu.pitch.confirm() is False
    assert _lines(fix) == []


# ---------------------------------------------------------------------------
# a missing or failed key
# ---------------------------------------------------------------------------

def test_a_missing_key_shows_the_entry_unavailable(win, fix, caplog):
    # the fix fixture's database defines no PITCHSET
    _sent(fix).reset_mock()
    menu = _menu(win, fix)
    menu.open_menu()
    menu.buttons["Setup"].click()
    assert sm.SystemMenu.PITCH_ENTRY not in menu.buttons
    b = menu.buttons[sm.SystemMenu.PITCH_UNAVAILABLE]
    assert not b.isEnabled()
    menu._to_pitch()                   # even called directly: no page
    assert menu.page == sm.SystemMenu.SETUP
    assert menu.pitch.step(1) is False
    assert menu.pitch.confirm() is False
    assert "has no PITCHSET" in caplog.text
    assert _lines(fix) == []


@pytest.mark.parametrize("flag", ["bad", "fail"])
def test_a_failed_key_shows_the_entry_unavailable_and_writes_nothing(
        win, fix, flag):
    _define(fix, 3.0, **{flag: True})
    menu = _menu(win, fix)
    menu.open_menu()
    menu.buttons["Setup"].click()
    assert not menu.buttons[sm.SystemMenu.PITCH_UNAVAILABLE].isEnabled()
    assert menu.pitch.step(1) is False
    menu.pitch.pending = 3.5
    assert menu.pitch.confirm() is False
    assert _lines(fix) == []


@pytest.mark.parametrize("flag", ["bad", "fail"])
def test_a_key_that_fails_while_the_page_is_open_blocks_confirm(win, fix, flag):
    item = _define(fix, 3.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    assert menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()
    setattr(item, flag, True)
    assert not menu.buttons[sm.SystemMenu.PITCH_CONFIRM].isEnabled()
    assert not menu.buttons[sm.SystemMenu.PITCH_UP].isEnabled()
    assert "Unavailable" in _text(menu, "pitch_current")
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    assert _lines(fix) == []


# ---------------------------------------------------------------------------
# a value that is not a number (AER-8001)
# ---------------------------------------------------------------------------
# The gateway stores `@wPITCHSET;nan` unflagged, and pyavtools' bound check
# lets a NaN through (an infinity is clamped). An exception escaping a Qt slot
# aborts the whole display, so the page must treat the value as unusable.

NAN = float("nan")


def _press_every_pitch_button(menu):
    for name in (sm.SystemMenu.PITCH_DOWN, sm.SystemMenu.PITCH_UP,
                 sm.SystemMenu.PITCH_CONFIRM):
        menu.buttons[name].click()
    menu._pitch_step(-1)               # the slots themselves, enabled or not
    menu._pitch_step(1)
    menu._pitch_confirm()


def test_a_value_not_a_number_shows_the_entry_unavailable(win, fix):
    _define(fix, NAN)
    menu = _menu(win, fix)
    menu.open_menu()
    menu.buttons["Setup"].click()
    assert sm.SystemMenu.PITCH_ENTRY not in menu.buttons
    assert not menu.buttons[sm.SystemMenu.PITCH_UNAVAILABLE].isEnabled()
    menu._to_pitch()                   # even called directly: no page
    assert menu.page == sm.SystemMenu.SETUP
    assert menu.pitch.step(1) is False
    menu.pitch.pending = 1.0
    assert menu.pitch.confirm() is False
    assert _lines(fix) == []


def test_a_value_not_a_number_on_the_open_page_writes_nothing(win, fix):
    item = _define(fix, 1.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()   # a pending value, too
    item.value = "nan"                 # another client writes it
    assert "Unavailable" in _text(menu, "pitch_current")
    for name in (sm.SystemMenu.PITCH_DOWN, sm.SystemMenu.PITCH_UP,
                 sm.SystemMenu.PITCH_CONFIRM):
        assert not menu.buttons[name].isEnabled()
    _press_every_pitch_button(menu)
    menu.pitch.reset()
    _press_every_pitch_button(menu)
    assert _lines(fix) == []


def test_a_read_back_not_a_number_says_so(win, fix):
    item = _define(fix, 0.0)
    menu = _menu(win, fix)
    _open_pitch_page(menu)
    menu.buttons[sm.SystemMenu.PITCH_UP].click()
    menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
    _reply(item, "nan")
    assert _text(menu, "pitch_status") == "Gateway now holds no valid value"
    assert "Unavailable" in _text(menu, "pitch_current")
    assert len(_writes(fix)) == 1


def test_initialize_wires_the_entry_from_the_database(fix, qtbot):
    _define(fix, 0.4)
    screens = [_FakeScreen("PFD")]
    w = _Window(screens)
    qtbot.addWidget(w)
    w.resize(W, H)
    w.show()
    qtbot.waitExposed(w)
    menu = sm.initialize(w, fix, screens)
    try:
        assert menu.pitch is not None and menu.pitch.available()
        _open_pitch_page(menu)
        assert "+0.4°" in _text(menu, "pitch_current")
    finally:
        QApplication.instance().removeEventFilter(menu.swipe)


def test_the_pitch_page_fits_its_controls_on_the_card(fix, qtbot):
    _define(fix, 0.0)
    screens = [_FakeScreen("PFD")]
    w = _Window(screens)
    qtbot.addWidget(w)
    for size, ppm in (((800, 480), 5.0), ((1024, 600), 6.0), ((1920, 1080), 4.0)):
        w.resize(*size)
        w.show()
        menu = sm.SystemMenu(w, screens, px_per_mm=ppm)
        menu.attach_pitch(po.PitchOffset(parent=menu))
        _open_pitch_page(menu)
        menu.buttons[sm.SystemMenu.PITCH_UP].click()
        menu.buttons[sm.SystemMenu.PITCH_CONFIRM].click()
        QApplication.processEvents()
        card = menu.panel.rect()
        for label, b in menu.buttons.items():
            g = b.geometry()
            if b.parentWidget() is not menu.panel:
                g = g.translated(b.parentWidget().mapTo(menu.panel, QPoint(0, 0)))
            assert card.contains(g), (size, label, g, card)
            assert g.height() >= menu._row_px(), (size, label)
        for name, lab in menu.labels.items():
            assert card.contains(lab.geometry()), (size, name)
        assert menu.rect().contains(menu.panel.geometry()), size
        menu.close_menu()
        menu.setParent(None)
        menu.deleteLater()
