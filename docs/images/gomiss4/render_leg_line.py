#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""GOMISS4 (pyEfis#1157): the real leg_line widget, drawn by its own
paintEvent, for each moment of GOMISS1's KTRI RNAV 09 missed and each flag
state, at the Beelink PFD's strip size (691 x 39: 72 of 200 columns at
1920 px, 4 of 110 rows at 1080 px) and at a narrow 400 px, in the bundled
B612 font. Writes leg_line_sheet.png (1:1) and leg_line_sheet_2x.png
(nearest-neighbour 2x).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src LEG_FIX_PORT=3700 \
        python3 docs/images/gomiss4/render_leg_line.py docs/images/gomiss4

pyavtools waits for a fix-gateway to answer on LEG_FIX_PORT (default 3490)
before it lets keys be defined. Every key is defined and set locally; the
script writes nothing to the gateway.
"""
import os
import sys

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from pyavtools import fix
from pyefis.flightplan import fixbridge, vocab

ROUTE = [("ZUNAK", "IF", 0.0, "", ""), ("VEXOX", "TF", 0.0, "", ""),
         ("RW09", "TF", 0.0, "", ""), ("", "CA", 96.0, "+2000", ""),
         ("BOYVA", "DF", 0.0, "+4600", "R"), ("BOYVA", "HM", 276.0, "", "R")]
STRS = {"WPNAME", "WPFROM", "WPNEXT", "FPLPHASE", "FPLTURN"}
BOOLS = {"FPLINTEG", "FPLALERT"}
FLOATS = {"CDISCALE", "FPLCRS", "FPLXTK", "FPLCDI", "FPLFRLAT", "FPLFRLON",
          "WPLAT", "WPLON", "WPDIS", "FPLREMDIS", "FPLSEGREM"}
# caption, engine keys, flags to set (key, flag)
MOMENTS = [
    ("On final, before the MAP", dict(FPLSTATE=1, FPLACTLEG=3), []),
    ("At the MAP, suspended", dict(FPLSTATE=3, FPLACTLEG=3, FPLSUSPMAP=1, FPLCRS=96.0), []),
    ("Fly the missed from below 2,000 ft", dict(FPLSTATE=1, FPLACTLEG=4), []),
    ("Flying the right turn (m1)", dict(FPLSTATE=1, FPLACTLEG=5, FPLTURN="R"), []),
    ("The turn done", dict(FPLSTATE=1, FPLACTLEG=5, FPLTURN=""), []),
    ("In the hold", dict(FPLSTATE=1, FPLACTLEG=6), []),
    ("Direct-To VEXOX", dict(FPLSTATE=2, FPLACTLEG=2, WPNAME="VEXOX"), []),
    ("A slot it reads is bad (grey)", dict(FPLSTATE=1, FPLACTLEG=4), [("FPL5ID", "bad")]),
    ("FPLACTLEG failed (red XXX)", dict(FPLSTATE=1, FPLACTLEG=4), [("FPLACTLEG", "fail")]),
]
WIDTHS = (691, 400)
H = 39


def define():
    port = os.environ.get("LEG_FIX_PORT", "3490")
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": port}})
    keys = [(k, d) for k, d, _ in fixbridge.route_key_specs()]
    for k in fixbridge.ENGINE_OUTPUT_KEYS + ("FPLSUSPMAP", "FPLLDSEQ", "FPLTURN"):
        keys.append((k, "str" if k in STRS else "bool" if k in BOOLS
                     else "float" if k in FLOATS else "int"))
    for key, dtype in keys:
        lo, hi = (None, None) if dtype in ("str", "bool") else (-1e9, 1e9)
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
    for n, (ident, pt, crs, alt, turn) in enumerate(ROUTE, 1):
        for name, value in (("ID", ident), ("PT", pt), ("CRS", crs), ("ALT", alt),
                            ("TURN", turn)):
            fix.db.set_value("FPL%d%s" % (n, name), value)
    fix.db.set_value("FPLCOUNT", len(ROUTE))
    for k, (kind, first, last) in enumerate((("approach", 1, 3), ("missed", 4, 6)), 1):
        for name, value in (("KIND", vocab.SEGMENT_KINDS.index(kind)), ("ID", "R09"),
                            ("FIRST", first), ("LAST", last)):
            fix.db.set_value("FPLS%d%s" % (k, name), value)
    fix.db.set_value("FPLSEGCNT", 2)
    fix.db.set_value("FPLSEQ", 41)
    fix.db.set_value("FPLLDSEQ", 41)


def clean():
    for key, _, _ in fixbridge.route_key_specs():
        it = fix.db.get_item(key)
        it.old = it.bad = it.fail = False
    for key in fixbridge.ENGINE_OUTPUT_KEYS + ("FPLSUSPMAP", "FPLLDSEQ", "FPLTURN"):
        it = fix.db.get_item(key)
        it.old = it.bad = it.fail = False


def main(out):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fonts = os.path.join(os.path.dirname(__file__), "..", "..", "..", "src", "pyefis", "fonts")
    for f in ("B612-Regular.ttf", "B612-Bold.ttf"):
        QFontDatabase.addApplicationFont(os.path.join(fonts, f))
    define()
    from pyefis.instruments.leg_line import LegLine
    widget = LegLine(font_family="B612")
    cap_w, pad = 300, 6
    sheet = QImage(cap_w + sum(WIDTHS) + pad * 3, (H + pad) * (len(MOMENTS) + 1) + pad,
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor("#303030"))
    p = QPainter(sheet)
    p.setPen(QColor("#ffffff"))
    font = QFont("B612")
    font.setPixelSize(14)
    p.setFont(font)
    x = cap_w + pad
    for w in WIDTHS:
        p.drawText(QRectF(x, pad, w, H), Qt.AlignmentFlag.AlignVCenter, "%d x %d px" % (w, H))
        x += w + pad
    for row, (caption, engine, flags) in enumerate(MOMENTS, 1):
        clean()
        for key in ("FPLSUSPMAP", "FPLCRS"):
            fix.db.set_value(key, 0)
        fix.db.set_value("FPLTURN", "")
        fix.db.set_value("WPNAME", "")
        for key, value in engine.items():
            fix.db.set_value(key, value)
        for key, flag in flags:
            setattr(fix.db.get_item(key), flag, True)
        y = pad + row * (H + pad)
        p.drawText(QRectF(pad, y, cap_w - pad, H), Qt.AlignmentFlag.AlignVCenter, caption)
        x = cap_w + pad
        for w in WIDTHS:
            widget.resize(w, H)
            img = QImage(w, H, QImage.Format.Format_RGB32)
            widget.render(img)
            p.drawImage(x, y, img)
            x += w + pad
    p.end()
    sheet.save(os.path.join(out, "leg_line_sheet.png"))
    sheet.scaled(sheet.width() * 2, sheet.height() * 2,
                 transformMode=Qt.TransformationMode.FastTransformation).save(
        os.path.join(out, "leg_line_sheet_2x.png"))
    print("wrote", out, flush=True)
    os._exit(0)  # pyavtools' client threads would hold the process open


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
