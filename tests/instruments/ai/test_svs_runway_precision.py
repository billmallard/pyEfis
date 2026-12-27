"""Runway geometry reaches the GPU to the millimetre (pyEfis #1049).

The runway collectors stored (lat, lon, elev_ft) as float32. A float32
holds a latitude in the contiguous US to 0.42 m and a longitude to about
0.7 m, so every corner sat on that grid: threshold bars of unequal width,
edges that were not straight, a centreline stripe a third of a metre off
the centre. From 50 ft that is 4 to 15 px on a 1080-line display.
"""
import math

import numpy as np
import pytest

from pyefis.instruments.ai import svs_gl
from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.ai.svs import SVSRenderer

FT = 0.3048
# Aspen 15/33, from NASR: a runway 20 degrees off north, a degree and more
# from its patch corner on both axes.
ASE = {
    "thr1_lat": 39.23217577, "thr1_lon": -106.87314819,
    "thr1_elev_ft": 7680.3,
    "thr2_lat": 39.21158044, "thr2_lon": -106.86332011,
    "thr2_elev_ft": 7837.9,
    "width_ft": 100.0, "length_ft": 8006.0,
    "thr1_designator": "15", "thr2_designator": "33",
    "thr1_marking": "NPI", "thr2_marking": "NPI",
    "thr1_displaced_ft": 0.0, "thr2_displaced_ft": 0.0,
}
AIRPORTS = [("ASE", 39.2219, -106.8682, 7837.9, [ASE])]


def _markings():
    return SVSRenderer({})._build_runway_markings(39.25, -106.88, AIRPORTS)


def _metres(verts, lat=39.2219, lon=-106.8682):
    """Float32 metres about a nearby anchor, east scaled: what is drawn."""
    r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    r._anchor = (lat, lon)
    enu = r._to_enu(verts).astype(np.float64)
    enu[:, 0] *= math.cos(math.radians(lat))
    return enu


def test_runway_collectors_keep_double_precision():
    r = SVSRenderer({})
    assert r._build_runway_polygons(39.25, -106.88, AIRPORTS).dtype == np.float64
    assert _markings().dtype == np.float64


def test_threshold_bars_are_all_the_same_width():
    """NPI threshold bars are 5.75 ft wide. On the float32 grid they came
    out anywhere from 1.3 to 2.0 m, and visibly unequal on short final."""
    m = _metres(_markings())
    widths = [float(np.hypot(*(m[6 * k + 1, :2] - m[6 * k, :2])))
              for k in range(8)]        # the first end's eight bars
    assert widths == pytest.approx([5.75 * FT] * 8, abs=0.003)


def test_runway_edges_are_straight():
    """Each long edge is 17 vertices on one line. In float32 degrees each
    sat up to 0.35 m to one side of it."""
    tris = SVSRenderer({})._build_runway_polygons(39.2330, -106.8735, AIRPORTS)
    m = _metres(tris)
    # Strip order per segment is (R0, L0, L1, R0, L1, R1).
    left = np.vstack([m[1::6, :2], m[2::6, :2]])
    a, b = left[0], left[-1]
    along = (b - a) / np.hypot(*(b - a))
    off = np.abs((left[:, 0] - a[0]) * along[1] - (left[:, 1] - a[1]) * along[0])
    assert off.max() < 0.003


def test_a_float32_array_still_converts_exactly():
    """Water, obstacles and flags still arrive as float32 degrees: the
    anchor is subtracted in double precision either way."""
    v32 = np.array([[39.25, -106.88, 7800.0]], dtype=np.float32)
    r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    r._anchor = (39.2219, -106.8682)
    enu = r._to_enu(v32)
    assert enu.dtype == np.float32
    lat, lon = float(v32[0, 0]), float(v32[0, 1])
    assert enu[0, 0] == pytest.approx((lon + 106.8682) * M_PER_DEG_LAT, abs=1e-3)
    assert enu[0, 1] == pytest.approx((lat - 39.2219) * M_PER_DEG_LAT, abs=1e-3)
