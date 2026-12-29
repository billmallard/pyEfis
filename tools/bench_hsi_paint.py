#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""HSI paint cost, turning and straight (HSIPAINT1, pyEfis#1096).

Builds the HSI at the Pi 5 panel's native size (432 x 425 px, the live Pi
options, as tools/render_hsi_turn_trend_evidence.py) and repaints its
viewport N times, the heading either fixed (straight) or advancing at a
turn rate per frame (FRAME1's feed turns at 10 deg/s; at the Pi's 15
frames/s that is 0.67 deg a frame, past the 0.5 deg rose step every frame).

Reports ms per paint for the whole paint and for its parts, timed by
wrapping the HSI's own methods: the rotated-rose lookup (a miss renders the
rotation), and the rest of the paint; and the process's CPU time a frame,
which counts Qt's raster thread pool too. One discarded warm-up run of each,
then R repeats, straight and turning interleaved.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/bench_hsi_paint.py \
        [--frames N] [--fps F] [--rate DEG_S] [--repeats R] [--json OUT]

``--frames-out DIR`` instead writes one PNG of the composed HSI per fixed
heading in HEADINGS, and ``--hashes FILE`` one SHA-1 of the composed frame's
pixels per quarter degree in both readout layouts (the pixel-identity check:
run either before and after a change and compare byte for byte).
"""

import argparse
import hashlib
import json
import os
import sys
import time

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from tools import render_instrument as ri  # noqa: E402  (installs the mock FIX db)

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

PANEL_W, PANEL_H, COLS, ROWS = 1920, 1200, 200, 110
HSI_W, HSI_H = round(45 * PANEL_W / COLS), round(39 * PANEL_H / ROWS)
# Fixed headings for the identity check: on a step, between steps, at the
# quarter-degree rounding edge, and across north.
HEADINGS = (0.0, 0.25, 0.3, 37.0, 87.2, 90.0, 133.75, 180.0, 271.4, 359.8)


def _settle(app, n=20):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.005)


def _seed(head):
    for key, val in (("HEAD", head), ("HEADBUG", 120.0), ("COURSE", 70.0),
                     ("NAVSRC", 2.0), ("NAVTYPE", 0.0), ("CDI", -0.3),
                     ("CDIV", 1.0), ("GSV", 0.0), ("TOFROM", 1.0),
                     ("TRACKM", 92.0), ("GS", 110.0), ("ROT", 0.0)):
        lo, hi = {"CDI": (-1.0, 1.0), "ROT": (-3000.0, 3000.0),
                  "NAVSRC": (0.0, 3.0), "NAVTYPE": (0.0, 3.0),
                  "CDIV": (0.0, 1.0), "GSV": (0.0, 1.0), "TOFROM": (0.0, 2.0),
                  "GS": (0.0, 999.0)}.get(key, (0.0, 359.9))
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        fix.db.set_value(key, val)
        it = fix.db.get_item(key)
        it.bad = it.old = it.fail = False


def build(app, head=87.0, layout="top_panel", bg="black"):
    from pyefis.instruments.hsi import HSI

    _seed(head)
    host = QWidget()
    host.setStyleSheet("background: %s" % bg)
    host.resize(HSI_W, HSI_H)
    h = HSI(host, cdi_enabled=True, gsi_enabled=False,
            font_family="DejaVu Sans Condensed")
    for k, v in dict(bg_opacity=30, heading_bug_enabled=True, needle_width=2,
                     track_indicator_enabled=True, track_min_speed=20,
                     depth_rings=False, shadow_enabled=True,
                     center_symbol="aircraft", source_auto_color=True,
                     readout_layout=layout).items():
        setattr(h, k, v)
    h.setGeometry(0, 0, HSI_W, HSI_H)
    host.show()
    _settle(app, 40)
    return host, h


class _Timer:
    def __init__(self, obj, name):
        self.total = 0.0
        self.calls = 0
        orig = getattr(obj, name)

        def wrapped(*a, **kw):
            t = time.perf_counter()
            try:
                return orig(*a, **kw)
            finally:
                self.total += time.perf_counter() - t
                self.calls += 1
        setattr(obj, name, wrapped)


def run(app, frames, step_deg):
    host, h = build(app)
    paint = _Timer(h, "paintEvent")
    rose = _Timer(h, "_rotated_rose_image")
    head = 87.0
    # warm the bake and the glyph caches
    for _ in range(10):
        h.viewport().repaint()
    paint.total = rose.total = 0.0
    paint.calls = rose.calls = 0
    cpu0 = time.process_time()
    for _ in range(frames):
        head = (head + step_deg) % 360.0
        if step_deg:
            h.setHeading(head)
        h.viewport().repaint()
    cpu = time.process_time() - cpu0
    host.close()
    n = max(1, paint.calls)
    return {"paints": paint.calls,
            "paint_ms": 1000.0 * paint.total / n,
            # every thread's CPU, Qt's raster pool included, per frame
            "cpu_ms": 1000.0 * cpu / max(1, frames),
            "rose_ms": 1000.0 * rose.total / n,
            "rest_ms": 1000.0 * (paint.total - rose.total) / n,
            "size": [HSI_W, HSI_H], "step_deg": step_deg}


def frames_out(app, outdir):
    os.makedirs(outdir, exist_ok=True)
    host, h = build(app)
    for hd in HEADINGS:
        # Arrive from a different heading so the cache must serve (or build)
        # the entry for this one, as in flight.
        h.setHeading((hd + 7.0) % 360.0)
        h.viewport().repaint()
        h.setHeading(hd)
        h.viewport().repaint()
        img = host.grab().toImage()
        img.save(os.path.join(outdir, "hsi_%06.2f.png" % hd))
    host.close()


def hashes(app, path):
    with open(path, "w") as f:
        for layout in ("top_panel", "corners"):
            # Grey, not the panel's black: the rose and readout shadows are
            # black, and over black a cut shadow pixel would not show.
            host, h = build(app, layout=layout, bg="#808080")
            for i in range(4 * 360):
                hd = i * 0.25
                h.setHeading(hd)
                h.viewport().repaint()
                img = host.grab().toImage()
                bits = img.constBits()
                bits.setsize(img.sizeInBytes())
                f.write("%s %07.2f %s\n" % (layout, hd,
                                             hashlib.sha1(bytes(bits)).hexdigest()))
            host.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--fps", type=float, default=15.0)
    ap.add_argument("--rate", type=float, default=10.0)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--json")
    ap.add_argument("--frames-out")
    ap.add_argument("--hashes")
    a = ap.parse_args()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})
    if a.frames_out:
        frames_out(app, a.frames_out)
        return
    if a.hashes:
        hashes(app, a.hashes)
        return
    step = a.rate / a.fps
    run(app, 50, 0.0)                    # warm-up, discarded: fonts, caches
    run(app, 50, step)
    out = {"straight": [], "turning": []}
    for _ in range(a.repeats):
        out["straight"].append(run(app, a.frames, 0.0))
        out["turning"].append(run(app, a.frames, step))
    for k, runs in out.items():
        for v in runs:
            print("%-9s paint %.2f ms  (rose lookup %.2f, rest %.2f)  "
                  "cpu %.2f ms/frame  n=%d" % (k, v["paint_ms"], v["rose_ms"],
                                               v["rest_ms"], v["cpu_ms"],
                                               v["paints"]))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
