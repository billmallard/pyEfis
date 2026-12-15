"""Write stations_reply_tg30.json.gz: the netfix ``@xstations`` reply
fix-gateway gives for the tg30 capture's METARs (WXD6, AER-7156).

It runs fix-gateway's own code -- the stratux plugin's FIS-B decoder, its
weather store and the station-list reply the netfix plugin sends (WXD5) --
over fisb-decode's test group 30 capture, which fix-gateway carries
(``tests/plugins/stratux/data/README.md`` there). The reply is taken at the
capture's last receive time, as fix-gateway's own ``test_tg30_capture``
does, so its 552 stations are those that test pins: 300 VFR, 205 MVFR,
29 IFR, 8 LIFR and 10 with no category.

    PYTHONPATH=<fix-gateway>/src python3 make_stations_reply.py \\
        <fix-gateway>/tests/plugins/stratux/data/fisb-decode-tg30-2020.978.gz \\
        | gzip -9n > stations_reply_tg30.json.gz
"""
import gzip
import json
import sys

from fixgw.plugins.stratux import fisb, weather

store = weather.WeatherStore()
weather.register(store)
rx = None
for ln in gzip.open(sys.argv[1], "rt"):
    if not ln.startswith("+"):
        continue
    ln = ln.strip()
    rx = float(ln.rsplit("t=", 1)[1].rstrip(";"))
    msg = bytes([fisb.UPLINK, 0x12, 0x34, 0x00]) + bytes.fromhex(ln[1:].split(";")[0])
    uplink = fisb.parse_uplink_message(msg)
    if uplink is not None:
        store.ingest(uplink, rx)
reply = weather.station_list_reply(rx)
assert reply is not None and len(reply["stations"]) == 552
json.dump(reply, sys.stdout, separators=(",", ":"))
sys.stdout.write("\n")
