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

"""GLIDE5 (CAP-505): the glide ring map layer, its reason text, the WIND
HELD mark, the reachable airports and the ``MAPGLIDE`` toggle.

Requirements MAP-GLD-001 to MAP-GLD-007, ``docs/moving_map_spec.md``
section 5.16. The keys are fix-gateway's ``database/glide.yaml``, defined
here on the in-memory database with their real types and ``tol``; the
layer is the real one, on a real ``MapTransform``, painted into a QImage
through a painter that records what it draws."""

import math

import pytest
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis.flightplan.geo import EARTH_RADIUS_NM
from pyefis.instruments import map as moving_map
from pyefis.instruments.map import MapTransform
from pyefis.instruments.map.layers import airports as airports_mod
from pyefis.instruments.map.layers import glide as glide_mod
from pyefis.instruments.map.layers.airports import AirportsLayer
from tests.instruments.test_map_declutter import _new_map
from tests.instruments.test_map_flight_category import (
    AIRPORTS, CENTRE, _mkdb, _Owner)
from tests.instruments.test_map_layer_toggles import _tap_toggle

W = H = 600
#: GLDAPT<j> rows the in-memory gateway carries (fix-gateway's j).
J = 5
#: A ring no reach model would draw: each radial a different length, so a
#: point drawn on the wrong bearing or from the wrong key is caught.
RING = [4.0 + 0.25 * i for i in range(36)]


class _Rec(QPainter):
    """A real painter on a QImage that also records each polygon and each
    text it is asked to draw."""

    def __init__(self, img):
        super().__init__(img)
        self.polygons = []
        self.texts = []

    def drawPolygon(self, poly, *a):
        self.polygons.append([(poly[i].x(), poly[i].y())
                              for i in range(poly.count())])
        return super().drawPolygon(poly, *a)

    def drawText(self, *a):
        self.texts.append(a[-1])
        return super().drawText(*a)


def _define(fix, key, dtype, lo, hi, value, units=""):
    fix.db.define_item(key, key, dtype, lo, hi, units, 3000, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False
    return item


def _define_block(fix, status=0, ring=RING, airports=()):
    """The GLD* block as the glide plugin leaves it on a good tick."""
    _define(fix, "GLDSTAT", "int", 0, 255, status)
    for i, nm in enumerate(ring, 1):
        _define(fix, "GLDRNG%d" % i, "float", 0.0, 999.9, nm, "nM")
    _define(fix, "GLDAPTCNT", "int", 0, 99, len(airports))
    for j in range(1, J + 1):
        it = _define(fix, "GLDAPT%d" % j, "str", 0, 0,
                     airports[j - 1] if j <= len(airports) else "")
        it.fail = j > len(airports)


def _ring_items(fix):
    return [fix.db.get_item("GLDRNG%d" % i) for i in range(1, 37)]


def _status(fix, value):
    fix.db.set_value("GLDSTAT", value)


def _invalidate(fix, status):
    """The plugin's tick with an input missing: the bit set, every ring and
    list key failed (fix-gateway plugins/glide publish())."""
    _status(fix, status)
    for it in _ring_items(fix) + [fix.db.get_item("GLDAPTCNT")]:
        it.fail = True


def _layer(fix, owner=None):
    lay = glide_mod.GlideLayer()
    lay.configure(owner if owner is not None else _Owner(), db=fix.db)
    return lay


def _xform(rot_deg=0.0, range_nm=20.0, lat=CENTRE[0], lon=CENTRE[1]):
    return MapTransform(lat, lon, range_nm, rot_deg, W, H, 0.5)


def _paint(lay, x=None):
    """The layer on, painted as the map paints it: its layer image, then
    its screen-space overlay (the label)."""
    x = x or _xform()
    lay.enabled = True
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(16, 24, 32))
    p = _Rec(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    lay.paint(p, x)
    lay.paint_overlay(p, x, [])
    p.end()
    return p, x, img


def _rings(p):
    """The ring outlines drawn: casing then ink, the same points twice."""
    return p.polygons


# --- MAP-GLD-001: the ring is drawn from the keys ----------------------------

@pytest.mark.parametrize("rot_deg", [0.0, 37.0])
def test_map_gld_001_drawn_points_are_the_planted_ring(fix, qtbot, rot_deg):
    """MAP-GLD-001: a ring planted in the database is drawn as one closed
    outline through its 36 points, GLDRNG<i> at its published distance on
    true bearing (i - 1) * 10 deg from ownship, north up and track up."""
    _define_block(fix)
    lay = _layer(fix)
    p, x, _img = _paint(lay, _xform(rot_deg=rot_deg))
    casing, ink = _rings(p)
    assert casing == ink and len(ink) == 36
    for i, pt in enumerate(ink):
        # Where a radial of RING[i] NM on true (i - 1) * 10 deg lands on
        # this screen, worked from the screen's own scale and rotation. The
        # map's local plane against the plugin's great circle differs by a
        # fraction of a pixel at these distances.
        a = math.radians(10.0 * i - rot_deg)
        r = x.nm_to_px(RING[i])
        want = (x.cx + r * math.sin(a), x.cy - r * math.cos(a))
        assert math.hypot(pt[0] - want[0], pt[1] - want[1]) < 0.5, i


def test_map_gld_001_ring_is_centred_on_ownship_not_the_view(fix, qtbot):
    """The ring is around ownship: a panned view (centre off ownship) moves
    the ring with ownship's screen point."""
    _define_block(fix, ring=[5.0] * 36)
    owner = _Owner()
    owner._lat, owner._lon = CENTRE[0] + 0.05, CENTRE[1]
    lay = _layer(fix, owner)
    p, x, _img = _paint(lay)
    own = x.to_screen(owner._lat, owner._lon)
    ink = _rings(p)[-1]
    cx = sum(q[0] for q in ink) / 36.0
    cy = sum(q[1] for q in ink) / 36.0
    assert (cx, cy) == pytest.approx((own.x(), own.y()), abs=0.5)


def test_map_gld_001_a_new_ring_is_drawn_as_written(fix, qtbot):
    """No last ring held: the next paint draws the values now on the bus."""
    _define_block(fix, ring=[5.0] * 36)
    lay = _layer(fix)
    fix.db.set_value("GLDRNG10", 9.0)              # true 090
    p, x, _img = _paint(lay)
    pt = _rings(p)[-1][9]
    want = (x.cx + x.nm_to_px(9.0), x.cy)
    assert math.hypot(pt[0] - want[0], pt[1] - want[1]) < 0.5


def test_map_gld_001_a_key_change_asks_for_a_frame(fix, qtbot):
    """A GLD* write repaints through the map's frame clock, from any thread
    (request_frame), never through update()."""
    _define_block(fix)
    owner = _Owner()
    lay = _layer(fix, owner)
    assert lay.enabled is False                    # MAPGLIDE's initial
    before = owner.frames
    fix.db.set_value("GLDRNG3", 11.0)
    _status(fix, glide_mod.WIND_HELD)
    fix.db.get_item("GLDSTAT").old = True
    assert owner.frames >= before + 3


def test_map_gld_001_glide_draws_under_airports_route_and_traffic():
    """Behind the route and traffic (section 4), and under the airports it
    marks, which paint after it on the same frame."""
    from pyefis.instruments.map.layers import LAYER_REGISTRY
    from pyefis.instruments.map.layers import flight_plan, traffic  # noqa: F401
    z = {lid: cls.z for lid, cls in LAYER_REGISTRY.items()}
    assert z["glide"] < z["airports"] < z["flight_plan"] < z["traffic"]


# --- MAP-GLD-002: no ring without a valid status, and the reason -------------

@pytest.mark.parametrize("bit, reason", glide_mod.REASONS)
def test_map_gld_002_each_ring_bit_removes_the_ring_and_says_why(
        fix, qtbot, bit, reason):
    """MAP-GLD-002: each ring bit of section 5's table (0x01 NO PERF to
    0x20 NO TERRAIN) leaves no ring, and the label names the bit."""
    _define_block(fix, airports=("KJZP",))
    lay = _layer(fix)
    _invalidate(fix, bit)
    p, x, _img = _paint(lay)
    assert _rings(p) == []
    assert p.texts == ["GLIDE " + reason]
    assert x.glide_airports == frozenset()


@pytest.mark.parametrize("bit, reason", glide_mod.REASONS)
def test_map_gld_002_the_status_alone_removes_the_ring(fix, qtbot, bit,
                                                       reason):
    """GLDSTAT decides, not the radials' flags: a ring bit set over radials
    still marked good draws no ring."""
    _define_block(fix)
    lay = _layer(fix)
    _status(fix, bit)
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + reason]


def test_map_gld_002_several_bits_name_the_first_and_count_the_rest(fix,
                                                                    qtbot):
    _define_block(fix)
    lay = _layer(fix)
    _invalidate(fix, glide_mod.NO_POSITION | glide_mod.NO_WIND
                | glide_mod.NO_TERRAIN)
    p, _x, _img = _paint(lay)
    assert p.texts == ["GLIDE NO POSITION +2"]


def test_map_gld_002_the_plugin_stopped(fix, qtbot):
    """The glide plugin stops: every GLD* key goes old within its 3 s tol
    (section 5's last row). No ring, and the reason says so."""
    _define_block(fix, airports=("KJZP",))
    lay = _layer(fix)
    for key in (["GLDSTAT", "GLDAPTCNT"] + ["GLDRNG%d" % i for i in range(1, 37)]
                + ["GLDAPT%d" % j for j in range(1, J + 1)]):
        fix.db.get_item(key).old = True
    p, x, _img = _paint(lay)
    assert _rings(p) == []
    assert p.texts == ["GLIDE " + glide_mod.NO_DATA]
    assert x.glide_airports == frozenset()


@pytest.mark.parametrize("key", ["GLDSTAT", "GLDRNG1", "GLDRNG36",
                                 "GLDAPTCNT", "GLDAPT1"])
def test_map_gld_002_any_one_key_old_removes_the_ring(fix, qtbot, key):
    """Any GLD* key old is the plugin not keeping up: no partial ring."""
    _define_block(fix, airports=("KJZP",))
    lay = _layer(fix)
    fix.db.get_item(key).old = True
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]


@pytest.mark.parametrize("flag", ["bad", "fail"])
def test_map_gld_002_a_flagged_status_removes_the_ring(fix, qtbot, flag):
    _define_block(fix)
    lay = _layer(fix)
    setattr(fix.db.get_item("GLDSTAT"), flag, True)
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]


@pytest.mark.parametrize("flag", ["bad", "fail"])
def test_map_gld_002_a_flagged_radial_under_a_valid_status(fix, qtbot, flag):
    """A valid status over a flagged radial is not repaired into a partial
    ring: no ring at all."""
    _define_block(fix)
    lay = _layer(fix)
    setattr(fix.db.get_item("GLDRNG18"), flag, True)
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"),
                                   -1.0, 1000.0, 1e300])
def test_map_gld_002_a_radial_that_is_not_a_reach_is_never_drawn(fix, qtbot,
                                                                  value):
    """NANDISP1: a radial that is not a finite number in GLDRNG's 0 to 999.9
    nm range, with good flags, leaves no ring (NO DATA). Drawn, a NaN or an
    infinite radial hung Qt's rasteriser and the CI runner with it."""
    _define_block(fix)
    lay = _layer(fix)
    fix.db.get_item("GLDRNG7")._value = value
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 1e300])
def test_map_gld_002_a_status_or_count_that_is_not_a_number(fix, qtbot,
                                                            value):
    _define_block(fix, airports=("KJZP",))
    lay = _layer(fix)
    fix.db.get_item("GLDAPTCNT")._value = value
    st = lay.state()
    assert st.airports == () or st.airports == ("KJZP",)
    fix.db.get_item("GLDSTAT")._value = value
    p, _x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]


@pytest.mark.parametrize("own", [(float("nan"), CENTRE[1]),
                                 (CENTRE[0], float("inf"))])
def test_map_gld_002_no_ring_at_a_position_that_is_not_a_number(fix, qtbot,
                                                                own):
    _define_block(fix, airports=("KJZP",))
    owner = _Owner()
    owner._lat, owner._lon = own
    lay = _layer(fix, owner)
    p, x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]
    assert x.glide_airports == frozenset()


def test_configure_reads_a_bounded_airport_list_from_any_database(fix):
    """A database that defines every key asked for (tools/render_instrument,
    behind the NaN sweep) must not make configure read GLDAPT<j> forever:
    the unbounded read grew without end and took the CI runner down. At most
    GLDAPTCNT's max (99) rows are read."""
    asked = []

    class _AnyKey:
        def get_item(self, key):
            asked.append(key)
            if len(asked) > 10000:
                raise AssertionError("configure never stops asking")
            return fix.db.get_item(key, create=True)

    _define_block(fix)
    lay = glide_mod.GlideLayer()
    lay.configure(_Owner(), db=_AnyKey())
    assert len(lay._airports) == glide_mod.MAX_AIRPORTS == 99
    assert len(asked) == 2 + 36 + 99


def test_map_gld_002_no_glide_keys_on_the_bus(fix, qtbot):
    """A gateway older than GLIDE2: the layer says NO DATA, never draws a
    ring, and never raises."""
    lay = _layer(fix)
    p, x, _img = _paint(lay)
    assert _rings(p) == [] and p.texts == ["GLIDE " + glide_mod.NO_DATA]
    assert x.glide_airports == frozenset()


def test_map_gld_002_the_ring_comes_back_when_the_status_clears(fix, qtbot):
    _define_block(fix)
    lay = _layer(fix)
    _invalidate(fix, glide_mod.NO_WIND)
    assert _rings(_paint(lay)[0]) == []
    _status(fix, 0)
    for it in _ring_items(fix):
        it.fail = False
    p, _x, _img = _paint(lay)
    assert len(_rings(p)[-1]) == 36


# --- MAP-GLD-003: the label calls the ring an estimate -----------------------

def test_map_gld_003_a_valid_ring_is_labelled_an_estimate(fix, qtbot):
    """MAP-GLD-003: whenever the ring is drawn, the label calls it an
    estimate, and the label is the only text the layer draws."""
    _define_block(fix)
    p, _x, _img = _paint(_layer(fix))
    assert p.texts == ["GLIDE EST"]


def test_map_gld_003_the_label_is_drawn_over_every_layer(fix, qtbot):
    """The label is screen-space overlay, drawn after every layer, so no
    airport ident or route text covers it: the layer image itself carries
    no text, and the overlay draws nothing while the layer is off."""
    _define_block(fix)
    lay = _layer(fix)
    lay.enabled = True
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = _Rec(img)
    lay.paint(p, _xform())
    assert p.texts == [] and len(p.polygons) == 2
    lay.enabled = False
    lay.paint_overlay(p, _xform(), [])
    p.end()
    assert p.texts == []


# --- MAP-GLD-004: WIND HELD --------------------------------------------------

def test_map_gld_004_wind_held_is_marked_and_clears(fix, qtbot):
    """MAP-GLD-004: 0x80 WIND HELD keeps the ring and the marked airports,
    and puts WIND HELD on the label; clearing the bit clears the mark."""
    _define_block(fix, airports=("KJZP",))
    lay = _layer(fix)
    _status(fix, glide_mod.WIND_HELD)
    p, x, _img = _paint(lay)
    assert len(_rings(p)[-1]) == 36
    assert p.texts == ["GLIDE EST  WIND HELD"]
    assert x.glide_airports == frozenset({"KJZP"})
    _status(fix, 0)
    p, x, _img = _paint(lay)
    assert len(_rings(p)[-1]) == 36
    assert p.texts == ["GLIDE EST"]
    assert x.glide_airports == frozenset({"KJZP"})


def test_map_gld_004_wind_held_with_the_ring_off_screen(fix, qtbot):
    """The mark goes with the label, not with the ring's pixels: zoomed in
    so far that the ring is off screen, WIND HELD still shows while the
    marked airports are drawn on the held wind."""
    _define_block(fix, ring=[80.0] * 36, airports=("KJZP",))
    lay = _layer(fix)
    _status(fix, glide_mod.WIND_HELD)
    p, x, _img = _paint(lay, _xform(range_nm=2.0))
    assert p.texts == ["GLIDE EST  WIND HELD"]
    assert x.glide_airports == frozenset({"KJZP"})


def test_map_gld_004_wind_held_is_ignored_on_an_invalid_ring(fix, qtbot):
    _define_block(fix)
    lay = _layer(fix)
    _invalidate(fix, glide_mod.WIND_HELD | glide_mod.NO_HEIGHT)
    p, _x, _img = _paint(lay)
    assert p.texts == ["GLIDE NO HEIGHT"]


# --- MAP-GLD-005: the reachable airports -------------------------------------

@pytest.fixture
def airports(tmp_path, qapp):
    db = tmp_path / "airports.sqlite"
    _mkdb(db)
    lay = AirportsLayer()
    lay.configure(_Owner(db))
    assert lay._db_all.ready
    return lay


def _frame(fix, airports, monkeypatch, x=None):
    """The glide layer, then the airports layer, on one transform, as the
    map paints them (z order); returns the airport marks drawn, as screen
    centres."""
    x = x or _xform(range_nm=40.0)
    key = airports._key(x)
    airports._snap = (key, airports._collect((key, x.lat0, x.lon0,
                                              x.range_nm)))
    marks = []
    real = airports_mod.paint_airport_mark
    monkeypatch.setattr(airports_mod, "paint_airport_mark",
                        lambda p, xx, c, r: (marks.append((c.x(), c.y())),
                                             real(p, xx, c, r)))
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(16, 24, 32))
    p = QPainter(img)
    lay = _layer(fix)
    lay.paint(p, x)
    airports.paint(p, x)
    p.end()
    return marks, x


def _centres(x, idents):
    out = set()
    for faa, icao, lat, lon, _s in AIRPORTS:
        if (icao or "K" + faa) in idents or faa in idents:
            c = x.to_screen(lat, lon)
            out.add((round(c.x(), 3), round(c.y(), 3)))
    return out


def test_map_gld_005_listed_airports_are_marked_by_ident(fix, airports,
                                                         monkeypatch):
    """MAP-GLD-005: each GLDAPT<j> up to GLDAPTCNT is marked on the airport
    the airports layer drew under that ident; no other airport is."""
    _define_block(fix, airports=("KJZP", "06C", "KLNP"))
    marks, x = _frame(fix, airports, monkeypatch)
    assert x.glide_airports == frozenset({"KJZP", "06C", "KLNP"})
    got = {(round(a, 3), round(b, 3)) for a, b in marks}
    assert got == _centres(x, {"KJZP", "06C", "KLNP"})


def test_map_gld_005_rows_past_the_count_are_not_marked(fix, airports,
                                                       monkeypatch):
    _define_block(fix, airports=("KJZP", "KLNP"))
    fix.db.set_value("GLDAPTCNT", 1)
    marks, x = _frame(fix, airports, monkeypatch)
    assert x.glide_airports == frozenset({"KJZP"})
    assert {(round(a, 3), round(b, 3)) for a, b in marks} == _centres(
        x, {"KJZP"})


def test_map_gld_005_an_ident_not_in_the_pack_marks_nothing(fix, airports,
                                                           monkeypatch):
    _define_block(fix, airports=("KXYZ",))
    marks, _x = _frame(fix, airports, monkeypatch)
    assert marks == []


def test_map_gld_005_no_airports_keeps_the_ring_and_marks_none(
        fix, airports, monkeypatch, qtbot):
    """0x40 NO AIRPORTS: the ring stands (section 5), no airport is marked,
    and the label says so, so no marks never reads as none in reach."""
    _define_block(fix, airports=("KJZP",))
    _status(fix, glide_mod.NO_AIRPORTS)
    fix.db.get_item("GLDAPTCNT").fail = True
    marks, x = _frame(fix, airports, monkeypatch)
    assert marks == [] and x.glide_airports == frozenset()
    p, _x, _img = _paint(_layer(fix))
    assert len(_rings(p)[-1]) == 36
    assert p.texts == ["GLIDE EST  NO AIRPORTS"]


@pytest.mark.parametrize("bit", [b for b, _r in glide_mod.REASONS])
def test_map_gld_005_an_invalid_ring_marks_no_airport(fix, airports,
                                                      monkeypatch, bit):
    _define_block(fix, airports=("KJZP",))
    _status(fix, bit)
    marks, _x = _frame(fix, airports, monkeypatch)
    assert marks == []


def test_map_gld_005_glide_off_marks_no_airport(fix, airports, monkeypatch):
    """The marks belong to the glide layer: with it not painted (off or
    decluttered), the airports layer draws none."""
    _define_block(fix, airports=("KJZP",))
    x = _xform(range_nm=40.0)
    key = airports._key(x)
    airports._snap = (key, airports._collect((key, x.lat0, x.lon0,
                                              x.range_nm)))
    marks = []
    monkeypatch.setattr(airports_mod, "paint_airport_mark",
                        lambda p, xx, c, r: marks.append(c))
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    airports.paint(p, x)
    p.end()
    assert marks == []


# --- MAP-GLD-006/007: the toggle and declutter, on the real map --------------

def _define_mapglide(fix, value=False):
    """fix-gateway GLIDE2's key: bool, initial off."""
    fix.db.define_item("MAPGLIDE", "MAPGLIDE", "bool", 0, 1, "", 0, "")
    fix.db.set_value("MAPGLIDE", value)
    item = fix.db.get_item("MAPGLIDE")
    item.bad = item.fail = False


def _map(qtbot, **opts):
    m = _new_map(qtbot, **dict(dict(layer_nexrad=False,
                                    layer_flight_category=False,
                                    layer_terrain=False,
                                    layer_range_rings=False,
                                    orientation="north_up", range_nm=20.0,
                                    layer_panel=True), **opts))
    m.resize(W, H)
    m._lat, m._lon = CENTRE
    return m


def _glide(m):
    layer, = [la for la in m._layers if la.id == "glide"]
    return layer


def _painted_rings(m, monkeypatch):
    """Run the map's own _paint_layers and record the glide layer's state
    on each paint of it."""
    seen = []
    lay = _glide(m)
    real = lay.paint
    monkeypatch.setattr(lay, "paint",
                        lambda p, x: (seen.append(lay.state()), real(p, x)))
    m.update()
    m.grab()
    return seen


def test_map_gld_006_off_by_default_and_on_by_the_screen(fix, qtbot):
    """MAP-GLD-006: the layer starts off, MAPGLIDE's initial, unless the
    screen turns it on."""
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m._build_layers()
    assert _glide(m).enabled is False
    assert _glide(m).pilot_toggle
    assert _glide(_map(qtbot, layer_glide=True)).enabled is True


def test_map_gld_006_layer_keys_binds_mapglide(fix, qtbot, monkeypatch):
    """layer_keys MAP binds the layer to MAPGLIDE: a write turns it on and
    off, and a tap on its toggle publishes the new state there."""
    _define_mapglide(fix, False)
    _define_block(fix)
    m = _map(qtbot, layer_keys="MAP", layer_glide=False)
    m.init_live_bindings(m._live_binding_specs())
    assert {item.key for b, item, _s in m._live_binds
            if b.attr == "layer_glide"} == {"MAPGLIDE"}
    assert _painted_rings(m, monkeypatch) == []
    fix.db.set_value("MAPGLIDE", True)
    assert _glide(m).enabled
    assert len(_painted_rings(m, monkeypatch)) == 1
    _tap_toggle(m, "glide")
    assert not _glide(m).enabled
    assert fix.db.get_item("MAPGLIDE").value is False
    _tap_toggle(m, "glide")
    assert fix.db.get_item("MAPGLIDE").value is True


def test_map_gld_007_declutter_level_4_hides_the_ring(fix, qtbot,
                                                      monkeypatch):
    """MAP-GLD-007: subject to declutter, with the airports it marks: level
    4 hides it, below that it draws, and declutter never changes
    ``enabled``."""
    _define_block(fix)
    m = _map(qtbot, layer_glide=True)
    for level in range(4):
        m.declutter = level
        assert len(_painted_rings(m, monkeypatch)) == 1, level
    m.declutter = 4
    assert _painted_rings(m, monkeypatch) == []
    assert _glide(m).enabled
    # and the label goes with it
    labels = []
    lay = _glide(m)
    monkeypatch.setattr(lay, "_paint_label",
                        lambda p, x, text, pal: labels.append(text))
    m.update()
    m.grab()
    assert labels == []
    m.declutter = 3
    m.update()
    m.grab()
    assert labels == ["GLIDE EST"]


def test_map_gld_006_the_ring_and_label_reach_the_glass(fix, qtbot):
    """Through the real paint path: the ring's colour is on the frame along
    true north at its radius, and gone when the status goes invalid."""
    _define_block(fix, ring=[10.0] * 36)
    m = _map(qtbot, layer_glide=True, layer_airports=False,
             layer_airspace=False, layer_roads=False, layer_rivers=False)
    want = glide_mod.STANDARD_PALETTE["glide_ring"]

    def ring_px():
        """The colours in a 5x5 patch on the ring's vertex at true north."""
        m.update()
        img = m.grab().toImage()
        x = m._layer_x
        (lat, lon), = glide_mod.ring_points(CENTRE[0], CENTRE[1],
                                            [(0.0, 10.0)])
        top = x.to_screen(lat, lon)
        cx, cy = int(round(top.x())), int(round(top.y()))
        return {img.pixelColor(cx + dx, cy + dy).getRgb()[:3]
                for dx in range(-2, 3) for dy in range(-2, 3)}

    assert tuple(want[:3]) in ring_px()
    _invalidate(fix, glide_mod.NO_WIND)
    assert tuple(want[:3]) not in ring_px()


def test_ring_points_follow_the_plugins_great_circle():
    """The projection helper is the plugin's geometry: one radial 60 NM
    north is one degree of latitude on the 3440.065 NM sphere."""
    (lat, lon), = glide_mod.ring_points(10.0, 20.0, [(0.0, 60.0)])
    assert lat == pytest.approx(10.0 + math.degrees(60.0 / EARTH_RADIUS_NM))
    assert lon == pytest.approx(20.0)
