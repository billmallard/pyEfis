"""SVSRWY1 (pyEfis #1044): the SVS terrain meets the runway.

The runway is drawn as a plane between its two NASR end elevations, the
terrain from the DEM, and nothing reconciled them, so the runway floated (or
sank). The terrain vertex shader now moves every vertex whose cells touch a
runway onto the runway's plane (runway_terrain.py). No GL context in CI, so:

- the GLSL runway_height() is evaluated line by line here and held equal to
  its numpy twin, which the rest of the tests (and tools/svs_runway_probe.py)
  run;
- the mesh is emulated level by level as the shader draws it: vertices on the
  level's lattice, one height each, linear across the template's triangles.
"""

import math
import re

import numpy as np
import pytest

from pyefis.instruments.ai import runway_terrain as rt
from pyefis.instruments.ai import svs_gl

FT = 3.28084

# --------------------------------------------------------------- a GLSL subset


class _V:
    """A GLSL vector with the swizzles runway_height() uses."""

    def __init__(self, *c):
        self.c = tuple(float(x) for x in c)

    def __getattr__(self, name):
        idx = ["xyzw".index(ch) for ch in name]
        if len(idx) == 1:
            return self.c[idx[0]]
        return _V(*(self.c[i] for i in idx))

    def __sub__(self, o):
        return _V(*(a - b for a, b in zip(self.c, o.c)))


def _py(expr):
    return expr.replace("&&", " and ").replace("||", " or ")


def _glsl_fn(name, src):
    """A Python callable for GLSL function *name* in *src*, written as
    `T x = E;`, `if (C) return E;` and `return E;` lines."""
    m = re.search(r"\bfloat\s+" + name + r"\(([^)]*)\)\s*\{(.*?)\n\}", src,
                  re.S)
    assert m, f"{name}() not found"
    params = [p.split()[-1] for p in m.group(1).split(",")]
    steps = []
    for line in m.group(2).strip().splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        am = re.fullmatch(r"(?:float|vec2) (\w+) = (.*);", line)
        cm = re.fullmatch(r"if \((.*)\) return (.*);", line)
        rm = re.fullmatch(r"return (.*);", line)
        assert am or cm or rm, f"{name}(): unexpected line {line!r}"
        if am:
            steps.append(("let", am.group(1), _py(am.group(2))))
        elif cm:
            steps.append(("if", _py(cm.group(1)), _py(cm.group(2))))
        else:
            steps.append(("if", "True", _py(rm.group(1))))

    def dot(a, b):
        return sum(x * y for x, y in zip(a.c, b.c))

    env = {"abs": abs, "max": max, "dot": dot,
           "NO_RUNWAY": rt.NO_RUNWAY}

    def call(*args):
        scope = dict(zip(params, args))
        for kind, x, y in steps:
            if kind == "let":
                scope[x] = eval(y, env, scope)
            elif eval(x, env, scope):
                return eval(y, env, scope)
        raise AssertionError(f"{name}() fell off the end")
    return call


# ------------------------------------------------------- a synthetic airfield

O_LAT, O_LON = 38, -108                     # patch SW corner
GRID_COS = math.cos(math.radians(O_LAT + 1.0))
TEXELS = 3601                               # GLO-30 2x2 patch, decimated x2
BASE_M = 2.0 * 111139.0 / (TEXELS - 1)      # level-0 cell, grid metres
N_CELLS = 64

# Aspen-like: 8000 x 100 ft, about 2 % downhill toward runway 15's end.
RWY = {"thr1_lat": 39.2297, "thr1_lon": -106.8730, "thr1_elev_ft": 7680.3,
       "thr2_lat": 39.2116, "thr2_lon": -106.8584, "thr2_elev_ft": 7837.9,
       "width_ft": 100.0}
AIRPORTS = [("ASE", 39.22, -106.87, 7820.0, [RWY])]


def _grid(lat, lon):
    return ((lon - O_LON) * 111139.0 * GRID_COS, (lat - O_LAT) * 111139.0)


def _dem_m(e, n):
    """Terrain with the runway's own slope, 6 m low, plus relief at 300 m
    and 2 km: the DEM below the runway in places and above it in others."""
    c_e, c_n = _grid(0.5 * (RWY["thr1_lat"] + RWY["thr2_lat"]),
                     0.5 * (RWY["thr1_lon"] + RWY["thr2_lon"]))
    base = 7759.1 / FT + 0.012 * (c_n - n) - 6.0
    return (base + 5.0 * np.sin(e / 300.0) * np.cos(n / 300.0)
            + 30.0 * np.sin((e - c_e) / 2000.0))


def _planes():
    return rt.runway_planes(AIRPORTS, O_LAT, O_LON, GRID_COS,
                            39.25, -106.89, reach_m=20000.0)


def _runway_points(stations=17):
    """Left edge, centreline and right edge at *stations* along the runway,
    the probe's sampling, as (grid points (N, 2), the runway's height m)."""
    t1 = np.array(_grid(RWY["thr1_lat"], RWY["thr1_lon"]))
    t2 = np.array(_grid(RWY["thr2_lat"], RWY["thr2_lon"]))
    rect = rt.runway_rect(RWY, O_LAT, O_LON, GRID_COS)
    v = rect[2]
    pts, hts = [], []
    for k in range(stations):
        f = k / (stations - 1)
        c = t1 + f * (t2 - t1)
        h = (RWY["thr1_elev_ft"]
             + f * (RWY["thr2_elev_ft"] - RWY["thr1_elev_ft"])) / FT
        for side in (-1.0, 0.0, 1.0):
            # A hair inside the edge: the rectangle's boundary is where the
            # published width ends.
            pts.append(c + side * 0.999 * v)
            hts.append(h)
    return np.array(pts), np.array(hts)


def _drawn(points, spacing, heights_at):
    """Height of a level's mesh at *points*: vertices every *spacing* grid
    metres, one height each from *heights_at(vertices (N, 2))*, linear across
    the template's triangles (each cell split along its north-west to
    south-east diagonal, _build_clipmap_template)."""
    out = []
    for x, y in points:
        i, j = math.floor(x / spacing), math.floor(y / spacing)
        fx, fy = x / spacing - i, y / spacing - j
        corners = np.array([(i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)],
                           dtype=float) * spacing
        h00, h10, h01, h11 = heights_at(corners)   # SW, E, N, NE
        if fx + fy <= 1.0:
            out.append(h00 + fx * (h10 - h00) + fy * (h01 - h00))
        else:
            out.append(h11 + (1 - fx) * (h01 - h11) + (1 - fy) * (h10 - h11))
    return np.array(out)


def _flattened(spacing, scale):
    planes = _planes()

    def heights(v):
        h, _w = rt.flatten(v, spacing, _dem_m(v[:, 0], v[:, 1]),
                           np.zeros(len(v)), planes, scale)
        return h
    return heights


def _unflattened(v):
    return _dem_m(v[:, 0], v[:, 1])


# ------------------------------------------------------------------- the GLSL

def test_the_glsl_runway_height_is_the_numpy_twin():
    fn = _glsl_fn("runway_height", rt.GLSL)
    n, a, b, c = _planes()
    assert n == 1
    rng = np.random.default_rng(3)
    centre = a[0, :2].astype(float)
    hits = 0
    for _ in range(400):
        g = centre + rng.uniform(-1800.0, 1800.0, 2)
        s = float(rng.choice([BASE_M, 2 * BASE_M, 4 * BASE_M, 8 * BASE_M]))
        want = rt.runway_height(g[None, :], s, a[0], b[0], c[0])[0]
        got = fn(_V(*g), s, _V(*a[0]), _V(*b[0]), _V(*c[0]))
        if want == rt.NO_RUNWAY:
            assert got == rt.NO_RUNWAY
        else:
            hits += 1
            assert got == pytest.approx(want, abs=1e-6)
    assert 50 < hits < 350          # both outcomes exercised


def test_the_terrain_shader_draws_the_runway_planes():
    body = svs_gl._VERT_BODY
    assert rt.GLSL in body
    assert body.index(rt.GLSL) < body.index("void main()")
    # The vertex at its own level's footprint...
    assert ("vec3 surf = runway_surface(cell, u_level_scale, surface(cell));"
            in body)
    # ...and the geomorph targets at the coarser lattice's.
    assert "float cs = 2.0 * u_level_scale;" in body
    assert "runway_surface(cell + d, cs, surface(cell + d))" in body
    assert "runway_surface(cell - d, cs, surface(cell - d))" in body
    # The lattice being sampled gates it: ring 1's geomorph target, on
    # ring 2's lattice, is not moved.
    assert ("if (u_rwy_n <= 0 || scale > RWY_MAX_LEVEL_SCALE) "
            "return surf;" in rt.GLSL)
    assert rt.RWY_MAX_LEVEL_SCALE == 2.0


def test_the_sun_lit_shader_keeps_the_runway_planes():
    assert rt.GLSL in svs_gl.terrain_vert_body(sun_lighting=True)


# ------------------------------------------------------------- the definition

@pytest.mark.parametrize("level", [0, 1])
def test_drawn_terrain_is_on_the_runway_at_rings_0_and_1(level):
    spacing = BASE_M * 2 ** level
    pts, rwy_m = _runway_points()
    before = _drawn(pts, spacing, _unflattened)
    after = _drawn(pts, spacing, _flattened(spacing, 2 ** level))
    # The fixture floats the runway by feet to tens of feet...
    assert np.max(np.abs(rwy_m - before)) * FT > 5.0
    # ...and the drawn terrain now meets it within 1 ft everywhere.
    assert np.max(np.abs(rwy_m - after)) * FT < 1.0


def test_ring_0s_geomorph_target_is_on_the_runway_too():
    # Toward its outer edge ring 0 blends onto ring 1's lattice, which is
    # moved to the runway too, so the runway stays on the ground across it.
    spacing = BASE_M * 2
    pts, rwy_m = _runway_points()
    after = _drawn(pts, spacing, _flattened(spacing, 2))
    assert np.max(np.abs(rwy_m - after)) * FT < 1.0


@pytest.mark.parametrize("lattice", [2, 3])
def test_ring_2_and_coarser_leave_the_terrain_alone(lattice):
    # Ring 2 itself, and ring 1's geomorph target on ring 2's lattice: the
    # project owner's ruling (2026-12-28) keeps terrain past about 2 NM as
    # the DEM draws it, where moving it reshaped valley walls by 180 ft.
    spacing = BASE_M * 2 ** lattice
    pts, _ = _runway_points()
    np.testing.assert_array_equal(
        _drawn(pts, spacing, _flattened(spacing, 2 ** lattice)),
        _drawn(pts, spacing, _unflattened))


@pytest.mark.parametrize("level", [0, 1])
def test_terrain_beyond_the_shoulder_is_unchanged(level):
    # The shoulder is the ring of cells around the moved vertices: past two
    # cells (on the diagonal) from the rectangle nothing differs.
    spacing = BASE_M * 2 ** level
    centre, u, v, _h1, _h2 = rt.runway_rect(RWY, O_LAT, O_LON, GRID_COS)
    vn = v / np.linalg.norm(v)
    un = u / np.linalg.norm(u)
    off = np.linalg.norm(v) + 2.0 * math.sqrt(2.0) * spacing + 1.0
    pts = []
    for f in np.linspace(-1.0, 1.0, 21):
        for side in (-1.0, 1.0):
            pts.append(centre + f * u + side * off * vn)
    for side in (-1.0, 1.0):
        pts.append(centre + side * (u + 2.0 * math.sqrt(2.0) * spacing * un
                                    + un))
    pts = np.array(pts)
    np.testing.assert_array_equal(
        _drawn(pts, spacing, _flattened(spacing, 2 ** level)),
        _drawn(pts, spacing, _unflattened))


def test_terrain_above_the_runway_comes_down_to_it():
    # Grand Prairie mid-field: the DEM 8 ft above the runway.
    spacing = BASE_M
    pts, rwy_m = _runway_points()
    rise = 8.0 / FT

    def high(v):
        return rt.flatten(v, spacing, _dem_m(v[:, 0], v[:, 1]) + 20.0 + rise,
                          np.zeros(len(v)), _planes(), 1.0)[0]
    assert np.min(_drawn(pts, spacing, lambda v: _dem_m(
        v[:, 0], v[:, 1]) + 20.0 + rise) - rwy_m) * FT > 5.0
    assert np.max(np.abs(_drawn(pts, spacing, high) - rwy_m)) * FT < 1.0


def test_a_moved_vertex_is_land():
    g = np.array([_grid(RWY["thr1_lat"], RWY["thr1_lon"])])
    h, w = rt.flatten(g, BASE_M, np.array([-9999.0]), np.array([1.0]),
                      _planes())
    assert h[0] == pytest.approx(RWY["thr1_elev_ft"] / FT, abs=0.01)
    assert w[0] == 0.0


# ----------------------------------------------------------- which runways

def _rwy_at(d_lat, elev1=1000.0, elev2=1010.0):
    return {"thr1_lat": 39.0 + d_lat, "thr1_lon": -107.0,
            "thr2_lat": 39.01 + d_lat, "thr2_lon": -107.0,
            "thr1_elev_ft": elev1, "thr2_elev_ft": elev2, "width_ft": 75.0}


def test_planes_are_the_nearest_runways_within_reach():
    rwys = [_rwy_at(0.01 * k) for k in range(40)]
    n, a, _b, _c = rt.runway_planes([("X", 39.0, -107.0, 0.0, rwys)],
                                    O_LAT, O_LON, GRID_COS, 39.0, -107.0,
                                    reach_m=25000.0, max_n=8)
    assert n == 8
    # The nearest eight, centres 0.01 deg apart north from the aircraft.
    norths = sorted(a[:n, 1])
    assert norths[0] == pytest.approx(_grid(39.005, -107.0)[1], abs=0.5)
    assert np.diff(norths) == pytest.approx(0.01 * 111139.0, abs=0.5)

    n, *_ = rt.runway_planes([("X", 39.0, -107.0, 0.0, rwys)],
                             O_LAT, O_LON, GRID_COS, 39.0, -107.0,
                             reach_m=3000.0)
    assert n == 3     # 0, 1.1 and 2.2 km away; the next is 3.3 km


def test_a_runway_without_both_elevations_moves_nothing():
    rwy = _rwy_at(0.0)
    rwy["thr2_elev_ft"] = None
    n, *_ = rt.runway_planes([("X", 39.0, -107.0, 0.0, [rwy])], O_LAT, O_LON,
                             GRID_COS, 39.0, -107.0, reach_m=5000.0)
    assert n == 0


def test_a_runway_far_from_the_terrain_is_not_trusted():
    # A missing NASR elevation reads 0 ft; at a 7,000 ft field that would
    # pull the terrain down 7,000 ft.
    terrain = lambda lat, lon: 7000.0       # noqa: E731
    near = _rwy_at(0.0, 7010.0, 7060.0)
    zero = _rwy_at(0.02, 0.0, 7050.0)
    n, a, *_ = rt.runway_planes([("X", 39.0, -107.0, 0.0, [near, zero])],
                                O_LAT, O_LON, GRID_COS, 39.0, -107.0,
                                reach_m=5000.0, terrain_ft=terrain)
    assert n == 1
    assert a[0, 2] == pytest.approx(7035.0 * 0.3048, abs=0.01)
    # No terrain there (a missing tile or the water sentinel): trusted.
    n, *_ = rt.runway_planes([("X", 39.0, -107.0, 0.0, [zero])],
                             O_LAT, O_LON, GRID_COS, 39.0, -107.0,
                             reach_m=5000.0,
                             terrain_ft=lambda lat, lon: -9999.0 * FT)
    assert n == 1


def test_the_plane_runs_threshold_to_threshold():
    n, a, b, c = _planes()
    for k in ("1", "2"):
        g = np.array([_grid(RWY["thr%s_lat" % k], RWY["thr%s_lon" % k])])
        # (On the rectangle's end, so a metre of square to land inside it
        # through the float32 uniforms.)
        h = rt.runway_height(g, 1.0, a[0], b[0], c[0])[0]
        assert h * FT == pytest.approx(RWY["thr%s_elev_ft" % k], abs=0.01)
