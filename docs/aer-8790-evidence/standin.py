#!/usr/bin/env python3
# Parked-ownship stand-in (as AER-8760's), with what the SVS also needs:
# LAT/LONG/TALT for its position, attitude and heading, PALT for relative
# altitude.  Written once a second over netfix for the given seconds.
import socket, sys, time
lat, lon, alt, hdg, seconds = (float(a) for a in sys.argv[1:6])
s = socket.create_connection(("127.0.0.1", 3490), 5)
end = time.monotonic() + seconds
vals = {"LAT": "%.6f" % lat, "LONG": "%.6f" % lon, "ALT": "%.0f" % alt,
        "TALT": "%.0f" % alt, "PALT": "%.0f" % alt, "HEAD": "%.0f" % hdg,
        "TRACK": "%.0f" % hdg, "PITCH": "0", "ROLL": "0", "GS": "120",
        "IAS": "120", "TAS": "125"}
while time.monotonic() < end:
    s.sendall("".join("%s;%s;0000\n" % kv for kv in vals.items()).encode())
    time.sleep(1.0)
