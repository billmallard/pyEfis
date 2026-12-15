"""Peak resident memory of the SVS and moving-map pack readers in one
process, on one tile tree (BRF10, pyEfis#791).

Builds what a screen with an SVS and a moving map builds, minus GL: an
``SVSRenderer`` and the map's terrain and airports layers, all pointed at
the same terrain tree and airports pack. Then it flies a straight route,
and at each step does what those widgets read:

* SVS: the 2 x 2 native tiles the GL heightmap patch assembles, the
  airport-proximity test, the airports in range;
* map: one terrain window render (cycling 2.5..160 NM, so every pyramid
  level is read) and one airports collect.

It prints one JSON line: peak RSS (``ru_maxrss``), RSS at the end, the
open connections to the airports pack, and the TileCaches holding tiles.
Run it once with a ``dev`` tree's ``src`` on PYTHONPATH and once with
this branch's; the readers' public constructors are the same in both.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=<tree>/src python3 rss_probe.py \
        --tiles /data/makerplane-data/terrain/tiles \
        --nasr /data/makerplane-data/navdata/current/airports.sqlite
"""
import argparse
import gc
import json
import math
import os
import resource
import time


def _rss_kb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    return -1


def _open_fds_to(path):
    real = os.path.realpath(path)
    n = 0
    for fd in os.listdir("/proc/self/fd"):
        try:
            if os.path.realpath(os.readlink("/proc/self/fd/" + fd)) == real:
                n += 1
        except OSError:
            pass
    return n


class _Owner:
    perf = None
    terrain_mode = "relief"

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def update(self):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles", required=True)
    ap.add_argument("--nasr", required=True)
    ap.add_argument("--start", default="34.43,-119.84")
    ap.add_argument("--end", default="36.60,-116.20")
    ap.add_argument("--steps", type=int, default=28)
    args = ap.parse_args()

    from PyQt6.QtWidgets import QApplication
    app = QApplication([])  # noqa: F841 -- QImage needs it

    from pyefis.instruments.ai.svs import SVSRenderer, TileCache
    from pyefis.instruments.map import MapTransform
    from pyefis.instruments.map.layers.airports import AirportsLayer
    from pyefis.instruments.map.layers.terrain import TerrainLayer

    rss0 = _rss_kb()
    svs = SVSRenderer({"enabled": True, "tile_path": args.tiles,
                       "nasr_db_path": args.nasr})
    svs._collect_range_nm = svs.range_nm
    ter = TerrainLayer()
    ter.configure(_Owner(tile_path=args.tiles, nasr_db_path=args.nasr))
    apt = AirportsLayer()
    apt.configure(_Owner(nasr_db_path=args.nasr))

    lat0, lon0 = (float(v) for v in args.start.split(","))
    lat1, lon1 = (float(v) for v in args.end.split(","))
    ranges = (2.5, 5.0, 10.0, 20.0, 40.0, 80.0, 160.0)
    t0 = time.monotonic()
    native_read = set()
    for i in range(args.steps):
        f = i / max(1, args.steps - 1)
        lat = lat0 + f * (lat1 - lat0)
        lon = lon0 + f * (lon1 - lon0)
        # SVS: the heightmap patch's 2 x 2 tiles around the aircraft.
        sl, so = int(round(lat)) - 1, int(round(lon)) - 1
        for di in range(2):
            for dj in range(2):
                if svs.cache.get(sl + di, so + dj) is not None:
                    native_read.add((sl + di, so + dj))
        svs.near_airport(lat, lon)
        list(svs._airports_in_range(lat, lon))
        # Map: one terrain window and one airports collect.
        rng = ranges[i % len(ranges)]
        x = MapTransform(lat, lon, rng, 0.0, 800, 480, 0.5)
        ter._render((ter._key(x), x.lat0, x.lon0, x.range_nm, x.w,
                     x.cover_h, x.range_px))
        apt._collect((apt._key(x), x.lat0, x.lon0, x.range_nm))
    elapsed = time.monotonic() - t0
    gc.collect()

    caches = [o for o in gc.get_objects() if isinstance(o, TileCache)]

    def held_mb(attr):
        """MB of arrays a TileCache map holds (a dict on dev, a _ByteLRU
        with its dict in ``_d`` after BRF10)."""
        total = 0
        for c in caches:
            d = getattr(c, attr)
            d = getattr(d, "_d", d)
            total += sum(getattr(v, "nbytes", 0) for v in d.values())
        return round(total / 2 ** 20, 1)
    print(json.dumps({
        "peak_rss_mb": round(resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1),
        "end_rss_mb": round(_rss_kb() / 1024.0, 1),
        "start_rss_mb": round(rss0 / 1024.0, 1),
        "tile_caches": len(caches),
        "native_tiles_held": sum(len(c._cache) for c in caches),
        "native_tiles_read": len(native_read),
        "native_mb": held_mb("_cache"),
        "mip_mb": held_mb("_mip"),
        "mask_mb": held_mb("_wmask"),
        "airports_pack_fds": _open_fds_to(args.nasr),
        "steps": args.steps,
        "seconds": round(elapsed, 1),
    }))


if __name__ == "__main__":
    main()
