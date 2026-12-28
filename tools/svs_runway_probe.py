"""How far the SVS draws each runway from the terrain under it (SVSRWY1).

The SVS draws a runway as a plane between its two NASR end elevations and
the terrain from the DEM; overlays are not depth-tested, so where the two
disagree the runway floats over a gap or sinks out of sight. This probe
prints, for every paved runway at an airport, the drawn runway height minus
the drawn terrain under it at the left edge, centreline and right edge of 17
stations along it (positive: the runway floats):

  dem          the DEM at full resolution, bilinear: the best available truth
  L0, L1, L2   the SVS terrain mesh at clipmap levels 0 to 2 (62, 123 and
               247 m cells; level 2 is what a runway sits on from about 2 to
               4 NM), without the runway planes and with them. The planes
               apply to levels 0 and 1 only, so L2 reads the same both ways
  L1>2         level 1's geomorph target: level 2's lattice, which level 1
               blends onto toward its outer edge (about 1.5 to 2 NM); it is
               not moved, so a runway there fades back to today's float

The mesh is emulated as svs_gl.py draws it: the heightmap is the renderer's
own patch build (SVSGLRenderer._build_patch, decimated to the texture cap),
each vertex one linearly filtered texel fetch, the runway planes applied by
runway_terrain.flatten (the shader's twin, held equal to it by
tests/instruments/ai/test_svs_runway_terrain.py), linear across the
template's triangles. It is not a frame capture. No GL context is needed.

    python tools/svs_runway_probe.py --nasr <airports.sqlite> \\
        --tiles <terrain tiles dir> ASE TEX EGE HKY MRN GCY GPM

On a bench the packs are under /data/makerplane-data (navdata
current/airports.sqlite, terrain/tiles). ``--before`` prints only the mesh
without the runway planes (the dev renderer).
"""
import argparse
import math
import os
import sqlite3
import sys
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from pyefis.instruments.ai import runway_terrain as rt  # noqa: E402

FT = 3.28084
STATIONS = 17


def _airport(nasr, ident):
    con = sqlite3.connect("file:%s?mode=ro" % nasr, uri=True)
    cols = {r[1] for r in con.execute("pragma table_info(airports)")}
    where = "icao=? or icao=?" + (" or icao_id=?" if "icao_id" in cols else "")
    args = (ident, "K" + ident) + ((ident,) if "icao_id" in cols else ())
    row = con.execute("select lat, lon from airports where " + where,
                      args).fetchone()
    con.close()
    return row


def _runways(db, lat, lon, ident):
    """The runways the SVS draws at the airport at (lat, lon), as the
    renderer's dicts (SVSRenderer._airports_in_range)."""
    best = None
    for ap in db.airports_in_range(lat, lon, 1.0):
        d = math.hypot(ap.ref_lat - lat, ap.ref_lon - lon)
        if best is None or d < best[0]:
            best = (d, ap)
    if best is None:
        return []
    return [{
        "name": r.name, "width_ft": r.width_ft,
        "thr1_lat": r.thr1_lat, "thr1_lon": r.thr1_lon,
        "thr1_elev_ft": r.thr1_elev_ft,
        "thr2_lat": r.thr2_lat, "thr2_lon": r.thr2_lon,
        "thr2_elev_ft": r.thr2_elev_ft,
    } for r in best[1].runways]


class _Mesh:
    """The SVS terrain mesh of one 2x2-degree patch."""

    def __init__(self, cache, lat, lon, max_px, cells):
        from pyefis.instruments.ai import svs_gl
        r = svs_gl.SVSGLRenderer.__new__(svs_gl.SVSGLRenderer)
        r._parent = types.SimpleNamespace(cache=cache, heightmap_max_px=max_px)
        self.o_lat, self.o_lon = svs_gl.SVSGLRenderer._patch_origin_for(
            lat, lon)
        self.patch = r._build_patch(self.o_lat, self.o_lon).astype(np.float64)
        self.texels = self.patch.shape[0]
        self.grid_cos = math.cos(math.radians(self.o_lat + 1.0))
        self.base_m = 2.0 * rt.M_PER_DEG_LAT / (self.texels - 1)
        self.cells = cells

    def grid(self, lat, lon):
        return ((lon - self.o_lon) * rt.M_PER_DEG_LAT * self.grid_cos,
                (lat - self.o_lat) * rt.M_PER_DEG_LAT)

    def surface(self, g):
        """What the shader's surface() gives at grid points *g* (N, 2):
        height m and water flag, one linearly filtered fetch each (texel
        centres on the lattice; the Pi 5 point-samples, which differs only
        between lattice points and the vertices sit on them north-south)."""
        x = g[:, 0] / self.base_m / self.grid_cos
        y = g[:, 1] / self.base_m
        n = self.texels - 1
        x0 = np.clip(np.floor(x).astype(int), 0, n)
        y0 = np.clip(np.floor(y).astype(int), 0, n)
        x1, y1 = np.minimum(x0 + 1, n), np.minimum(y0 + 1, n)
        fx, fy = x - np.floor(x), y - np.floor(y)
        p = self.patch
        h = ((p[y0, x0] * (1 - fx) + p[y0, x1] * fx) * (1 - fy)
             + (p[y1, x0] * (1 - fx) + p[y1, x1] * fx) * fy)
        water = (h <= -1000.0).astype(float)
        return np.where(water > 0, 0.0, h), water

    def drawn(self, pts, level, planes, lattice_level=None):
        """The level's drawn height at grid points *pts*. *lattice_level*
        (default *level*) is the lattice sampled: level + 1 for a geomorph
        target."""
        lat_lvl = level if lattice_level is None else lattice_level
        s = self.base_m * 2 ** lat_lvl
        out = np.empty(len(pts))
        for k, (x, y) in enumerate(pts):
            i, j = math.floor(x / s), math.floor(y / s)
            fx, fy = x / s - i, y / s - j
            corners = np.array([(i, j), (i + 1, j), (i, j + 1),
                                (i + 1, j + 1)], dtype=float) * s
            h, w = self.surface(corners)
            if planes is not None:
                h, w = rt.flatten(corners, s, h, w, planes, 2.0 ** lat_lvl)
            h00, h10, h01, h11 = h
            if fx + fy <= 1.0:
                out[k] = h00 + fx * (h10 - h00) + fy * (h01 - h00)
            else:
                out[k] = (h11 + (1 - fx) * (h01 - h11)
                          + (1 - fy) * (h10 - h11))
        return out


def _moved(mesh, rwy, planes, level, lattice_level):
    """The vertices the runway planes move near *rwy* on a lattice: how many,
    and the most each way, ft (raised: the plane over the DEM; lowered: the
    DEM over the plane)."""
    s = mesh.base_m * 2 ** lattice_level
    centre, u, v, _h1, _h2 = rt.runway_rect(rwy, mesh.o_lat, mesh.o_lon,
                                            mesh.grid_cos)
    ext = np.abs(u) + np.abs(v) + 2 * s
    xs = np.arange(math.floor((centre[0] - ext[0]) / s),
                   math.ceil((centre[0] + ext[0]) / s) + 1) * s
    ys = np.arange(math.floor((centre[1] - ext[1]) / s),
                   math.ceil((centre[1] + ext[1]) / s) + 1) * s
    g = np.array([(x, y) for x in xs for y in ys])
    h0, w0 = mesh.surface(g)
    h1, _w1 = rt.flatten(g, s, h0, w0, planes, 2.0 ** lattice_level)
    d = (h1 - h0) * FT
    on = d != 0.0
    if not on.any():
        return 0, 0.0, 0.0
    return int(on.sum()), max(0.0, d.max()), max(0.0, -d.min())


def _stations(mesh, rwy):
    """Left, centre and right at STATIONS along the runway: (lat/lon points,
    grid points, drawn runway height ft)."""
    rect = rt.runway_rect(rwy, mesh.o_lat, mesh.o_lon, mesh.grid_cos)
    _c, _u, v, _h1, _h2 = rect
    ll, gp, hts = [], [], []
    hw = (rwy["width_ft"] / 2.0) / rt.FT_PER_DEG_LAT
    lat_cos = math.cos(math.radians(rwy["thr1_lat"]))
    dl = rwy["thr2_lat"] - rwy["thr1_lat"]
    dm = (rwy["thr2_lon"] - rwy["thr1_lon"]) * lat_cos
    length = math.hypot(dl, dm)
    perp_lat, perp_lon = -dm / length * hw, dl / length / lat_cos * hw
    for k in range(STATIONS):
        f = k / (STATIONS - 1)
        clat = rwy["thr1_lat"] + f * dl
        clon = rwy["thr1_lon"] + f * (rwy["thr2_lon"] - rwy["thr1_lon"])
        h = rwy["thr1_elev_ft"] + f * (rwy["thr2_elev_ft"]
                                       - rwy["thr1_elev_ft"])
        for side in (-1.0, 0.0, 1.0):
            la, lo = clat + side * perp_lat, clon + side * perp_lon
            ll.append((la, lo))
            gp.append(mesh.grid(la, lo))
            hts.append(h)
    return ll, np.array(gp), np.array(hts)


def _row(name, d):
    return "  %-14s min %7.1f  median %7.1f  max %7.1f   |max| %6.1f" % (
        name, d.min(), np.median(d), d.max(), np.abs(d).max())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("idents", nargs="+", help="FAA or ICAO idents (ASE)")
    ap.add_argument("--nasr", required=True, help="airports.sqlite")
    ap.add_argument("--tiles", required=True, help="terrain tile root")
    ap.add_argument("--max-px", type=int, default=4096,
                    help="heightmap cap (the heightmap_max_px option)")
    ap.add_argument("--cells", type=int, default=64,
                    help="clipmap cells a side (the clipmap_cells option)")
    ap.add_argument("--before", action="store_true",
                    help="only the mesh without the runway planes")
    a = ap.parse_args()

    from pathlib import Path
    from pyefis.instruments.ai.airport_db import NASRAirportDB
    from pyefis.instruments.ai.svs import TileCache
    db = NASRAirportDB(a.nasr)
    if not db.ready:
        sys.exit("cannot open %s" % a.nasr)
    cache = TileCache(Path(a.tiles))

    def terrain_ft(lat, lon):
        return float(cache.elevation(lat, lon)) * FT

    worst = {}
    for ident in a.idents:
        row = _airport(a.nasr, ident)
        if row is None:
            print("%s: not in %s" % (ident, a.nasr))
            continue
        lat, lon = row
        rwys = _runways(db, lat, lon, ident)
        mesh = _Mesh(cache, lat, lon, a.max_px, a.cells)
        planes = rt.runway_planes(
            [(ident, lat, lon, 0.0, rwys)], mesh.o_lat, mesh.o_lon,
            mesh.grid_cos, lat, lon,
            reach_m=a.cells * mesh.base_m * rt.RWY_MAX_LEVEL_SCALE,
            terrain_ft=terrain_ft)
        print("\n%s (%.5f, %.5f): patch from (%d, %d), heightmap %d px, "
              "level-0 cell %.1f m; %d runway plane(s)" % (
                  ident, lat, lon, mesh.o_lat, mesh.o_lon, mesh.texels,
                  mesh.base_m, planes[0]))
        for rwy in rwys:
            ll, gp, rwy_ft = _stations(mesh, rwy)
            print(" runway %s: ends %.1f / %.1f ft, %.0f ft wide; drawn "
                  "runway minus drawn terrain, ft (+ = floats)" % (
                      rwy["name"], rwy["thr1_elev_ft"], rwy["thr2_elev_ft"],
                      rwy["width_ft"]))
            dem = np.array([terrain_ft(la, lo) for la, lo in ll])
            print(_row("dem", rwy_ft - dem))
            cases = [("L0", 0, None), ("L1", 1, None), ("L1>2", 1, 2),
                     ("L2", 2, None)]
            for name, lvl, lat_lvl in cases:
                d0 = rwy_ft - mesh.drawn(gp, lvl, None, lat_lvl) * FT
                print(_row(name + " before", d0))
                if a.before:
                    continue
                d1 = rwy_ft - mesh.drawn(gp, lvl, planes, lat_lvl) * FT
                print(_row(name + " after", d1))
                n_mv, up, down = _moved(mesh, rwy, planes, lvl,
                                        lvl if lat_lvl is None else lat_lvl)
                print("  %-14s %d vertices moved: raised up to %.1f ft, "
                      "lowered up to %.1f ft" % ("", n_mv, up, down))
                if lat_lvl is None and lvl <= 1:
                    key = (ident, rwy["name"])
                    worst[key] = max(worst.get(key, 0.0),
                                     float(np.abs(d1).max()))
    if worst:
        print("\nworst |runway - drawn terrain| with the planes, rings 0 "
              "and 1:")
        for (ident, name), v in worst.items():
            print("  %-5s %-8s %5.2f ft  %s" % (
                ident, name, v, "ok" if v <= 1.0 else "OVER 1 FT"))


if __name__ == "__main__":
    main()
