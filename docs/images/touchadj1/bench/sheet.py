import sys
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtCore import QRect, Qt
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)
# (file, crop x, y, w, h, caption)
# Run from bench/: python3 sheet.py touch_sheet.png (offscreen Qt is enough).
cells = [
 ("01_hdg_drag.png", 380, 440, 520, 300, "HSI HDG, mid-drag up: the readout beside it"),
 ("02_altsel_outer.png", 760, 0, 520, 300, "ALT SEL, sideways = outer ring (1000 ft)"),
 ("03_vssel_drag.png", 900, 40, 520, 300, "Selected VS on the VSI, mid-drag"),
 ("04_iassel_drag.png", 0, 0, 520, 300, "IAS bug on the tape (IAS fed live): 100 -> 103"),
 ("05_baro_drag.png", 800, 480, 520, 300, "Baro, mid-drag up"),
 ("07_baro_after_hold.png", 800, 480, 520, 300, "Baro after a 1.5 s hold: unchanged, no push"),
 ("12_ap_hdg.png", 1250, 20, 520, 300, "Autopilot HDG box"),
 ("13_ap_vs.png", 1300, 20, 520, 300, "Autopilot VS box"),
 ("14_ap_altsel.png", 1400, 20, 520, 300, "Autopilot ALT SEL box"),
 ("15_nav1crs_drag.png", 1250, 430, 520, 300, "NAV1 CRS, mid-drag"),
 ("16_com1stby_drag.png", 1250, 90, 520, 300, "COM1 standby (fed live): 121.500 -> 121.575"),
 ("17_nav1stby_drag.png", 1250, 430, 520, 300, "NAV1 standby (fed live): 110.50 -> 110.65"),
 ("21_ias_box.png", 1450, 20, 470, 300, "Autopilot IAS box: touch +4, then wheel +2"),
]
cw, ch, cap = 520, 300, 30
cols = 3
rows = (len(cells) + cols - 1) // cols
out = QImage(cols * cw, rows * (ch + cap), QImage.Format.Format_RGB32)
out.fill(QColor(20, 20, 20))
p = QPainter(out)
f = QFont("DejaVu Sans"); f.setPixelSize(18); p.setFont(f)
for i, (fn, x, y, w, h, c) in enumerate(cells):
    img = QImage(fn)
    cx, cy = (i % cols) * cw, (i // cols) * (ch + cap)
    p.drawImage(QRect(cx, cy, w, h), img, QRect(x, y, w, h))
    p.setPen(QColor(255, 255, 255))
    p.drawText(QRect(cx + 6, cy + ch, cw - 12, cap), Qt.AlignmentFlag.AlignVCenter, c)
p.end()
out.save(sys.argv[1])
