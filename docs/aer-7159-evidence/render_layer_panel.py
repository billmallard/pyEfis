#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""DCLTR4 (billmallard/pyEfis#693) evidence: the layer panel over the real
moving map, real layer workers and real data packs, with the in-memory mock
FIX database (no fix-gateway). Waits until every visible layer reports
``is_settled`` before each grab. See README.md for the command line.

Frames:
  panel_closed.png   level 0, the LAYERS key only
  panel_open.png     level 0, every toggle on
  panel_mixed.png    level 1 (hides roads, rivers), ROADS turned off:
                     filled = on, dimmed + DCLTR = on but hidden, outline = off
"""

import argparse
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (_ROOT, os.path.join(_ROOT, "src"), os.path.join(_ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_instrument as ri  # noqa: E402  (mock FIX swap happens here)
import render_map_style_evidence as rms  # noqa: E402

from PyQt6.QtWidgets import QApplication  # noqa: E402


def _settle(w, app, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        w.repaint()
        if w._layers_built:
            x = w._transform()
            if all(not w.layer_visible(la) or la.is_settled(x)
                   for la in w._layers):
                break
        time.sleep(0.05)
    for _ in range(2):
        w.repaint()
        app.processEvents()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data/makerplane-data")
    ap.add_argument("--lat", type=float, default=34.4262)
    ap.add_argument("--lon", type=float, default=-119.8404)
    ap.add_argument("--track", type=float, default=250.0)
    ap.add_argument("--range", type=float, default=20.0)
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--out", default=".")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()

    from pyavtools import fix
    from pyefis.instruments.map import MovingMap
    for key, lo, hi in (("LAT", -90.0, 90.0), ("LONG", -180.0, 180.0),
                        ("TRACKM", 0.0, 360.0), ("ALT", -1000.0, 60000.0)):
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
    for key, val in (("LAT", args.lat), ("LONG", args.lon),
                     ("TRACKM", args.track), ("ALT", 3500.0)):
        it = fix.db.get_item(key)
        fix.db.set_value(key, val)
        it.bad = it.fail = it.old = False

    w = MovingMap()
    for k, v in rms._paths(args.data).items():
        if os.path.exists(v):
            setattr(w, k, v)
    w.range_nm = args.range
    w.layer_fixes = True
    w.layer_airways = True
    w.layer_panel = True
    w.resize(args.width, args.height)
    w.show()

    def shot(name):
        _settle(w, app, args.timeout)
        path = os.path.join(args.out, name)
        w.grab().save(path)
        print(path)

    shot("panel_closed.png")
    w.toggle_layer_panel(True)
    shot("panel_open.png")
    w.declutter = 1
    w.set_layer("roads", False)
    shot("panel_mixed.png")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
