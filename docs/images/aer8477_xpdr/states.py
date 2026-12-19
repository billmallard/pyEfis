"""AER-8477 (XPDR3): the xpdr instrument in the states the PR names, one
400x240 cell each, into one sheet. The real widget over render_instrument's
mock FIX db, seeded with the registry preview, offscreen.

    IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \\
      python docs/images/aer8477_xpdr/states.py . docs/images/aer8477_xpdr/states.png
"""
import os
import sys

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/src"]
from tools import render_instrument as ri  # noqa: E402
from PyQt6.QtCore import QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
ri._load_fonts()
font_dir = os.environ.get("IFLAG_FONT_DIR")
for f in sorted(os.listdir(font_dir)) if font_dir else ():
    if f.lower().endswith(".ttf"):
        QFontDatabase.addApplicationFont(os.path.join(font_dir, f))
QFont.insertSubstitution("DejaVu Sans Condensed", "DejaVu Sans")
ri._setup_fix()
from pyavtools import fix  # noqa: E402
from pyefis.instruments.radio.xpdr import Transponder  # noqa: E402

W, H = 400, 240


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def fresh():
    ri._demo_xpdr("xpdr")


def item(key):
    return fix.db.get_item(key)


def make():
    w = Transponder(None)
    w._clock = Clock()
    w.resize(W, H)
    return w


def s_report(w):
    pass


def s_bench(w):
    # The X-Plane bench: nothing writes XPDRALT or XPDRADSB, so they go old.
    item("XPDRALT").old = True
    item("XPDRADSB").old = True
    item("XPDRFLTID").value = ""


def s_pending(w):
    w.keypad_open = True
    w.entry.last = w._clock()
    for d in (7, 7):
        w.entry.type_digit(d, w._clock())


def s_sent(w):
    w.entry.type_digit(4, 0)
    w.entry.type_digit(5, 0)
    w.entry.type_digit(2, 0)
    w.entry.type_digit(1, w._clock())   # sent, not yet reported


def s_knob(w):
    w.focused = True
    w.entry.knob(w._clock(), "1200", inner=1, outer=0)
    w.entry.knob(w._clock(), "1200", inner=0, outer=1)
    w.entry.knob(w._clock(), "1200", inner=1, outer=0)


def special(code, series):
    def s(w):
        item("XPDRCODE").value = code
        item("XPDRSPECIAL").value = series
    return s


def s_ident_stby(w):
    item("XPDRIDENT").value = True
    item("XPDRMODE").value = 1
    item("XPDRREPLY").value = False


STATES = [
    ("report (1200, ALT)", s_report),
    ("X-Plane bench: no XPDRALT/ADSB", s_bench),
    ("keypad, pending 77--", s_pending),
    ("4521 sent, not yet reported", s_sent),
    ("knob: 2300, cursor digit 2", s_knob),
    ("IDENT lit, STBY reported", s_ident_stby),
    ("7700, XPDRSPECIAL 3", special(7700, 3)),
    ("7500, XPDRSPECIAL 1", special(7500, 1)),
    ("7777, XPDRSPECIAL 4", special(7777, 4)),
]

label_h, gap, cols = 22, 6, 3
rows = (len(STATES) + cols - 1) // cols
sheet = QImage(cols * (W + gap) + gap, rows * (H + label_h + gap) + gap,
               QImage.Format.Format_RGB32)
sheet.fill(QColor("#3a3f47"))
p = QPainter(sheet)
font = QFont("DejaVu Sans")
font.setPixelSize(14)
for i, (label, setup) in enumerate(STATES):
    fresh()
    w = make()
    setup(w)
    img = w.grab().toImage()
    x = gap + (i % cols) * (W + gap)
    y = gap + (i // cols) * (H + label_h + gap)
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRect(x, y, W, label_h), Qt.AlignmentFlag.AlignCenter, label)
    p.drawImage(x, y + label_h, img)
    w.deleteLater()
p.end()
sheet.save(sys.argv[2])
print("wrote", sys.argv[2])
