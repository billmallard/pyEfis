"""Render the moving map's NEXRAD radar layer (WXD4) from the tg30 golden reply.

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7045-evidence/render_evidence.py \\
        <out_dir> <WxH> [--tiles <terrain tile dir>] [--font <ttf>]
    ... render_evidence.py <out_dir> <WxH> --live <host:port> [--tiles ...]

Each frame is the real MovingMap widget, painted offscreen, with the radar
layer's own worker thread asking for its blocks. In the first form the answer
is the golden reply in tests/instruments/weather/data (fix-gateway's own
@xnexrad reply for fisb-decode's tg30 capture; see make_nexrad_reply.py
there), cut to the box asked for the way the gateway cuts it. The second
form renders one frame from a running gateway through the real
pyefis.weather_client, nothing substituted. No FIX server is needed: the test
suite's mock FIX client is swapped in first (tools/bench_map_gestures.py).
"""

import argparse
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
from tools.bench_map_gestures import _bootstrap_fix_db  # noqa: E402

# Near Washington DC, heading east into the capture's strongest CONUS
# returns (levels 6 and 7 off the Delmarva coast, 35-39N 74-76W); the
# regional frame sits over the regional image's strongest returns, round
# 41.2N 82.0W.
LAT, LON, TRACK = 38.3, -77.0, 90.0
REGIONAL = (41.2, -82.0, 90.0)

fix = _bootstrap_fix_db(LAT, LON, TRACK, 6500.0)

from PyQt6.QtGui import QFontDatabase             # noqa: E402
from PyQt6.QtWidgets import QApplication          # noqa: E402

from pyefis import weather_client                 # noqa: E402

GOLDEN = "tests/instruments/weather/data/nexrad_reply_tg30.json.gz"


def golden():
    with gzip.open(GOLDEN, "rt") as f:
        return json.load(f)


def cut(reply, box):
    """The golden reply cut to *box* as the gateway would: every block that
    shares some area with it."""
    s, w, n, e = box
    out = dict(reply)
    out["box"] = list(box)
    out["blocks"] = [b for b in reply["blocks"]
                     if b["south"] < n and s < b["north"]
                     and b["west"] < e and w < b["east"]]
    out["total"] = len(out["blocks"])
    return out


def fake(reply=None, status=weather_client.OK, truncated=False, fisb=None):
    def request(south, west, north, east):
        box = "%.4f,%.4f,%.4f,%.4f" % (south, west, north, east)
        if status != weather_client.OK:
            return weather_client.WeatherResult(status, box)
        r = cut(reply, (south, west, north, east))
        if truncated:
            r["truncated"] = True
        if fisb is not None:
            r["fisb"] = fisb
        return weather_client.WeatherResult(weather_client.OK, box, reply=r)
    return request


def build(w, h, tiles, range_nm, nd_mode="off", control=True, pos=None):
    from pyefis.instruments import map as moving_map
    lat, lon, track = pos or (LAT, LON, TRACK)
    for key, v in (("LAT", lat), ("LONG", lon), ("TRACKM", track), ("TRACK", track)):
        fix.db.set_value(key, v)
    m = moving_map.MovingMap()
    m.resize(w, h)
    m.range_ladder = "5,10,20,40,80,160,300"
    m.range_nm = range_nm
    m.orientation = "track_up"
    m.layer_nexrad = True
    m.nexrad_control = control
    m.nd_mode = nd_mode
    if tiles:
        m.tile_path = tiles
    return m


def radar_layer(m):
    return next(layer for layer in m._layers if layer.id == "nexrad")


def settle(app, m, request, until, timeout=20.0):
    """Paint until the radar worker has answered (and the terrain worker
    rendered), then once more."""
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
    return lay._img is not None


def has_status(lay):
    return lay._status["result"] is not None


FRAMES = [
    # name, range NM, nd mode, request, wait for, after
    ("1_radar_160nm", 160.0, "off", lambda: fake(golden()), has_image, None),
    ("2_radar_80nm", 80.0, "off", lambda: fake(golden()), has_image, None),
    ("3_radar_20nm_regional", 20.0, "off", lambda: fake(golden()), has_image, "regional"),
    ("4_partial_truncated", 160.0, "off",
     lambda: fake(golden(), truncated=True), has_image, None),
    ("5_no_fisb_last_uplink", 80.0, "off",
     lambda: fake(golden(), fisb={"last_uplink": "2020-10-30T09:00:17Z",
                                  "receiving": False}), has_image, None),
    ("6_not_updated_stale", 80.0, "off", lambda: fake(golden()), has_image, "stale"),
    ("7_no_fisb_no_store", 80.0, "off",
     lambda: fake(status=weather_client.NO_STORE), has_status, None),
    ("8_older_gateway", 80.0, "off",
     lambda: fake(status=weather_client.UNKNOWN_COMMAND), has_status, None),
    ("9_radar_off_toggle", 80.0, "off", lambda: fake(golden()), has_image, "off"),
    ("10_nd_expanded_wxr", 40.0, "expanded", lambda: fake(golden()), has_image, None),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("size")
    ap.add_argument("--tiles", default="")
    ap.add_argument("--font", default="")
    ap.add_argument("--live", default="")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    if a.font:
        QFontDatabase.addApplicationFont(a.font)

    if a.live:
        host, port = a.live.split(":")
        client = weather_client.WeatherClient(host, int(port), 10.0)
        m = build(w, h, a.tiles, 80.0)
        img = settle(app, m, client.request_nexrad, has_status)
        lay = radar_layer(m)
        path = os.path.join(a.out, "live_%dx%d.png" % (w, h))
        img.save(path)
        print(path, lay._status["result"], [t for t, _ in lay.legend_lines()])
        return

    for name, rng, nd_mode, request, until, after in FRAMES:
        m = build(w, h, a.tiles, rng, nd_mode,
                  pos=REGIONAL if after == "regional" else None)
        img = settle(app, m, request(), until)
        lay = radar_layer(m)
        if after == "stale":
            st = dict(lay._status)
            st["ok_t"] = time.monotonic() - 4 * lay.refresh_s
            lay._status = st
            st2 = dict(lay._status)
            lay._request_fn = fake(status=weather_client.NO_GATEWAY)
            st2["result"] = weather_client.NO_GATEWAY
            lay._status = st2
            m.update()
            img = m.grab()
        elif after == "off":
            m.set_layer("nexrad", False)
            img = m.grab()
        path = os.path.join(a.out, "%s_%dx%d.png" % (name, w, h))
        img.save(path)
        print(path, [t for t, _ in lay.legend_lines()] if lay.enabled else "off")
        m.deleteLater()


if __name__ == "__main__":
    main()
