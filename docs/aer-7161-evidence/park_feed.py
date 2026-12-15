"""AER-7161 (MAPTRK1) bench replay: a parked aircraft's bus, as sampled live
from X-Plane (Baron at KSBA: GS 0.001-0.006 kt, TRACK 97, 85, 276, 239 deg in
four seconds), fed over netfix while X-Plane is off, with an x11grab frame
every 1.5 s. Phase 1 (3 s): taxi at 40 kt on track 087 (the last good track).
Phase 2 (~20 s): GS 0.005 kt, TRACK a seeded random value each second.

usage: python3 park_feed.py <outdir> <label>
"""
import os, random, select, socket, subprocess, sys, time

out, label = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
rng = random.Random(7161)
s = socket.create_connection(("127.0.0.1", 3490), 5)
log = open(os.path.join(out, label + ".bus.log"), "w")


def w(**kv):
    for k, v in kv.items():
        s.sendall(("@w%s;%s\n" % (k, v)).encode())
    while select.select([s], [], [], 0.05)[0]:
        s.recv(4096)


def readback(keys=("GS", "TRACK", "TRACKM")):
    for k in keys:
        s.sendall(("@r%s\n" % k).encode())
    time.sleep(0.2)
    buf = b""
    while select.select([s], [], [], 0.1)[0]:
        buf += s.recv(4096)
    return buf.decode().strip().replace("\n", " ")


POS = dict(LAT=34.4262, LONG=-119.8404, HEAD=87.0, TALT=13.0)


def grab(i):
    p = os.path.join(out, "%s_%02d.png" % (label, i))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
                    "-i", ":0", "-frames:v", "1", p],
                   env=dict(os.environ, DISPLAY=":0"), check=True)
    log.write("%.2f grab %s | %s\n" % (time.time(), p, readback()))
    log.flush()


# phase 1: taxi
t0 = time.time()
while time.time() - t0 < 3.0:
    w(GS=40.0, TRACK=87.0, TRACKM=75.0, **POS)
    time.sleep(0.25)
grab(0)
# phase 2: parked, noise track
t0 = time.time()
nxt_track, nxt_grab, i, trk = t0, t0 + 1.5, 1, 87.0
while time.time() - t0 < 20.0:
    now = time.time()
    if now >= nxt_track:
        trk = round(rng.uniform(0, 360), 1)
        nxt_track += 1.0
        log.write("%.2f TRACK %s\n" % (now, trk))
    w(GS=0.005, TRACK=trk, TRACKM=round((trk - 12.0) % 360, 1), **POS)
    if now >= nxt_grab:
        grab(i)
        i += 1
        nxt_grab += 1.5
    time.sleep(0.25)
log.close()
print("done", label, i, "frames")
