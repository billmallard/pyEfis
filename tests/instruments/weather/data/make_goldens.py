"""Regenerate the weather page goldens from the FIS-B capture corpus (WXD2).

The goldens are the fix-gateway's own `@xweather` replies, built by its
weather store from a real FIS-B capture: fisb-decode's tg30 recording
(963 uplinks, 2020-10-30, with receive times), which fix-gateway carries as
tests/plugins/stratux/data/fisb-decode-tg30-2020.978.gz.  Each uplink is
ingested at its own receive time, and each reply is built by
weather.station_reply() at the clock named below, exactly as netfix sends it.

Run from a fix-gateway checkout:

    python <pyEfis>/tests/instruments/weather/data/make_goldens.py \
        <fix-gateway checkout> <pyEfis>/tests/instruments/weather/data

Generated at fix-gateway dev 643591a8ff23123a7a0c9dd42293e50d59e963fc, which
adds the ``fisb`` and ``area`` fields (fix-gateway #339).
"""

import gzip
import json
import os
import re
import sys

LAST_UPLINK = 1604048417.144   # receive time of the corpus's last uplink

# (file, station, seconds after the last uplink)
GOLDENS = [
    # KCVG: METAR, TAF.AMD, 29 NOTAM-D and 7 NOTAM-FDC, all current.
    ("kcvg_end.json", "KCVG", 0),
    # CVG: two PIREPs (one current, one already old) and two winds aloft
    # forecasts (one current, one future).
    ("cvg_end.json", "CVG", 0),
    # 80 minutes on: the METAR is old (75 min), and with no uplink for 80
    # minutes the gateway says fisb.receiving false.
    ("kcvg_plus80.json", "KCVG", 80 * 60),
    # A station the store holds nothing for.
    ("ksba_end.json", "KSBA", 0),
]


def main(fgw, out):
    sys.path.insert(0, os.path.join(fgw, "src"))
    from fixgw.plugins.stratux import fisb, weather

    store = weather.WeatherStore()
    path = os.path.join(fgw, "tests/plugins/stratux/data/fisb-decode-tg30-2020.978.gz")
    with gzip.open(path, "rt") as f:
        for ln in f:
            if not ln.startswith("+"):
                continue
            rx = float(re.search(r"t=([\d.]+)", ln).group(1))
            up = fisb.parse_uat_uplink(bytes.fromhex(ln[1:].split(";")[0]))
            if up is not None:
                store.ingest(up, rx)
    weather.register(store)
    try:
        for name, station, dt in GOLDENS:
            reply = weather.station_reply(station, LAST_UPLINK + dt)
            with open(os.path.join(out, name), "w") as f:
                json.dump(reply, f, indent=1, sort_keys=True)
                f.write("\n")
    finally:
        weather.unregister(store)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
