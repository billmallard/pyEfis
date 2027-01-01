#  SPDX-License-Identifier: GPL-2.0-or-later
"""BRF26 (billmallard/pyEfis#807, AER-8967): the moving map's airways layer
draws from the procedures pack's CIFP ``airway_legs`` -- the rows
``AirwayGraph`` routes on -- and falls back to NASR ``awy_segments`` when no
usable procedures pack is configured.

The procedures fixture is the real cycle-2611 V27 stretch ``test_airways``
pins, plus three constructed airways for the cases V27 has none of: a leg
crossing the whole query box with both ends outside it, a fix with no
position, and an airway nowhere near the box. Expected segments are always
built from ``AirwayGraph.legs()``, one airway at a time, never from
``segments()`` -- the scan under test."""

import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest

from pyefis.flightplan.airways import AirwayGraph
from pyefis.instruments import map as moving_map
from pyefis.instruments.map.layers.navaids import AirwaysLayer
from tests.flightplan.test_airways import GVO, _SCHEMA, _V27_LEGS

LAT0, LON0 = GVO
RANGE = 20.0
W = H = 400

_CROSSER = [  # both ends ~2 deg from GVO, the leg passes 6 NM east of it
    (100, "XSOUT", (LAT0 - 2.0, LON0 + 0.12), "waypoint", 5000, 17500, None),
    (110, "XNORT", (LAT0 + 2.0, LON0 + 0.12), "waypoint", None, None, None),
]
_HOLED = [   # the middle fix has no position: neither leg touching it draws
    (100, "HOLEA", (LAT0 + 0.10, LON0 - 0.20), "waypoint", 5000, 17500, None),
    (110, "HOLEB", (None, None), "waypoint", 5000, 17500, None),
    (120, "HOLEC", (LAT0 + 0.20, LON0 - 0.10), "waypoint", 5000, 17500, None),
    (130, "HOLED", (LAT0 + 0.25, LON0 - 0.05), "waypoint", None, None, None),
]
_FAR = [     # Iowa: outside every box here
    (100, "FARAA", (41.5, -93.0), "waypoint", 3000, 17500, None),
    (110, "FARBB", (41.8, -92.5), "waypoint", None, None, None),
]


def _procedures(path, airways=(("V27", _V27_LEGS), ("X1", _CROSSER),
                               ("X2", _HOLED), ("X3", _FAR))):
    con = sqlite3.connect(str(path))
    con.executescript(_SCHEMA)
    for ident, legs in airways:
        aid = con.execute("INSERT INTO airways (ident, cycle) VALUES (?, ?)",
                          (ident, "2611")).lastrowid
        for seq, fix_id, (lat, lon), fix_type, lo, hi, direction in legs:
            con.execute(
                "INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, "
                "fix_lon, fix_type, min_alt_ft, max_alt_ft, direction) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (aid, seq, fix_id, lat, lon, fix_type, lo, hi, direction))
    con.commit()
    con.close()
    return str(path)


def _navaids(path):
    """A NASR navaids pack whose only airway, N1, is not in the CIFP
    fixture, so a drawn N1 means the layer read NASR."""
    con = sqlite3.connect(str(path))
    con.executescript("""
        CREATE TABLE awy_segments (awy_id TEXT, seq INTEGER, p1 TEXT,
          lat1 REAL, lon1 REAL, p2 TEXT, lat2 REAL, lon2 REAL);
        CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO pack_meta VALUES ('kind', 'navaids');""")
    con.execute("INSERT INTO awy_segments VALUES ('N1', 0, 'A', ?, ?, 'B', ?, ?)",
                (LAT0 - 0.1, LON0, LAT0 + 0.1, LON0))
    con.commit()
    con.close()
    return str(path)


_OPEN = []


@pytest.fixture(autouse=True)
def _close_layers():
    yield
    while _OPEN:
        con = _OPEN.pop()._con
        if con is not None:
            con.close()


def _layer(**opts):
    lay = AirwaysLayer()
    lay.configure(SimpleNamespace(perf=None, **opts))
    _OPEN.append(lay)
    return lay


def _collect(lay, lat0=LAT0, lon0=LON0, range_nm=RANGE):
    """One collect through the worker's own entry point."""
    return lay._work((None, lat0, lon0, range_nm))


def _graph_pairs(path):
    """Every airway's consecutive-leg pairs, from ``AirwayGraph.legs``."""
    graph = AirwayGraph(path)
    con = sqlite3.connect(path)
    idents = [r[0] for r in con.execute("SELECT ident FROM airways ORDER BY id")]
    con.close()
    out = []
    for ident in idents:
        legs = graph.legs(ident)
        for a, b in zip(legs, legs[1:]):
            if None not in (a.lat, a.lon, b.lat, b.lon):
                out.append((ident, a.lat, a.lon, b.lat, b.lon))
    graph.close()
    return out


def _meets(row, box):
    _, la1, lo1, la2, lo2 = row
    a, b, c, d = box
    return (max(la1, la2) >= a and min(la1, la2) <= b
            and max(lo1, lo2) >= c and min(lo1, lo2) <= d)


@pytest.fixture
def packs(tmp_path):
    return SimpleNamespace(procedures=_procedures(tmp_path / "procedures.sqlite"),
                           navaids=_navaids(tmp_path / "navaids.sqlite"))


# --- the CIFP source ----------------------------------------------------

def test_the_collected_segments_are_the_graphs_leg_pairs_in_the_box(packs):
    lay = _layer(navaid_db_path=packs.navaids,
                 procedures_db_path=packs.procedures)
    box = lay._bbox(LAT0, LON0, RANGE)
    want = [r for r in _graph_pairs(packs.procedures) if _meets(r, box)]
    got = [tuple(r) for r in _collect(lay)]
    assert got == want
    # The box is a real cut: V27 has legs on both sides of it.
    v27 = [r for r in _graph_pairs(packs.procedures) if r[0] == "V27"]
    assert 0 < sum(r[0] == "V27" for r in got) < len(v27)
    assert not any(r[0] in ("N1", "X3") for r in got)


def test_a_leg_crossing_the_box_with_both_ends_outside_is_kept(packs):
    lay = _layer(procedures_db_path=packs.procedures)
    a, b, c, d = lay._bbox(LAT0, LON0, RANGE)
    (_, la1, _, la2, _), = [r for r in _graph_pairs(packs.procedures)
                            if r[0] == "X1"]
    assert la1 < a and la2 > b          # neither end is in the box
    assert [r for r in _collect(lay) if r[0] == "X1"]


def test_a_fix_with_no_position_drops_both_legs_it_ends(packs):
    got = [r for r in _collect(_layer(procedures_db_path=packs.procedures))
           if r[0] == "X2"]
    assert got == [("X2", LAT0 + 0.20, LON0 - 0.10, LAT0 + 0.25, LON0 - 0.05)]


def test_the_graph_yields_no_segment_ending_at_a_fix_with_no_position(packs):
    graph = AirwayGraph(packs.procedures)
    try:
        assert [s for s in graph.segments() if s[0] == "X2"] == [
            ("X2", LAT0 + 0.20, LON0 - 0.10, LAT0 + 0.25, LON0 - 0.05)]
    finally:
        graph.close()


def test_segments_are_read_once_not_per_collect(packs, monkeypatch):
    lay = _layer(procedures_db_path=packs.procedures)
    calls = []
    real = lay._graph.segments
    monkeypatch.setattr(lay._graph, "segments",
                        lambda: calls.append(1) or real())
    first = _collect(lay)
    _collect(lay, LAT0 + 0.3, LON0 - 0.3)
    assert first and calls == [1]


def test_the_drawn_lines_are_the_collected_cifp_segments(packs, qapp):
    """Paint the collected snapshot through a recording painter: every
    line drawn is a graph leg pair, and every pair with an end on screen
    is drawn."""
    lay = _layer(procedures_db_path=packs.procedures)
    x = moving_map.MapTransform(LAT0, LON0, RANGE, 0.0, W, H, 0.5)
    x.defer_render = True
    lay._snap = (lay._key(x), _collect(lay))

    class Rec:
        def __init__(self):
            self.lines = []
            self.texts = []

        def setPen(self, pen):
            pass

        def setFont(self, font):
            pass

        def drawLine(self, line):
            self.lines.append((round(line.x1(), 3), round(line.y1(), 3),
                               round(line.x2(), 3), round(line.y2(), 3)))

        def drawText(self, rect, flags, text):
            self.texts.append(text)

    rec = Rec()
    lay.paint(rec, x)

    def screen(row):
        sx, sy = x.to_screen_xy(np.array([row[1], row[3]]),
                                np.array([row[2], row[4]]))
        return (round(float(sx[0]), 3), round(float(sy[0]), 3),
                round(float(sx[1]), 3), round(float(sy[1]), 3))

    def on(px, py):
        return 0 <= px <= W and 0 <= py <= H

    pairs = {screen(r): r for r in _graph_pairs(packs.procedures)}
    assert rec.lines and set(rec.lines) <= set(pairs)
    for s, r in pairs.items():
        if on(s[0], s[1]) or on(s[2], s[3]):
            assert s in rec.lines, r
    # Labels are the airway idents (one per airway, where its first
    # collected segment's midpoint is on screen).
    assert rec.texts and set(rec.texts) <= {r[0] for r in pairs.values()}


# --- with no procedures pack --------------------------------------------

def test_no_procedures_pack_configured_draws_nasr(packs):
    lay = _layer(navaid_db_path=packs.navaids)
    assert lay._graph is None
    assert [r[0] for r in _collect(lay)] == ["N1"]


@pytest.mark.parametrize("bad", ["missing", "not_procedures"])
def test_an_unusable_procedures_pack_falls_back_to_nasr(packs, tmp_path,
                                                        caplog, bad):
    path = tmp_path / ("%s.sqlite" % bad)
    if bad == "not_procedures":
        con = sqlite3.connect(str(path))
        con.executescript("CREATE TABLE t (x);")
        con.close()
    lay = _layer(navaid_db_path=packs.navaids, procedures_db_path=str(path))
    assert lay._graph is None
    assert [r[0] for r in _collect(lay)] == ["N1"]
    assert "drawing NASR airways" in caplog.text


def test_a_procedures_pack_alone_draws_without_a_navaid_pack(packs):
    lay = _layer(procedures_db_path=packs.procedures)
    x = moving_map.MapTransform(LAT0, LON0, RANGE, 0.0, W, H, 0.5)
    x.defer_render = True
    assert not lay.is_settled(x)        # it has something to collect
    assert {r[0] for r in _collect(lay)} == {"V27", "X1", "X2"}


def test_neither_pack_leaves_the_layer_off(qapp):
    lay = _layer()
    x = moving_map.MapTransform(LAT0, LON0, RANGE, 0.0, W, H, 0.5)
    assert lay.is_settled(x) and lay._snapshot(x, lay._max_range) is None


def test_the_map_widget_carries_the_option_with_an_empty_default(fix, qtbot):
    from pyefis.screens import screenbuilder_factory as factory
    assert factory.REGISTRY["moving_map"].prop("procedures_db_path").default == ""
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    assert w.procedures_db_path == ""
