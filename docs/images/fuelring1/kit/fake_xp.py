#!/usr/bin/env python3
"""Stand-in X-Plane for rehearsing fuelclimb.py (AER-8789).  Not a flight
model: a point flying south at a rate the VS dial sets, with a crude power,
speed and fuel-flow response, answering RREF at the requested rate and taking
DREF and CMND.  Time runs --speed times faster than the wall clock.

    python3 fake_xp.py [port] [speed]
"""
import socket
import struct
import sys
import time

port = int(sys.argv[1]) if len(sys.argv) > 1 else 49000
speed = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", port))
s.setblocking(False)
P = "sim/flightmodel/position/"
v = {P + "latitude": 37.82, P + "longitude": -121.18, P + "elevation": 1500 / 3.28084,
     P + "groundspeed": 57.0, P + "true_airspeed": 59.0, P + "indicated_airspeed": 110.0,
     P + "vh_ind_fpm": 0.0, P + "psi": 140.0, P + "hpath": 140.0,
     "sim/cockpit2/engine/indicators/fuel_flow_kg_sec[0]": 0.012,
     "sim/flightmodel/weight/m_fuel_total": 200.0,
     "sim/cockpit2/engine/indicators/EGT_deg_C[0]": 650.0,
     "sim/cockpit2/engine/actuators/throttle_ratio_all": 0.6,
     "sim/cockpit2/engine/actuators/mixture_ratio_all": 1.0,
     "sim/cockpit2/engine/indicators/engine_speed_rpm[0]": 2500.0,
     "sim/cockpit2/autopilot/heading_mode": 2, "sim/cockpit2/autopilot/servos_on": 1,
     "sim/cockpit2/autopilot/altitude_hold_status": 2, "sim/cockpit2/autopilot/vvi_dial_fpm": 0.0,
     "sim/cockpit2/autopilot/altitude_dial_ft": 1500.0, "xpbench/speed/target_kias": 110.0,
     "sim/time/paused": 0.0}
subs = {}
vs_mode = False
last = time.time()
while True:
    try:
        while True:
            data, addr = s.recvfrom(2048)
            if data[:5] == b"RREF\0":
                hz, idx = struct.unpack("<ii", data[5:13])
                name = data[13:].split(b"\0")[0].decode()
                subs[(addr, idx)] = (name, 1.0 / max(1, hz), 0.0)
            elif data[:5] == b"DREF\0":
                val = struct.unpack("<f", data[5:9])[0]
                name = data[9:].split(b"\0")[0].decode()
                v[name] = val
            elif data[:5] == b"CMND\0":
                if data[5:].split(b"\0")[0] == b"sim/autopilot/alt_vs":
                    vs_mode = True
                    v["sim/cockpit2/autopilot/altitude_hold_status"] = 1
    except BlockingIOError:
        pass
    now = time.time()
    dt = (now - last) * speed
    last = now
    alt = v[P + "elevation"] * 3.28084
    dial = v["sim/cockpit2/autopilot/altitude_dial_ft"]
    tgt = v["xpbench/speed/target_kias"]
    thr = v["sim/cockpit2/engine/actuators/throttle_ratio_all"]
    if tgt > 0:   # the plugin's throttle hold
        thr += 0.02 * dt * (tgt - v[P + "indicated_airspeed"])
        thr = min(1.0, max(0.1, thr))
        v["sim/cockpit2/engine/actuators/throttle_ratio_all"] = thr
    vs = 0.0
    if vs_mode:
        vs = v["sim/cockpit2/autopilot/vvi_dial_fpm"]
        if abs(dial - alt) < 50:
            vs_mode = False
            v["sim/cockpit2/autopilot/altitude_hold_status"] = 2
    ias_eq = 60 + 110 * thr - vs / 20.0
    v[P + "indicated_airspeed"] += (ias_eq - v[P + "indicated_airspeed"]) * min(1.0, 0.1 * dt)
    v[P + "vh_ind_fpm"] = vs
    v[P + "elevation"] += vs / 60.0 * dt / 3.28084
    tas = v[P + "indicated_airspeed"] * (1 + alt / 1000 * 0.02)
    v[P + "true_airspeed"] = tas / 1.943844
    v[P + "groundspeed"] = (tas - 10) / 1.943844
    v[P + "latitude"] -= v[P + "groundspeed"] * dt / 1852.0 / 60.0 * 0.77
    v[P + "longitude"] += v[P + "groundspeed"] * dt / 1852.0 / 60.0 * 0.64 / 0.79
    mix = v["sim/cockpit2/engine/actuators/mixture_ratio_all"]
    ff = 0.004 + 0.016 * thr * (0.55 + 0.45 * mix) * (1 - alt / 30000)
    v["sim/cockpit2/engine/indicators/fuel_flow_kg_sec[0]"] = ff
    v["sim/flightmodel/weight/m_fuel_total"] -= ff * dt
    v["sim/cockpit2/engine/indicators/EGT_deg_C[0]"] = 700 - 400 * (mix - 0.7) ** 2
    for (addr, idx), (name, per, nxt) in list(subs.items()):
        if now >= nxt:
            s.sendto(b"RREF\0" + struct.pack("<if", idx, float(v.get(name, 0.0))), addr)
            subs[(addr, idx)] = (name, per, now + per / speed)
    time.sleep(0.01)
