#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Capture the moving map's VFR chart layer at a fixed pose, and time its
layer paint (CHARTSMOOTH1, pyEfis #1102).

The real ``MovingMap`` widget, fed a mock FIX pose and rendered offscreen
(QPainter only), once every layer's worker (the chart's, and with
``--tiles`` the terrain relief's under it) has published its window for
that pose. ``--source`` also writes the chart tile under ownship at
its own pitch, cropped to the same ground span, for a side-by-side.
``--paints N`` then redraws the layer image N times, moving ownship a
little each time (and turning it in track up, as in flight), and prints
the median and p90 ms of ``_paint_layers``: the map's layer paint, the
part of its paint that blits the chart.

Example (Denver, Bill's 1880 x 1000 map in ND EXPANDED, track up)::

    QT_QPA_PLATFORM=offscreen python tools/map_chart_capture.py \\
        --charts /data/makerplane-data/charts --lat 39.74 --lon -104.99 \\
        --track 23 --range 10 --width 1880 --height 1000 \\
        --nd-mode expanded --orientation track_up --out den10.png

The tool reads only the map's public layer state, so it runs unchanged
against an older tree (``PYTHONPATH=<tree>/src``) for a before/after.
"""

import argparse
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "tests"))
if not os.environ.get("PYTHONPATH"):
    sys.path.insert(0, os.path.join(_ROOT, "src"))

# Run against the mock FIX db, as svs_capture.py does -- no gateway.
import mock_db.client  # noqa: E402
import mock_db.scheduler  # noqa: E402

sys.modules["pyavtools.fix.client"] = mock_db.client
sys.modules["pyavtools.scheduler"] = mock_db.scheduler

import pyavtools.fix as fix  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", required=True)
    p.add_argument("--charts", required=True, help="charts pack path")
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--alt", type=float, default=6000.0, help="feet MSL")
    p.add_argument("--track", type=float, default=0.0, help="degrees true")
    p.add_argument("--range", type=float, default=10.0, dest="range_nm")
    p.add_argument("--width", type=int, default=800)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--nd-mode", default="off",
                   choices=("off", "expanded", "ctr"))
    p.add_argument("--orientation", default="track_up",
                   choices=("track_up", "north_up"))
    p.add_argument("--max-nm", type=float, default=100.0,
                   help="charts_max_nm (the layer's range gate)")
    p.add_argument("--tiles", default="",
                   help="terrain tiles: the relief drawn under the chart")
    p.add_argument("--airspace", default="", help="airspace.sqlite")
    p.add_argument("--nasr", default="", help="airports.sqlite")
    p.add_argument("--source", default="",
                   help="also write the source tile crop to this PNG")
    p.add_argument("--paints", type=int, default=0,
                   help="time this many layer repaints after the capture")
    p.add_argument("--timeout", type=float, default=120.0)
    return p.parse_args(argv)


def seed_mock_fix(args):
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    values = {"LAT": args.lat, "LONG": args.lon, "ALT": args.alt,
              "TRACKM": args.track % 360.0, "TRACK": args.track % 360.0,
              "HEAD": args.track % 360.0, "GS": 0.0, "MAGVAR": 0.0}
    ranges = {"LAT": (-90, 90), "LONG": (-180, 180), "ALT": (-2000, 60000),
              "TRACKM": (0, 359.9), "TRACK": (0, 359.9), "HEAD": (0, 359.9),
              "GS": (0, 2000), "MAGVAR": (-30, 30)}
    for key, value in values.items():
        lo, hi = ranges[key]
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        item = fix.db.get_item(key)
        item.bad = item.fail = item.old = False
        fix.db.set_value(key, value)


def source_crop(args, x, out):
    """The tile pixels under the map's view at the pitch the pack stores
    them, nearest-sampled on the tile's own grid (so a pixel of it is one
    tile pixel), north up, spanning the map's width in ground metres."""
    import math

    import numpy as np
    from PyQt6.QtGui import QImage

    from pyefis.instruments.map import chart_tiles as ct
    tiles = ct.ChartTiles(args.charts)
    smpp = 1.0 / x._px_per_m                      # screen metres per px
    k = ct.level_for(smpp)
    k = ct.TAC_LEVEL if k >= ct.TAC_LEVEL else 2
    pitch = ct._PITCH0_M / (1 << k)
    w = int(args.width * smpp / pitch)
    h = int(args.height * smpp / pitch)
    idx_r = np.arange(h) - (h - 1) / 2.0
    idx_c = np.arange(w) - (w - 1) / 2.0
    lats = x.lat0 - idx_r * pitch / 111_320.0
    lons = x.lon0 + idx_c * pitch / (111_320.0 * math.cos(math.radians(x.lat0)))
    px = tiles.compose(lats, lons, k)
    img = QImage(px.data, w, h, 4 * w, QImage.Format.Format_RGBA8888).copy()
    img.save(out)
    print(f"source: k={k} pitch {pitch:.1f} m, {w}x{h} px -> {out}")


def main(argv=None):
    args = parse_args(argv)
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    seed_mock_fix(args)
    import numpy as np

    from pyefis.instruments import map as moving_map

    w = moving_map.MovingMap()
    w.layer_charts = True
    w.charts_path = args.charts
    w.charts_max_nm = args.max_nm
    w.tile_path = args.tiles
    w.terrain_mode = "relief"
    w.airspace_db_path = args.airspace
    w.nasr_db_path = args.nasr
    w.nd_mode = args.nd_mode
    w.orientation = args.orientation
    # A bound orientation key lets an ND draw north up (MAPORIENT2).
    w.orientation_key = "MAPORIENT" if args.orientation == "north_up" else ""
    w.range_nm = args.range_nm
    w._lat, w._lon, w._alt_ft = args.lat, args.lon, args.alt
    w._track = args.track % 360.0
    w.resize(args.width, args.height)
    w._build_layers()
    charts = next(lay for lay in w._layers if lay.id == "charts")
    if charts.tiles is None:
        print("map: no chart pack at %s" % args.charts, file=sys.stderr)
        return 2

    deadline = time.monotonic() + args.timeout
    t0 = time.monotonic()
    img = w.grab()                   # posts the chart job
    # While the worker builds, this (GUI) thread ticks every 2 ms; the
    # longest gap between ticks is the longest it waited on the GIL.
    gap, last = 0.0, time.perf_counter()
    while time.monotonic() < deadline:
        app.processEvents()
        x = w._layer_x
        if x is not None and all(lay.is_settled(x) for lay in w._layers):
            build_s = time.monotonic() - t0
            time.sleep(0.5)          # let the other layers land too
            app.processEvents()
            img = w.grab()
            break
        time.sleep(0.002)
        now = time.perf_counter()
        gap, last = max(gap, now - last - 0.002), now
    else:
        print("map: charts did not settle", file=sys.stderr)
        return 3
    img.save(args.out)
    cimg = charts._img[0]
    print(f"map: wrote {args.out} ({args.width}x{args.height} "
          f"{w.view_orientation()} nd={w.view_nd_mode()} {args.range_nm} NM; "
          f"window {cimg.width()} px, format {cimg.format().name}, "
          f"meta mpp {charts._img[2][2]:.1f} m, screen mpp "
          f"{1.0 / x._px_per_m:.1f} m, settled in {build_s:.2f} s, "
          f"GUI thread's longest wait {gap * 1000:.0f} ms)")
    if args.source:
        source_crop(args, x, args.source)

    if args.paints:
        from PyQt6.QtGui import QImage, QPainter
        target = QImage(args.width, args.height, QImage.Format.Format_RGB32)
        times = []
        lat, lon = w._lat, w._lon
        for i in range(args.paints):
            # A few metres north-east each frame: inside the window's snap,
            # so every paint blits the published window, never a rebuild.
            w._lat = lat + (i % 20) * 2e-5
            w._lon = lon + (i % 20) * 2e-5
            if w.view_orientation() == "track_up":
                w._track = (args.track + 0.37 * (i % 20)) % 360.0
            w._layer_gen += 1                       # the layer image is stale
            p = QPainter(target)
            t = time.perf_counter()
            w._paint_layers(p)
            times.append((time.perf_counter() - t) * 1000.0)
            p.end()
        a = np.array(times[3:] or times)
        print(f"paint: _paint_layers median {np.median(a):.2f} ms, "
              f"p90 {np.percentile(a, 90):.2f} ms over {a.size} "
              f"(layer renders {w.perf.layer_renders})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
