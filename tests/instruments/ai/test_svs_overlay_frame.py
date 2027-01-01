"""The frame the SVS overlays are uploaded in, and the precision of what
goes into it (pyEfis #1049).

On short final a runway drawn 30 m from the eye turns a third of a metre
into more than half a degree, so three things that were invisible at
altitude showed as a runway that slid and shook:

- the overlay buffers were in metres scaled by the cosine of the aircraft's
  latitude AT UPLOAD, and were re-uploaded only when that cosine changed in
  its fourth decimal, while the camera used each frame's own;
- runway vertices were float32 degrees, a 0.42 m by 0.7 m grid;
- positions were measured from the heightmap patch corner, up to 200 km
  away, where a float32 holds 1.6 cm.

No GL here: the shader's arithmetic is repeated in float32 numpy.
"""
import math
import types

import numpy as np
import pytest

from pyefis.instruments.ai import svs_gl
from pyefis.instruments.ai.camera import M_PER_DEG_LAT, M_PER_FT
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


def _camera(lat, lon, anchor=None, alt_ft=8200.0, head=160.0):
    """A stand-in renderer with this frame's camera, as _update_camera
    leaves it."""
    r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
    r._parent = types.SimpleNamespace()
    r._patch_origin = (38, -108)
    r._anchor = anchor
    r._update_camera(1920, 1080, lat, lon, alt_ft, 0.0, 0.0, head, 21.6)
    return r


def _shader(r, enu):
    """What the overlay vertex shader computes, in float32: metres east
    and north of the aircraft."""
    f = np.float32
    de = (enu[:, 0] - f(r._frame_ovl_e)) * f(r._frame_lat_cos)
    dn = enu[:, 1] - f(r._frame_ovl_n)
    return de.astype(np.float64), dn.astype(np.float64)


def _truth(lat, lon, verts):
    """The same, in double precision from the degrees."""
    c = math.cos(math.radians(lat))
    return ((verts[:, 1] - lon) * M_PER_DEG_LAT * c,
            (verts[:, 0] - lat) * M_PER_DEG_LAT)


def _markings():
    return SVSRenderer({})._build_runway_markings(39.25, -106.88, AIRPORTS)


# --- the anchor ---------------------------------------------------------

def test_the_anchor_starts_at_the_aircraft_and_holds_within_reach():
    a = svs_gl.overlay_anchor(None, 39.25, -106.88)
    assert a == (39.25, -106.88)
    reach = svs_gl.OVERLAY_ANCHOR_REACH_DEG
    assert svs_gl.overlay_anchor(a, 39.25 + reach * 0.99, -106.88) is a
    assert svs_gl.overlay_anchor(a, 39.25, -106.88 - reach * 0.99) is a


def test_the_anchor_moves_to_the_aircraft_and_not_back():
    a = svs_gl.overlay_anchor(None, 39.25, -106.88)
    far = 39.25 + svs_gl.OVERLAY_ANCHOR_REACH_DEG * 1.01
    b = svs_gl.overlay_anchor(a, far, -106.88)
    assert b == (far, -106.88)
    # Turning back across the line it moved on does not move it again.
    assert svs_gl.overlay_anchor(b, 39.25 + 0.04, -106.88) is b


# --- a cached buffer is never stale ---------------------------------------

def test_a_buffer_uploaded_once_stays_right_as_the_aircraft_flies_south():
    """The slide. One upload on a three-mile final, then 4 km flown down
    the approach with that same buffer: every marking vertex stays where
    double precision puts it. Scaled by the cosine at upload, the east
    position was 0.4 m out per kilometre flown here."""
    verts = _markings()
    start = _camera(39.2800, -106.8960)
    enu = start._to_enu(verts)           # the one upload
    worst = 0.0
    for k in range(0, 41):
        lat = 39.2800 - k * 0.0009       # 100 m south each step
        lon = -106.8960 + k * 0.00042
        cam = _camera(lat, lon, anchor=start._anchor)
        assert cam._anchor is start._anchor, "re-anchored: the buffer is void"
        de, dn = _shader(cam, enu)
        te, tn = _truth(lat, lon, verts)
        worst = max(worst, float(np.abs(de - te).max()),
                    float(np.abs(dn - tn).max()))
    assert worst < 0.005, "a marking vertex moved %.3f m" % worst


def test_the_cache_key_is_the_anchor_and_nothing_that_moves(monkeypatch):
    """A cached layer re-uploads when its array or the anchor changes. It
    used to carry round(cos(latitude), 4), which changed every 1.1 km flown
    north or south and was the only thing that ever corrected the slide."""
    seen = []
    r = _camera(39.28, -106.896)
    monkeypatch.setattr(r, "_to_enu", lambda v: seen.append(1) or np.zeros(
        (len(v), 3), np.float32))
    verts = _markings()

    class _Vao:
        def bind(self): pass
        def release(self): pass

    class _Vbo(_Vao):
        def allocate(self, data, n): pass

    r._layer_buffers = {"runway_markings": {
        "vao": _Vao(), "vbo": _Vbo(), "ref": None, "n": 0, "frame": None}}
    r._overlay_program = types.SimpleNamespace(
        programId=lambda: 7, bind=lambda: None,
        setUniformValue=lambda *a: None)
    r._overlay_u = {"u_color": 0, "u_fog_strength": 1}
    monkeypatch.setattr(svs_gl, "gl", types.SimpleNamespace(
        GL_CURRENT_PROGRAM=1, GL_TRIANGLES=4, glGetError=lambda: 0,
        glGetIntegerv=lambda p: 7, glDrawArrays=lambda *a: None))

    def draw():
        r._draw_overlay_cached("runway_markings", verts,
                               (1, 1, 1, 1), svs_gl.gl.GL_TRIANGLES)
    draw()
    r._update_camera(1920, 1080, 39.25, -106.89, 8200.0, 0, 0, 160.0, 21.6)
    draw()                               # 3 km on: same anchor, no upload
    assert len(seen) == 1
    r._update_camera(1920, 1080, 39.20, -106.86, 8200.0, 0, 0, 160.0, 21.6)
    draw()                               # past the reach: re-anchored
    assert len(seen) == 2


# --- the two cameras are one view -----------------------------------------

def test_overlays_and_terrain_put_a_ground_point_in_the_same_place():
    """The terrain keeps the patch-corner matrix, the overlays use a
    camera-relative one. A runway has to sit on the terrain: the two agree
    to 3 cm on the ground at any range. Not closer, because the terrain's
    matrix is float32 with the patch-corner translation in it (about a
    centimetre here), which is the rounding the overlays no longer carry."""
    lat, lon = 39.2500, -106.8817
    w, h = 1920, 1080
    cam = _camera(lat, lon)
    vp_t = np.array(cam._frame_vp.data(), dtype=float).reshape(4, 4).T
    vp_o = np.array(cam._frame_ovl_vp.data(), dtype=float).reshape(4, 4).T
    sx = 57.29577951 * (h / 30.0) * 2.0 / w      # clip x per metre right
    sy = 57.29577951 * 21.6 * 2.0 / h            # clip y per metre up
    for de, dn in ((120.0, -1500.0), (-40.0, -300.0), (15.0, -35.0)):
        u = 7700.0 * M_PER_FT
        a = vp_t @ np.array([cam._frame_ac_e + de, cam._frame_ac_n + dn, u, 1])
        b = vp_o @ np.array([de, dn, u, 1.0])
        assert b[3] > 0
        assert a[3] == pytest.approx(b[3], abs=0.03)
        assert (a[0] - b[0]) / sx == pytest.approx(0.0, abs=0.03)
        assert (a[1] - b[1]) / sy == pytest.approx(0.0, abs=0.03)


def test_the_overlay_matrix_carries_no_horizontal_translation():
    cam = _camera(39.25, -106.8817)
    vp = np.array(cam._frame_ovl_vp.data(), dtype=float).reshape(4, 4).T
    # The aircraft itself, at its own height: at the eye (w = 0, no x).
    at_eye = vp @ np.array([0.0, 0.0, 8200.0 * M_PER_FT, 1.0])
    assert at_eye[0] == pytest.approx(0.0, abs=1e-6)
    assert at_eye[3] == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("body", [svs_gl._OVERLAY_VERT_BODY,
                                  svs_gl._TEXT_VERT_BODY])
def test_the_vertex_shaders_work_relative_to_the_aircraft(body):
    assert "(a_world_pos.x - u_ac_e) * u_east_scale" in body
    assert "u_vp * vec4(de, dn, a_world_pos.z - drop, 1.0)" in body
    # Nothing hands the matrix a position measured from far away.
    assert "vec4(\n        a_world_pos.x" not in body
