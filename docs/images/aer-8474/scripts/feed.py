#!/usr/bin/env python3
"""AER-8474 bench feeder: be the position source over netfix.
feed.py fly LAT LON TRK GS_KT ALT SECS   -- move along TRK at GS
feed.py hold LAT LON TRK ALT SECS        -- hold still (GS 0)
Writes LAT, LONG, TRACK, GS, ALT, TALT, HEAD, PITCH, ROLL, IAS, TAS, VS at
10 Hz (TALT so the SVS has its height, SVSALT1). Prints the last position."""
import math, socket, sys, time
mode = sys.argv[1]
a = [float(v) for v in sys.argv[2:]]
if mode == "fly":
    lat, lon, trk, gs, alt, secs = a
else:
    lat, lon, trk, alt, secs = a
    gs = 0.0
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
f = s.makefile("rw")
def w(k, v):
    f.write("@w%s;%s\n" % (k, v)); f.flush(); f.readline()
t0 = time.monotonic(); last = t0
while True:
    now = time.monotonic()
    if now - t0 >= secs:
        break
    dt = now - last; last = now
    d_nm = gs * dt / 3600.0
    lat += d_nm / 60.0 * math.cos(math.radians(trk))
    lon += d_nm / 60.0 * math.sin(math.radians(trk)) / math.cos(math.radians(lat))
    for k, v in (("LAT", "%.6f" % lat), ("LONG", "%.6f" % lon), ("TRACK", trk),
                 ("GS", gs), ("ALT", alt), ("TALT", alt), ("HEAD", trk),
                 ("PITCH", 0.0), ("ROLL", 0.0), ("IAS", gs), ("TAS", gs),
                 ("VS", 0.0)):
        w(k, v)
    time.sleep(0.1)
print("end %.6f %.6f" % (lat, lon))
