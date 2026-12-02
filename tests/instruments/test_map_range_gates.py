#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""DCLTR5 (CAP-217, billmallard/pyEfis#691): every moving-map range gate is
a per-layer screen option, with the old code constant as its default.

Each test paints the real layer into an image and counts ink. Whether the
gated part draws at a range is measured against the same layer, at the same
range, with that part stripped from its data (no rows, an empty label, the
flight plan's symbol painter stubbed out): anything more than that baseline
is the gated part. The baseline never uses the new options, so the dev-gate
test runs unchanged on dev, and a label gate is measured with the symbols
in both pictures."""

import numpy as np
import pytest
from PyQt6.QtGui import QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import layers as map_layers
from pyefis.instruments.map.layers import airports as airports_layer
from pyefis.instruments.map.layers import flight_plan as fp_layer
from pyefis.instruments.map.layers import navaids as navaids_layer
from pyefis.instruments.map.layers.rivers import RiversLayer
from pyefis.instruments.map.layers.roads import RoadsLayer
from pyefis.screens import screenbuilder_factory as factory
from tests.instruments.test_map_flight_plan_layer import _owner, _publish_plan

LAT0, LON0 = 34.0, -119.0
W = H = 400

#: option -> (layer id, the constant it replaced on dev)
GATES = {
    "airports_max_nm": ("airports", 80.0),
    "airports_ident_max_nm": ("airports", 40.0),
    "navaids_max_nm": ("navaids", 160.0),
    "navaids_freq_max_nm": ("navaids", 40.0),
    "fixes_max_nm": ("fixes", 20.0),
    "airways_max_nm": ("airways", 160.0),
    "airways_label_max_nm": ("airways", 80.0),
    "flight_plan_max_nm": ("flight_plan", 160.0),
    "flight_plan_ident_max_nm": ("flight_plan", 80.0),
    "roads_max_nm": ("roads", 80.0),
    "rivers_max_nm": ("rivers", 60.0),
}


class _Owner:
    perf = None

    def __init__(self, **opts):
        for k, v in opts.items():
            setattr(self, k, v)


class _Ready:
    ready = True


class _FakeHighwayDB:
    """One line of every class through the map centre, north-south."""

    ready = True

    def __init__(self, classes=("motorway", "river")):
        class L:
            def __init__(self, fclass):
                self.vertices = np.array([[LAT0 - 0.5, LON0],
                                          [LAT0 + 0.5, LON0]],
                                         dtype=np.float32)
                self.fclass = fclass
        self._lines = [L(c) for c in classes]

    def polylines_in_range(self, lat, lon, range_nm, classes=None):
        for line in self._lines:
            if classes is None or line.fclass in classes:
                yield line


def _xform(range_nm):
    x = moving_map.MapTransform(LAT0, LON0, range_nm, 0.0, W, H, 0.5)
    x.defer_render = True       # never start a worker; snapshots are injected
    return x


def _paint(layer, x):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    layer.paint(p, x)
    p.end()
    buf = img.constBits()
    buf.setsize(img.sizeInBytes())
    px = np.frombuffer(buf, np.uint32).reshape(H, img.bytesPerLine() // 4)
    return int(np.count_nonzero(px[:, :W] & 0xFFFFFF))


def _airports(opts, x, strip):
    lay = airports_layer.AirportsLayer()
    # The rows are injected, not collected, so DCLTR7's far band (which
    # thins in the collect) is switched off: this measures the full gate.
    lay.configure(_Owner(airports_far_max_nm=0, **opts))
    lay._db_all = lay._db_paved = _Ready()
    rows = [{"icao": "" if strip == "airports_ident_max_nm" else "KABC",
             "lat": LAT0, "lon": LON0, "longest": 3000.0, "hard": False,
             "rwys": [], "runways": [], "span_nm": 0.0}]
    lay._snap = (lay._key(x), [] if strip == "airports_max_nm" else rows)
    return lay


def _db_layer(cls, max_option, row, label_option=None, label_col=0,
              stripped_label=""):
    def build(opts, x, strip):
        lay = cls()
        lay.configure(_Owner(navaid_db_path="navaids.sqlite", **opts))
        r = list(row)
        if strip == label_option:
            r[label_col] = stripped_label
        lay._snap = (lay._key(x), [] if strip == max_option else [tuple(r)])
        return lay
    return build


def _highway_layer(cls, max_option):
    def build(opts, x, strip):
        lay = cls()
        lay.configure(_Owner(**opts))
        lay._db = _FakeHighwayDB()
        # The window image is rendered by an ungated twin (its coarsest
        # band reaches everywhere), so only the tested layer's own paint
        # gate decides whether it shows.
        twin = cls()
        twin._owner = _Owner()
        twin._db = lay._db if strip != max_option else _FakeHighwayDB(())
        twin._BAND_BASE = ((1e9, cls._BAND_BASE[-1][1]),)
        twin._max_nm = 1e9
        key = lay._key(x)
        img, meta = twin._render((key, x.lat0, x.lon0, x.range_nm, x.w,
                                  x.cover_h, x.range_px))
        lay._img = (img, key, meta)
        return lay
    return build


BUILD = {
    "airports": _airports,
    "navaids": _db_layer(navaids_layer.NavaidsLayer, "navaids_max_nm",
                         ("ABC", "VORTAC", "112.30", LAT0, LON0),
                         "navaids_freq_max_nm", 2, None),
    "fixes": _db_layer(navaids_layer.FixesLayer, "fixes_max_nm",
                       ("FIXXA", LAT0, LON0)),
    "airways": _db_layer(navaids_layer.AirwaysLayer, "airways_max_nm",
                         ("V27", LAT0 - 0.2, LON0, LAT0 + 0.2, LON0),
                         "airways_label_max_nm", 0, ""),
    "roads": _highway_layer(RoadsLayer, "roads_max_nm"),
    "rivers": _highway_layer(RiversLayer, "rivers_max_nm"),
}


def _strip_flight_plan(lay, strip):
    """Stub the symbol painter (symbols and idents) or turn its idents
    off; the legs, never gated, draw in both pictures."""
    paint_symbols = lay._paint_symbols
    if strip == "flight_plan_max_nm":
        lay._paint_symbols = lambda p, x, symbols, show_labels: {}
    elif strip == "flight_plan_ident_max_nm":
        lay._paint_symbols = (lambda p, x, symbols, show_labels:
                              paint_symbols(p, x, symbols, False))


@pytest.fixture
def ink(fix, qtbot):
    """``ink(layer_id, opts, range_nm, strip=None)``: pixels the layer
    paints, with the part the *strip* option gates removed."""
    plan = []

    def measure(layer_id, opts, range_nm, strip=None):
        x = _xform(range_nm)
        if layer_id == "flight_plan":
            if not plan:
                plan.append(_publish_plan(fix, 2))
            owner = _owner(qtbot)
            for k, v in opts.items():
                setattr(owner, k, v)
            lay = fp_layer.FlightPlanLayer()
            lay.configure(owner)
            _strip_flight_plan(lay, strip)
        else:
            lay = BUILD[layer_id](opts, x, strip)
        return _paint(lay, x)
    return measure


@pytest.fixture
def drawn(ink):
    """``drawn(option, value, range_nm)``: does the part *option* gates
    draw at *range_nm*? ``value`` None leaves the option unset (dev)."""
    def check(option, value, range_nm):
        layer_id = GATES[option][0]
        opts = {} if value is None else {option: value}
        return ink(layer_id, opts, range_nm) > ink(layer_id, opts, range_nm,
                                                   strip=option)
    return check


@pytest.mark.parametrize("option", sorted(GATES))
def test_unset_option_gates_where_dev_did(drawn, option):
    """A screen without the option draws exactly to the old constant."""
    old = GATES[option][1]
    assert drawn(option, None, old * 0.9)
    assert drawn(option, None, old)
    assert not drawn(option, None, old * 1.1)


@pytest.mark.parametrize("option", sorted(GATES))
def test_raised_option_draws_past_old_gate(drawn, option):
    """Raised by half: draws past the old constant, stops at the new gate.
    Fails on dev, which ignores the option and stops at the constant."""
    old = GATES[option][1]
    new = old * 1.5
    assert drawn(option, new, (old + new) / 2)
    assert drawn(option, new, new)
    assert not drawn(option, new, new * 1.1)


@pytest.mark.parametrize("option", sorted(GATES))
def test_lowered_option_stops_at_new_gate(drawn, option):
    """Lowered by half: stops at the new gate, inside the old constant.
    Fails on dev, which draws on out to the constant."""
    old = GATES[option][1]
    new = old / 2
    assert drawn(option, new, new * 0.9)
    assert not drawn(option, new, (old + new) / 2)


def test_lowered_roads_gate_leaves_inner_bands():
    """Only the last band's outer edge moves: a roads gate inside the
    40 NM trunk band hides the layer past it, and keeps the trunk band's
    classes inside it."""
    lay = RoadsLayer()
    lay.configure(_Owner(roads_max_nm=30.0))
    assert set(lay._classes_for_range(25.0)) == {
        "motorway", "motorway_link", "trunk", "trunk_link"}
    assert lay._classes_for_range(35.0) is None
    lay.configure(_Owner(roads_max_nm=120.0))
    assert set(lay._classes_for_range(15.0)) == {
        "motorway", "motorway_link", "trunk", "trunk_link", "primary",
        "primary_link"}
    assert set(lay._classes_for_range(100.0)) == {"motorway",
                                                  "motorway_link"}


def _map_spec():
    return next(s for t, s in factory.REGISTRY.items() if t == "moving_map")


def test_options_declared_with_label_help_and_minimum():
    props = {p.name: p for p in _map_spec().properties}
    for option, (_, old) in GATES.items():
        p = props[option]
        assert p.kind == "number" and p.minimum == 0
        assert p.default == old
        assert p.label and p.help


def test_unconfigured_screen_keeps_dev_gates(fix, qtbot):
    """A screen that sets none of the options: the widget's defaults, and
    every layer's effective gate, are dev's constants exactly."""
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m._build_layers()
    for option, (_, old) in GATES.items():
        assert getattr(m, option) == old
    lay = {layer.id: layer for layer in m._layers}
    assert lay["airports"]._max_nm == 80.0
    assert lay["airports"]._ident_max_nm == 40.0
    assert lay["navaids"]._max_range == 160.0
    assert lay["navaids"]._freq_max_nm == 40.0
    assert lay["fixes"]._max_range == 20.0
    assert lay["airways"]._max_range == 160.0
    assert lay["airways"]._label_max_nm == 80.0
    assert lay["flight_plan"]._max_nm == 160.0
    assert lay["flight_plan"]._ident_max_nm == 80.0
    assert lay["roads"]._max_nm == 80.0
    assert lay["rivers"]._max_nm == 60.0
    # The band tables themselves are untouched.
    assert RoadsLayer._BAND_BASE[-1][0] == 80.0
    assert RiversLayer._BAND_BASE[-1][0] == 60.0


@pytest.mark.parametrize("value, want", [
    (None, 25.0), ("", 25.0), ("wide", 25.0), ([1], 25.0),
    ("35", 35.0), (0, 0.0), (-5, 0.0), (300, 300.0)])
def test_range_gate_reads_the_option(value, want):
    owner = _Owner() if value is None else _Owner(gate=value)
    assert map_layers.range_gate(owner, "gate", 25.0) == want
