#!/usr/bin/env python3
# The true bearing from ownship to the nearest airborne target 2-7 NM out
# (adsb.fi, via the bench relay), so the SVS's forward view holds one.
import json, math, sys, urllib.request
lat, lon = float(sys.argv[1]), float(sys.argv[2])
d = json.load(urllib.request.urlopen(
    "http://127.0.0.1:8790/api/v3/lat/%.4f/lon/%.4f/dist/8" % (lat, lon), timeout=8))
best = None
for a in d.get("ac") or []:
    if "lat" not in a or a.get("alt_baro") == "ground":
        continue
    if 2.0 <= a.get("dst", 0) <= 7.0 and (best is None or a["dst"] < best["dst"]):
        best = a
if best is None:
    print(70); sys.exit()
dlat = best["lat"] - lat; dlon = (best["lon"] - lon) * math.cos(math.radians(lat))
print(int(round(math.degrees(math.atan2(dlon, dlat)) % 360)))
