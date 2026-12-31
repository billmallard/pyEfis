#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK1 (AER-9542): dev's six-pack HSI and airspeed dial beside their Qt
Quick views, from the same controllers in the same FIX state.

The six-pack screen's two instrument entries (the bench config's
``screens/sixpack.yaml``, options included) are built by the real screen
builder at 1920x1080 over the in-memory FIX database. For each pinned state
the widgets are grabbed (dev's picture), then the Qt Quick window built from
the same controllers is grabbed (QUICK1's picture). Writes, per state,
``<state>-dev.png``, ``<state>-quick.png``, ``<state>-diff.png`` (pixels off
by more than 24/255 in red), and ``diffs.json``.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 tools/quick1/capture.py OUT

On the Pi run it on the live compositor (QT_QPA_PLATFORM=wayland) so the Qt
Quick picture is the V3D's; dev's picture is Qt's raster engine either way.
"""

import json
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RENDER_LOOP", "threaded")
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (_REPO, os.path.join(_REPO, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools import render_instrument as ri  # noqa: E402  (the mock FIX db)

import numpy as np  # noqa: E402
import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

W, H = 1920, 1080

# The six-pack's two moved instruments, as the bench config's sixpack.yaml
# places them (rows 110, columns 200).
SIXPACK_TWO = [
    {"type": "airspeed_dial", "row": 0, "column": 0, "span": {"rows": 50, "columns": 62},
     "options": {"bg_color": "#00000000"}},
    {"type": "horizontal_situation_indicator", "row": 50, "column": 62,
     "span": {"rows": 50, "columns": 62}, "move": {"shrink": 11, "justify": ["bottom"]},
     "options": {"gsi_enabled": True, "cdi_enabled": True, "font_percent": 0.07}},
]

RANGES = {"CDI": (-1.0, 1.0), "GSI": (-1.0, 1.0), "ROT": (-3000.0, 3000.0),
          "NAVSRC": (0.0, 3.0), "NAVTYPE": (0.0, 3.0), "CDIV": (0.0, 1.0), "GSV": (0.0, 1.0),
          "TOFROM": (0.0, 2.0), "GS": (0.0, 999.0)}
BASE = {"HEAD": 117.0, "HEADBUG": 120.0, "COURSE": 70.0, "NAVSRC": 2.0, "NAVTYPE": 0.0,
        "CDI": -0.3, "CDIV": 1.0, "GSV": 0.0, "GSI": 0.0, "TOFROM": 1.0, "TRACKM": 122.0,
        "GS": 120.0, "ROT": 0.0, "IAS": 110.0}
# name: (values over BASE, {key: (old, bad, fail)})
STATES = {
    "cruise-gps": ({}, {}),
    "turn-vloc-gs": ({"HEAD": 251.4, "COURSE": 255.0, "NAVSRC": 0.0, "CDI": 0.6, "TOFROM": 2.0,
                      "ROT": 2.5, "GSV": 1.0, "GSI": 0.4, "TRACKM": 248.0, "IAS": 72.0}, {}),
    "turn-capped": ({"HEAD": 3.2, "COURSE": 350.0, "ROT": -6.0, "TRACKM": 359.0, "IAS": 150.0}, {}),
    "failed": ({"GSV": 1.0}, {"HEAD": (0, 0, 1), "CDI": (0, 0, 1), "GSI": (0, 0, 1),
                              "IAS": (0, 0, 1)}),
    "suspect": ({}, {"HEAD": (0, 1, 0), "IAS": (0, 1, 0)}),
}


def _define():
    for key in BASE:
        lo, hi = RANGES.get(key, (0.0, 359.9))
        if key == "IAS":
            continue  # render_instrument defines it with its V-speeds
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")


def _apply(values, flags):
    for key, val in {**BASE, **values}.items():
        it = fix.db.get_item(key)
        o, b, f = flags.get(key, (0, 0, 0))
        it.old, it.bad, it.fail = bool(o), bool(b), bool(f)
        fix.db.set_value(key, val)


def _settle(app, n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def arr(img):
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    b = img.constBits()
    b.setsize(img.sizeInBytes())
    a = np.frombuffer(bytes(b), dtype=np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)
    return a[:, :img.width(), :3].astype(np.int16)


def diff(dev, quick, rect):
    x, y, w, h = rect
    a, b = arr(dev)[y:y + h, x:x + w], arr(quick)[y:y + h, x:x + w]
    d = np.abs(a - b).max(axis=2)
    off = d > 24
    return {"px_off_pct": round(100.0 * off.mean(), 2), "mean_abs": round(float(np.abs(a - b).mean()), 2),
            "max": int(d.max())}, off


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()
    _define()
    _apply({}, {})
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})
    from tests.screenshots import gui
    config = {"main": {"screenColor": "(0,0,0)", "screenWidth": W, "screenHeight": H, "nodeID": 1},
              "screens": {"TEST": {"module": "pyefis.screens.screenbuilder", "title": "quick1",
                                   "layout": {"rows": 110, "columns": 200},
                                   "instruments": SIXPACK_TWO}}}
    gui.initialize(config, _REPO, {}, fullscreen=False)
    screen = gui.mainWindow.scr.object
    from tools.quick1 import second
    qs = second.build(screen, (W, H), title="QUICK1-capture")
    ctrls = second.controllers(screen)
    qs.view.show()
    _settle(app)
    results = {"platform": app.platformName(), "qt": __import__("PyQt6.QtCore").QtCore.QT_VERSION_STR,
               "graphics_api": None, "states": {},
               "rects": {n: r for n, (_c, r) in ctrls.items()}}
    try:
        results["graphics_api"] = qs.view.rendererInterface().graphicsApi().name
    except Exception as e:  # recorded, never fatal
        results["graphics_api"] = repr(e)
    for name, (values, flags) in STATES.items():
        _apply(values, flags)
        # dev: the screen shown off screen, grabbed whole (its black field
        # under the widgets, as the six-pack window draws it)
        screen.show()
        _settle(app)
        dev = screen.grab().toImage()
        screen.hide()
        # QUICK1: the same controllers, through the views
        qs._frame()
        qs.view.update()
        _settle(app)
        quick = qs.view.grabWindow()
        dev.save(os.path.join(out, name + "-dev.png"))
        quick.save(os.path.join(out, name + "-quick.png"))
        res = {}
        mark = QImage(dev.convertToFormat(QImage.Format.Format_RGB32))
        p = QPainter(mark)
        for inst, (_c, rect) in ctrls.items():
            res[inst], off = diff(dev, quick, rect)
            x, y, _w, _h = rect
            ys, xs = np.nonzero(off)
            p.setPen(QColor(255, 0, 0))
            for yy, xx in zip(ys.tolist(), xs.tolist()):
                p.drawPoint(x + xx, y + yy)
        p.end()
        mark.save(os.path.join(out, name + "-diff.png"))
        results["states"][name] = res
        print(name, json.dumps(res), flush=True)
    with open(os.path.join(out, "diffs.json"), "w") as f:
        json.dump(results, f, indent=1)
    os._exit(0)


if __name__ == "__main__":
    main()
