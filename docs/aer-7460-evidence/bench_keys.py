"""MAPCTL2 evidence: each map key, written by a netfix client, drives the map.

Run from the repo root, with a fix-gateway listening on --fix:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7460-evidence/bench_keys.py \\
        --fix 127.0.0.1:3499 --out <dir> [--size 1000x700] [--tiles ... --nasr ...]

pyEfis's own FIX client (pyavtools.fix) connects to the gateway, and the real
MovingMap is built with the four bindings the shipped map screens carry
(layer_keys MAP, map_style_key MAPSTYLE, nexrad_key MAPRADAR,
flight_category_key MAPMETAR) and painted offscreen. A second, raw netfix
client on its own socket writes each key (``@wKEY;value``), as a control head
or a test client would; the script then waits for the map to follow and saves
a frame. The RADAR key drawn on the map is tapped through the widget's tap
handler, and MAPRADAR is read back over the raw client. Every check is written
to ``checks.json``; the script exits 1 if any fails.
"""

import argparse
import json
import os
import socket
import sys
import time

from PyQt6.QtWidgets import QApplication

import pyavtools.fix as fix

KEYS_TRUE = ("1", "true", "True")


class Netfix:
    """A bare netfix client: one socket, one request at a time."""

    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), 10)
        self.s.settimeout(10)
        self.buf = b""

    def _line(self, prefix):
        while True:
            while b"\n" not in self.buf:
                self.buf += self.s.recv(65536)
            line, _, self.buf = self.buf.partition(b"\n")
            line = line.decode()
            if line.startswith(prefix):
                return line

    def write(self, key, value):
        self.s.sendall(("@w%s;%s\n" % (key, value)).encode())
        return self._line("@w" + key)

    def read(self, key):
        self.s.sendall(("@r%s\n" % key).encode())
        return self._line("@r" + key).split(";")[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1000x700")
    ap.add_argument("--range", type=float, default=50.0)
    ap.add_argument("--tiles", default="")
    ap.add_argument("--nasr", default="")
    ap.add_argument("--navaids", default="")
    ap.add_argument("--water", default="")
    ap.add_argument("--highways", default="")
    ap.add_argument("--font", default="")
    a = ap.parse_args()
    host, port = a.fix.split(":")
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)

    app = QApplication(sys.argv)
    family = "DejaVu Sans Condensed"
    if a.font:
        from PyQt6.QtGui import QFontDatabase
        fid = QFontDatabase.addApplicationFont(a.font)
        family = QFontDatabase.applicationFontFamilies(fid)[0]
    fix.initialize({"main": {"FixServer": host, "FixPort": port,
                             "FixInitTimeout": 20}})
    raw = Netfix(host, int(port))
    checks = []

    def check(name, ok, **detail):
        checks.append(dict(name=name, ok=bool(ok), **detail))
        print(("PASS " if ok else "FAIL ") + name, detail)

    from pyefis.instruments import map as moving_map
    m = moving_map.MovingMap(font_family=family)
    m.resize(w, h)
    m.range_ladder = "10,20,50,100,200"
    m.range_nm = a.range
    m.orientation = "north_up"
    m.layer_fixes = False
    m.layer_airways = False
    m.nexrad_control = True
    m.layer_keys = "MAP"
    m.map_style_key = "MAPSTYLE"
    m.nexrad_key = "MAPRADAR"
    m.flight_category_key = "MAPMETAR"
    for opt, path in (("tile_path", a.tiles), ("nasr_db_path", a.nasr),
                      ("navaid_db_path", a.navaids),
                      ("water_db_path", a.water),
                      ("highway_db_path", a.highways)):
        if path:
            setattr(m, opt, path)
    m.show()

    def layer(lid):
        return next(la for la in m._layers if la.id == lid)

    def pump(seconds):
        t0 = time.monotonic()
        while time.monotonic() - t0 < seconds:
            app.processEvents()
            time.sleep(0.05)

    def settle(timeout=30.0):
        """Repaint until every enabled layer has the image for this view."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            pump(0.3)
            m.update()
            m.grab()
            x = m._layer_x
            if x is not None and all(not la.enabled or la.is_settled(x)
                                     for la in m._layers):
                break
        pump(1.0)
        m.update()
        return m.grab()

    def wait_for(pred, timeout=10.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            pump(0.1)
            if pred():
                return True
        return False

    def frame(name):
        img = settle()
        path = os.path.join(a.out, name + ".png")
        img.save(path)
        print("frame", path)

    m.grab()                                   # builds layers, binds on idle
    if not wait_for(lambda: getattr(m, "_live_binds_ready", False)):
        check("bindings ready", False)
    bound = {b.attr: item.key for b, item, _slot in m._live_binds}
    check("the map binds the shipped keys", set(bound.values()) >= {
        "MAPSTYLE", "MAPRADAR", "MAPMETAR", "MAPAIRPORTS", "MAPROADS"},
        bound=bound)

    # Start from the gateway's initials: standard, radar off, METAR off.
    for key, v in (("MAPSTYLE", 0), ("MAPRADAR", 0), ("MAPMETAR", 0)):
        raw.write(key, v)
    wait_for(lambda: m.map_style == "standard"
             and not layer("nexrad").enabled)
    frame("1_standard")

    raw.write("MAPSTYLE", 1)
    check("MAPSTYLE 1 -> nav_only",
          wait_for(lambda: m.map_style == "nav_only"))
    frame("2_nav_only")
    check("nav_only restyled the terrain layer to flat water",
          layer("terrain")._flat)

    raw.write("MAPSTYLE", 0)
    check("MAPSTYLE 0 -> standard",
          wait_for(lambda: m.map_style == "standard"))
    raw.write("MAPRADAR", 1)
    check("MAPRADAR 1 -> radar on",
          wait_for(lambda: layer("nexrad").enabled))
    wait_for(lambda: layer("nexrad")._status["result"] is not None, 30.0)
    frame("3_radar_on")
    check("the radar asked the gateway",
          layer("nexrad")._status["result"] is not None,
          legend=[t for t, _c in layer("nexrad").legend_lines()])

    raw.write("MAPMETAR", 1)
    check("MAPMETAR 1 -> METAR dots on",
          wait_for(lambda: layer("flight_category").enabled))
    wait_for(lambda: layer("flight_category")._status["result"] is not None,
             30.0)
    frame("4_radar_and_metar_on")

    # The glass RADAR key: tap the radar legend, read MAPRADAR back.
    m.update()
    m.grab()
    radar = layer("nexrad")
    rects = [r for r, cb in m._ui_targets
             if getattr(cb, "__self__", None) is radar]
    check("the RADAR key is drawn", len(rects) == 1)
    if rects:
        c = rects[0].center()
        m._on_tap(c.x(), c.y())
        check("a tap on the radar legend turns the radar off",
              not radar.enabled)
        check("... and MAPRADAR reads 0 on the gateway",
              wait_for(lambda: raw.read("MAPRADAR") not in KEYS_TRUE),
              value=raw.read("MAPRADAR"))
        frame("5_radar_tapped_off")
        m.update()
        m.grab()
        rects = [r for r, cb in m._ui_targets
                 if getattr(cb, "__self__", None) is radar]
        c = rects[0].center()
        m._on_tap(c.x(), c.y())
        check("a tap on RADAR OFF turns it back on, MAPRADAR 1",
              radar.enabled and wait_for(
                  lambda: raw.read("MAPRADAR") in KEYS_TRUE),
              value=raw.read("MAPRADAR"))

    # The six layer keys: each write flips its layer, and only its layer.
    for lid in ("airports", "fixes", "navaids", "airways", "roads",
                "rivers"):
        key = "MAP" + lid.upper()
        before = {la.id: la.enabled for la in m._layers}
        want = not before[lid]
        raw.write(key, int(want))
        ok = wait_for(lambda: layer(lid).enabled == want)
        after = {la.id: la.enabled for la in m._layers}
        moved = sorted(k for k in before if before[k] != after[k])
        check("%s %d -> %s %s" % (key, want, lid, "on" if want else "off"),
              ok and moved == [lid], moved=moved)
        raw.write(key, int(not want))
        wait_for(lambda: layer(lid).enabled != want)

    with open(os.path.join(a.out, "checks.json"), "w") as f:
        json.dump(checks, f, indent=1)
    failed = [c["name"] for c in checks if not c["ok"]]
    print("%d checks, %d failed %s" % (len(checks), len(failed), failed))
    fix.stop()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
