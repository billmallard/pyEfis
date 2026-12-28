"""Render the radar layer's no-coverage crosshatch (WXD4b, pyEfis #710).

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python \\
        docs/evidence/wxd4b_no_radar_data/render_evidence.py <out_dir> <WxH> \\
        [--tiles <terrain tile dir>] [--font <ttf>]

Each frame is the real MovingMap widget, painted offscreen, with the radar
layer's own worker thread asking for its blocks. The answers are the tg30
golden reply (tests/instruments/weather/data/nexrad_reply_tg30.json.gz,
fix-gateway's own @xnexrad reply for fisb-decode's tg30 capture), cut to the
box asked for the way the gateway cuts it; the synthetic frames change it as
their captions say. The same script runs against a tree from before WXD4b
for the before frames: that tree ignores ``held`` and draws no hatch.
"""

import argparse
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
from tools.bench_map_gestures import _bootstrap_fix_db  # noqa: E402

# Over the Gulf south of Louisiana, heading north: the CONUS image's
# level-0 bins over the open Gulf, past the coastal radars' reach, beside
# the empty blocks (radar coverage, no precipitation) nearer the coast.
GULF = (27.5, -91.0, 0.0)
# North Dakota, heading north into Canada: CONUS level 0 past the border
# radars, then no block at all north of the CONUS image's 53N edge.
NORTH = (48.5, -98.0, 0.0)
# Near Washington DC (the WXD4 frames' place), for the synthetic hole.
DC = (38.3, -77.0, 90.0)

fix = _bootstrap_fix_db(DC[0], DC[1], DC[2], 6500.0)

from PyQt6.QtCore import Qt                       # noqa: E402
from PyQt6.QtGui import QFontDatabase             # noqa: E402
from PyQt6.QtWidgets import QApplication          # noqa: E402

from pyefis import weather_client                 # noqa: E402

GOLDEN = "tests/instruments/weather/data/nexrad_reply_tg30.json.gz"


def golden():
    with gzip.open(GOLDEN, "rt") as f:
        r = json.load(f)
    r["held"] = len(r["blocks"])
    return r


def holed(reply):
    """A synthetic coverage hole: every CONUS bin in 38.0-38.7N, 76.4-75.4W
    (the Delmarva peninsula, east of DC) set to level 0, no data, and the
    regional blocks there dropped, as a radar outage would leave them.
    Everything round it is the capture's own picture."""
    s, w, n, e = 38.0, -76.4, 38.7, -75.4
    out = dict(reply)
    blocks = []
    for b in reply["blocks"]:
        inside = b["south"] < n and s < b["north"] and b["west"] < e and w < b["east"]
        if not inside:
            blocks.append(b)
            continue
        if b["product"] == 63:
            continue
        bins = list(b["bins"] or "1" * 128)
        for r in range(4):
            lat = b["north"] - (r + 0.5) * (b["north"] - b["south"]) / 4
            for c in range(32):
                lon = b["west"] + (c + 0.5) * (b["east"] - b["west"]) / 32
                if s < lat < n and w < lon < e:
                    bins[r * 32 + c] = "0"
        blocks.append(dict(b, bins="".join(bins)))
    out["blocks"] = blocks
    return out


def cut(reply, box):
    s, w, n, e = box
    out = dict(reply)
    out["box"] = list(box)
    out["blocks"] = [b for b in reply["blocks"]
                     if b["south"] < n and s < b["north"]
                     and b["west"] < e and w < b["east"]]
    out["total"] = len(out["blocks"])
    return out


def fake(reply=None, status=weather_client.OK):
    def request(south, west, north, east):
        box = "%.4f,%.4f,%.4f,%.4f" % (south, west, north, east)
        if status != weather_client.OK:
            return weather_client.WeatherResult(status, box)
        return weather_client.WeatherResult(
            weather_client.OK, box, reply=cut(reply, (south, west, north, east)))
    return request


def build(w, h, tiles, range_nm, pos):
    from pyefis.instruments import map as moving_map
    lat, lon, track = pos
    for key, v in (("LAT", lat), ("LONG", lon), ("TRACKM", track), ("TRACK", track)):
        fix.db.set_value(key, v)
    m = moving_map.MovingMap()
    m.resize(w, h)
    m.range_ladder = "5,10,20,40,80,160,300"
    m.range_nm = range_nm
    m.orientation = "track_up"
    m.layer_nexrad = True
    m.nexrad_control = True
    if tiles:
        m.tile_path = tiles
    return m


def radar_layer(m):
    return next(layer for layer in m._layers if layer.id == "nexrad")


def settle(app, m, request, until, timeout=20.0):
    m.grab()
    lay = radar_layer(m)
    lay._request_fn = request
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        app.processEvents()
        m.update()
        m.grab()
        if until(lay) and all(not layer.enabled or layer.is_settled(m._layer_x)
                              for layer in m._layers):
            break
        time.sleep(0.1)
    time.sleep(0.3)
    app.processEvents()
    m.update()
    return m.grab()


def has_image(lay):
    """A picture from a reply: before the first reply the layer draws the
    all-hatched no-picture image, which is not the frame wanted. (A tree
    from before WXD4b has no ``_blank``.)"""
    return lay._img is not None and not getattr(lay, "_blank", False)


FRAMES = [
    # name, range NM, position, request, after
    ("1_gulf_edge_160nm", 160.0, GULF, lambda: fake(golden()), None),
    ("2_gulf_edge_40nm", 40.0, (26.5, -92.0, 0.0), lambda: fake(golden()), None),
    ("3_north_edge_160nm", 160.0, NORTH, lambda: fake(golden()), None),
    ("4_synthetic_hole_80nm", 80.0, DC, lambda: fake(holed(golden())), None),
    ("5_waiting_for_radar", 80.0, DC,
     lambda: fake(dict(golden(), blocks=[], held=0)), None),
    ("6_not_updated_stale", 80.0, DC, lambda: fake(golden()), "stale"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("size")
    ap.add_argument("--tiles", default="")
    ap.add_argument("--font", default="")
    ap.add_argument("--zoom", type=int, default=3,
                    help="nearest-neighbour scale of the crops")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    if a.font:
        QFontDatabase.addApplicationFont(a.font)
    for name, rng, pos, request, after in FRAMES:
        m = build(w, h, a.tiles, rng, pos)
        img = settle(app, m, request(), has_image)
        lay = radar_layer(m)
        if after == "stale":
            st = dict(lay._status)
            st["ok_t"] = time.monotonic() - 4 * lay.refresh_s
            st["result"] = weather_client.NO_GATEWAY
            lay._status = st
            lay._request_fn = fake(status=weather_client.NO_GATEWAY)
            lay._wake.set()
            for _ in range(20):         # the worker re-renders for staleness
                time.sleep(0.1)
                app.processEvents()
            m.update()
            img = m.grab()
        path = os.path.join(a.out, "%s_%dx%d.png" % (name, w, h))
        img.save(path)
        # a crop of the frame's centre, enlarged, to show the pattern
        cw, ch = w // 4, h // 4
        crop = img.copy(w // 2 - cw // 2, h // 2 - ch // 2, cw, ch).scaled(
            cw * a.zoom, ch * a.zoom, Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation)
        crop.save(os.path.join(a.out, "%s_%dx%d_centre_x%d.png"
                               % (name, w, h, a.zoom)))
        print(path, [t for t, _ in lay.legend_lines()])
        m.deleteLater()


if __name__ == "__main__":
    main()
