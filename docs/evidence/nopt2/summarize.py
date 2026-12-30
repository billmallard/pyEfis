"""Summarise one NOPT2 run from its 5 Hz bus log (fix.jsonl): closest pass
to GOODL after the Direct-To, whether and for how long FPLPHASE was HOLD, the worst cross-track
while coupled in the hold, and each FPLMSG.  python3 summarize.py RUN_DIR"""
import json
import math
import sys

GOODL = (35.98209444, -83.781375)


def nm(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3440.065 * math.asin(math.sqrt(h))


def f(r, k):
    try:
        return float(r.get(k))
    except (TypeError, ValueError):
        return None


# From the page's Direct-To on: before it the bench's own plan is on the bus.
t0 = next(json.loads(line)["t"] for line in open(sys.argv[1] + "/page.jsonl")
          if '"direct-to GOODL sent"' in line)
rows = [r for r in map(json.loads, open(sys.argv[1] + "/fix.jsonl")) if r["t"] >= t0]
best, hold, xtk, msgs, last = (1e9, None), [], 0.0, [], None
for r in rows:
    lat, lon = f(r, "LAT"), f(r, "LONG")
    if lat is not None and lon is not None and f(r, "FPLACTLEG") == 1:
        d = nm((lat, lon), GOODL)
        if d < best[0]:
            best = (d, r["t"])
    if r.get("FPLPHASE") == "HOLD":
        hold.append(r["t"])
        x = f(r, "FPLXTK") or f(r, "XTK")
        if x is not None and r.get("APENG") == "True":
            xtk = max(xtk, abs(x))
    m = r.get("FPLMSG")
    if m and m != last:
        msgs.append((round(r["t"] - rows[0]["t"]), m))
    last = m
print("closest to GOODL on leg 1: %.3f nm" % best[0])
print("HOLD phase: %s" % ("%d s" % (hold[-1] - hold[0]) if hold else "never"))
if hold:
    print("worst coupled cross-track in the hold: %.3f nm" % xtk)
print("FPLMSG:", msgs)
