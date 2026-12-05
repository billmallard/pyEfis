"""DCLTR7 (CAP-217, billmallard/pyEfis#694): past ``airports_max_nm`` the
airports layer thins instead of dropping everything. Out to
``airports_far_max_nm`` it keeps only airports with a hard runway at least
``airports_far_min_rwy_ft`` long, drawn as symbols without idents.

Each case builds a one-airport NASR ``airports.sqlite`` (the RWY1 test
schema), collects synchronously through the layer's own worker code, and
paints. "Draws" means the layer put ink on the image.
"""
import sqlite3

import numpy as np
import pytest
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import MapTransform
from pyefis.instruments.map.layers.airports import AirportsLayer
from pyefis.screens import screenbuilder_factory as factory
from tests.instruments.test_map_airports_true_size import SCHEMA, _Rec

LAT0, LON0 = 39.0, -117.0
#: half a runway's length in degrees of latitude, per ft
_DEG_PER_FT = 1.0 / (6076.12 * 60.0)


def _mkdb(path, runways, icao="KAAA"):
    """One airport at the map centre; *runways* is ``[(length_ft,
    surface), ...]``, each laid north-south through the centre."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO airports VALUES (?,?,?,?,?,?,?,?,?)",
                ("1", icao, icao, LAT0, LON0, 5000, 0, "NV", "City"))
    for i, (length, surface) in enumerate(runways):
        rid = "%02d/%02d" % (i + 1, i + 19)
        half = length / 2.0 * _DEG_PER_FT
        lon = LON0 + i * 0.002
        con.execute("INSERT INTO runways VALUES (?,?,?,?,?,?)",
                    ("1", rid, length, 100, surface, "MED"))
        for end_id, lat in (("%02d" % (i + 1), LAT0 - half),
                            ("%02d" % (i + 19), LAT0 + half)):
            con.execute(
                "INSERT INTO runway_ends VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("1", rid, end_id, 0, lat, lon, 5000, None, None, 0,
                 None, "", "", "", "", "", None, None))
    con.commit()
    con.close()


class _Owner:
    perf = None

    def __init__(self, path, **opts):
        self.nasr_db_path = str(path)
        for k, v in opts.items():
            setattr(self, k, v)

    def update(self):
        pass


@pytest.fixture
def paint(qapp, tmp_path):
    """``paint(runways, range_nm, **opts)`` -> (recording painter, ink px)."""
    n = [0]

    def run(runways, range_nm, **opts):
        n[0] += 1
        db = tmp_path / ("airports%d.sqlite" % n[0])
        _mkdb(db, runways)
        lay = AirportsLayer()
        lay.configure(_Owner(db, **opts))
        assert lay._db_all.ready
        x = MapTransform(LAT0, LON0, range_nm, 0.0, 400, 400, 0.5)
        key = lay._key(x)
        lay._snap = (key, lay._collect((key, x.lat0, x.lon0, x.range_nm)))
        img = QImage(400, 400, QImage.Format.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        p = _Rec(img)
        lay.paint(p, x)
        p.end()
        buf = img.constBits()
        buf.setsize(img.sizeInBytes())
        px = np.frombuffer(buf, np.uint32)
        return p, img, int(np.count_nonzero(px & 0xFFFFFF))
    return run


def _drawn(paint, runways, range_nm, **opts):
    return paint(runways, range_nm, **opts)[2] > 0


@pytest.mark.parametrize("range_nm", [120.0, 173.0])
@pytest.mark.parametrize("runways, want", [
    ([(5000, "ASPH")], True),
    ([(5000, "CONC")], True),
    ([(9000, "ASPH")], True),               # strips-only symbol class
    ([(4999, "ASPH")], False),
    ([(5000, "TURF")], False),
    ([(8000, "GRVL")], False),
    # the long runway is soft, the hard one is short: no hard 5,000 ft
    ([(6000, "TURF"), (3000, "ASPH")], False),
    # a short soft strip beside a long hard one does not matter
    ([(2000, "TURF"), (5200, "ASPH")], True),
])
def test_far_band_keeps_only_long_hard_runways(paint, range_nm, runways,
                                               want):
    """Fails on dev, which draws no airports at all above 80 NM."""
    assert _drawn(paint, runways, range_nm) is want


def test_far_band_draws_no_idents(paint):
    """Symbols only past airports_max_nm, even with the ident gate above."""
    p, _, ink = paint([(6000, "ASPH")], 120.0, airports_ident_max_nm=200.0)
    assert ink > 0
    assert p.texts == []
    p, _, _ = paint([(6000, "ASPH")], 60.0, airports_ident_max_nm=200.0)
    assert [t[0] for t in p.texts] == ["KAAA"]


@pytest.mark.parametrize("opts, inside, past", [
    ({}, 250.0, 260.0),
    ({"airports_far_max_nm": 200.0}, 195.0, 205.0),
    ({"airports_far_max_nm": 300.0}, 295.0, 305.0),
])
def test_nothing_draws_past_far_max(paint, opts, inside, past):
    assert _drawn(paint, [(9000, "ASPH")], inside, **opts)
    assert not _drawn(paint, [(9000, "ASPH")], past, **opts)


def test_far_min_runway_option(paint):
    opts = {"airports_far_min_rwy_ft": 7000.0}
    assert not _drawn(paint, [(6999, "ASPH")], 120.0, **opts)
    assert _drawn(paint, [(7000, "ASPH")], 120.0, **opts)


@pytest.mark.parametrize("far_max", [80.0, 0.0])
def test_far_max_at_or_below_max_restores_todays_picture(paint, far_max):
    """airports_far_max_nm <= airports_max_nm: nothing past 80 NM, and
    every airport -- short and soft too -- at 80 NM and in."""
    opts = {"airports_far_max_nm": far_max}
    for rng in (81.0, 120.0, 173.0):
        assert not _drawn(paint, [(9000, "ASPH")], rng, **opts)
    for rwys in ([(2000, "TURF")], [(3000, "ASPH")], [(9000, "ASPH")]):
        assert _drawn(paint, rwys, 80.0, **opts)


@pytest.mark.parametrize("range_nm", [20.0, 40.0, 60.0, 80.0])
@pytest.mark.parametrize("runways", [[(2000, "TURF")], [(3000, "ASPH")],
                                     [(6000, "ASPH"), (2500, "GRVL")]])
def test_inside_max_the_far_options_change_nothing(paint, range_nm,
                                                   runways):
    """Guardrail: at and below airports_max_nm the picture is byte-identical
    whatever the far options say."""
    base = paint(runways, range_nm, airports_far_max_nm=0.0)[1]
    for opts in ({}, {"airports_far_min_rwy_ft": 20000.0},
                 {"airports_far_max_nm": 320.0, "airports_far_min_rwy_ft": 0}):
        assert paint(runways, range_nm, **opts)[1] == base, opts


@pytest.mark.parametrize("runways, want", [
    ([(2000, "TURF")], False), ([(3000, "ASPH")], False),
    ([(6000, "ASPH")], True)])
def test_near_snapshot_after_zoom_out_shows_only_far_fields(
        qapp, tmp_path, runways, want):
    """Zoomed out past airports_max_nm before the far collect lands, the
    near snapshot is still the one painted and hit-tested: only its far-
    qualifying airports may show."""
    db = tmp_path / "airports.sqlite"
    _mkdb(db, runways)
    lay = AirportsLayer()
    lay.configure(_Owner(db))
    near = MapTransform(LAT0, LON0, 60.0, 0.0, 400, 400, 0.5)
    key = lay._key(near)
    lay._snap = (key, lay._collect((key, LAT0, LON0, 60.0)))
    far = MapTransform(LAT0, LON0, 120.0, 0.0, 400, 400, 0.5)
    far.defer_render = True         # no worker: the near snapshot stays
    assert lay._key(far) != key
    img = QImage(400, 400, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    lay.paint(p, far)
    p.end()
    assert (img != _blank()) is want
    assert bool(lay.hit(far, far.cx, far.cy, 20.0)) is want
    assert lay.hit(near, near.cx, near.cy, 20.0)


def _blank():
    img = QImage(400, 400, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    return img


def test_snapshot_key_splits_at_max(qapp):
    """79.9 and 80.1 NM share a range bucket; the far flag keeps a full
    snapshot from being served in the far band, and the reverse."""
    lay = AirportsLayer()
    lay.configure(_Owner(""))
    near = MapTransform(LAT0, LON0, 79.9, 0.0, 400, 400, 0.5)
    far = MapTransform(LAT0, LON0, 80.1, 0.0, 400, 400, 0.5)
    assert lay._key(near)[:3] == lay._key(far)[:3]
    assert lay._key(near) != lay._key(far)


def test_options_declared_and_defaulted(qapp, fix, qtbot):
    spec = next(s for t, s in factory.REGISTRY.items() if t == "moving_map")
    props = {p.name: p for p in spec.properties}
    for name, default in (("airports_far_max_nm", 250.0),
                          ("airports_far_min_rwy_ft", 5000.0)):
        p = props[name]
        assert p.kind == "number" and p.minimum == 0
        assert p.default == default
        assert p.label and p.help
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m._build_layers()
    lay = {layer.id: layer for layer in m._layers}["airports"]
    assert lay._far_max_nm == 250.0
    assert lay._far_min_rwy_ft == 5000.0
