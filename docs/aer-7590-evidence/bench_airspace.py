#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""AIRSP4 (AER-7590) bench evidence: drive the Beelink kiosk's map over
netfix and grab the glass.

Runs ON the bench, against the bench's own fix-gateway (netfix
127.0.0.1:3490), with both AIRSP4 branches staged and the map's screen
options carrying ``airspace_db_path``, ``layer_keys: MAP`` and
``map_style_key: MAPSTYLE`` (README.md). X-Plane is not flying, so this
script is the only position writer: it holds LAT/LONG (and a level,
northbound GS/track) at each scene, five times a second, so the position
never goes old.

    python3 bench_airspace.py OUTDIR scene [scene ...]

A scene is ``<name>`` from SCENES, optionally ``@nav`` for nav_only, or one
of the toggle steps ``airspace-off`` / ``airspace-on`` (a netfix write of
``MAPAIRSPACE``, as a head or the AIRSPACE button would), ``read`` (print
``MAPAIRSPACE``), ``hold:<name>`` (park at a scene without grabbing), or
``tap:X,Y`` (a mouse click on the glass at screen pixel X,Y through xdotool,
which the kiosk takes as a touch on the map). Each grab is ``<OUTDIR>/<n>_<step>.png``, the full 1920x1080
frame by ffmpeg x11grab, and a line in ``<OUTDIR>/steps.jsonl``.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time

HOST, PORT = "127.0.0.1", 3490

#: (lat, lon, MAPRANGE NM): the DoD's three places, plus the wide view
SCENES = {
    # KLAX Class B, 10 NM: the surface core and the inner shelves, labelled
    "lax": (33.9425, -118.4081, 10.0),
    # KBUR Class C, 10 NM: Burbank's core and shelf, under the LA Class B
    "bur": (34.2007, -118.3585, 10.0),
    # R-2515 (Edwards), 10 NM: a restricted area's hatched border and label
    "r2515": (34.92, -117.88, 10.0),
    # the R-2508 complex, 50 NM: restricted areas and MOAs, no labels
    "r2508": (35.40, -117.60, 50.0),
}


class Netfix:
    """A bare netfix client: one socket, one request at a time."""

    def __init__(self):
        self.s = socket.create_connection((HOST, PORT), 10)
        self.s.settimeout(10)
        self.buf = b""
        self.lock = threading.Lock()

    def _line(self, prefix):
        while True:
            while b"\n" not in self.buf:
                self.buf += self.s.recv(65536)
            line, _, self.buf = self.buf.partition(b"\n")
            line = line.decode()
            if line.startswith(prefix):
                return line

    def write(self, key, value):
        with self.lock:
            self.s.sendall(("@w%s;%s\n" % (key, value)).encode())
            return self._line("@w" + key)

    def read(self, key):
        with self.lock:
            self.s.sendall(("@r%s\n" % key).encode())
            return self._line("@r" + key).split(";")[1]


class Position(threading.Thread):
    def __init__(self, c):
        super().__init__(daemon=True)
        self.c = c
        self.at = None
        self.stop = False

    def run(self):
        while not self.stop:
            if self.at is not None:
                lat, lon = self.at
                for k, v in (("LAT", lat), ("LONG", lon), ("GS", 120.0),
                             ("TRACK", 0.0), ("TRACKM", 0.0),
                             ("ALT", 4500.0), ("TALT", 4500.0)):
                    try:
                        self.c.write(k, v)
                    except Exception as e:
                        print("position write %s failed: %s" % (k, e))
            time.sleep(0.2)


def grab(path):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
                    "-i", ":0", "-frames:v", "1", path],
                   env=dict(os.environ, DISPLAY=":0"), check=True)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    c = Netfix()
    pos = Position(Netfix())
    pos.start()
    log = open(os.path.join(out, "steps.jsonl"), "a")
    n = len([f for f in os.listdir(out) if f.endswith(".png")])
    try:
        for step in sys.argv[2:]:
            rec = {"step": step, "t": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                    time.gmtime())}
            if step in ("airspace-off", "airspace-on"):
                c.write("MAPAIRSPACE", 1 if step == "airspace-on" else 0)
                time.sleep(3.0)
            elif step.startswith("tap:"):
                x, y = step[4:].split(",")
                subprocess.run(["xdotool", "mousemove", x, y, "click", "1"],
                               env=dict(os.environ, DISPLAY=":0"), check=True)
                time.sleep(3.0)
            elif step == "read":
                rec["MAPAIRSPACE"] = c.read("MAPAIRSPACE")
                print(json.dumps(rec))
                log.write(json.dumps(rec) + "\n")
                continue
            else:
                hold = step.startswith("hold:")
                name, _, style = step.split(":", 1)[-1].partition("@")
                lat, lon, rng = SCENES[name]
                pos.at = (lat, lon)
                c.write("MAPSTYLE", 1 if style == "nav" else 0)
                c.write("MAPRANGE", rng)
                rec.update(lat=lat, lon=lon, range_nm=rng,
                           style="nav_only" if style == "nav" else "standard")
                time.sleep(8.0)     # pack load on first use + window render
                if hold:
                    print(json.dumps(rec))
                    log.write(json.dumps(rec) + "\n")
                    continue
            n += 1
            path = os.path.join(out, "%d_%s.png" % (
                n, step.replace("@", "_").replace(":", "_")))
            grab(path)
            rec["png"] = os.path.basename(path)
            rec["MAPAIRSPACE"] = c.read("MAPAIRSPACE")
            rec["MAPSTYLE"] = c.read("MAPSTYLE")
            print(json.dumps(rec))
            log.write(json.dumps(rec) + "\n")
            log.flush()
    finally:
        pos.stop = True
        log.close()


if __name__ == "__main__":
    main()
