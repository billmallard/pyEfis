#  SPDX-License-Identifier: GPL-2.0-or-later
"""A fixed-wing aircraft's Direct-To nearest list leaves heliports off
(NRSTHELI1, AER-7887).

The category comes from the ``aircraft: {category: ...}`` block of
preferences, which config-pull writes from the aircraft profile. The filter
is the airports pack's facility type (``site_type`` "H"), never pad length.
With no category, or any category but ``fixed_wing``, the list is the one it
was: heliports listed. The tab paints from a real ``WaypointIndex`` over real
NASR 2612 records around KSBA (``tests/flightplan/test_nearest_site_type.py``).
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from pyefis.instruments import flight_plan
from tests.flightplan.test_nearest_site_type import POS, SITES, _index

AIRPORTS = ["KSBA", "KIZA", "0CA4", "CA97"]
HELIPORTS = ["3CN2", "33CN"]
ALL = ["KSBA", "3CN2", "33CN", "KIZA", "0CA4", "CA97"]
IDENTS = set(ALL)


@pytest.fixture(autouse=True)
def _db(fix):
    """A FIX database, so the page's flight-plan bridge can start."""


def _page(qtbot, monkeypatch, tmp_path, preferences, **pack):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.parent = SimpleNamespace(parent=SimpleNamespace(
        screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5,
        preferences=preferences))
    w.resize(672, 1080)
    idx = _index(tmp_path, **pack)
    monkeypatch.setattr(w, "_ensure_waypoint_index", lambda: idx)
    monkeypatch.setattr(w, "_aircraft_position", lambda: POS)
    return w


def _listed(w):
    """The idents the tab draws, in order."""
    p = MagicMock()
    w._tap_targets, w._tap_kinds = [], []
    w._paint_dto_nrst_tab(p, w.width(), 0, 900)
    return [c.args[-1] for c in p.mock_calls
            if c[0] == "drawText" and c.args[-1] in IDENTS]


def _cat(category):
    return {"nearest": {"min_runway_ft": 3000}, "aircraft": {"category": category}}


def test_fixed_wing_leaves_heliports_off(qtbot, monkeypatch, tmp_path):
    w = _page(qtbot, monkeypatch, tmp_path, _cat("fixed_wing"))
    assert _listed(w) == AIRPORTS


def test_fixed_wing_rows_select_the_airport_drawn(qtbot, monkeypatch, tmp_path):
    """The rows' taps follow the filtered list: the second row is KIZA, not
    the hospital pad that used to sit there."""
    w = _page(qtbot, monkeypatch, tmp_path, _cat("fixed_wing"))
    _listed(w)
    rows = [t[4] for t, kind in zip(w._tap_targets, w._tap_kinds) if kind == "row"]
    assert len(rows) == len(AIRPORTS)
    rows[1]()
    assert w._dto_target[2].id == "KIZA"


@pytest.mark.parametrize("prefs", [
    {}, {"aircraft": None}, {"aircraft": {}}, {"aircraft": {"category": None}},
    _cat("rotorcraft")])
def test_no_fixed_wing_category_lists_heliports(qtbot, monkeypatch, tmp_path, prefs):
    w = _page(qtbot, monkeypatch, tmp_path, prefs)
    assert _listed(w) == ALL


@pytest.mark.parametrize("bad", ["airplane", "FIXED_WING", 1, True, ["fixed_wing"]])
def test_an_unknown_category_lists_heliports(qtbot, monkeypatch, tmp_path, bad, caplog):
    w = _page(qtbot, monkeypatch, tmp_path, _cat(bad))
    assert _listed(w) == ALL
    _listed(w)
    warned = [r for r in caplog.records if "aircraft.category" in r.getMessage()]
    assert len(warned) == 1, "said once, not once per paint"


def test_a_pack_without_facility_type_lists_heliports(qtbot, monkeypatch, tmp_path):
    """A pack built before ``site_type`` cannot tell a heliport from an
    airport, so a fixed-wing list keeps them rather than guess by pad size."""
    w = _page(qtbot, monkeypatch, tmp_path, _cat("fixed_wing"), with_site_type=False)
    assert _listed(w) == ALL


def test_a_window_without_preferences_leaves_nothing_off(qtbot, monkeypatch, tmp_path):
    w = _page(qtbot, monkeypatch, tmp_path, {})
    w.parent = None
    assert w._nearest_hidden_site_types() == frozenset()


def test_no_category_queries_the_index_as_before(qtbot, monkeypatch, tmp_path):
    """With no category the call into the index is the NRSTRWY1 call
    unchanged, so a list served no category matches #836 exactly."""
    w = _page(qtbot, monkeypatch, tmp_path, {})
    calls = []
    monkeypatch.setattr(w, "_ensure_waypoint_index", lambda: SimpleNamespace(
        nearest=lambda *a, **kw: calls.append(kw) or []))
    _listed(w)
    assert calls == [{"types": frozenset({"airport"})}]
