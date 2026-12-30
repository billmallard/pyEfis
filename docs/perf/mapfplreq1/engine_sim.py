"""MAPFPLREQ1 (AER-9471): drive fix-gateway's flight-plan engine offline on the
bench's saved plan and FRAME1's feed positions, and count which drawn outputs
change per 5 Hz cycle. Usage: engine_sim.py <fix-gateway>/src <flightplan_state.json>"""
import json, math, sys, collections
sys.path.insert(0, sys.argv[1])
from fixgw.plugins.flightplan.engine import Engine

DRAWN = ("state", "act_leg", "act_seg", "apr", "phase", "fr_lat", "fr_lon", "wp_lat", "wp_lon",
         "crs", "hold_slot", "hold_ent", "hold_commit", "fail", "bad", "fr_fail", "wp_fail")


def feed(t):
    return 34.392858 + 0.0004 * t, -119.841493 - 0.0004 * t


def run(state, label, secs=135.0, hz=5.0, pos=feed, gs=120.0, magvar=-11.7):
    e = Engine()
    e.restore_from_dict(state)
    prev = None
    ch = collections.Counter()
    crs_vals = []
    n = int(secs * hz)
    for i in range(n):
        t = i / hz
        lat, lon = pos(t)
        out = e.update(lat, lon, gs, magvar, True, True, 0.05, 1000.0 + t, 4500.0)
        cur = {k: out.get(k) for k in DRAWN}
        crs_vals.append(out.get("crs"))
        if prev is not None:
            for k in DRAWN:
                if cur[k] != prev[k]:
                    ch[k] += 1
        prev = cur
    r1 = [round(c, 1) for c in crs_vals if c is not None]
    ch["crs@0.1"] = sum(1 for a, b in zip(r1, r1[1:]) if a != b)
    print(label, "cycles", n, dict(ch), "crs first/last", crs_vals[0], crs_vals[-1], "state", prev["state"], "apr", prev["apr"])


st = json.load(open(sys.argv[2]))
run(st, "bench state as saved (SUSP at MAP)")
a = dict(st, suspended=False, map_suspended=False)
run(a, "same plan, ACTIVE leg 4")

wps = st["route"]
for leg in range(2, len(wps) + 1):
    fr = wps[leg - 2]; to = wps[leg - 1]
    s = dict(st, suspended=False, map_suspended=False, act_leg=leg, missed=leg > 4,
             from_point={"lat": fr["lat"], "lon": fr["lon"], "id": fr.get("id", "")},
             to_point={"lat": to["lat"], "lon": to["lon"], "id": to.get("id", "")})
    try:
        run(s, "leg %d (%s %s)" % (leg, to.get("pt"), to.get("id")))
    except Exception as ex:
        print("leg", leg, "error", repr(ex))
