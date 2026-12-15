"""Render the weather source label (WXNET2, pyEfis #735) on the radar and
category legends and on the weather page, for each source.

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7289-evidence/render_evidence.py \\
        <out_dir> <WxH> --nasr <airports.sqlite> [--tiles <terrain tile dir>]
    ... render_evidence.py <out_dir> <WxH> --nasr ... --live <host:port> [--tiles ...]

Each frame is the real MovingMap or WeatherPage widget, painted offscreen.
In the first form the answers are the tg30 goldens in
tests/instruments/weather/data (fix-gateway's own @xnexrad, @xstations and
@xweather replies for fisb-decode's tg30 capture), with ``source`` and the
reception fields set as a WXNET1 gateway sends them for each source; the
caption of each frame says which. The second form renders the map and the
page from a running gateway through the real pyefis.weather_client, nothing
substituted. No FIX server is needed: the test suite's mock FIX client is
swapped in first (tools/bench_map_gestures.py).
"""

import argparse
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
from tools.bench_map_gestures import _bootstrap_fix_db  # noqa: E402

# Between the capture's CONUS returns and the western-PA airports (AER-7156).
RADAR = (39.4, -77.9, 270.0)

fix = _bootstrap_fix_db(RADAR[0], RADAR[1], RADAR[2], 6500.0)

from PyQt6.QtWidgets import QApplication          # noqa: E402

from pyefis import weather_client                 # noqa: E402

DATA = "tests/instruments/weather/data"
STATIONS = os.path.join(DATA, "stations_reply_tg30.json.gz")
NEXRAD = os.path.join(DATA, "nexrad_reply_tg30.json.gz")
PAGE = {"KCVG": "kcvg_end.json", "CVG": "cvg_end.json"}

# How a WXNET1 gateway marks each source (fix-gateway doc/plugins/netfix.rst).
SOURCES = {
    "absent": {},
    "fisb": {"source": "fisb"},
    "internet": {"source": "internet", "fisb": None,
                 "internet": {"last_fetch": "2020-10-30T09:00:17Z",
                              "fetching": True}},
    "internet_failing": {"source": "internet", "fisb": None,
                         "internet": {"last_fetch": "2020-10-30T09:00:17Z",
                                      "fetching": False}},
}


def load(path):
    if path.endswith(".gz"):
        with gzip.open(path, "rt") as f:
            return json.load(f)
    with open(path) as f:
        return json.load(f)


def marked(reply, source):
    r = json.loads(json.dumps(reply))
    r.update(json.loads(json.dumps(SOURCES[source])))
    return r


def fake_stations(source):
    reply = marked(load(STATIONS), source)
    return lambda: weather_client.WeatherResult(weather_client.OK, "", reply=reply)


def fake_radar(source):
    reply = marked(load(NEXRAD), source)

    def request(south, west, north, east):
        box = "%.4f,%.4f,%.4f,%.4f" % (south, west, north, east)
        out = dict(reply)
        out["blocks"] = [b for b in reply["blocks"]
                         if b["south"] < north and south < b["north"]
                         and b["west"] < east and west < b["east"]]
        return weather_client.WeatherResult(weather_client.OK, box, reply=out)
    return request


def fake_page(source):
    replies = {k: marked(load(os.path.join(DATA, v)), source) for k, v in PAGE.items()}

    def request(station):
        r = replies.get(station)
        if r is None:
            return weather_client.WeatherResult(weather_client.OK, station,
                                                reply={"station": station, "now": "",
                                                       "products": []})
        return weather_client.WeatherResult(weather_client.OK, station, reply=r)
    return request


def layer(m, lid):
    return next(lay for lay in m._layers if lay.id == lid)


def render_map(app, w, h, nasr, tiles, stations, radar, timeout=20.0):
    from pyefis.instruments import map as moving_map
    lat, lon, track = RADAR
    for key, v in (("LAT", lat), ("LONG", lon), ("TRACKM", track), ("TRACK", track)):
        fix.db.set_value(key, v)
    m = moving_map.MovingMap()
    m.resize(w, h)
    m.range_ladder = "5,10,20,40,80,160,300"
    m.range_nm = 80.0
    m.orientation = "track_up"
    m.nasr_db_path = nasr
    m.layer_flight_category = True
    m.layer_nexrad = True
    m.nexrad_control = True
    if tiles:
        m.tile_path = tiles
    m._build_layers()
    cat, nx = layer(m, "flight_category"), layer(m, "nexrad")
    cat._request_fn, nx._request_fn = stations, radar
    m.grab()
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        app.processEvents()
        m.update()
        m.grab()
        if cat._status["result"] is not None and nx._status["result"] is not None \
                and all(not m.layer_visible(x) or x.is_settled(m._layer_x)
                        for x in m._layers):
            break
        time.sleep(0.1)
    time.sleep(0.3)
    app.processEvents()
    m.update()
    img = m.grab()
    lines = ([t for t, _ in nx.legend_lines()], cat.key_label(),
             [t for t, _ in cat.legend_lines()])
    m.deleteLater()
    return img, lines


def render_page(app, w, h, request, station="KCVG"):
    from pyefis.instruments import weather
    weather.weather_client.request = request
    p = weather.WeatherPage(None)
    p.resize(w, h)
    p.station_source = weather.TYPED
    p.station = station
    p.fetch_once()
    p.snapshot()
    app.processEvents()
    img = p.grab()
    p.stop()
    p.deleteLater()
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("size")
    ap.add_argument("--nasr", required=True)
    ap.add_argument("--tiles", default="")
    ap.add_argument("--live", default="")
    ap.add_argument("--station", default="KMEM")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    if a.live:
        host, port = a.live.split(":")
        client = weather_client.WeatherClient(host, int(port), 10.0)
        img, lines = render_map(app, w, h, a.nasr, a.tiles,
                                client.request_stations, client.request_nexrad)
        path = os.path.join(a.out, "live_map_%dx%d.png" % (w, h))
        img.save(path)
        print(path, lines)
        page = render_page(app, w, h, client.request, a.station)
        path = os.path.join(a.out, "live_page_%dx%d.png" % (w, h))
        page.save(path)
        print(path)
        return

    for source in SOURCES:
        img, lines = render_map(app, w, h, a.nasr, a.tiles,
                                fake_stations(source), fake_radar(source))
        path = os.path.join(a.out, "map_%s_%dx%d.png" % (source, w, h))
        img.save(path)
        print(path, lines)
        path = os.path.join(a.out, "page_%s_%dx%d.png" % (source, w, h))
        render_page(app, w, h, fake_page(source)).save(path)
        print(path)


if __name__ == "__main__":
    main()
