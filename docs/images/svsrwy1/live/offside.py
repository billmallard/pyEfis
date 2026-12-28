"""SVSRWY1 live check: hold the aircraft at points across a runway on the
live Beelink pyEfis by writing the position keys on the FIX bus (netfix),
and grab the screen with x11grab at each one.

    python offside.py --tree <pyEfis clone> --ident ASE --rwy 15 --frac 0.49 \
        --offsets -150,-61,0,61,150 --out DIR

For each offset (ft right of the centreline, facing the named end's
direction) it prints the DEM, the drawn level-0 mesh (both fetches), the
runway line and the camera the floor gives for a TALT set 2.4 ft under the
DEM (X-Plane's ground at Aspen 15, 49 %, sat 2.4 ft under GLO-30).
"""
import argparse, math, os, socket, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("--tree", required=True)
ap.add_argument("--ident", default="ASE")
ap.add_argument("--rwy", default="15")
ap.add_argument("--frac", type=float, default=0.49)
ap.add_argument("--offsets", default="-150,-61,0,61,150")
ap.add_argument("--below-dem-ft", type=float, default=2.4)
ap.add_argument("--hold-s", type=float, default=8.0)
ap.add_argument("--out", required=True)
ap.add_argument("--grab", choices=("x11", "grim"), default="x11")
a = ap.parse_args()
sys.path.insert(0, os.path.join(a.tree, "src"))
sys.path.insert(0, os.path.join(a.tree, "tools"))
from pathlib import Path
from pyefis.instruments.ai import runway_terrain as rt
from pyefis.instruments.ai.airport_db import NASRAirportDB
from pyefis.instruments.ai.svs import TileCache, SVS_EYE_HEIGHT_FT
import svs_runway_probe as probe

NASR = "/data/makerplane-data/navdata/current/airports.sqlite"
TILES = "/data/makerplane-data/terrain/tiles"
FT = 3.28084
db = NASRAirportDB(NASR)
cache = TileCache(Path(TILES))
lat0, lon0 = probe._airport(NASR, a.ident)
rwys = probe._runways(db, lat0, lon0, a.ident)
rwy = [r for r in rwys if a.rwy in r["name"].split("/")][0]
mesh = probe._Mesh(cache, lat0, lon0, 4096, 64)
planes = rt.runway_planes([(a.ident, lat0, lon0, 0.0, rwys)], mesh.o_lat,
                          mesh.o_lon, mesh.grid_cos, lat0, lon0,
                          reach_m=64 * mesh.base_m * rt.RWY_MAX_LEVEL_SCALE,
                          terrain_ft=lambda la, lo: cache.elevation(la, lo) * FT)
first = rwy["name"].split("/")[0] == a.rwy
e1 = (rwy["thr1_lat"], rwy["thr1_lon"], rwy["thr1_elev_ft"])
e2 = (rwy["thr2_lat"], rwy["thr2_lon"], rwy["thr2_elev_ft"])
near, far = (e1, e2) if first else (e2, e1)
cmid = math.cos(math.radians(0.5 * (near[0] + far[0])))
dn, de = (far[0] - near[0]) * 111139.0, (far[1] - near[1]) * 111139.0 * cmid
L = math.hypot(dn, de)
un, ue = dn / L, de / L
brg = math.degrees(math.atan2(ue, un)) % 360.0
rwy_ft = near[2] + a.frac * (far[2] - near[2])

s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
def w(k, v):
    s.sendall(("@w%s;%s\n" % (k, v)).encode())
def r(k):
    s.sendall(("@r%s\n" % k).encode()); time.sleep(0.05)
    return s.recv(4096).decode(errors="replace").strip()

os.makedirs(a.out, exist_ok=True)
saved = {k: r(k) for k in ("LAT", "LONG", "TALT", "ALT", "HEAD", "TRACK",
                           "PITCH", "ROLL")}
print("saved", saved)
for off_ft in [float(x) for x in a.offsets.split(",")]:
    along = a.frac * L
    x = off_ft * 0.3048          # right of the direction of travel
    lat = near[0] + (along * un - x * ue) / 111139.0
    lon = near[1] + (along * ue + x * un) / (111139.0 * cmid)
    dem = cache.elevation(lat, lon) * FT
    g = [mesh.grid(lat, lon)]
    lin = rt.mesh_heights(mesh.patch, mesh.base_m, mesh.grid_cos, g, 0, planes, "linear")[0] * FT
    nr = rt.mesh_heights(mesh.patch, mesh.base_m, mesh.grid_cos, g, 0, planes, "nearest")[0] * FT
    dev = rt.mesh_heights(mesh.patch, mesh.base_m, mesh.grid_cos, g, 0, None, "linear")[0] * FT
    talt = dem - a.below_dem_ft
    floor_old = max(talt, dem + SVS_EYE_HEIGHT_FT)
    floor_new = max(talt, max(lin, nr) + SVS_EYE_HEIGHT_FT)
    print("off %+6.0f ft: DEM %.1f  drawn %.1f/%.1f (dev %.1f)  runway line %.1f"
          "  TALT %.1f  camera old floor %.1f (%+.1f over drawn), new floor %.1f (%+.1f)"
          % (off_ft, dem, lin, nr, dev, rwy_ft, talt, floor_old,
             floor_old - max(lin, nr), floor_new, floor_new - max(lin, nr)),
          flush=True)
    t_end = time.time() + a.hold_s
    while time.time() < t_end:
        for k, v in (("LAT", "%.7f" % lat), ("LONG", "%.7f" % lon),
                     ("TALT", "%.1f" % talt), ("ALT", "%.1f" % talt),
                     ("HEAD", "%.1f" % brg), ("TRACK", "%.1f" % brg),
                     ("PITCH", "0.0"), ("ROLL", "0.0"), ("ALAT", "0.0"),
                     ("TAS", "0.0"), ("IAS", "0.0"), ("GS", "0.0"),
                     ("VS", "0.0"), ("MAGVAR", "0.0")):
            w(k, v)
        time.sleep(0.1)
        try:
            s.setblocking(False); s.recv(65536)
        except BlockingIOError:
            pass
        finally:
            s.setblocking(True)
    png = os.path.join(a.out, "%s%s_%02d_off%+04d.png" % (a.ident, a.rwy, int(a.frac * 100), int(off_ft)))
    if a.grab == "grim":
        subprocess.run(["grim", png], env=dict(
            os.environ, WAYLAND_DISPLAY="wayland-0",
            XDG_RUNTIME_DIR="/run/user/%d" % os.getuid()), check=False)
    else:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
                        "-video_size", "1920x1080", "-i", ":0.0", "-frames:v",
                        "1", png], env=dict(os.environ, DISPLAY=":0"),
                       check=False)
    print("  grabbed", png, flush=True)
s.close()
