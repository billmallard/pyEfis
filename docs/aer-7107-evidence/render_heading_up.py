#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Heading-up HSI renders for the before/after identity check (HSIO1, AER-7107).

Renders the HSI, heading-up, in every readout layout and a spread of data
states: VOR CDI with glideslope, GPS with both bearing pointers, the ADF
pointer, turn-rate trend at standard and capped rate, and the HDG / NAV / GS
flags. Two sizes (the Pi 5 panel's 432 x 425 and a 300 x 300 square). One PNG
per cell, named <layout>_<state>_<w>x<h>.png, plus ``sha256.txt``.

Run it on `dev` and on the branch, then diff the two ``sha256.txt`` files:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src [HSI_FONT=DejaVuSans.ttf] python3 \\
        docs/aer-7107-evidence/render_heading_up.py OUTDIR
"""

import hashlib
import os
import sys
import time

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from tools import render_instrument as ri  # noqa: E402  (installs the mock FIX db)

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

SIZES = ((432, 425), (300, 300))
LAYOUTS = ("top_panel", "corners", "split", "none")
BASE = {"HEAD": 87.0, "HEADBUG": 120.0, "COURSE": 70.0, "NAVSRC": 2.0,
        "NAVTYPE": 0.0, "CDI": -0.3, "CDIV": 1.0, "GSV": 1.0, "GSI": 0.4,
        "TOFROM": 1.0, "TRACKM": 92.0, "GS": 110.0, "ROT": 0.0,
        "BRG1": 40.0, "BRG2": 200.0, "BRG1SRC": 0.0, "BRG2SRC": 0.0,
        "ADF1RB": 30.0, "ADF1BRG": 117.0, "ADF1FREQ": 209.0, "ADF1MODE": 2.0,
        "GPSSRC": 0.0}
RANGES = {"CDI": (-1.0, 1.0), "GSI": (-1.0, 1.0), "ROT": (-3000.0, 3000.0),
          "NAVSRC": (0.0, 3.0), "NAVTYPE": (0.0, 3.0), "CDIV": (0.0, 1.0),
          "GSV": (0.0, 1.0), "TOFROM": (0.0, 2.0), "GS": (0.0, 999.0),
          "BRG1SRC": (0.0, 9.0), "BRG2SRC": (0.0, 9.0),
          "ADF1FREQ": (0.0, 2000.0), "ADF1MODE": (0.0, 3.0),
          "GPSSRC": (0.0, 9.0)}
# state name -> (value overrides, {key: quality flag}, widget options)
STATES = {
    "vor_ils": ({}, {}, {}),
    "gps_bearings": ({"NAVSRC": 0.0, "BRG1SRC": 1.0, "BRG2SRC": 2.0}, {},
                     {"bearing1_enabled": True, "bearing2_enabled": True}),
    "adf": ({"NAVSRC": 0.0, "BRG1SRC": 1.0, "BRG2SRC": 4.0}, {},
            {"bearing1_enabled": True, "bearing2_enabled": True,
             "bearing2_source": "adf1"}),
    "turn_std": ({"ROT": 3.0}, {}, {}),
    "turn_capped": ({"ROT": -5.0}, {}, {}),
    "hdg_fail": ({}, {"HEAD": "fail"}, {}),
    "nav_bad": ({}, {"CDI": "bad", "GSI": "old"}, {}),
}


def _seed(values, quality):
    for key, val in values.items():
        lo, hi = RANGES.get(key, (0.0, 359.9))
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        fix.db.set_value(key, val)
        it = fix.db.get_item(key)
        it.bad = it.old = it.fail = False
        q = quality.get(key)
        if q:
            setattr(it, q, True)


def _settle(app, n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def render(app, layout, state, size):
    from pyefis.instruments.hsi import HSI

    values, quality, opts = STATES[state]
    _seed({**BASE, **values}, quality)
    w, hgt = size
    host = QWidget()
    host.setStyleSheet("background: black")
    host.resize(w, hgt)
    h = HSI(host, cdi_enabled=True, gsi_enabled=True,
            font_family="DejaVu Sans Condensed")
    for k, v in dict(bg_opacity=30, heading_bug_enabled=True, needle_width=2,
                     track_indicator_enabled=True, track_min_speed=20,
                     shadow_enabled=True, center_symbol="aircraft",
                     source_auto_color=True, readout_layout=layout,
                     **opts).items():
        setattr(h, k, v)
    if opts.get("bearing1_enabled"):
        h._brgOn = {1: True, 2: True}       # both pointers on, as BOTH on the tab
    h.setGeometry(0, 0, w, hgt)
    host.show()
    _settle(app, 50)
    h.viewport().repaint()
    _settle(app)
    img = host.grab().toImage()
    host.close()
    return img


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    font = os.environ.get("HSI_FONT")       # a TTF, where DejaVu is not installed
    if font:
        from PyQt6.QtGui import QFont, QFontDatabase
        fam = QFontDatabase.applicationFontFamilies(
            QFontDatabase.addApplicationFont(font))[0]
        for req in ("DejaVu Sans Condensed", "DejaVu Sans"):
            QFont.insertSubstitution(req, fam)
    ri._setup_fix()
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})
    lines = []
    for size in SIZES:
        for layout in LAYOUTS:
            for state in STATES:
                img = render(app, layout, state, size)
                name = "%s_%s_%dx%d.png" % (layout, state, *size)
                img.save(os.path.join(outdir, name))
                bits = img.constBits()
                bits.setsize(img.sizeInBytes())
                lines.append("%s  %s" % (hashlib.sha256(bytes(bits)).hexdigest(),
                                         name))
    with open(os.path.join(outdir, "sha256.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote %d renders to %s" % (len(lines), outdir))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
