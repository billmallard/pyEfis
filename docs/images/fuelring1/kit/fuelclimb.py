#!/usr/bin/env python3
"""AER-8789 (FUELRING1): a real climb, cruise and descent in X-Plane, with the
fuel flow, fuel on board and speeds logged, so fuel-over-destination
estimators can be replayed against the fuel actually left at the end.

Runs on the Beelink, detached, from session.sh start.  Stdlib only.

    fuelclimb.py <dir> --xp <x-plane host> [--port 49000]

The xplane-bench driver air-starts the SR22 1,500 ft MSL over the Central
Valley (25 nm before MOD), couples the autopilot to GPS on LIN MOD HYP COR,
and holds 110 KIAS on the throttle.  The driver holds the start altitude and never
re-commands the vertical in an en-route session.  This script then flies the
vertical profile and the power a pilot would:

  CLIMB    throttle hold off, full throttle, full rich, VS mode to 8,500 ft,
           the rate trimmed every 3 s to hold 100 KIAS (the driver's own
           pitch-for-speed rule, climb_rate(), SIM3).
  CRUISE   at capture: the plugin's throttle hold back on at 140 KIAS; (run 1
           only, LEAN) after 90 s, lean: mixture down 0.02 every 3 s until EGT falls 5 C below
           its peak, then 0.06 richer than the peak setting.
  DESCENT  at a top of descent computed from the along-route distance to
           DEST (18 nm past HYP toward COR, near Madera): 500 fpm to 2,500 ft
           at 140 KIAS (the hold takes the power off), enriching with height
           lost.
  LEVEL    2,500 ft through DEST, logged as ARRIVED there, until the driver's
           max_s ends the session.

It writes only autopilot dials and modes, the throttle and mixture, and the
plugin's speed target.  Every write is logged.  STOP in <dir> ends it.

Outputs in <dir>: fuel.jsonl (5 Hz, every subscribed value), fuelclimb.log
(phase changes and every write).
"""
import argparse
import json
import math
import os
import socket
import struct
import threading
import time

CRUISE_FT = 8500.0
LEVEL_FT = 2500.0
CLIMB_KIAS = 100.0
CRUISE_KIAS = 140.0
# Run 2 (2026-12-24): run 1's 1,000 fpm cap let the SR22 climb at 150 KIAS, a
# cruise climb; 2,500 lets the trim slow it to the 100 KIAS target.
CLIMB_FPM0, CLIMB_MAX, CLIMB_MIN, CLIMB_STEP, CLIMB_BAND = 1000.0, 2500.0, 200.0, 100.0, 3.0
# Run 2: no leaning. On run 1 the SR22's mixture read back 0.62 or 1.0 whatever
# was written, so the hook never had the mixture; the cruise flow is X-Plane's.
LEAN = False
DESCENT_FPM = 500.0
HYP = (37.21943255, -120.40021836)
DEST = (36.96344135, -120.20460410)   # 18 nm past HYP on HYP-COR
HYP_DEST_NM = 18.0
LEAN_STEP, LEAN_EVERY_S, LEAN_DROP_C, LEAN_RICH, LEAN_FLOOR = 0.02, 3.0, 5.0, 0.06, 0.40

DREFS = [
    ("lat", "sim/flightmodel/position/latitude"),
    ("lon", "sim/flightmodel/position/longitude"),
    ("elev_m", "sim/flightmodel/position/elevation"),
    ("gs_ms", "sim/flightmodel/position/groundspeed"),
    ("tas_ms", "sim/flightmodel/position/true_airspeed"),
    ("ias", "sim/flightmodel/position/indicated_airspeed"),
    ("vs_fpm", "sim/flightmodel/position/vh_ind_fpm"),
    ("psi", "sim/flightmodel/position/psi"),
    ("trk", "sim/flightmodel/position/hpath"),
    ("ff_kgs", "sim/cockpit2/engine/indicators/fuel_flow_kg_sec[0]"),
    ("fuel_kg", "sim/flightmodel/weight/m_fuel_total"),
    ("egt", "sim/cockpit2/engine/indicators/EGT_deg_C[0]"),
    ("thr", "sim/cockpit2/engine/actuators/throttle_ratio_all"),
    ("mix", "sim/cockpit2/engine/actuators/mixture_ratio_all"),
    ("rpm", "sim/cockpit2/engine/indicators/engine_speed_rpm[0]"),
    ("hmode", "sim/cockpit2/autopilot/heading_mode"),
    ("servos", "sim/cockpit2/autopilot/servos_on"),
    ("alt_status", "sim/cockpit2/autopilot/altitude_hold_status"),
    ("vvi_dial", "sim/cockpit2/autopilot/vvi_dial_fpm"),
    ("alt_dial", "sim/cockpit2/autopilot/altitude_dial_ft"),
    ("spd_target", "xpbench/speed/target_kias"),
    ("paused", "sim/time/paused"),
]
NAMES = [n for n, _ in DREFS]
FT_PER_M = 3.28084


def nm_between(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3440.065 * math.asin(math.sqrt(h))


def climb_rate(cmd, ias, target):
    """The driver's rule (xplane-bench session.climb_rate): slower than the
    target, climb less; faster, climb more; inside the band, hold."""
    if ias < target - CLIMB_BAND and cmd > CLIMB_MIN:
        return max(CLIMB_MIN, cmd - CLIMB_STEP)
    if ias > target + CLIMB_BAND and cmd < CLIMB_MAX:
        return min(CLIMB_MAX, cmd + CLIMB_STEP)
    return cmd


def _local_addr_toward(host, port):
    """The local interface address that routes to host, so the reply socket
    listens there and not on every interface. Connecting a UDP socket sends
    nothing; it only picks the route."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((host, port))
        return probe.getsockname()[0]
    finally:
        probe.close()


class Sim:
    """This script's own RREF subscription and DREF/CMND writes."""

    def __init__(self, host, out, port=49000):
        self.addr = (host, port)
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind((_local_addr_toward(host, port), 0))
        self.s.settimeout(0.5)
        self.v, self.t, self._logged = {}, 0.0, 0.0
        self.out = open(out, "a")
        self.lock = threading.Lock()
        self.subscribe()

    def subscribe(self, hz=5):
        for i, (_, d) in enumerate(DREFS):
            self.s.sendto(struct.pack("<5sii400s", b"RREF\0", hz, i, d.encode()), self.addr)

    def cmnd(self, name):
        self.s.sendto(b"CMND\0" + name.encode() + b"\0", self.addr)

    def dref(self, name, value):
        self.s.sendto(struct.pack("<5sf500s", b"DREF\0", float(value), name.encode()), self.addr)

    def run(self, stop):
        last_sub = time.time()
        while not stop.is_set():
            if time.time() - last_sub > 5.0:
                self.subscribe()
                last_sub = time.time()
            try:
                data, _ = self.s.recvfrom(8192)
            except socket.timeout:
                continue
            if data[:4] != b"RREF":
                continue
            body = data[5:]
            vals = {}
            for k in range(len(body) // 8):
                i, f = struct.unpack("<if", body[8 * k:8 * k + 8])
                if 0 <= i < len(NAMES):
                    vals[NAMES[i]] = f
            now = time.time()
            with self.lock:
                self.v.update(vals)
                self.t = now
                snap = dict(self.v)
            if now - self._logged < 0.19:
                continue
            self._logged = now
            self.out.write(json.dumps({"t": round(now, 3), **{k: round(x, 6) for k, x in snap.items()}}) + "\n")
            self.out.flush()

    def get(self):
        with self.lock:
            return dict(self.v), self.t


class Run:
    def __init__(self, a):
        self.d = a.dir
        self.stop = threading.Event()
        self.sim = Sim(a.xp, os.path.join(a.dir, "fuel.jsonl"), a.port)
        self.phase = "WAIT"
        self.arrived = False

    def log(self, *x):
        line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(str(v) for v in x)
        with open(os.path.join(self.d, "fuelclimb.log"), "a") as f:
            f.write(line + "\n")

    def write(self, name, value):
        self.sim.dref(name, value)
        self.log("write", name, value)

    def stopped(self):
        return os.path.exists(os.path.join(self.d, "STOP"))

    def fresh(self):
        v, t = self.sim.get()
        return v if v and time.time() - t < 1.5 else None

    def to(self, phase, **kw):
        self.phase = phase
        self.log("phase", phase, json.dumps(kw))

    def vertical(self, alt_ft, fpm):
        """The driver's order: dial, alt_vs, then the rate (session.goto_alt)."""
        self.write("sim/cockpit2/autopilot/altitude_dial_ft", alt_ft)
        self.sim.cmnd("sim/autopilot/alt_vs")
        self.log("cmnd sim/autopilot/alt_vs")
        time.sleep(0.5)
        self.write("sim/cockpit2/autopilot/vvi_dial_fpm", fpm)

    def main(self):
        threading.Thread(target=self.sim.run, args=(self.stop,), daemon=True).start()
        self.log("start", "x-plane", self.sim.addr)
        coupled_since = None
        cmd = CLIMB_FPM0
        t_adj = t_cruise = t_lean = 0.0
        egt_peak, mix_peak, lean_alt = -1e9, 1.0, None
        try:
            while not self.stopped():
                time.sleep(0.5)
                v = self.fresh()
                if not v or v.get("paused", 0) > 0.5:
                    continue
                now = time.time()
                alt = v.get("elev_m", 0.0) * FT_PER_M
                if self.phase == "WAIT":
                    if int(round(v.get("hmode", 0))) == 2 and int(round(v.get("servos", 0))) == 1:
                        coupled_since = coupled_since or now
                        if now - coupled_since >= 20:
                            self.to("CLIMB", alt_ft=round(alt), ias=round(v.get("ias", 0)))
                            self.write("xpbench/speed/target_kias", 0.0)
                            if LEAN:
                                self.write("sim/cockpit2/engine/actuators/mixture_ratio_all", 1.0)
                            self.write("sim/cockpit2/engine/actuators/throttle_ratio_all", 1.0)
                            self.vertical(CRUISE_FT, cmd)
                            t_adj = now
                    else:
                        coupled_since = None
                elif self.phase == "CLIMB":
                    if v.get("thr", 1.0) < 0.98:       # the hold may still be moving it
                        self.write("sim/cockpit2/engine/actuators/throttle_ratio_all", 1.0)
                    if now - t_adj >= 3.0:
                        new = climb_rate(cmd, v.get("ias", 0.0), CLIMB_KIAS)
                        if v.get("ias", 999) < 88.0:
                            new = CLIMB_MIN
                        if new != cmd:
                            cmd = new
                            self.write("sim/cockpit2/autopilot/vvi_dial_fpm", cmd)
                        t_adj = now
                        if abs(v.get("vs_fpm", 0)) < 50 and CRUISE_FT - alt > 300 and int(v.get("alt_status", 0)) != 1:
                            self.vertical(CRUISE_FT, cmd)   # VS mode lost: re-command
                    if CRUISE_FT - alt < 80 or int(round(v.get("alt_status", 0))) == 2 and CRUISE_FT - alt < 300:
                        self.to("CRUISE", alt_ft=round(alt))
                        self.write("xpbench/speed/target_kias", CRUISE_KIAS)
                        t_cruise = now
                elif self.phase == "CRUISE":
                    if LEAN and t_lean == 0.0 and now - t_cruise >= 90:
                        self.to("LEAN", egt=round(v.get("egt", 0)), mix=round(v.get("mix", 0), 3))
                        t_lean = now
                    if self.tod(v, alt):
                        self.start_descent(alt)
                elif self.phase == "LEAN":
                    if now - t_lean >= LEAN_EVERY_S:
                        t_lean = now
                        egt, mix = v.get("egt", 0.0), v.get("mix", 1.0)
                        if egt > egt_peak:
                            egt_peak, mix_peak = egt, mix
                        if egt < egt_peak - LEAN_DROP_C or mix <= LEAN_FLOOR:
                            m = min(1.0, mix_peak + LEAN_RICH)
                            self.write("sim/cockpit2/engine/actuators/mixture_ratio_all", m)
                            self.to("CRUISE_LEAN", egt_peak=round(egt_peak), mix_peak=round(mix_peak, 3), mix=m)
                            lean_alt = (alt, m)
                        else:
                            self.write("sim/cockpit2/engine/actuators/mixture_ratio_all", mix - LEAN_STEP)
                    if self.tod(v, alt):
                        self.start_descent(alt)
                        lean_alt = lean_alt or (alt, v.get("mix", 1.0))
                elif self.phase == "CRUISE_LEAN":
                    if self.tod(v, alt):
                        self.start_descent(alt)
                elif self.phase == "DESCENT":
                    if LEAN and lean_alt and now - t_adj >= 10:
                        a0, m0 = lean_alt
                        m = min(1.0, m0 + (1.0 - m0) * max(0.0, a0 - alt) / max(1.0, a0 - LEVEL_FT))
                        if abs(m - v.get("mix", m)) > 0.01:
                            self.write("sim/cockpit2/engine/actuators/mixture_ratio_all", m)
                        t_adj = now
                    if alt - LEVEL_FT < 80:
                        self.to("LEVEL", alt_ft=round(alt), dist_nm=round(self.to_go(v), 2))
                if self.phase in ("DESCENT", "LEVEL") and not self.arrived and v["lat"] < HYP[0] \
                        and nm_between((v["lat"], v["lon"]), DEST) < 0.5:
                    self.arrived = True
                    self.log("ARRIVED", json.dumps({"lat": v["lat"], "lon": v["lon"], "alt_ft": round(alt),
                                                    "fuel_kg": v.get("fuel_kg")}))
                if self.phase in ("CRUISE", "LEAN", "CRUISE_LEAN", "DESCENT", "LEVEL") and v.get("ias", 999) < 85:
                    self.log("low airspeed", round(v.get("ias", 0)), "phase", self.phase)
        finally:
            self.stop.set()
            self.log("end", "phase", self.phase)
            open(os.path.join(self.d, "FINISHED"), "w").close()

    def to_go(self, v):
        """Along-route distance to DEST: via HYP until past it (the route runs south)."""
        p = (v["lat"], v["lon"])
        if p[0] > HYP[0]:
            return nm_between(p, HYP) + HYP_DEST_NM
        return nm_between(p, DEST)

    def tod(self, v, alt):
        d = self.to_go(v)
        gs = v.get("gs_ms", 0.0) * 1.943844
        need = (alt - LEVEL_FT) / DESCENT_FPM / 60.0 * gs + 2.0
        return d <= need

    def start_descent(self, alt):
        self.to("DESCENT", alt_ft=round(alt))
        self.vertical(LEVEL_FT, -DESCENT_FPM)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--xp", required=True, help="X-Plane host; no default (AER-5856)")
    ap.add_argument("--port", type=int, default=49000)
    a = ap.parse_args()
    Run(a).main()


if __name__ == "__main__":
    main()
