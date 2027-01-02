"""FAFIF1 bench, step 2 (PTURN2's bench fly.py): fixgw's point-mass airplane on
the live gateway, steered by the guidance computer's NAV law (laws.nav_track)
on the live engine's FPLCRS and FPLXTK, from 3 nm before TNTOE to 0.5 nm from
RW03. The airplane is stepped by the wall time each loop took, so it flies at
its 120 kt however slow the bus round trips are; the quality and attitude
keys are written every fifth loop, position every loop. Stops on STOP, on X-Plane starting, or at the limit. Logs the engine's
leg, phase, approach state and CDI scale at 1 Hz to RUN/track.jsonl.
    cd fix-gateway && PYTHONPATH=src python fly.py RUN"""
import json, os, sys, time, urllib.request
import fixgw.geo as geo
from fixgw.netfix import Client
from fixgw.plugins.guidance import laws
from fixgw.sim import geoid, live
from fixgw.sim.aircraft import Aircraft, Performance, State
RUN = sys.argv[1]; LIMIT = 1500.0; DT = 0.2; MV = -8.3   # KABQ, 8.3 E; the bus is west-positive
TNTOE = (34.95433056, -106.55215278); PLNET = (34.91398333, -106.60001667)
GERNL = (34.98002222, -106.68151944); RW03 = (35.02224722, -106.63060278)
ALTS = {1: 10000, 2: 9000, 3: 6900, 4: 6500, 5: 5800}
P = lambda n: os.path.join(RUN, n)
def health_xp():
    try: return json.load(urllib.request.urlopen("http://10.110.10.167:8770/health", timeout=2))["xplane_running"]
    except Exception: return None
c = Client("127.0.0.1", 3490)
assert c.connect()
def rd(k):
    r = c.read(k); return r[1] if isinstance(r, tuple) else None
def num(k):
    try: return float(rd(k))
    except (TypeError, ValueError): return None
moving = live.other_writer(c, 2.0)
if moving or health_xp(): open(P("FAILED"), "w").write(f"other writer {moving}"); sys.exit(2)
crs0 = geo.bearing_deg(*TNTOE, *PLNET)
start = geo.destination_point(*TNTOE, (crs0 + 180) % 360, 3.0)
ac = Aircraft(Performance(tas_kt=120.0), State(start[0], start[1], 10000.0, crs0))
log = open(P("track.jsonl"), "w"); t0 = time.monotonic(); n = 0; flown = 0.0; why = "limit"; nxt = t0; last = t0; lastlog = -9.0
while time.monotonic() - t0 < LIMIT:
    if os.path.exists(P("STOP")): why = "stop"; break
    if n % 50 == 0 and health_xp(): why = "X-Plane started"; break
    s = ac.s; go = os.path.exists(P("GO"))
    row = dict(MAGVAR=MV, GPS_FIX_TYPE=3, GPS_ACCURACY_HORIZ=10.0,
        GPS_ELLIPSOID_ALT=round(geoid.ellipsoid_ft(s.lat, s.lon, s.alt_ft), 1), GPS_PROTECTION_HORIZ=30.0, GPS_PROTECTION_VERT=45.0,
        ALT=round(s.alt_ft, 1), TALT=round(s.alt_ft, 1), GS=round(s.gs_kt, 1), TAS=120.0, IAS=105.0, VS=round(s.vs_fpm), TRACK=round(s.track_true, 2),
        HEAD=round((s.heading_true + MV) % 360, 2), PITCH=round(s.pitch_deg, 2), ROLL=round(s.roll_deg, 2), ALAT=0.0,
        LAT=round(s.lat, 8), LONG=round(s.lon, 8))
    fast = ("GS", "TRACK", "HEAD", "ALT", "ROLL", "LAT", "LONG")
    for k, v in row.items():
        if n % 5 == 0 or k in fast:
            c.writeValue(k, v) if hasattr(c, "writeValue") else c.write(k, v)
    if flown - lastlog >= 1.0 or not go:
        lastlog = flown
        r = {k: rd(k) for k in ("FPLCRS", "FPLXTK", "FPLPHASE", "FPLAPR", "CDISCALE", "FPLACTLEG", "FPLMSG", "WPNAME", "FPLSTATE")}
        r.update(t=round(flown, 1), go=go, lat=s.lat, lon=s.lon, alt=round(s.alt_ft), trk=round(s.track_true, 1),
                 roll=round(s.roll_deg, 1), dfaf=round(geo.distance_nm(*GERNL, s.lat, s.lon), 2))
        log.write(json.dumps(r) + "\n"); log.flush()
    if go:
        crs, xtk, leg = num("FPLCRS"), num("FPLXTK"), int(num("FPLACTLEG") or 0)
        if leg == 5 and geo.distance_nm(*RW03, s.lat, s.lon) < 0.5: why = "done at RW03"; break
        if crs is None or xtk is None: why = f"no guidance: FPLCRS {crs} FPLXTK {xtk}"; break
        want = laws.nav_track(laws.mag_to_true(crs, MV), xtk, s.gs_kt)
        now = time.monotonic(); dt = min(1.0, now - last)
        ac.step(dt, want, 0.0, ALTS.get(leg, 5800)); flown += dt
    last = time.monotonic()
    n += 1; nxt += DT; d = nxt - time.monotonic()
    if d > 0: time.sleep(d)
    else: nxt = time.monotonic()
log.close(); c.disconnect(); open(P("DONE"), "w").write(why); print(why)
