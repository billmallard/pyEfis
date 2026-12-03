#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Render the moving map offscreen at one pose, once per declutter level.

DCLTR3 (billmallard/pyEfis#690) evidence: the real ``MovingMap`` with real
data packs and the mock FIX database from render_instrument.py, as
render_map_style_evidence.py does. Fixes and airways are on, so every row of
the level table has something to hide. Each level waits for every visible
layer to settle before the grab, and the status chip is in the frame, so
``DCLTR -n`` shows on levels 1 to 4.

Run it where the data and the fonts are (the Beelink)::

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \\
        tools/render_map_declutter_evidence.py --data /data/makerplane-data \\
        --lat 34.4262 --lon -119.8404 --track 250 --range 20 --out out/

Writes ``<out>/map_dcltr<n>.png`` for n = 0 to 4 and prints each sha256.
"""

import argparse
import hashlib
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src"),
           os.path.join(_REPO_ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_instrument as ri  # noqa: E402  (mock FIX swap happens here)
from render_map_style_evidence import _paths  # noqa: E402

from PyQt6.QtWidgets import QApplication  # noqa: E402


def render(level, args, app):
    from pyavtools import fix
    from pyefis.instruments.map import MovingMap

    for key, lo, hi in (("LAT", -90.0, 90.0), ("LONG", -180.0, 180.0),
                        ("TRACKM", 0.0, 360.0), ("ALT", -1000.0, 60000.0)):
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
    for key, val in (("LAT", args.lat), ("LONG", args.lon),
                     ("TRACKM", args.track), ("ALT", args.alt)):
        it = fix.db.get_item(key)
        fix.db.set_value(key, val)
        it.bad = it.fail = it.old = False

    w = MovingMap()
    for k, v in _paths(args.data).items():
        if os.path.exists(v):
            setattr(w, k, v)
        else:
            print("  missing %s: %s" % (k, v), file=sys.stderr)
    w.range_nm = args.range
    w.ownship_position = args.ownship
    w.layer_fixes = True
    w.layer_airways = True
    w.declutter = level
    w.resize(args.width, args.height)
    w.show()
    deadline = time.monotonic() + args.timeout
    settled = False
    while time.monotonic() < deadline:
        app.processEvents()
        w.repaint()
        if w._layers_built:
            x = w._transform()
            if all(not w.layer_visible(lay) or lay.is_settled(x)
                   for lay in w._layers):
                settled = True
                break
        time.sleep(0.05)
    for _ in range(2):
        w.repaint()
        app.processEvents()
    out = os.path.join(args.out, "map_dcltr%d.png" % level)
    w.grab().save(out)
    w.close()
    with open(out, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    print("%s  %s%s" % (digest, out, "" if settled else "  (NOT SETTLED)"))
    return settled


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--data", default="/data/makerplane-data")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--track", type=float, default=0.0)
    ap.add_argument("--alt", type=float, default=3500.0)
    ap.add_argument("--range", type=float, default=20.0)
    ap.add_argument("--ownship", type=float, default=50.0)
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--levels", nargs="+", type=int, default=[0, 1, 2, 3, 4])
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--out", default=".")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()
    ok = all([render(n, args, app) for n in args.levels])
    sys.stdout.flush()
    os._exit(0 if ok else 3)


if __name__ == "__main__":
    main()
