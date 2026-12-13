#  SPDX-License-Identifier: GPL-2.0-or-later
"""The Direct-To nearest list dims an airport whose longest runway is shorter
than the aircraft's minimum (NRSTRWY1, pyEfis #778).

The minimum comes from the ``nearest: {min_runway_ft: N}`` block of
preferences, which config-pull writes from the aircraft profile's performance
section. A short airport is dimmed, never hidden: it stays in the list, its
runway length is still drawn, and its row still selects it. With no
preference, or one that is not a positive number, nothing is dimmed. An
airport with no runway length is not dimmed either: there is nothing to
compare.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from pyefis.flightplan import model as fp_model
from pyefis.instruments import flight_plan

WHITE, GREY, CYAN, DIM_CYAN = "#ffffff", "#808080", "#00ffff", "#008080"

LONG = fp_model.Waypoint(id="KSBA", type="airport", lat=34.43, lon=-119.84)
SHORT = fp_model.Waypoint(id="L52", type="airport", lat=35.04, lon=-120.62)
UNKNOWN = fp_model.Waypoint(id="CA99", type="airport", lat=34.50, lon=-119.90)
ROWS = [(LONG, 2.0, 90.0, 6052), (SHORT, 9.0, 300.0, 2325), (UNKNOWN, 12.0, 10.0, None)]


@pytest.fixture(autouse=True)
def _db(fix):
    """A FIX database, so the page's flight-plan bridge can start."""


def _page(qtbot, monkeypatch, preferences):
    w = flight_plan.FlightPlan(None)
    qtbot.addWidget(w)
    w.parent = SimpleNamespace(parent=SimpleNamespace(
        screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5,
        preferences=preferences))
    w.resize(672, 1080)
    idx = SimpleNamespace(nearest=lambda lat, lon, types=None: list(ROWS),
                          recent=SimpleNamespace(list=lambda: []))
    monkeypatch.setattr(w, "_ensure_waypoint_index", lambda: idx)
    return w


def _rows(w):
    """``{ident: (pen colour, [texts])}`` for each row the tab draws."""
    p = MagicMock()
    w._tap_targets, w._tap_kinds = [], []
    w._paint_dto_nrst_tab(p, w.width(), 0, 900)
    rows, pen, current = {}, None, None
    for name, args, _ in p.mock_calls:
        if name == "setPen":
            pen = args[0].color().name()
        elif name == "drawText":
            text = args[-1]
            if text in (LONG.id, SHORT.id, UNKNOWN.id):
                current = text
                rows[current] = (pen, [])
            rows[current][1].append(text)
            assert rows[current][0] == pen, f"{current} drew in two colours"
    return rows


def _prefs(value):
    return {"units": {"Pressure": "inHg"}, "nearest": {"min_runway_ft": value}}


def test_unset_dims_nothing(qtbot, monkeypatch):
    for prefs in ({}, {"nearest": {}}, {"nearest": None}):
        rows = _rows(_page(qtbot, monkeypatch, prefs))
        assert {k: v[0] for k, v in rows.items()} == {
            "KSBA": WHITE, "L52": WHITE, "CA99": WHITE}, prefs


def test_short_runway_is_dimmed_still_listed_with_its_length(qtbot, monkeypatch):
    rows = _rows(_page(qtbot, monkeypatch, _prefs(3000)))
    assert rows["L52"][0] == GREY
    assert "RWY 2325FT" in rows["L52"][1]
    assert rows["KSBA"][0] == WHITE
    assert rows["CA99"][0] == WHITE, "no runway length, nothing to compare"


def test_equal_to_the_minimum_is_not_dimmed(qtbot, monkeypatch):
    rows = _rows(_page(qtbot, monkeypatch, _prefs(2325)))
    assert rows["L52"][0] == WHITE


def test_string_value_from_yaml_is_read(qtbot, monkeypatch):
    rows = _rows(_page(qtbot, monkeypatch, _prefs("3000")))
    assert rows["L52"][0] == GREY


def test_dimmed_row_is_still_selectable(qtbot, monkeypatch):
    w = _page(qtbot, monkeypatch, _prefs(3000))
    _rows(w)
    rows = [cb for cb, kind in zip((t[4] for t in w._tap_targets), w._tap_kinds)
            if kind == "row"]
    assert len(rows) == 3
    rows[1]()
    assert w._dto_target == ("wp", None, SHORT)
    drawn = _rows(w)
    assert drawn["L52"][0] == DIM_CYAN
    assert drawn["KSBA"][0] == WHITE


@pytest.mark.parametrize("bad", [0, -500, True, "abc", float("nan"), float("inf"), [3000]])
def test_a_bad_value_dims_nothing(qtbot, monkeypatch, bad):
    w = _page(qtbot, monkeypatch, _prefs(bad))
    assert w._min_runway_ft() is None, bad
    assert _rows(w)["L52"][0] == WHITE, bad


def test_a_window_without_preferences_dims_nothing(qtbot, monkeypatch):
    w = _page(qtbot, monkeypatch, {})
    w.parent = None
    assert w._min_runway_ft() is None


def test_a_zero_runway_length_is_unknown_not_short(qtbot, monkeypatch):
    """A length of 0 is no length on file: the list draws no length for it,
    so it is not dimmed either."""
    w = _page(qtbot, monkeypatch, _prefs(3000))
    rows = [(LONG, 2.0, 90.0, 6052), (UNKNOWN, 12.0, 10.0, 0)]
    monkeypatch.setattr(w, "_ensure_waypoint_index", lambda: SimpleNamespace(
        nearest=lambda lat, lon, types=None: rows))
    assert _rows(w)["CA99"][0] == WHITE
