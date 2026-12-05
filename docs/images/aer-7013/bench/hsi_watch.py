"""AER-7013 (ADF2): the pyEfis half of the bench run.

Connects this pyEfis branch to gateway.py's private netfix port and shows its
HSI offscreen, twice -- heading_up and arc -- at the Pi panel size, with
`bearing2_source: adf1` and the bench's navaid pack. It turns pointer 2 on
with a real tap on the BRG tab (which writes BRG2SRC = 4 to the PRIVATE bus,
so its compute routes ADF1BRG into BRG2), then watches whatever the sim's ADF
does (another run, ADF3, tunes and switches it): every change of mode,
frequency, BRG2 validity or looked-up ident is grabbed 1.5 s later, and a
periodic grab every 60 s. Writes out/hsi.csv (1 Hz) and out/hsi_*.png.

Usage: hsi_watch.py <pyefis-tree> <outdir> --navaids PATH [--netfix-port N]
                    [--max-s S]
"""
import argparse
import csv
import os
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out")
ap.add_argument("--navaids", required=True)
ap.add_argument("--netfix-port", type=int, default=3492)
ap.add_argument("--max-s", type=float, default=2700)
ap.add_argument("--max-grabs", type=int, default=80)
a = ap.parse_args()
a.out = os.path.abspath(a.out)
os.makedirs(a.out, exist_ok=True)
STOP = os.path.join(a.out, "STOP")
ev = open(os.path.join(a.out, "hsi.log"), "a", buffering=1)
t0 = time.time()


def log(*x):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(map(str, x))
    ev.write(line + "\n")
    print(line, flush=True)


sys.path.insert(0, os.path.join(a.src, "src"))
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication(sys.argv[:1])
import pyavtools.fix as fix  # noqa: E402

fix.initialize({"main": {"FixServer": "127.0.0.1", "FixPort": str(a.netfix_port)}})
import pyefis  # noqa: E402
import pyefis.hmi as hmi  # noqa: E402

hmi.initialize({})
head = open(os.path.join(a.src, "HEAD_SHA")).read().strip() \
    if os.path.exists(os.path.join(a.src, "HEAD_SHA")) else "?"
log("hsi_watch: pyEfis", head, "from", os.path.dirname(pyefis.__file__))


def pump(secs):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


for _ in range(300):
    try:
        for k in ("BRG2SRC", "BRG2", "ADF1FREQ", "ADF1MODE", "HEAD", "LAT", "LONG"):
            fix.db.get_item(k)
        break
    except Exception:
        pump(0.1)
else:
    log("FAILED: the private bus never offered the keys")
    sys.exit(1)

from pyefis.instruments.hsi import HSI  # noqa: E402

W, H = 432, 425
views = {}
for orient in ("heading_up", "arc"):
    host = QWidget()
    host.setStyleSheet("background: black")
    host.resize(W, H)
    h = HSI(host, cdi_enabled=True, gsi_enabled=True,
            font_family="DejaVu Sans Condensed")
    for k, v in dict(bg_opacity=30, heading_bug_enabled=False, needle_width=2,
                     track_indicator_enabled=False, shadow_enabled=True,
                     center_symbol="aircraft", readout_layout="top_panel",
                     orientation=orient, bearing2_enabled=True,
                     bearing2_source="adf1", navaid_db_path=a.navaids).items():
        setattr(h, k, v)
    h.setGeometry(0, 0, W, H)
    host.show()
    views[orient] = (host, h)
pump(2)
for orient, (host, h) in views.items():
    h.viewport().repaint()
    pump(0.5)
    for _ in range(3):
        if h._bearing_selected(2):
            break
        x, y, w, hh = h._brg_tab_rect
        QTest.mouseClick(h.viewport(), Qt.MouseButton.LeftButton,
                         pos=QPoint(int(x + w / 2), int(y + hh / 2)))
        pump(0.5)
    log(orient, "tab", h._bearing_tab_label(), "BRG2SRC",
        fix.db.get_item("BRG2SRC").value)
    if not h._bearing_selected(2):
        log("FAILED: pointer 2 did not come on in", orient)

grabs = 0


def grab(tag):
    global grabs
    if grabs >= a.max_grabs:
        return
    stamp = time.strftime("%H%M%SZ", time.gmtime())
    for orient, (host, h) in views.items():
        h.viewport().repaint()
        app.processEvents()
        p = os.path.join(a.out, "hsi_%s_%s_%s.png" % (stamp, orient, tag))
        host.grab().save(p)
    grabs += 1
    log("grab", stamp, tag)


def item_state(k):
    i = fix.db.get_item(k)
    return i.value, "".join(c for c, on in zip("obf", (i.old, i.bad, i.fail)) if on)


_, hu = views["heading_up"]
last_key, pending, last_periodic = None, None, 0.0
with open(os.path.join(a.out, "hsi.csv"), "a", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["utc", "HEAD", "ADF1FREQ", "ADF1MODE", "BRG2", "BRG2_flags",
                "BRG2SRC", "label", "ident", "needle", "angle_deg"])
    last_row = 0.0
    while not os.path.exists(STOP) and time.time() - t0 < a.max_s:
        pump(0.25)
        brg2, fl = item_state("BRG2")
        label, invalid = hu._bearing_corner_label(2)
        ident = hu._bearing_ident(2)
        mode = fix.db.get_item("ADF1MODE").value
        freq = fix.db.get_item("ADF1FREQ").value
        key = (mode, round(freq * 2) / 2, fl, ident, invalid)
        now = time.time()
        if key != last_key:
            last_key, pending = key, now + 1.5
        if pending and now >= pending:
            pending = None
            grab("m%s_f%s_%s_%s" % (int(mode), ("%g" % freq).replace(".", "p"),
                                    fl or "ok", ident or "noid"))
            last_periodic = now
        elif now - last_periodic > 60:
            grab("periodic")
            last_periodic = now
        if now - last_row >= 1.0:
            last_row = now
            w.writerow([time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                        "%.1f" % fix.db.get_item("HEAD").value, freq, mode,
                        "%.1f" % brg2, fl, fix.db.get_item("BRG2SRC").value,
                        label, ident, hu._bearing_visible(2),
                        "%.1f" % hu._bearing_angle_deg(2)])
            fh.flush()
log("hsi_watch: done,", grabs, "grabs")
ev.close()
os._exit(0)   # the netfix client thread would keep the process alive
