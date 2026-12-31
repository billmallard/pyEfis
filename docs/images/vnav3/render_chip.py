"""Render the nav_status chip for VNAV3's moments: the approach service level
beside or in place of the phase. Usage (pyavtools waits for a fix-gateway to
answer on CHIP_FIX_PORT; keys are defined and set locally):

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src CHIP_FIX_PORT=<port> \\
        python3 docs/images/vnav3/render_chip.py docs/images/vnav3
"""
import os
import sys

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PyQt6.QtWidgets import QApplication

import pyavtools.fix as fix

KEYS = {"FPLSTATE": "int", "FPLPHASE": "str", "WPFROM": "str", "WPNAME": "str",
        "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLAPRTYPE": "str",
        "FPLDBCYC": "str", "FPLTURN": "str", "FPLSUSPMAP": "int",
        "FPLAPRLVL": "str", "FPLAPR": "int", "FPLVFLGC": "int"}
BASE = dict(FPLSTATE=1, WPFROM="VEXOX", WPNAME="RW09", WPNEXT="", WPDIS=3.2,
            WPETE=115, FPLAPRTYPE="RNAV", FPLDBCYC="2701", FPLTURN="",
            FPLSUSPMAP=0, FPLVFLGC=0)
MOMENTS = [
    ("LPV armed", dict(FPLAPR=1, FPLPHASE="TERM", FPLAPRLVL="LPV")),
    ("LPV active", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="LPV")),
    ("LNAV/VNAV active", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="LNAV/VNAV")),
    ("LNAV+V active (advisory)", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="LNAV+V")),
    ("LPV held, vertical flag", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="LPV", FPLVFLGC=4)),
    ("LPV held, lateral integrity lost", dict(FPLAPR=1, FPLPHASE="LOI", FPLAPRLVL="LPV", FPLVFLGC=2)),
    ("LNAV: no vertical data", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="LNAV")),
    ("Older gateway (no FPLAPRLVL)", dict(FPLAPR=2, FPLPHASE="LNAV", FPLAPRLVL="")),
]
W, H = 900, 40


def main(out):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fonts = os.path.join(os.path.dirname(__file__), "..", "..", "..", "src", "pyefis", "fonts")
    for f in ("B612-Regular.ttf", "B612-Bold.ttf"):
        QFontDatabase.addApplicationFont(os.path.join(fonts, f))
    fix.initialize({"main": {"FixServer": "localhost",
                             "FixPort": os.environ.get("CHIP_FIX_PORT", "3490")}})
    for key, dtype in KEYS.items():
        lo, hi = (None, None) if dtype == "str" else (-1e9, 1e9)
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
    from pyefis.instruments.nav_status import NavStatus
    chip = NavStatus(font_family="B612")
    chip.resize(W, H)
    cap, pad = 320, 6
    sheet = QImage(cap + W + 2 * pad, (H + pad) * len(MOMENTS) + pad, QImage.Format.Format_RGB32)
    sheet.fill(QColor("#303030"))
    p = QPainter(sheet)
    p.setPen(QColor("#ffffff"))
    font = QFont("B612")
    font.setPixelSize(15)
    p.setFont(font)
    for row, (caption, values) in enumerate(MOMENTS):
        for key, value in dict(BASE, **values).items():
            fix.db.set_value(key, value)
            item = fix.db.get_item(key)
            item.old = item.bad = item.fail = False
        y = pad + row * (H + pad)
        p.drawText(QRectF(pad, y, cap - pad, H), Qt.AlignmentFlag.AlignVCenter, caption)
        img = QImage(W, H, QImage.Format.Format_RGB32)
        chip.render(img)
        p.drawImage(cap + pad, y, img)
    p.end()
    sheet.save(os.path.join(out, "vnav3_chip_sheet.png"))
    big = sheet.scaled(sheet.width() * 2, sheet.height() * 2,
                       transformMode=Qt.TransformationMode.FastTransformation)
    big.save(os.path.join(out, "vnav3_chip_sheet_2x.png"))
    print("saved", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1])
