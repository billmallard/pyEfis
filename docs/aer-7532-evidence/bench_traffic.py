"""MAPCTL3 evidence: the pilot's traffic toggle, TFC OFF, and an alert that
still draws with traffic off.

Run from the repo root, with a fix-gateway listening on --fix that carries
the TFC block, MAPTRAFFIC and a live position, and no traffic writer of its
own (the DEMO plugin with ``traffic: false`` flies the KSBA route):

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7532-evidence/bench_traffic.py \\
        --fix 127.0.0.1:3499 --out <dir> [--size 1000x700] [--tiles ... --nasr ...]

pyEfis's own FIX client (pyavtools.fix) connects to the gateway, and the real
MovingMap is built with ``layer_keys: MAP`` (as the shipped map screens are)
and ``layer_panel``, and painted offscreen. A second, raw netfix client is
the traffic source: once a second it writes four targets around ownship into
TFC slots 1-4 (fields first, TFCkTGT last, as the gateway's traffic writer
does), three quiet and one in alert (TFCkALRT 1, 2 NM east), and TFCCOUNT.
It forces the alert; nothing on the bus computes one. A third raw client
writes MAPTRAFFIC, as a head or the TRAFFIC button would. Every check is
written to ``checks.json``; the script exits 1 if any fails.
"""

import argparse
import json
import math
import os
import socket
import sys
import threading
import time

from PyQt6.QtWidgets import QApplication

import pyavtools.fix as fix

KEYS_TRUE = ("1", "true", "True")
#: (slot, ident, call sign, NM north, NM east, ft above ownship, alert)
TARGETS = ((1, 0x1A1E01, "TFC1", 3.0, 0.0, 1000.0, 0),
           (2, 0x1A1E02, "TFC2", 0.0, -4.0, -500.0, 0),
           (3, 0x1A1E03, "TFC3", -5.0, 1.0, 2500.0, 0),
           (4, 0x1A1E04, "ALERT", 0.0, 2.0, 300.0, 1))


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


class TrafficSource(threading.Thread):
    """TARGETS around ownship, rewritten once a second so none goes old.
    ``alerting`` False writes the alert target with TFCkALRT 0."""

    def __init__(self, host, port):
        super().__init__(daemon=True)
        self.c = Netfix(host, port)
        self.stop = threading.Event()
        self.alerting = True
        self.rounds = 0
        self.error = None

    def run(self):
        try:
            while not self.stop.is_set():
                lat = float(self.c.read("LAT"))
                lon = float(self.c.read("LONG"))
                palt = self.c.read("PALT")
                alt0 = float(palt) if palt not in ("", "None") else 5000.0
                coslat = max(0.2, math.cos(math.radians(lat)))
                for n, ident, cs, dn, de, dalt, alert in TARGETS:
                    for field, v in (
                            ("ADDR", ident & 0xFFFFFF), ("ATYP", ident >> 24),
                            ("LAT", lat + dn / 60.0),
                            ("LON", lon + de / 60.0 / coslat),
                            ("ALT", alt0 + dalt), ("GS", 110.0), ("VS", 0.0),
                            ("TRK", 270.0), ("TTYP", 1), ("EXTR", 0), ("AIR", 1),
                            ("NIC", 8), ("NACP", 9), ("CAT", 1), ("CS", cs),
                            ("ALRT", int(bool(alert and self.alerting))),
                            ("EMRG", 0)):
                        self.c.write("TFC%d%s" % (n, field), v)
                    self.c.write("TFC%dTGT" % n, ident)
                self.c.write("TFCCOUNT", len(TARGETS))
                self.rounds += 1
                self.stop.wait(1.0)
        except Exception as e:                  # noqa: BLE001 -- reported
            self.error = repr(e)

    def clear(self):
        self.stop.set()
        self.join(5.0)
        for n, *_rest in TARGETS:
            self.c.write("TFC%dTGT" % n, -1)
        self.c.write("TFCCOUNT", 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1000x700")
    ap.add_argument("--range", type=float, default=10.0)
    ap.add_argument("--tiles", default="")
    ap.add_argument("--nasr", default="")
    ap.add_argument("--navaids", default="")
    ap.add_argument("--water", default="")
    ap.add_argument("--highways", default="")
    a = ap.parse_args()
    host, port = a.fix.split(":")
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)

    app = QApplication(sys.argv)
    fix.initialize({"main": {"FixServer": host, "FixPort": port,
                             "FixInitTimeout": 20}})
    raw = Netfix(host, int(port))
    checks = []

    def check(name, ok, **detail):
        checks.append(dict(name=name, ok=bool(ok), **detail))
        print(("PASS " if ok else "FAIL ") + name, detail)

    from pyefis.instruments import map as moving_map
    m = moving_map.MovingMap()
    m.resize(w, h)
    m.range_ladder = "5,10,20,50"
    m.range_nm = a.range
    m.orientation = "north_up"
    m.layer_fixes = False
    m.layer_airways = False
    m.layer_keys = "MAP"
    m.layer_panel = True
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
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            pump(0.3)
            m.update()
            m.grab()
            x = m._layer_x
            if x is not None and all(not la.enabled or la.is_settled(x)
                                     for la in m._layers):
                break
        pump(0.5)
        layer("traffic")._flash_on = True       # the alert's filled phase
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
        img.save(os.path.join(a.out, name + ".png"))
        print("frame", name)
        return img.toImage()

    def colours(img):
        """Each drawn target's fill at its centre: (callsign, alert, rgb)."""
        x = m._layer_x
        out = []
        for t in layer("traffic").targets():
            c = x.to_screen(t.lat, t.lon)
            if 0 <= c.x() < w and 0 <= c.y() < h:
                p = img.pixelColor(int(round(c.x())), int(round(c.y())))
                out.append((t.callsign, t.alert, (p.red(), p.green(), p.blue())))
        return sorted(out)

    def is_white(rgb):
        return min(rgb) > 230

    def is_yellow(rgb):
        return rgb[0] > 230 and rgb[1] > 180 and rgb[2] < 60

    def chip():
        return m._status_chip_text(m._stale("LAT") or m._stale("LONG"))

    m.grab()
    if not wait_for(lambda: getattr(m, "_live_binds_ready", False)):
        check("bindings ready", False)
    bound = {b.attr: item.key for b, item, _slot in m._live_binds}
    check("layer_keys MAP binds traffic to MAPTRAFFIC",
          bound.get("layer_traffic") == "MAPTRAFFIC", bound=bound)
    check("a live position (the demo's KSBA flight)",
          wait_for(lambda: not (m._stale("LAT") or m._stale("LONG")), 60.0))
    raw.write("MAPTRAFFIC", 1)
    src = TrafficSource(host, int(port))
    src.start()
    check("the four targets arrive, one in alert",
          wait_for(lambda: len(layer("traffic").targets()) == 4
                   and any(t.alert for t in layer("traffic").targets()),
                   15.0), n=len(layer("traffic").targets()), error=src.error)

    img = frame("1_traffic_on")
    col = colours(img)
    check("traffic on: the quiet targets draw white, the alert yellow",
          any(is_yellow(c) for _cs, al, c in col if al)
          and any(is_white(c) for _cs, al, c in col if not al), targets=col)
    check("traffic on: no TFC OFF on the chip", "TFC OFF" not in chip(),
          chip=chip())

    raw.write("MAPTRAFFIC", 0)
    check("MAPTRAFFIC 0 -> the traffic layer off",
          wait_for(lambda: not layer("traffic").enabled))
    img = frame("2_traffic_off_alert_still_drawn")
    col = colours(img)
    check("traffic off: TFC OFF on the chip", "TFC OFF" in chip(), chip=chip())
    check("traffic off: the alerted target still draws yellow",
          any(is_yellow(c) for _cs, al, c in col if al), targets=col)
    check("traffic off: no other target draws",
          not any(is_white(c) or is_yellow(c)
                  for _cs, al, c in col if not al), targets=col)

    src.alerting = False
    wait_for(lambda: not any(t.alert for t in layer("traffic").targets()))
    img = frame("3_traffic_off_no_alert")
    col = colours(img)
    check("traffic off, alert cleared: no target draws",
          not any(is_white(c) or is_yellow(c) for _cs, _al, c in col),
          targets=col)

    raw.write("MAPTRAFFIC", 1)
    check("MAPTRAFFIC 1 -> traffic restored",
          wait_for(lambda: layer("traffic").enabled))
    img = frame("4_traffic_on_again")
    col = colours(img)
    check("traffic on again: the targets draw, no TFC OFF",
          any(is_white(c) for _cs, _al, c in col) and "TFC OFF" not in chip(),
          targets=col, chip=chip())

    m.declutter = 4
    img = frame("5_declutter_4_traffic_kept")
    check("declutter 4 never hides traffic",
          m.layer_visible(layer("traffic"))
          and any(is_white(c) for _cs, _al, c in colours(img)))
    m.declutter = 0

    # The layer panel: the Traffic key, tapped through the widget's handler.
    m.grab()
    key = m.layer_panel_geometry()["key"].center()
    m._on_tap(key.x(), key.y())
    m.grab()
    toggles = {la.id: r for la, r in m.layer_panel_geometry()["toggles"]}
    check("the layer panel lists Traffic", "traffic" in toggles,
          panel=sorted(toggles))
    frame("6_panel_traffic_on")
    if "traffic" in toggles:
        c = toggles["traffic"].center()
        m._on_tap(c.x(), c.y())
        check("a tap on the panel's Traffic key turns traffic off, MAPTRAFFIC 0",
              not layer("traffic").enabled and wait_for(
                  lambda: raw.read("MAPTRAFFIC") not in KEYS_TRUE),
              value=raw.read("MAPTRAFFIC"))
        frame("7_panel_traffic_off")
        m.grab()
        toggles = {la.id: r for la, r in m.layer_panel_geometry()["toggles"]}
        c = toggles["traffic"].center()
        m._on_tap(c.x(), c.y())
        check("a second tap turns it back on, MAPTRAFFIC 1",
              layer("traffic").enabled and wait_for(
                  lambda: raw.read("MAPTRAFFIC") in KEYS_TRUE),
              value=raw.read("MAPTRAFFIC"))

    src.alerting = True
    raw.write("MAPTRAFFIC", 1)
    src.clear()
    check("the traffic source wrote throughout",
          src.error is None and src.rounds > 3, rounds=src.rounds,
          error=src.error)

    with open(os.path.join(a.out, "checks.json"), "w") as f:
        json.dump(checks, f, indent=1)
    failed = [c["name"] for c in checks if not c["ok"]]
    print("%d checks, %d failed %s" % (len(checks), len(failed), failed))
    fix.stop()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
