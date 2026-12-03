"""Render the weather page (WXD2) from the FIS-B capture goldens.

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-6957-evidence/render_evidence.py [out_dir] [WxH]
    ... render_evidence.py <out_dir> <WxH> --live <host:port> <STATION>

The second form renders one frame from a running gateway through the real
pyefis.weather_client, nothing substituted (the Pi 5 bench frame).

Each frame is the real WeatherPage widget, painted offscreen, with its replies
taken from tests/instruments/weather/data (fix-gateway's own @xweather replies
built from a real FIS-B capture; see make_goldens.py there).  No gateway or FIX
server is needed: the test suite's mock FIX client is swapped in first.
"""

import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
import tests.mock_db.client as mock_client      # noqa: E402
import tests.mock_db.scheduler as mock_sched    # noqa: E402
sys.modules["pyavtools.fix.client"] = mock_client
sys.modules["pyavtools.scheduler"] = mock_sched

from PyQt6.QtGui import QImage                   # noqa: E402
from PyQt6.QtWidgets import QApplication         # noqa: E402

from pyefis import weather_client                # noqa: E402
from pyefis.instruments import weather           # noqa: E402

DATA = "tests/instruments/weather/data"


def golden(name):
    with open(os.path.join(DATA, name)) as f:
        return json.load(f)


def answer(files):
    def request(station):
        v = files.get(station, "ksba_end.json")
        if isinstance(v, dict):
            return weather_client.WeatherResult(weather_client.OK, station, reply=v)
        if v.endswith(".json"):
            return weather_client.WeatherResult(weather_client.OK, station, reply=golden(v))
        return weather_client.WeatherResult(v, station)
    return request


CVG = {"KCVG": "kcvg_end.json", "CVG": "cvg_end.json"}


def older_gateway(name):
    # The reply as a fix-gateway from before the fisb and area fields sends it.
    reply = golden(name)
    reply.pop("fisb", None)
    reply.pop("area", None)
    return reply


OLD = {"KCVG": older_gateway("kcvg_end.json"), "CVG": older_gateway("cvg_end.json")}
FRAMES = [
    ("1_metar_current", CVG, "metar", None),
    ("2_metar_old_plus80min", dict(CVG, KCVG="kcvg_plus80.json"), "metar", None),
    ("3_pirep_old_and_current", CVG, "pirep", None),
    ("4_winds_current_and_future", CVG, "winds", None),
    ("5_notam", CVG, "notam", None),
    ("6_airsig_stationless_note", CVG, "advisory", None),
    ("7_no_fisb_no_store", {"KCVG": weather_client.NO_STORE, "CVG": weather_client.NO_STORE}, "metar", None),
    ("8_not_updated_stale", CVG, "metar", "stale"),
    ("9_keypad", CVG, "metar", "keypad"),
    ("10_lost_receiver_plus80min", dict(CVG, KCVG="kcvg_plus80.json"), "metar", None),
    ("11_tfrs_with_station_notams", CVG, "notam", None),
    ("12_older_gateway_airsig", OLD, "advisory", None),
    ("13_older_gateway_footer", OLD, "metar", None),
]


def main(out, size):
    os.makedirs(out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    w, h = size
    for name, files, section, extra in FRAMES:
        page = weather.WeatherPage(None)
        page.resize(w, h)
        page.station_source = weather.TYPED
        page.station = "KCVG"
        weather.weather_client.request = answer(files)
        page.fetch_once()
        page.snapshot()
        page.select_section(section)
        real = time.monotonic
        if extra == "stale":
            later = real() + 3 * page.refresh_s + 1
            weather.time.monotonic = lambda: later
        if extra == "keypad":
            page.select_source(weather.TYPED)
            for ch in "KSB":
                page.entry_key(ch)
        img = QImage(w, h, QImage.Format.Format_RGB32)
        page._paint(img)
        weather.time.monotonic = real
        path = os.path.join(out, "%s_%dx%d.png" % (name, w, h))
        img.save(path)
        print("wrote", path)
    del app


def live(out, size, gateway, station):
    os.makedirs(out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    host, port = gateway.split(":")
    weather_client.configure(host, int(port))
    page = weather.WeatherPage(None)
    page.resize(*size)
    page.station_source = weather.TYPED
    page.station = station
    page.fetch_once()
    view = page.snapshot()
    img = QImage(size[0], size[1], QImage.Format.Format_RGB32)
    page._paint(img)
    path = os.path.join(out, "live_%s_%dx%d.png" % (station, size[0], size[1]))
    img.save(path)
    print("wrote", path, "status", view[4].status, view[4].detail)
    del app


if __name__ == "__main__":
    if "--live" in sys.argv:
        i = sys.argv.index("--live")
        size = tuple(int(v) for v in sys.argv[2].split("x"))
        live(sys.argv[1], size, sys.argv[i + 1], sys.argv[i + 2])
        sys.exit(0)
    out = sys.argv[1] if len(sys.argv) > 1 else "docs/aer-6957-evidence"
    size = tuple(int(v) for v in (sys.argv[2] if len(sys.argv) > 2 else "800x480").split("x"))
    main(out, size)
