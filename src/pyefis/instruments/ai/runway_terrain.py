"""The SVS terrain meets the runway (SVSRWY1, pyEfis #1044).

The SVS draws a runway as the threshold-to-threshold rectangle at its
published width, its height a straight line between the two NASR end
elevations (svs.py ``_build_runway_polygons``, ``_runway_surface_ft``). The
terrain under it comes from the DEM (GLO-30), and the two disagree: at Aspen
the runway hung 2 to 10 ft above the drawn ground, at Telluride up to 25 ft,
and up to 68 ft once the runway sat on a coarse clipmap ring. Overlays are not
depth-tested against the terrain, so a floating runway shows as a gap under it
and one below the ground is hidden.

The fix is in the terrain vertex shader. A terrain vertex takes the runway's
plane height when any mesh cell it belongs to touches the runway rectangle,
so every triangle that covers part of the runway has all three corners on the
runway's plane and is drawn exactly on it; the plane is linear, so linear
interpolation across the triangle reproduces it. The next ring of cells
ramps back to the DEM, one cell wide, and nothing beyond that moves. A
vertex's cells are its level's cells, so the footprint grows with the ring:
one 62 m cell around the runway near the aircraft, one 123 m cell on ring 1.

Only lattices up to RWY_MAX_LEVEL_SCALE level-0 cells apart are moved: rings
0 and 1, a runway within about 2 NM (the project owner's ruling, 2026-12-28,
on pyEfis #1044). Ring 2's 247 m cells moved terrain up to 180 ft low beside the
runway at Aspen and 767 ft high off the Telluride mesa. Ring 1's geomorph band
(about 1.5 to 2 NM) blends onto ring 2's unmoved lattice, so a runway there
goes from meeting the terrain back to today's float gradually, never with a
step.

Both directions: where the DEM is above the runway the terrain comes down to
it, within the same footprint.

This module is GL-free (numpy only) so the probe in ``tools/`` and the tests
can run it. ``GLSL`` is the shader text, inserted into the terrain vertex
shader by svs_gl.py; ``flatten`` is its numpy twin, and
``tests/instruments/ai/test_svs_runway_terrain.py`` evaluates the GLSL
function's lines and holds the two equal.
"""

from __future__ import annotations

import math

import numpy as np

M_PER_DEG_LAT = 111139.0      # camera.M_PER_DEG_LAT; repeated to stay GL-free
M_PER_FT = 0.3048
FT_PER_DEG_LAT = 364491.0     # as svs.py's runway builders

# Most runways uploaded to the shader at once: the nearest ones. A uniform
# array of RWY_MAX x 3 vec4s (96 of the 256 vectors ES 3.0 guarantees).
RWY_MAX = 32

# The coarsest lattice moved onto a runway: cell size in level-0 cells
# (2^level). 2 = levels 0 and 1 (and level 0's geomorph target, which sits on
# level 1's lattice). The project owner's ruling, 2026-12-28 (pyEfis #1044).
RWY_MAX_LEVEL_SCALE = 2.0

# A runway whose surveyed end elevation is farther than this from the DEM at
# that end is not trusted to move terrain (a missing NASR elevation reads 0 ft;
# the largest real gap measured was 25 ft, Telluride).
MAX_END_GAP_FT = 75.0

# Below every real height: "no runway here".
NO_RUNWAY = -1.0e6

# Kept as one statement per line in runway_height(): the tests evaluate
# those lines directly (vec2/vec4 swizzles, dot, abs, max).
GLSL = """
const int   RWY_MAX = %d;
const float RWY_MAX_LEVEL_SCALE = %.1f;
const float NO_RUNWAY = %.1f;
uniform int  u_rwy_n;              // runways uploaded (runway_terrain.py)
uniform vec4 u_rwy_a[RWY_MAX];     // centre (grid m), mid height m, half rise m
uniform vec4 u_rwy_b[RWY_MAX];     // the along and across dual vectors
uniform vec4 u_rwy_c[RWY_MAX];     // half extents on x, y, along and across

// The runway plane's height at grid point g, metres, when the square of
// half-side s around g (every mesh cell with a corner at g) touches the
// runway rectangle; NO_RUNWAY otherwise. The rectangle is the centre a.xy
// plus al * U + be * V for |al|, |be| <= 1 (U from the centre to the second
// threshold, V across to one edge); b holds the duals, so al and be are dot
// products. The overlap test is the separating-axis test of the square
// against the rectangle on x, y and the two dual axes.
float runway_height(vec2 g, float s, vec4 a, vec4 b, vec4 c) {
    vec2 q = g - a.xy;
    float al = dot(q, b.xy);
    float be = dot(q, b.zw);
    if (abs(q.x) > s + c.x) return NO_RUNWAY;
    if (abs(q.y) > s + c.y) return NO_RUNWAY;
    if (abs(al) > 1.0 + s * c.z) return NO_RUNWAY;
    if (abs(be) > 1.0 + s * c.w) return NO_RUNWAY;
    return a.z + al * a.w;
}

// *surf* (height m, light, water flag, from surface()) for the lattice point
// *cell* of a lattice *scale* level-0 cells apart, moved onto a runway's
// plane where one of that lattice's cells around it touches the runway.
// Highest wins where runways meet. A moved point is land and keeps its light.
// A lattice coarser than RWY_MAX_LEVEL_SCALE is never moved, the geomorph
// target of the last moved level included.
vec3 runway_surface(vec2 cell, float scale, vec3 surf) {
    if (u_rwy_n <= 0 || scale > RWY_MAX_LEVEL_SCALE) return surf;
    vec2 g = cell * u_base_m;
    float s = scale * u_base_m;
    float h = NO_RUNWAY;
    for (int i = 0; i < RWY_MAX; i++) {
        if (i >= u_rwy_n) break;
        h = max(h, runway_height(g, s, u_rwy_a[i], u_rwy_b[i], u_rwy_c[i]));
    }
    if (h <= NO_RUNWAY) return surf;
    return vec3(h, surf.y, 0.0);
}
""" % (RWY_MAX, RWY_MAX_LEVEL_SCALE, NO_RUNWAY)


def runway_rect(rwy, o_lat, o_lon, grid_cos):
    """One runway's rectangle and plane in the clipmap's grid frame (metres
    from the patch SW corner (*o_lat*, *o_lon*), east scaled by *grid_cos*):
    ``(centre, U, V, h1_m, h2_m)``, or None for a runway of no length.

    The rectangle is the one ``_build_runway_polygons`` draws: thresholds
    offset by half the published width along the perpendicular taken with
    the runway's own latitude cosine (the polygon builder takes the
    aircraft's; within the ~8 NM this is used, the two differ by less than a
    millimetre of height)."""
    t1_lat, t1_lon = float(rwy["thr1_lat"]), float(rwy["thr1_lon"])
    t2_lat, t2_lon = float(rwy["thr2_lat"]), float(rwy["thr2_lon"])
    lat_cos = math.cos(math.radians(t1_lat))
    dl = t2_lat - t1_lat
    dm = (t2_lon - t1_lon) * lat_cos
    length = math.hypot(dl, dm)
    if length < 1e-9:
        return None
    hw = (float(rwy.get("width_ft") or 100.0) / 2.0) / FT_PER_DEG_LAT
    perp_lat = -dm / length * hw
    perp_lon = dl / length / lat_cos * hw

    def grid(lat, lon):
        return ((lon - o_lon) * M_PER_DEG_LAT * grid_cos,
                (lat - o_lat) * M_PER_DEG_LAT)

    p1 = np.array(grid(t1_lat, t1_lon))
    p2 = np.array(grid(t2_lat, t2_lon))
    centre = 0.5 * (p1 + p2)
    u = 0.5 * (p2 - p1)
    v = np.array((perp_lon * M_PER_DEG_LAT * grid_cos,
                  perp_lat * M_PER_DEG_LAT))
    return (centre, u, v, float(rwy["thr1_elev_ft"]) * M_PER_FT,
            float(rwy["thr2_elev_ft"]) * M_PER_FT)


def plane_rows(rect):
    """The three uniform vec4s for one runway (see GLSL)."""
    centre, u, v, h1, h2 = rect
    m = np.array([[u[0], v[0]], [u[1], v[1]]])
    du, dv = np.linalg.inv(m)          # rows: al = du.q, be = dv.q
    return (
        (centre[0], centre[1], 0.5 * (h1 + h2), 0.5 * (h2 - h1)),
        (du[0], du[1], dv[0], dv[1]),
        (abs(u[0]) + abs(v[0]), abs(u[1]) + abs(v[1]),
         abs(du[0]) + abs(du[1]), abs(dv[0]) + abs(dv[1])),
    )


def runway_planes(airports, o_lat, o_lon, grid_cos, ac_lat, ac_lon,
                  reach_m, terrain_ft=None, max_n=RWY_MAX):
    """The runways the terrain meets, as the shader's uniform arrays:
    ``(n, a, b, c)``, each an (max(n, 1), 4) float32 array.

    *airports* is ``SVSRenderer._get_airports_cached``'s list of ``(label,
    lat, lon, elev_ft, runways)``. A runway qualifies when both ends carry an
    elevation and its nearest point is within *reach_m* of the aircraft; the
    *max_n* nearest are kept. *terrain_ft(lat, lon)*, when given, is the DEM
    at a point (None or below -1000 where there is none): a runway with an
    end more than MAX_END_GAP_FT from it is skipped."""
    lat_cos = math.cos(math.radians(ac_lat))
    picked = []
    for ap in airports or ():
        for rwy in ap[4]:
            if (rwy.get("thr1_elev_ft") is None
                    or rwy.get("thr2_elev_ft") is None):
                continue
            # Distance from the aircraft to the runway's centreline segment.
            dl = rwy["thr2_lat"] - rwy["thr1_lat"]
            dm = (rwy["thr2_lon"] - rwy["thr1_lon"]) * lat_cos
            pl = ac_lat - rwy["thr1_lat"]
            pm = (ac_lon - rwy["thr1_lon"]) * lat_cos
            len2 = dl * dl + dm * dm
            f = 0.0 if len2 < 1e-18 else max(
                0.0, min(1.0, (pl * dl + pm * dm) / len2))
            d_m = math.hypot(pl - f * dl, pm - f * dm) * M_PER_DEG_LAT
            if d_m > reach_m:
                continue
            picked.append((d_m, rwy))
    picked.sort(key=lambda x: x[0])
    rows = []
    for _d, rwy in picked:
        if len(rows) >= max_n:
            break
        if terrain_ft is not None and not _ends_agree(rwy, terrain_ft):
            continue
        rect = runway_rect(rwy, o_lat, o_lon, grid_cos)
        if rect is not None:
            rows.append(plane_rows(rect))
    n = len(rows)
    out = np.zeros((3, max(n, 1), 4), dtype=np.float32)
    for i, r in enumerate(rows):
        out[:, i, :] = r
    return n, out[0], out[1], out[2]


def _ends_agree(rwy, terrain_ft):
    for k in ("1", "2"):
        t = terrain_ft(rwy["thr%s_lat" % k], rwy["thr%s_lon" % k])
        if t is None or t < -1000.0:
            continue
        if abs(float(rwy["thr%s_elev_ft" % k]) - t) > MAX_END_GAP_FT:
            return False
    return True


def runway_height(g, s, a, b, c):
    """numpy twin of the GLSL runway_height for N points: *g* (N, 2) grid
    metres, *s* the half-side, *a*/*b*/*c* one runway's rows."""
    q = g - np.asarray(a[:2], dtype=np.float64)
    al = q @ np.asarray(b[:2], dtype=np.float64)
    be = q @ np.asarray(b[2:], dtype=np.float64)
    hit = ((np.abs(q[:, 0]) <= s + c[0]) & (np.abs(q[:, 1]) <= s + c[1])
           & (np.abs(al) <= 1.0 + s * c[2]) & (np.abs(be) <= 1.0 + s * c[3]))
    return np.where(hit, a[2] + al * a[3], NO_RUNWAY)


def flatten(g, spacing, height_m, water, planes, scale=1.0):
    """numpy twin of the GLSL runway_surface for N lattice points: *g* (N, 2)
    grid metres, *spacing* the lattice's cell size in grid metres, *height_m*
    and *water* (N,) as surface() returns them, *planes* runway_planes()'s
    ``(n, a, b, c)``. *scale* is the lattice's cell size in level-0 cells
    (2^level, or 2^(level+1) for a geomorph target); past RWY_MAX_LEVEL_SCALE
    nothing moves. Returns new (height_m, water)."""
    n, a, b, c = planes
    height_m = np.asarray(height_m, dtype=np.float64)
    water = np.asarray(water, dtype=np.float64)
    if n <= 0 or scale > RWY_MAX_LEVEL_SCALE:
        return height_m, water
    g = np.asarray(g, dtype=np.float64)
    h = np.full(g.shape[0], NO_RUNWAY)
    for i in range(n):
        h = np.maximum(h, runway_height(g, spacing, a[i], b[i], c[i]))
    on = h > NO_RUNWAY
    return np.where(on, h, height_m), np.where(on, 0.0, water)


# ---------------------------------------------------------------------------
# The drawn mesh on the CPU: the camera floor and the probe
# ---------------------------------------------------------------------------
# SVSFLOOR1 keeps the camera above the surface the SVS draws. With the
# runway planes that surface is no longer the DEM near a runway: the shoulder
# cell is drawn at the runway's height, and a camera floored against the DEM
# there sat under the drawn ground (Aspen 15, rolled off the pavement: 0.8 ft
# under, the terrain above the aircraft). So the floor reads the mesh itself,
# computed here the way the vertex shader draws it.

def vertex_heights(patch, base_m, grid_cos, g, sample="linear"):
    """What the shader's surface() gives at lattice points *g* (N, 2, grid
    metres from the patch SW corner): (height m, water flag). *patch* is the
    heightmap texture's array, row 0 south. The fetch is at texel coordinate
    (g.x / base_m / grid_cos, g.y / base_m): whole numbers north-south, off
    texel centres east-west. "linear" filters it as GL_LINEAR does (the
    Beelink); "nearest" point-samples it (the Pi 5's V3D)."""
    g = np.asarray(g, dtype=np.float64)
    x = g[:, 0] / base_m / grid_cos
    y = g[:, 1] / base_m
    n = patch.shape[0] - 1
    if sample == "nearest":
        # floor(uv * w) with uv = (texel + 0.5) / w: the nearest texel.
        xi = np.clip(np.floor(x + 0.5).astype(int), 0, n)
        yi = np.clip(np.floor(y + 0.5).astype(int), 0, n)
        h = patch[yi, xi].astype(np.float64)
    else:
        x0 = np.clip(np.floor(x).astype(int), 0, n)
        y0 = np.clip(np.floor(y).astype(int), 0, n)
        x1, y1 = np.minimum(x0 + 1, n), np.minimum(y0 + 1, n)
        fx, fy = x - np.floor(x), y - np.floor(y)
        p = patch
        h = ((p[y0, x0] * (1 - fx) + p[y0, x1] * fx) * (1 - fy)
             + (p[y1, x0] * (1 - fx) + p[y1, x1] * fx) * fy)
    water = (h <= -1000.0).astype(np.float64)
    return np.where(water > 0, 0.0, h), water


def mesh_heights(patch, base_m, grid_cos, pts, lattice_level=0, planes=None,
                 sample="linear"):
    """The drawn height, metres, of the clipmap lattice *lattice_level* (cells
    2^level level-0 cells wide) at grid points *pts* (N, 2): each cell's four
    corners from vertex_heights(), moved onto the runway planes by flatten()
    when *planes* is given, linear across the template's two triangles (split
    along the north-west to south-east diagonal, _build_clipmap_template)."""
    pts = np.atleast_2d(np.asarray(pts, dtype=np.float64))
    s = base_m * 2 ** lattice_level
    i = np.floor(pts[:, 0] / s)
    j = np.floor(pts[:, 1] / s)
    fx = pts[:, 0] / s - i
    fy = pts[:, 1] / s - j
    n = len(pts)
    corners = np.concatenate([
        np.column_stack([i, j]), np.column_stack([i + 1, j]),
        np.column_stack([i, j + 1]), np.column_stack([i + 1, j + 1])]) * s
    h, w = vertex_heights(patch, base_m, grid_cos, corners, sample)
    if planes is not None:
        h, w = flatten(corners, s, h, w, planes, 2.0 ** lattice_level)
    h00, h10, h01, h11 = h[:n], h[n:2 * n], h[2 * n:3 * n], h[3 * n:]
    lower = h00 + fx * (h10 - h00) + fy * (h01 - h00)
    upper = h11 + (1 - fx) * (h01 - h11) + (1 - fy) * (h10 - h11)
    return np.where(fx + fy <= 1.0, lower, upper)


def drawn_floor_m(patch, base_m, grid_cos, pts, planes=None):
    """The height the camera floor is measured from at grid points *pts*:
    level 0 of the drawn mesh (the aircraft is at its centre, where nothing
    geomorphs), the higher of the linear and the point-sampled fetch, so the
    floor holds on both benches."""
    return np.maximum(
        mesh_heights(patch, base_m, grid_cos, pts, 0, planes, "linear"),
        mesh_heights(patch, base_m, grid_cos, pts, 0, planes, "nearest"))
