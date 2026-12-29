"""GOMISS1: the FPL page's MAP strip at its real geometry, after the Design
review (AER-9397), whose script this is with the final rows. Originally:
the MAP strip at its real geometry
(flight_plan/__init__.py:4888-4908 on dev: 649 px page, banner 72 px, text
box w*0.5-8, words at banner_h*0.34 px). DejaVu Sans stands in for the
page's DejaVu Sans Condensed, so a line that fits here fits on the page.

    QT_QPA_PLATFORM=offscreen python3 strip_real.py <DejaVuSans.ttf> OUTDIR
"""
import os
import sys
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter, QPen, QBrush
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)
fid = QFontDatabase.addApplicationFont(sys.argv[1])
FAM = QFontDatabase.applicationFontFamilies(fid)[0]
W, BH = 649, 72
CAP = 22
ROWS = [
 ("Today", "SUSP AT MAP", None, "Fly the missed", "#ffaa00"),
 ("Options 1 and 3, KTRI RNAV 09: the press turns the airplane at once", "MAP: STRAIGHT AHEAD 096\u00b0", "Fly the missed: right turn to BOYVA", "Fly the missed", "#ffaa00"),
 ("Options 1 and 3, KTRI RNAV 05: a straight missed", "MAP: STRAIGHT AHEAD 050\u00b0", "Fly the missed: straight to BUYBA", "Fly the missed", "#ffaa00"),
 ("Option 2, KTRI RNAV 09: the turn and the altitude, in one line", "MAP: STRAIGHT AHEAD 096\u00b0", "Fly the missed: right turn, ALT SEL 4600", "Fly the missed", "#ffaa00"),
]
H = len(ROWS) * (BH + CAP + 8) + 8
img = QImage(W, H, QImage.Format.Format_RGB32); img.fill(QColor("#000000"))
p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
y = 4
box_w = W * 0.5 - 8
for cap, l1, l2, btn, col in ROWS:
    f = QFont(FAM); f.setPixelSize(13); p.setFont(f); p.setPen(QPen(QColor("#a0a0a0")))
    p.drawText(QRectF(4, y, W, CAP), Qt.AlignmentFlag.AlignVCenter, cap)
    y += CAP
    top = y
    p.setBrush(QBrush(QColor("#302000"))); p.setPen(QPen(QColor(col), 2)); p.drawRect(QRectF(1, top, W - 2, BH - 1))
    f1 = QFont(FAM); f1.setPixelSize(int(BH * 0.34) if not l2 else int(BH * 0.28))
    f2 = QFont(FAM); f2.setPixelSize(int(BH * 0.22))
    over = []
    if l2:
        p.setFont(f1); p.drawText(QRectF(8, top + 4, box_w, BH * 0.5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, l1)
        over.append(QFontMetrics(f1).horizontalAdvance(l1) > box_w)
        p.setFont(f2); p.setPen(QPen(QColor("#ffffff"))); p.drawText(QRectF(8, top + BH * 0.5, box_w, BH * 0.45), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, l2)
        over.append(QFontMetrics(f2).horizontalAdvance(l2) > box_w)
    else:
        p.setFont(f1); p.drawText(QRectF(8, top, box_w, BH), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, l1)
    b = QRectF(W * 0.5, top + BH * 0.12, W * 0.5 - 6, BH * 0.76)
    p.setBrush(QBrush(QColor(col))); p.setPen(QPen(QColor(col))); p.drawRect(b)
    p.setPen(QPen(QColor("#000000"))); p.setFont(QFont(FAM, -1)); fb = QFont(FAM); fb.setPixelSize(int(BH * 0.34)); p.setFont(fb)
    p.drawText(b, Qt.AlignmentFlag.AlignCenter, btn)
    print(cap, "overflow" if any(over) else "fits", [QFontMetrics(f1).horizontalAdvance(l1), QFontMetrics(f2).horizontalAdvance(l2 or "")], "box", round(box_w))
    y += BH + 8
p.end()
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
img.save(os.path.join(OUT, "strip_real.png"))
img.scaled(W * 2, H * 2, transformMode=Qt.TransformationMode.FastTransformation).save(os.path.join(OUT, "strip_real_2x.png"))
