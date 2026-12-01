"""Write nexrad_reply_tg30.json.gz: the netfix ``@xnexrad`` reply fix-gateway
gives for the whole of the tg30 capture's mosaic (WXD4, AER-7045).

It runs fix-gateway's own code -- the stratux plugin's FIS-B decoder and
NEXRAD store, and the box reply the netfix plugin sends -- over fisb-decode's
test group 30 capture, which fix-gateway carries with an independent decode
of every block (``tests/plugins/stratux/data/README.md`` there). The reply
is taken at the capture's last receive time, so every block is current.

    PYTHONPATH=<fix-gateway>/src python3 make_nexrad_reply.py \\
        <fix-gateway>/tests/plugins/stratux/data/fisb-decode-tg30-2020.978.gz \\
        | gzip -9n > nexrad_reply_tg30.json.gz

The box is 20N-55N, 130W-60W, every block in the capture (2,274: 861
regional, 1,413 CONUS), under the gateway's 4,000-block cap.
"""
import gzip
import json
import sys

from fixgw.plugins.stratux import fisb, nexrad

BOX = (20.0, -130.0, 55.0, -60.0)

lines = [ln.strip() for ln in gzip.open(sys.argv[1], "rt") if ln.startswith("+")]
mosaic = nexrad.Mosaic()
rx = None
for ln in lines:
    data = bytes.fromhex(ln[1:].split(";")[0])
    rx = float(ln.rsplit("t=", 1)[1].rstrip(";"))
    mosaic.ingest(fisb.parse_uat_uplink(data), rx)
nexrad.register(mosaic)
reply = nexrad.box_reply(BOX, rx)
assert reply is not None and not reply["truncated"]
json.dump(reply, sys.stdout, separators=(",", ":"))
sys.stdout.write("\n")
