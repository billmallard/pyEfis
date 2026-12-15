"""Render the moving map's flight-category layer (WXD6) from the tg30 golden reply.

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7156-evidence/render_evidence.py \\
        <out_dir> <WxH> --nasr <airports.sqlite> [--tiles <terrain tile dir>]
    ... render_evidence.py <out_dir> <WxH> --nasr ... --live <host:port> [--tiles ...]

Each frame is the real MovingMap widget, painted offscreen, with the real
airports layer over the given NASR pack and the flight-category layer's own
worker thread asking for the station list. In the first form the answer is
the golden reply in tests/instruments/weather/data (fix-gateway's own
@xstations reply for fisb-decode's tg30 capture; see make_stations_reply.py
there). The second form renders one frame from a running gateway through the
real pyefis.weather_client, nothing substituted. No FIX server is needed: the
test suite's mock FIX client is swapped in first (tools/bench_map_gestures.py).
"""

import argparse
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
from tools.bench_map_gestures import _bootstrap_fix_db  # noqa: E402

# Western Pennsylvania: every category within 40 NM of Somerset (2G9), and
# 2G4 (Garrett County, MD), an FAA ident with no ICAO form in a legacy pack,
# matched as K2G4. Lima, Ohio (AOH): its METAR is listed with no category.
PA = (40.04, -79.02, 300.0)
AOH = (40.71, -84.03, 0.0)
JST = (40.316, -78.834, 0.0)          # Johnstown: IFR, runways at true size
# For the radar frame, between the capture's CONUS returns and the PA airports.
RADAR = (39.4, -77.9, 270.0)

fix = _bootstrap_fix_db(PA[0], PA[1], PA[2], 6500.0)

from PyQt6.QtWidgets import QApplication          # noqa: E402

from pyefis import weather_client                 # noqa: E402

STATIONS = "tests/instruments/weather/data/stations_reply_tg30.json.gz"
NEXRAD = "tests/instruments/weather/data/nexrad_reply_tg30.json.gz"


def golden(path=STATIONS):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def fake(reply=None, status=weather_client.OK, fisb=None):
    def request():
        if status != weather_client.OK:
            return weather_client.WeatherResult(status, "")
        r = json.loads(json.dumps(reply))
        if fisb is not None:
            r["fisb"] = fisb
        return weather_client.WeatherResult(weather_client.OK, "", reply=r)
    return request


def fake_radar(reply):
    def request(south, west, north, east):
        box = "%.4f,%.4f,%.4f,%.4f" % (south, west, north, east)
        out = dict(reply)
        out["blocks"] = [b for b in reply["blocks"]
                         if b["south"] < north and south < b["north"]
                         and b["west"] < east and west < b["east"]]
        return weather_client.WeatherResult(weather_client.OK, box, reply=out)
    return request


def build(w, h, nasr, tiles, range_nm, pos, nd_mode="off", radar=False):
    from pyefis.instruments import map as moving_map
    lat, lon, track = pos
    for key, v in (("LAT", lat), ("LONG", lon), ("TRACKM", track), ("TRACK", track)):
        fix.db.set_value(key, v)
    m = moving_map.MovingMap()
    m.resize(w, h)
    m.range_ladder = "5,10,20,40,80,160,300"
    m.range_nm = range_nm
    m.orientation = "track_up"
    m.nasr_db_path = nasr
    m.layer_flight_category = True
    m.layer_nexrad = radar
    m.nexrad_control = radar
    m.nd_mode = nd_mode
    if tiles:
        m.tile_path = tiles
    return m


def layer(m, lid):
    return next(lay for lay in m._layers if lay.id == lid)


def settle(app, m, request, radar=None, timeout=20.0):
    """Paint until the category worker has answered and every async layer
    has rendered, then once more. The answers are swapped in before the
    first paint starts the workers."""
    m._build_layers()
    lay = layer(m, "flight_category")
    lay._request_fn = request
    if radar is not None:
        layer(m, "nexrad")._request_fn = radar
    m.grab()
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        app.processEvents()
        m.update()
        m.grab()
        if lay._status["result"] is not None and all(
                not m.layer_visible(x) or x.is_settled(m._layer_x)
                for x in m._layers):
            break
        time.sleep(0.1)
    time.sleep(0.3)
    app.processEvents()
    m.update()
    return m.grab()


FRAMES = [
    # name, range NM, position, nd mode, request, radar, after
    ("1_categories_40nm", 40.0, PA, "off", lambda: fake(golden()), False, None),
    ("2_categories_80nm", 80.0, PA, "off", lambda: fake(golden()), False, None),
    ("3_null_category_no_dot", 20.0, AOH, "off", lambda: fake(golden()), False, None),
    ("4_true_size_runways", 2.0, JST, "off", lambda: fake(golden()), False, None),
    ("5_with_radar", 80.0, RADAR, "off", lambda: fake(golden()), True, None),
    ("6_no_fisb_last_uplink", 40.0, PA, "off",
     lambda: fake(golden(), fisb={"last_uplink": "2020-10-30T09:00:17Z",
                                  "receiving": False}), False, None),
    ("7_not_updated_stale", 40.0, PA, "off", lambda: fake(golden()), False, "stale"),
    ("8_no_fisb_no_store", 40.0, PA, "off",
     lambda: fake(status=weather_client.NO_STORE), False, None),
    ("9_older_gateway", 40.0, PA, "off",
     lambda: fake(status=weather_client.UNKNOWN_COMMAND), False, None),
    ("10_nd_expanded", 40.0, PA, "expanded", lambda: fake(golden()), False, None),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("size")
    ap.add_argument("--nasr", required=True)
    ap.add_argument("--tiles", default="")
    ap.add_argument("--live", default="")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    if a.live:
        host, port = a.live.split(":")
        client = weather_client.WeatherClient(host, int(port), 10.0)
        m = build(w, h, a.nasr, a.tiles, 40.0, PA)
        img = settle(app, m, client.request_stations)
        lay = layer(m, "flight_category")
        path = os.path.join(a.out, "live_%dx%d.png" % (w, h))
        img.save(path)
        print(path, lay._status["result"], [t for t, _ in lay.legend_lines()],
              len(lay._status["cats"]))
        return

    for name, rng, pos, nd_mode, request, radar, after in FRAMES:
        m = build(w, h, a.nasr, a.tiles, rng, pos, nd_mode, radar)
        img = settle(app, m, request(),
                     fake_radar(golden(NEXRAD)) if radar else None)
        lay = layer(m, "flight_category")
        if after == "stale":
            st = dict(lay._status)
            st["ok_t"] = time.monotonic() - 4 * lay.refresh_s
            st["result"] = weather_client.NO_GATEWAY
            lay._request_fn = fake(status=weather_client.NO_GATEWAY)
            lay._status = st
            m.update()
            img = m.grab()
        path = os.path.join(a.out, "%s_%dx%d.png" % (name, w, h))
        img.save(path)
        drawn = m._layer_x.drawn_airports
        print(path, [t for t, _ in lay.legend_lines()],
              sorted((i, c) for i, c in
                     ((i, next((c for an, _m, c in lay.marks(m._layer_x)
                                if an == a_), None)) for i, a_, _r in drawn)))
        m.deleteLater()


if __name__ == "__main__":
    main()
