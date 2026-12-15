#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Renders of the FPL page header with the X-Plane crossfill line (AER-7315).

Draws the real ``flight_plan`` widget with an active plan, sets the gateway's
crossfill keys (fix-gateway FPLX4: ``XFSTAT``, ``XFMSG``) for each case, and
grabs the header. Pane sizes as ``render_fpl_message_overlap.py``: the
Beelink's Flight Plan tab (649 x 993 px, ``font_percent`` 0.8), 800 x 480,
and a short 649 x 400 pane. The procedure's type and cycle on the right are
set directly ("RNAV  AIRAC 2611"), as a loaded approach shows them.

Writes, to OUTDIR: ``<W>x<H>_<n>.png`` per case and ``strip_<W>x<H>.png``
(the header band of every case, stacked, nearest-neighbour 2x; the first
band is the header with no crossfill message, for comparison).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 \\
        tools/render_fpl_crossfill.py OUTDIR
"""

import argparse
import os
import sys
import time
from types import SimpleNamespace

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from tools import render_instrument as ri  # noqa: E402,F401  (installs the mock FIX db)

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from pyefis.flightplan import fixbridge  # noqa: E402
from pyefis.flightplan import model as fp_model  # noqa: E402

SIZES = [(649, 993), (800, 480), (649, 400)]
BEELINK = SimpleNamespace(screenWidth=1920, screenHeight=1080, screenDiagonalInches=21.5)

_BOUNDS = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
           "bool": (None, None), "str": (None, None)}
_ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float", "MAGVAR": "float",
}
_BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}

# (FPLAPR, FPLINTEG, procedure shown, XFSTAT, XFSTAT old, XFMSG). FPLAPR 2 is
# LNAV; FPLINTEG False raises LOI.
CASES = [
    (0, True, False, 1, False, ""),
    (0, True, False, 1, False, "XP SENT 15"),
    (2, True, True, 3, False, "XP NO APPROACH"),
    (0, True, False, 4, False, "XP NO FIX BLOSS"),
    (0, True, True, 0, True, "XP NO LINK"),
    (2, False, True, 4, False, "XP MOVED ELZUS 0.8NM"),
]


def _define(key, dtype, value):
    mn, mx = _BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.bad = item.fail = False


def _settle(app, n=20):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def _grab(app, w):
    w.update()
    _settle(app)
    return w.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("outdir")
    args = ap.parse_args(argv)
    os.makedirs(args.outdir, exist_ok=True)

    app = QApplication.instance() or QApplication(sys.argv)
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(key, dtype, blank)
    for key, dtype in _ENGINE.items():
        _define(key, dtype, _BLANK[dtype])
    _define("XFSTAT", "int", 0)
    _define("XFMSG", "str", "")

    from pyefis.instruments import flight_plan
    w = flight_plan.FlightPlan(None, font_percent=0.8)   # the bench's option
    w.parent = SimpleNamespace(parent=BEELINK)
    w._plan = fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.42621, lon=-119.84037),
        fp_model.Waypoint(id="GVO", type="vor", lat=34.53131944, lon=-120.09108889),
        fp_model.Waypoint(id="KSMX", type="airport", lat=34.89892, lon=-120.45758),
    ])
    w._commit()
    fix.db.set_value("FPLSTATE", 1)
    fix.db.set_value("FPLACTLEG", 2)
    fix.db.set_value("FPLREMDIS", 48.0)
    fix.db.set_value("FPLREMETE", 1440)
    proc = {"on": False}
    w._procedure_text = lambda: ("RNAV  AIRAC 2611", "#9a9a9a") if proc["on"] else None

    for pw, ph in SIZES:
        w.resize(pw, ph)
        _settle(app)
        header_h = int(w._chrome_h(ph, 2.0, 0.26))
        band = header_h + 6
        print(f"pane {pw}x{ph}: header 0-{header_h} px")
        crops = []
        for n, (apr, integ, proc_on, state, old, msg) in enumerate(CASES):
            fix.db.set_value("FPLAPR", apr)
            fix.db.set_value("FPLINTEG", integ)
            fix.db.set_value("XFSTAT", state)
            fix.db.get_item("XFSTAT").old = old
            fix.db.set_value("XFMSG", msg)
            proc["on"] = proc_on
            w._sync_engine_from_bridge()
            img = _grab(app, w)
            img.save(os.path.join(args.outdir, f"{pw}x{ph}_{n}.png"))
            print(f"  {n} {msg!r:24s} drawn {w._crossfill_drawn!r:26s}"
                  f" procedure ink left {w._proc_ink_left:.0f} px of {pw}")
            crops.append(img.copy(0, 0, pw, band))
        strip = QImage(pw, (band + 4) * len(crops), QImage.Format.Format_RGB32)
        strip.fill(QColor("#404040"))
        p = QPainter(strip)
        for n, img in enumerate(crops):
            p.drawImage(0, n * (band + 4), img)
        p.end()
        strip.scaled(pw * 2, strip.height() * 2,
                     transformMode=Qt.TransformationMode.FastTransformation
                     ).save(os.path.join(args.outdir, f"strip_{pw}x{ph}.png"))
    print("wrote", args.outdir)


if __name__ == "__main__":
    main()
