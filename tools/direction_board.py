#!/usr/bin/env python3
#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.

"""Direction boards (AER-9284): one real screen, rendered in a candidate house
direction, over a real scene.

Board-only. Nothing on this branch merges. It renders the PFD core (the two
tapes, the VSI and the HSI) as a real screen-builder screen whose background is
a real synthetic-vision frame captured on the bench by ``tools/svs_capture.py``
(that frame carries the attitude overlay, drawn by the same branch). Every
translucent fill therefore sits over real terrain and sky pixels. The engine
surface renders one engine cluster on the panel ground.

The direction is chosen by ``PYEFIS_DIRECTION`` (see
``pyefis/instruments/helpers/direction.py``); unset, every widget draws exactly
as ``dev`` does, which is the "today" column of the board.

    PYEFIS_DIRECTION=float python tools/direction_board.py pfd \\
        --scene day.png --fonts ../fonts --out float-pfd-day.png
    PYEFIS_DIRECTION=float python tools/direction_board.py engine \\
        --fonts ../fonts --out float-engine.png
"""

import argparse
import glob
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src"),
           os.path.join(_REPO_ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_instrument as ri  # noqa: E402  (patches pyavtools first)
import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtGui import QBrush, QColor, QFontDatabase, QPixmap, QPalette  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from pyefis.instruments.helpers import direction  # noqa: E402

# The same flight in every direction: a climb out of the Front Range on a
# heading-select, a VOR course set, the altitude target above.
PFD_VALUES = {
    "IAS": 118.0, "TAS": 131.0, "GS": 124.0,
    "ALT": 8540.0, "VS": 450.0, "BARO": 30.02, "OAT": 4.0,
    "HEAD": 247.0, "TRACK": 251.0, "COURSE": 235.0, "HEADBUG": 260.0,
    "TRACKM": 251.0, "CDI": 0.35, "GSI": 0.0,
    "PITCH": 3.0, "ROLL": -8.0, "ALAT": 0.02, "ROT": -1.5,
    "ALTSEL": 9500.0, "VSSEL": 500.0,
    "NAVSRC": 2.0, "NAVTYPE": 0.0, "CDIV": 1.0, "GSV": 0.0, "TOFROM": 1.0,
}

# One engine cluster: tach, manifold pressure, oil, fuel flow, and one CHT in
# its caution band so the board shows the state colours are untouched.
ENGINE_VALUES = {
    "TACH1": 2380.0, "MAP1": 24.1, "OILP1": 62.0, "OILT1": 196.0,
    "FUELF1": 8.6, "CHT11": 412.0, "EGT11": 1388.0, "VOLT": 14.1,
}


def _load_fonts(font_dir):
    ri._load_fonts()
    for path in sorted(glob.glob(os.path.join(font_dir or "", "*.ttf"))):
        QFontDatabase.addApplicationFont(path)


def _define(key, lo, hi, bands):
    db = fix.db
    try:
        db.get_item(key)
    except Exception:
        pass
    aux = ",".join(["Min", "Max"] + list(bands))
    db.define_item(key, key, "float", lo, hi, "", 50000, aux)
    item = db.get_item(key)
    item.set_aux_value("Min", lo)
    item.set_aux_value("Max", hi)
    for name, value in bands.items():
        item.set_aux_value(name, value)
    item.bad = item.fail = item.old = False


#: Ranges for keys the mock database would otherwise auto-define as 0..100,
#: which clamps a heading or an altitude to 100.
_RANGES = {
    "ALT": (-1000.0, 60000.0), "ALTSEL": (0.0, 60000.0), "VS": (-4000.0, 4000.0),
    "VSSEL": (-4000.0, 4000.0), "TAS": (0.0, 999.0), "GS": (0.0, 999.0),
    "BARO": (25.0, 35.0), "OAT": (-60.0, 60.0), "ROT": (-3000.0, 3000.0),
    "CDI": (-1.0, 1.0), "GSI": (-1.0, 1.0), "PITCH": (-90.0, 90.0),
    "ROLL": (-180.0, 180.0), "ALAT": (-1.0, 1.0),
    "NAVSRC": (0.0, 3.0), "NAVTYPE": (0.0, 3.0), "CDIV": (0.0, 1.0),
    "GSV": (0.0, 1.0), "TOFROM": (0.0, 2.0),
}
_HEADINGS = ("HEAD", "TRACK", "TRACKM", "COURSE", "HEADBUG")


def _seed(values):
    for key, value in values.items():
        if key in _RANGES or key in _HEADINGS:
            lo, hi = _RANGES.get(key, (0.0, 359.9))
            fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        item = fix.db.get_item(key)
        fix.db.set_value(key, value)
        item.bad = item.fail = item.old = False


def pfd_instruments(font_family):
    """The PFD core on a 160 x 100 grid (8 px a unit at 1280 x 800)."""
    common = {"font_family": font_family}
    hsi = dict(common, font_percent=0.05, cdi_enabled=True, gsi_enabled=False,
               heading_bug_enabled=True, track_indicator_enabled=True,
               center_symbol="aircraft", readout_layout="top_panel")
    if direction.get("hsi.bg_opacity") is not None:
        hsi["bg_opacity"] = direction.get("hsi.bg_opacity")
    return [
        {"type": "airspeed_tape", "row": 8, "column": 5,
         "span": {"rows": 62, "columns": 14},
         "options": dict(common, font_percent=0.25)},
        {"type": "altimeter_tape", "row": 8, "column": 136,
         "span": {"rows": 62, "columns": 14},
         "options": dict(common, font_percent=0.24, altitude=True,
                         majorDiv=100, font_scale=1.1)},
        {"type": "vsi_pfd", "row": 14, "column": 151,
         "span": {"rows": 50, "columns": 7},
         "options": dict(common)},
        {"type": "horizontal_situation_indicator", "row": 46, "column": 53,
         "span": {"rows": 54, "columns": 54},
         "options": hsi},
    ]


def engine_instruments(font_family):
    common = {"font_family": font_family}
    arc = lambda key, name, row, col, extra=None: {  # noqa: E731
        "type": "arc_gauge", "row": row, "column": col,
        "span": {"rows": 40, "columns": 50},
        "options": dict(common, dbkey=key, name=name, **(extra or {}))}
    bar = lambda key, name, col: {  # noqa: E731
        "type": "vertical_bar_gauge", "row": 44, "column": col,
        "span": {"rows": 54, "columns": 24},
        "options": dict(common, dbkey=key, name=name)}
    return [
        arc("TACH1", "RPM", 2, 2, {"decimal_places": 0}),
        arc("MAP1", "MAP", 2, 54, {"decimal_places": 1}),
        arc("FUELF1", "FF", 2, 106, {"decimal_places": 1}),
        bar("OILP1", "OIL P", 4),
        bar("OILT1", "OIL T", 30),
        bar("CHT11", "CHT", 56),
        bar("EGT11", "EGT", 82),
        bar("VOLT", "VOLT", 108),
        bar("FUELQ1", "FUEL L", 134),
    ]


def render(surface, out, scene=None, font_family="DejaVu Sans Condensed",
           width=1280, height=800, font_dir=None):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    _load_fonts(font_dir)
    ri._setup_fix()
    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})

    if surface == "pfd":
        _seed(PFD_VALUES)
        instruments = pfd_instruments(font_family)
        rows, cols = 100, 160
    else:
        _define("TACH1", 0, 2800, {"highWarn": 2600, "highAlarm": 2700})
        _define("MAP1", 10, 30, {"highWarn": 29, "highAlarm": 30})
        _define("FUELF1", 0, 16, {"highWarn": 15, "highAlarm": 16})
        _define("OILP1", 0, 100, {"lowAlarm": 25, "lowWarn": 50,
                                   "highWarn": 90, "highAlarm": 95})
        _define("OILT1", 50, 250, {"lowWarn": 100, "highWarn": 230,
                                    "highAlarm": 245})
        _define("CHT11", 100, 500, {"highWarn": 400, "highAlarm": 460})
        _define("EGT11", 800, 1700, {"highWarn": 1600, "highAlarm": 1650})
        _define("VOLT", 10, 16, {"lowAlarm": 11, "lowWarn": 12.5,
                                  "highWarn": 15, "highAlarm": 15.5})
        _define("FUELQ1", 0, 25, {"lowAlarm": 3, "lowWarn": 6})
        _seed(dict(ENGINE_VALUES, FUELQ1=17.5))
        instruments = engine_instruments(font_family)
        rows, cols = 100, 160

    config = {
        "main": {"screenColor": "(0,0,0)", "screenWidth": width,
                 "screenHeight": height, "nodeID": 1},
        "screens": {"TEST": {
            "module": "pyefis.screens.screenbuilder",
            "title": "direction board",
            "layout": {"rows": rows, "columns": cols},
            "instruments": instruments,
        }},
    }
    prefs = direction.preferences()
    from tests.screenshots import gui
    gui.initialize(config, _REPO_ROOT, prefs, fullscreen=False)
    screen = gui.mainWindow.scr.object
    palette = screen.palette()
    if scene:
        pix = QPixmap(scene).scaled(width, height)
        palette.setBrush(screen.backgroundRole(), QBrush(pix))
    else:
        palette.setColor(screen.backgroundRole(),
                         QColor(direction.color("surface.base", "#000000")))
    screen.setPalette(palette)
    screen.setAutoFillBackground(True)
    screen.resize(width, height)
    for _ in range(60):
        app.processEvents()
        time.sleep(0.01)
    if not screen.grab().save(out):
        raise SystemExit(f"could not write {out}")
    gui.mainWindow.close()
    print(f"board: wrote {out} ({direction.NAME or 'today'})")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("surface", choices=("pfd", "engine"))
    p.add_argument("--scene", help="SVS frame to composite the PFD over")
    p.add_argument("--fonts", help="directory of .ttf files to register (B612)")
    p.add_argument("--out", required=True)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=800)
    a = p.parse_args(argv)
    family = direction.get("font.family", "DejaVu Sans Condensed")
    render(a.surface, a.out, scene=a.scene, font_family=family,
           width=a.width, height=a.height, font_dir=a.fonts)


if __name__ == "__main__":
    main()
