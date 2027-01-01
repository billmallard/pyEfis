#  SPDX-License-Identifier: GPL-2.0-or-later
"""Expect further clearance on a pilot hold (BRF22, pyEfis #803): the Hold
editor takes an optional EFC, UTC, and while that hold is flown
(``FPLPHASE`` HOLD on its ``HM`` slot) the FPL page shows the EFC and the
time to it above the soft keys. Page state only: nothing goes on the bus.

Route and page as in test_hold_editor: AAA, BBB, CCC, the hold at BBB, so
the hold slot is 3.
"""

import datetime

import pytest

from pyefis.flightplan import fixbridge
from tests.instruments.flight_plan.test_hold_editor import (  # noqa: F401 (fixture)
    _flying, page)

UTC = datetime.timezone.utc
T0 = datetime.datetime(2026, 12, 25, 15, 17, 26, tzinfo=UTC)


@pytest.fixture()
def clocked(page):
    page.now = [T0]
    page._utc_now = lambda: page.now[0]
    return page


def _type(page, opener, text):
    opener()
    page._modal["value"] = text
    page._modal_enter()


def _hold_at_bbb(page, efc=None):
    page._open_hold_editor(1)
    if efc is not None:
        _type(page, page._hold_edit_efc, efc)
    page._hold_insert()


def _banner(page):
    """What the EFC strip paints on a grab, or None when it is not drawn."""
    seen = []
    real = page._paint_efc_banner

    def spy(p, w, bottom, h, text, remaining):
        seen.append((text, remaining))
        return real(p, w, bottom, h, text, remaining)
    page._paint_efc_banner = spy
    try:
        page.grab()
    finally:
        del page._paint_efc_banner
    return seen[0] if seen else None


def test_an_efc_entered_shows_with_the_time_left_while_holding(clocked):
    _hold_at_bbb(clocked, "1530")
    _flying(clocked, "HOLD", 3)
    assert _banner(clocked) == ("EFC 1530Z", "12:34 LEFT")


def test_the_countdown_runs_down_and_says_when_the_efc_has_gone_by(clocked):
    _hold_at_bbb(clocked, "1530")
    _flying(clocked, "HOLD", 3)
    clocked.now[0] = T0 + datetime.timedelta(minutes=12, seconds=4)
    assert _banner(clocked) == ("EFC 1530Z", "0:30 LEFT")
    clocked.now[0] = datetime.datetime(2026, 12, 25, 15, 30, 0, tzinfo=UTC)
    assert _banner(clocked) == ("EFC 1530Z", "0:00 LEFT")
    clocked.now[0] = datetime.datetime(2026, 12, 25, 15, 32, 10, tzinfo=UTC)
    assert _banner(clocked) == ("EFC 1530Z", "PASSED 2:10")


def test_the_page_repaints_each_second_only_while_the_efc_shows(clocked):
    _hold_at_bbb(clocked, "1530")
    _flying(clocked, "HOLD", 3)
    clocked.grab()
    assert clocked._efc_timer.isActive() and clocked._efc_timer.interval() == 1000
    _flying(clocked, "ENR", 4)
    clocked.grab()
    assert not clocked._efc_timer.isActive()


def test_a_hold_without_an_efc_shows_nothing(clocked):
    _hold_at_bbb(clocked)
    _flying(clocked, "HOLD", 3)
    assert clocked._hold_efc_shown() is None
    assert _banner(clocked) is None
    assert not clocked._efc_timer.isActive()


def test_nothing_shows_until_the_hold_is_flown(clocked):
    _hold_at_bbb(clocked, "1530")
    _flying(clocked, "ENR", 3)          # flying to the hold, not in it yet
    assert _banner(clocked) is None
    _flying(clocked, "HOLD", 2)         # an engine HOLD on a non-HM slot
    assert _banner(clocked) is None


def test_a_new_clearance_without_an_efc_replaces_the_old_one(clocked):
    _hold_at_bbb(clocked, "1530")
    clocked._seg_fix_menu = 2
    clocked._seg_fix_remove_hold()
    assert clocked._hold_efcs == []
    _hold_at_bbb(clocked)
    _flying(clocked, "HOLD", 3)
    assert _banner(clocked) is None


def test_a_hold_dropped_another_way_leaves_no_efc_for_the_next_one(clocked):
    # The route changed under the page (a new route, not Remove Hold): the
    # EFC kept for the old hold must not attach to a new one there.
    _hold_at_bbb(clocked, "1530")
    clocked._plan.remove_hold(2)
    clocked._commit()
    _hold_at_bbb(clocked)
    _flying(clocked, "HOLD", 3)
    assert _banner(clocked) is None


def test_the_efc_is_page_state_and_never_reaches_the_bus(clocked):
    before = {k: clocked.fixdb.db.get_item(k).value
              for k, _, _ in fixbridge.route_key_specs()}
    _hold_at_bbb(clocked)
    plain = {k: clocked.fixdb.db.get_item(k).value for k in before}
    clocked._seg_fix_menu = 2
    clocked._seg_fix_remove_hold()
    _hold_at_bbb(clocked, "1530")
    with_efc = {k: clocked.fixdb.db.get_item(k).value for k in before}
    changed = {k for k in before if plain[k] != with_efc[k]}
    assert changed <= {"FPLSEQ"}
    assert clocked.sent == []


def test_editor_row_enters_clears_and_refuses(clocked):
    clocked._open_hold_editor(1)
    assert clocked._hold_edit["efc"] is None
    clocked.grab()
    names = {getattr(t[4], "__name__", "") for t in clocked._tap_targets}
    assert "_hold_edit_efc" in names and "_hold_clear_efc" not in names
    _type(clocked, clocked._hold_edit_efc, "0930")
    assert clocked._hold_edit["efc"] == 9 * 60 + 30
    clocked.grab()
    names = {getattr(t[4], "__name__", "") for t in clocked._tap_targets}
    assert "_hold_clear_efc" in names
    _type(clocked, clocked._hold_edit_efc, "2475")
    assert clocked._hold_edit["message"] == "BAD EFC"
    assert clocked._hold_edit["efc"] == 9 * 60 + 30     # the last good one stays
    clocked._hold_clear_efc()
    assert clocked._hold_edit["efc"] is None
    _type(clocked, clocked._hold_edit_efc, "0930")
    _type(clocked, clocked._hold_edit_efc, "")             # nothing typed: no EFC
    assert clocked._hold_edit["efc"] is None and clocked._hold_edit["message"] == ""
