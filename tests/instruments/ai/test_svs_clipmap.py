"""The clipmap terrain mesh holds still on the ground (svs_gl.py).

Three things used to move it. A level's morph weight was measured from the
level's snapped centre, so it stepped at every re-centring. The mesh was
laid out in a frame scaled by the aircraft's latitude cosine, so it slid
east-west as the aircraft flew north or south. And the ground pattern was
computed in absolute world coordinates too large for a 32-bit float.
"""

import hashlib
import math
import re
import types

import numpy as np
import pytest

from pyefis.instruments.ai import svs_gl
from pyefis.instruments.ai.camera import M_PER_DEG_LAT


# --- level placement ---------------------------------------------------

def test_a_level_keeps_its_place_until_the_aircraft_leaves_the_cell():
    sp, n = 123.5, 64
    e, north = 405 * sp, 567 * sp       # on a cell corner
    a = svs_gl.level_placement(e + 0.1 * sp, north + 0.2 * sp, sp, n)
    b = svs_gl.level_placement(e + 0.9 * sp, north + 0.8 * sp, sp, n)
    assert a == b


def test_a_snap_moves_the_level_one_whole_cell_and_flips_its_parity():
    sp, n = 123.5, 64
    e = math.floor(50_000.0 / sp) * sp
    before = svs_gl.level_placement(e + sp - 0.01, 70_000.0, sp, n)
    after = svs_gl.level_placement(e + sp + 0.01, 70_000.0, sp, n)
    assert after[0] - before[0] == 1.0
    assert after[1] == before[1]
    assert after[2] == 1.0 - before[2]
    assert after[3] == before[3]


@pytest.mark.parametrize("e", [50_000.0, 50_130.0, 50_260.0, 50_391.0])
def test_parity_names_the_vertices_on_the_coarser_lattice(e):
    # A vertex is on the next-coarser level's lattice when its absolute
    # cell index is even: cell index a of a level whose corner parity is p
    # is on it exactly when (a + p) is even.
    sp, n = 123.5, 64
    cx, _, par_x, _ = svs_gl.level_placement(e, 0.0, sp, n)
    assert cx == int(cx)
    for a in range(n + 1):
        assert ((a + par_x) % 2 == 0) == ((int(cx) + a) % 2 == 0)


def test_the_aircraft_is_within_one_cell_of_the_level_centre():
    sp, n = 61.7, 64
    for e in np.linspace(40_000.0, 40_000.0 + 3 * sp, 40):
        cx, cy, _, _ = svs_gl.level_placement(float(e), float(e), sp, n)
        centre = (cx + n // 2) * sp
        assert 0.0 <= e - centre < sp


# --- the morph band ----------------------------------------------------

def test_default_band_is_the_documented_one():
    assert svs_gl.morph_band(64) == (0.70, 0.85, 0.95)


@pytest.mark.parametrize("n", [16, 32, 48, 64, 128, 256])
def test_band_completes_inside_the_nearest_edge(n):
    start, light, end = svs_gl.morph_band(n)
    assert 0.0 < start < light < end
    # The level centre trails the aircraft by up to a cell, so the nearest
    # edge is n/2 - 1 cells from the aircraft. The band must be complete
    # before it, or the row a snap adds at the edge is not yet coarse.
    assert end * (n / 2) <= n / 2 - 1.5


def test_the_weight_is_measured_from_the_aircraft_not_the_level_centre():
    body = svs_gl._VERT_BODY
    assert "abs(gxy - u_ac_grid)" in body
    assert "lvl_c" not in body
    assert "u_morph_band" in body


def _template(n):
    r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    r._parent = types.SimpleNamespace(_clip_cells=n)
    return r._build_clipmap_template()


def _on_triangles(tris, heights, x, y):
    """Height at (x, y) on the triangulated surface *tris* (vertex xy
    triples) with per-vertex *heights*: linear inside the triangle."""
    for tri in tris:
        (x0, y0), (x1, y1), (x2, y2) = tri
        det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        l0 = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / det
        l1 = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / det
        l2 = 1.0 - l0 - l1
        if min(l0, l1, l2) >= -1e-9:
            return (l0 * heights[tri[0]] + l1 * heights[tri[1]]
                    + l2 * heights[tri[2]])
    raise AssertionError("point outside the mesh")


def test_the_morph_target_lies_on_the_coarser_levels_triangles():
    # The shader's rule for a vertex between coarse vertices: the mean of
    # the two points one fine cell either side of it along d.
    assert ("vec2 d = vec2(odd.x, -odd.y) * u_level_scale;"
            in svs_gl._VERT_BODY)
    # (Each end is the coarser level's drawn point: its surface, moved onto
    # a runway where the coarser lattice's cells touch one, SVSRWY1.)
    assert ("vec3 coarse = 0.5 * (runway_surface(cell + d, cs, "
            "surface(cell + d))\n"
            "                                 + runway_surface(cell - d, cs, "
            "surface(cell - d)));" in svs_gl._VERT_BODY)

    # The coarser level's mesh, from the template the renderer draws: a
    # 2 x 2 grid of cells standing for coarse cells 2 fine cells wide.
    verts, full, _ = _template(2)
    xy = [(2.0 * float(v[0]), 2.0 * float(v[1])) for v in verts]
    tris = [tuple(xy[i] for i in full[t:t + 3])
            for t in range(0, len(full), 3)]
    rng = np.random.default_rng(7)
    heights = {p: float(rng.uniform(0.0, 900.0)) for p in xy}

    for fx in range(5):
        for fy in range(5):
            odd = (fx % 2, fy % 2)
            d = (odd[0], -odd[1])
            ends = [(fx + s * d[0], fy + s * d[1]) for s in (1, -1)]
            # Both ends are coarse vertices (or the vertex itself).
            target = 0.5 * sum(heights[(float(x), float(y))]
                               for x, y in ends)
            assert target == pytest.approx(
                _on_triangles(tris, heights, float(fx), float(fy)))


def test_a_bilinear_target_would_miss_the_triangles_at_a_cell_centre():
    # Why the rule above and not a bilinear blend of the four corners.
    verts, full, _ = _template(1)
    xy = [(2.0 * float(v[0]), 2.0 * float(v[1])) for v in verts]
    tris = [tuple(xy[i] for i in full[t:t + 3])
            for t in range(0, len(full), 3)]
    heights = {(0.0, 0.0): 0.0, (2.0, 0.0): 0.0, (0.0, 2.0): 0.0,
               (2.0, 2.0): 400.0}
    assert _on_triangles(tris, heights, 1.0, 1.0) == pytest.approx(0.0)
    assert sum(heights.values()) / 4.0 == pytest.approx(100.0)


def test_the_light_and_the_water_flag_morph_with_the_height():
    body = svs_gl._VERT_BODY
    assert "surf = mix(surf, coarse, vec3(w_m, w_l, w_m));" in body
    assert "float diff = surf.y;" in body
    assert "v_is_water     = surf.z;" in body


# --- the grid frame ----------------------------------------------------

def _camera_at(lat, lon):
    r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    r._parent = types.SimpleNamespace()
    r._patch_origin = (35, -83)
    r._update_camera(800, 600, lat, lon, 8000.0, 0.0, 0.0, 90.0, 12.0)
    return r


def test_the_grid_frame_does_not_move_with_aircraft_latitude():
    south = _camera_at(35.6, -82.3)
    north = _camera_at(36.4, -82.3)
    # Same longitude: the same grid east, at any latitude in the patch.
    assert north._frame_grid_cos == south._frame_grid_cos
    assert north._frame_grid_e == south._frame_grid_e
    # The camera frame does scale with it, and the shader converts.
    assert north._frame_ac_e != south._frame_ac_e
    for r in (south, north):
        assert (r._frame_grid_e * r._frame_lat_cos / r._frame_grid_cos
                == pytest.approx(r._frame_ac_e))


def test_the_vertex_shader_samples_in_the_grid_frame():
    body = svs_gl._VERT_BODY
    assert ("vec3 surf = runway_surface(cell, u_level_scale, surface(cell));"
            in body)
    assert "vec2 exy = vec2(gxy.x * u_east_scale, gxy.y);" in body
    # Nothing samples the heightmap at a metre position, camera or grid.
    assert not re.search(r"surface\(\s*[eg]xy", body)


def test_two_levels_reach_a_shared_point_through_the_same_whole_number():
    # A level-k vertex and the level-(k+1) vertex at the same ground point
    # must hand surface() the identical lattice index, in float32, so the
    # texture coordinate is bit-identical and a point-sampling GPU cannot
    # give the two levels different texels.
    body = svs_gl._VERT_BODY
    assert "vec2 cell = (u_level_origin + a_cell) * u_level_scale;" in body
    assert "vec2 uv = (cell * u_texel_step + 0.5) / u_patch_texels;" in body
    f = np.float32
    n, base, e = 64, 61.744, 58_857.3
    for k in range(5):
        fine = svs_gl.level_placement(e, e, base * 2 ** k, n)
        coarse = svs_gl.level_placement(e, e, base * 2 ** (k + 1), n)
        for a in range(n + 1):
            if (a + fine[2]) % 2:
                continue                      # not on the coarser lattice
            cell_fine = (f(fine[0]) + f(a)) * f(2 ** k)
            a_coarse = (fine[0] + a) / 2 - coarse[0]
            assert 0 <= a_coarse <= n and a_coarse == int(a_coarse)
            cell_coarse = (f(coarse[0]) + f(a_coarse)) * f(2 ** (k + 1))
            assert cell_fine == cell_coarse
            assert cell_fine.tobytes() == cell_coarse.tobytes()


# --- the ground pattern ------------------------------------------------

@pytest.mark.parametrize("name,scale", svs_gl._TEX_OCTAVES)
def test_pattern_offset_keeps_the_absolute_world_pattern(name, scale):
    o_lat, o_lon = 35, -83
    cos = math.cos(math.radians(o_lat + 1.0))
    off = svs_gl.tex_offset(o_lat, o_lon, cos, scale)
    assert 0.0 <= off[0] < 512.0 and 0.0 <= off[1] < 512.0
    world0 = (o_lon * M_PER_DEG_LAT * cos / 150.0,
              o_lat * M_PER_DEG_LAT / 150.0)
    for local in ((0.0, 0.0), (392.25, 1101.5), (1480.0, 7.125)):
        for axis in (0, 1):
            absolute = (world0[axis] + local[axis]) * scale
            shader = local[axis] * scale + off[axis]
            # Equal modulo the hash period: the same noise cell.
            delta = (shader - absolute) % 512.0
            assert min(delta, 512.0 - delta) < 1e-6


def test_the_fragment_shader_uses_every_octave_offset():
    for name, scale in svs_gl._TEX_OCTAVES:
        assert name in svs_gl._FRAG_BODY
    assert "v_tex * 3.1 + u_tex_off1" in svs_gl._FRAG_BODY
    assert "v_tex * 9.7 + u_tex_off2" in svs_gl._FRAG_BODY
    assert "v_tex * 0.5 + u_tex_offg" in svs_gl._FRAG_BODY
    assert "v_tex = gxy / 150.0;" in svs_gl._VERT_BODY


# --- the noise lattice (SVSTEX1) ------------------------------------------

def _hash2_as_written(x, y):
    """The hash the fragment shader computed per corner before SVSTEX1,
    one float32 step at a time in the order the GLSL wrote it."""
    f = np.float32

    def fract(v):
        return f(v - np.floor(v))

    p3 = [fract(f(x) * f(0.1031)), fract(f(y) * f(0.1031)),
          fract(f(x) * f(0.1031))]
    yzx = [p3[1] + f(33.33), p3[2] + f(33.33), p3[0] + f(33.33)]
    d = f(p3[0] * yzx[0] + p3[1] * yzx[1] + p3[2] * yzx[2])
    p3 = [v + d for v in p3]
    return fract((p3[0] + p3[1]) * p3[2])


def _hash2_as_compiled(x, y):
    """The same hash as Mesa's compiler evaluates it (the V3D and llvmpipe
    read-back): p3 = (a, b, a), dot = (a + c)(a + b) + a(b + c)."""
    f = np.float32

    def fract(v):
        return f(v - np.floor(v))

    a, b, c = fract(f(x) * f(0.1031)), fract(f(y) * f(0.1031)), f(33.33)
    d = f(f(f(a + c) * f(a + b)) + f(a * f(b + c)))
    qx, qy = f(a + d), f(b + d)
    return fract(f(f(qx + qy) * qx))


# Read back from the Pi 5's V3D running the pre-SVSTEX1 hash, quantised to
# 2^-24 (docs/perf/svstex1): the lattice must stay this one, point for point.
_V3D_LATTICE_SHA256_24BIT = (
    "755664bf689952342f9725c1a3864d862ca3913adf30b77852cd240adb27dddd")


def test_noise_lattice_is_the_hash_as_the_gpu_computed_it():
    lat = svs_gl.noise_lattice()
    assert lat.shape == (512, 512) and lat.dtype == np.float32
    for x, y in ((0, 0), (1, 0), (0, 1), (511, 511), (37, 400),
                 (256, 3), (129, 77), (500, 12)):
        assert lat[y, x] == _hash2_as_compiled(x, y)
    q = np.floor(lat.astype(np.float64) * 16777216.0).astype("<u4")
    assert hashlib.sha256(q.tobytes()).hexdigest() == _V3D_LATTICE_SHA256_24BIT
    assert 0.0 <= lat.min() and lat.max() < 1.0
    assert abs(float(lat.mean()) - 0.5) < 0.01


def test_the_compiled_order_is_the_written_hash():
    # The factoring is the same function: apart from rounding, which
    # flips a point across fract's wrap now and then, the two agree.
    lat = svs_gl.noise_lattice()
    pts = [(x, y) for x in range(0, 512, 7) for y in range(0, 512, 11)]
    err = np.array([abs(float(lat[y, x]) - float(_hash2_as_written(x, y)))
                    for x, y in pts])
    assert (err > 0.01).sum() <= 0.002 * len(pts)
    assert np.median(err) < 1e-3


def test_noise_texture_is_the_lattice_in_r8():
    raw = np.frombuffer(svs_gl.noise_texture_bytes(), np.uint8)
    assert raw.size == 512 * 512
    err = np.abs(raw.reshape(512, 512) / 255.0 - svs_gl.noise_lattice())
    assert err.max() <= 0.5 / 255.0 + 1e-7


def _bilinear_repeat(lat, s, t):
    """GL_LINEAR + GL_REPEAT on a 512x512 lattice at texture coords s, t."""
    x, y = s * 512.0 - 0.5, t * 512.0 - 0.5
    x0, y0 = math.floor(x), math.floor(y)
    fx, fy = x - x0, y - y0

    def at(i, j):
        return float(lat[j % 512, i % 512])
    top = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx
    bot = at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx
    return top * (1 - fy) + bot * fy


def test_vnoise_lookup_is_the_old_four_corner_blend():
    # The lookup samples at the smoothstep-warped point of the cell; a
    # bilinear filter there is the old mix of the four corner hashes,
    # with the lattice wrapped every 512 cells as mod() wrapped it.
    body = svs_gl._FRAG_BODY
    assert ("textureLod(u_noise, (i + u + 0.5) * (1.0 / 512.0), 0.0).r"
            in body)
    assert "hash2(" not in body
    lat = svs_gl.noise_lattice()
    for p in ((0.25, 0.75), (10.5, 3.9), (511.6, 511.2), (-3.3, 700.8),
              (1023.99, -0.01)):
        i = [math.floor(c) for c in p]
        f = [c - math.floor(c) for c in p]
        u = [v * v * (3.0 - 2.0 * v) for v in f]
        got = _bilinear_repeat(lat, (i[0] + u[0] + 0.5) / 512.0,
                               (i[1] + u[1] + 0.5) / 512.0)
        h = [[_hash2_as_compiled((i[0] + a) % 512, (i[1] + b) % 512)
              for a in (0, 1)] for b in (0, 1)]
        old = ((h[0][0] * (1 - u[0]) + h[0][1] * u[0]) * (1 - u[1])
               + (h[1][0] * (1 - u[0]) + h[1][1] * u[0]) * u[1])
        assert got == pytest.approx(old, abs=1e-6)


def test_the_noise_lattice_is_bound_to_its_own_unit():
    assert svs_gl._NOISE_UNIT != 0          # unit 0 holds the heightmap
    assert svs_gl._NOISE_UNIT < svs_gl.SVSGLRenderer._STATE_TEX_UNITS
    assert "uniform sampler2D u_noise;" in svs_gl._FRAG_BODY
