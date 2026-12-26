#  SPDX-License-Identifier: GPL-2.0-or-later
"""IFLAG8 (billmallard/pyEfis#707): the navigation text shows its own stale
and failed data.

IFLAG1 (docs/instrument_flag_inventory.md) found the engine outputs' flags
unread: ``flight_plan`` drew a stale or failed FPLSTATE, remaining distance
and ETE as current; ``nav_status`` ignored FPLSTATE bad and fail and every
ident's flags; the moving map's ND block ignored WPETE old and the WPNAME,
FPLPHASE and FPLSTATE bad/fail flags.

One look across the three, the selected-value bug's (helpers/bugs.py): grey
on old or bad, a red ``XXX`` on fail, ``--:--`` for an ETE the engine marks
bad (ground speed under 30 kt). A state that is not current greys everything
it governs; a failed state is no state.
"""

import calendar

import pytest
from PyQt6.QtGui import QColor

from pyefis.instruments import nav_status
from pyefis.instruments import flight_plan
from pyefis.instruments.map import nd
from tests.instruments.flight_plan.test_header_direct_nav import _direct_to_gso
from tests.instruments.nav_status.test_nav_status import _define_keys, _leg
from tests.instruments import test_map_nd as nd_tests

GREY = "#808080"
RED = "#ff0000"


# -- nav_status ----------------------------------------------------------
@pytest.fixture
def chip(qtbot, fix):
    _define_keys(fix)
    widget = nav_status.NavStatus()
    qtbot.addWidget(widget)
    widget.resize(400, 40)
    _leg(fix)
    return widget


def _names(runs):
    return [(t, c.name()) for t, c in runs]


def test_chip_bad_state_greys_the_whole_chip(chip, fix):
    fix.db.get_item("FPLSTATE").bad = True
    badge, runs, data, stale = chip.fields()
    assert badge == "LEG" and stale
    assert {c.name() for _, c in runs + data} == {GREY}


def test_chip_failed_state_is_no_state(chip, fix):
    fix.db.get_item("FPLSTATE").fail = True
    badge, runs, data, stale = chip.fields()
    assert badge == nav_status.FAIL_TEXT
    assert nav_status._BADGE_COLORS[badge].name() == RED
    assert [t for t, _ in runs] == ["____", ">", "____", ">", "____"]
    # No distance or time is claimed for a plan not known to be flown.
    assert [t for t, _ in data] == ["TERM"]
    assert not stale


@pytest.mark.parametrize("key,pos", [("WPFROM", 0), ("WPNAME", 2), ("WPNEXT", 4)])
@pytest.mark.parametrize("flag", ["old", "bad"])
def test_chip_stale_ident_is_grey(chip, fix, key, pos, flag):
    setattr(fix.db.get_item(key), flag, True)
    runs = chip.fields()[1]
    assert runs[pos][1].name() == GREY
    others = [c.name() for i, (_, c) in enumerate(runs) if i != pos and i % 2 == 0]
    assert GREY not in others


@pytest.mark.parametrize("key,pos", [("WPFROM", 0), ("WPNAME", 2), ("WPNEXT", 4)])
def test_chip_failed_ident_is_red_xxx(chip, fix, key, pos):
    fix.db.get_item(key).fail = True
    assert _names(chip.fields()[1])[pos] == (nav_status.FAIL_TEXT, RED)


def test_chip_stale_distance_and_time_are_grey(chip, fix):
    fix.db.get_item("WPDIS").old = True
    fix.db.get_item("WPETE").old = True
    data = _names(chip.fields()[2])
    assert data[0] == ("12.4 NM", GREY)
    assert data[1] == ("0:06", GREY)


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_chip_stale_phase_is_grey(chip, fix, flag):
    setattr(fix.db.get_item("FPLPHASE"), flag, True)
    assert _names(chip.fields()[2])[-1] == ("TERM", GREY)


def test_chip_failed_phase_is_red_xxx_and_keeps_the_numbers(chip, fix):
    fix.db.set_value("FPLPHASE", "VECTORS")
    fix.db.get_item("FPLPHASE").fail = True
    data = _names(chip.fields()[2])
    # Not known to be VECTORS: the distance and time follow their own keys.
    assert [t for t, _ in data] == ["12.4 NM", "0:06", nav_status.FAIL_TEXT]
    assert data[-1][1] == RED


def test_chip_fail_keeps_red_under_a_stale_state(chip, fix):
    fix.db.get_item("FPLSTATE").old = True
    fix.db.get_item("WPDIS").fail = True
    assert _names(chip.fields()[2])[0] == (nav_status.FAIL_TEXT, RED)


def test_chip_repaints_on_an_ident_flag(chip, fix, monkeypatch):
    calls = []
    monkeypatch.setattr(chip, "update", lambda *a: calls.append(a))
    fix.db.get_item("WPNEXT").old = True
    assert calls


# -- moving map ND block -------------------------------------------------
NOW = calendar.timegm((2026, 11, 8, 7, 10, 30, 0, 0, 0))


def _nd(fix, **flags):
    nd_tests._plan(fix)
    for key, flag in flags.items():
        setattr(fix.db.get_item(key), flag, True)
    return nd.top_right(nd.Reader(), now=NOW)


def test_nd_stale_eta_is_grey(fix):
    assert _nd(fix, WPETE="old")[1] == [("0721.1z", nd.GREY)]


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_nd_stale_ident_is_grey(fix, flag):
    lines = _nd(fix, WPNAME=flag)
    assert lines[0] == [("RZS", nd.GREY)]
    assert lines[1][0][1] == nd.WHITE


def test_nd_failed_ident_is_red_xxx(fix):
    assert _nd(fix, WPNAME="fail")[0] == [(nd.FAIL_TEXT, nd.RED)]


def test_nd_bad_state_greys_the_block(fix):
    lines = _nd(fix, FPLSTATE="bad")
    assert all(c == nd.GREY for line in lines for _, c in line)


def test_nd_failed_state_is_xxx_alone(fix):
    assert _nd(fix, FPLSTATE="fail") == [[(nd.FAIL_TEXT, nd.RED)]]


def test_nd_failed_phase_keeps_the_numbers(fix):
    nd_tests._plan(fix, FPLPHASE="VECTORS")
    fix.db.get_item("FPLPHASE").fail = True
    lines = nd.top_right(nd.Reader(), now=NOW)
    assert nd_tests._texts(lines) == [["RZS"], ["0721.1z"], ["23.5", "NM"]]


def test_nd_fail_keeps_red_under_a_stale_state(fix):
    nd_tests._plan(fix)
    fix.db.get_item("FPLSTATE").old = True
    fix.db.get_item("WPDIS").fail = True
    lines = nd.top_right(nd.Reader(), now=NOW)
    assert lines[2] == [(nd.FAIL_TEXT, nd.RED)]


# -- flight_plan header and list ------------------------------------------
def _page(fix, qtbot, state=2):
    w = _direct_to_gso(fix, qtbot)
    fix.db.set_value("FPLSTATE", state)
    fix.db.set_value("WPETE", 372)
    w._sync_engine_from_bridge()
    return w


def _flag(w, fix, key, flag):
    setattr(fix.db.get_item(key), flag, True)
    # No _sync_engine_from_bridge(): the page must hear the flag itself.


def test_fpl_clean_header_is_unchanged(fix, qtbot):
    w = _page(fix, qtbot)
    assert w._badge_text() == "DIRECT GSO"
    assert w._badge_color() == "#ffaa00"
    assert w._remaining_runs() == [("112 NM", "#00ffff"), ("  0:43", "#00ffff")]


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_fpl_stale_state_greys_the_badge(fix, qtbot, flag):
    w = _page(fix, qtbot, state=1)
    _flag(w, fix, "FPLSTATE", flag)
    assert w._badge_text() == "LEG"
    assert w._badge_color() == GREY


def test_fpl_failed_state_is_red_xxx(fix, qtbot):
    w = _page(fix, qtbot, state=1)
    _flag(w, fix, "FPLSTATE", "fail")
    assert w._badge_text() == "XXX"
    assert w._badge_color() == RED


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_fpl_stale_direct_ident_greys_the_badge(fix, qtbot, flag):
    w = _page(fix, qtbot)
    _flag(w, fix, "WPNAME", flag)
    assert w._badge_text() == "DIRECT GSO"
    assert w._badge_color() == GREY


def test_fpl_failed_direct_ident(fix, qtbot):
    w = _page(fix, qtbot)
    _flag(w, fix, "WPNAME", "fail")
    assert w._badge_text() == "DIRECT XXX"
    assert w._badge_color() == GREY


@pytest.mark.parametrize("flag", ["old", "bad"])
def test_fpl_stale_remaining_distance_is_grey(fix, qtbot, flag):
    w = _page(fix, qtbot)
    _flag(w, fix, "FPLREMDIS", flag)
    assert w._remaining_runs()[0] == ("112 NM", GREY)


def test_fpl_failed_remaining_distance_is_red_xxx(fix, qtbot):
    w = _page(fix, qtbot)
    _flag(w, fix, "FPLREMDIS", "fail")
    assert w._remaining_runs()[:2] == [("XXX", RED), (" NM", RED)]


@pytest.mark.parametrize("flag,look", [("old", ("  0:43", GREY)),
                                       ("bad", ("  --:--", GREY)),
                                       ("fail", ("  XXX", RED))])
def test_fpl_remaining_ete_follows_its_flags(fix, qtbot, flag, look):
    w = _page(fix, qtbot)
    _flag(w, fix, "FPLREMETE", flag)
    assert w._remaining_runs()[-1] == look


@pytest.mark.parametrize("flag,look", [("old", ("0:06", GREY)),
                                       ("bad", ("--:--", GREY)),
                                       ("fail", ("XXX", RED))])
def test_fpl_list_ete_follows_its_flags(fix, qtbot, flag, look):
    w = _page(fix, qtbot)
    _flag(w, fix, "WPETE", flag)
    assert w._ete_look("WPETE") == look


def test_fpl_nonfinite_remaining_distance_is_failed(fix, qtbot):
    w = _page(fix, qtbot)
    fix.db.set_value("FPLREMDIS", float("nan"))
    w._sync_engine_from_bridge()
    assert w._remaining_runs()[0] == ("XXX", RED)


@pytest.mark.parametrize("key", ("FPLSTATE", "WPNAME", "WPETE", "FPLREMDIS",
                                 "FPLREMETE", "FPLCRS"))
def test_fpl_repaints_on_a_flag_alone(fix, qtbot, monkeypatch, key):
    """A flag change carries no write, which the bridge would not hear."""
    w = _page(fix, qtbot)
    calls = []
    monkeypatch.setattr(w, "update", lambda *a: calls.append(a))
    fix.db.get_item(key).old = True
    assert calls
    assert w._engine_stale


def test_fpl_painted_header_uses_the_flag_colours(fix, qtbot, monkeypatch):
    from PyQt6.QtGui import QImage, QPainter
    pens = []

    class _Pens(QPainter):
        def drawText(self, *args):
            if len(args) == 3:
                pens.append((args[2], self.pen().color().name()))
            return super().drawText(*args)

    w = _page(fix, qtbot)
    _flag(w, fix, "FPLSTATE", "old")
    _flag(w, fix, "FPLREMETE", "fail")
    monkeypatch.setattr(flight_plan, "QPainter", _Pens)
    w._paint(QImage(w.width(), w.height(), QImage.Format.Format_RGB32))
    assert ("DIRECT GSO", GREY) in pens
    assert ("  XXX", RED) in pens
    assert ("112 NM", "#00ffff") in pens
