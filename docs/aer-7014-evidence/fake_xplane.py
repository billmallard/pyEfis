"""A stand-in X-Plane for rehearsing gateway.py + drive.py off the bench.

Answers RREF subscriptions at their rate and applies DREF writes to the ADF
datarefs the run uses. Like X-Plane, its ADF identifies an NDB only when
tuned to its frequency (HGT on 209 kHz). It coalesces nothing; the real sim
is the evidence, this only proves the harness runs end to end.

Usage: fake_xplane.py [--port 49100]
"""
import argparse
import socket
import struct
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=49100)
a = ap.parse_args()
state = {
    "sim/cockpit2/radios/actuators/adf1_frequency_hz": 362.0,
    "sim/cockpit2/radios/actuators/adf1_power": 2.0,
    "sim/cockpit2/radios/indicators/adf1_relative_bearing_deg": 10.0,
    "sim/flightmodel/position/latitude": 36.18,
    "sim/flightmodel/position/longitude": -121.25,
    "sim/flightmodel/position/mag_psi": 160.0,
}
NDB = {209: "HGT"}
subs = {}                      # (addr, index) -> (path, hz)
lock = threading.Lock()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", a.port))


def value(path):
    if path.startswith("sim/cockpit2/radios/indicators/adf1_nav_id["):
        k = int(path.rsplit("[", 1)[1].rstrip("]"))
        ident = NDB.get(int(round(state["sim/cockpit2/radios/actuators/adf1_frequency_hz"])), "")
        return float(ord(ident[k])) if k < len(ident) else 0.0
    return float(state.get(path, 0.0))


def sender():
    while True:
        with lock:
            by_addr = {}
            for (addr, idx), (path, hz) in subs.items():
                if hz > 0:
                    by_addr.setdefault(addr, []).append((idx, value(path)))
        for addr, items in by_addr.items():
            for k in range(0, len(items), 100):
                body = b"".join(struct.pack("<if", i, v) for i, v in items[k:k + 100])
                sock.sendto(b"RREF," + body, addr)
        time.sleep(0.1)


threading.Thread(target=sender, daemon=True).start()
print("fake X-Plane on 127.0.0.1:%d" % a.port, flush=True)
while True:
    d, addr = sock.recvfrom(1024)
    if d[:4] == b"RREF":
        hz, idx = struct.unpack("<ii", d[5:13])
        path = d[13:413].split(b"\0", 1)[0].decode()
        with lock:
            subs[(addr, idx)] = (path, hz)
    elif d[:4] == b"DREF":
        v = struct.unpack("<f", d[5:9])[0]
        path = d[9:509].split(b"\0", 1)[0].decode()
        state[path] = v
        print("DREF", path, v, flush=True)
