"""Each state of the trim style, on black, at the bench layout's sizes
(pitch 96x353, roll/yaw 250x98: 10x36 and 26x10 cells of a 1920x1080, 200x110 grid)."""
import sys
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtCore import QPoint, QRectF, Qt
app = QApplication(sys.argv)
from pyefis.instruments import gauges
def make(cls, size, value, band=None, flag=None, labels=("UP", "DN"), name="TRIM"):
    w = cls(min_size=False); w.name = name; w.show_value = False; w.show_units = False
    w.bar_style = "trim"; w.high_label, w.low_label = labels
    w.lowRange, w.highRange = -100, 100
    w.setAuxData({"takeoffLow": band[0], "takeoffHigh": band[1]} if band else {})
    if flag: setattr(w, flag, True)
    w.setColors(); w.setValue(value)
    w.resize(*size); w.resizeEvent(None)
    return w
P, H = (96, 353), (250, 98)
cols = [("neutral", make(gauges.VerticalBar, P, 0)),
        ("+40 nose up", make(gauges.VerticalBar, P, 40)),
        ("-60 nose down", make(gauges.VerticalBar, P, -60)),
        ("+20, takeoff\n10 to 35 set", make(gauges.VerticalBar, P, 20, (10, 35))),
        ("bad (suspect)", make(gauges.VerticalBar, P, 20, (10, 35), "bad")),
        ("old", make(gauges.VerticalBar, P, 20, (10, 35), "old")),
        ("failed", make(gauges.VerticalBar, P, 20, (10, 35), "fail"))]
rows = [("roll +50 (R wing down)", make(gauges.HorizontalBar, H, 50, labels=("R", "L"), name="ROLL")),
        ("yaw -30 (nose left)", make(gauges.HorizontalBar, H, -30, labels=("R", "L"), name="YAW")),
        ("roll old", make(gauges.HorizontalBar, H, 0, flag="old", labels=("R", "L"), name="ROLL"))]
gap = 24
W = len(cols) * (P[0] + gap) + gap
img = QImage(W, P[1] + 60 + len(rows) * 0 + H[1] + 70, QImage.Format.Format_RGB32)
img.fill(QColor(0, 0, 0))
p = QPainter(img)
cap = QFont("DejaVu Sans"); cap.setPixelSize(12); 
x = gap
for text, w in cols:
    w.render(p, QPoint(x, 10), flags=QWidget.RenderFlag.DrawChildren)
    p.setPen(QColor(200, 200, 200)); p.setFont(cap)
    p.drawText(QRectF(x - gap / 2, P[1] + 14, P[0] + gap, 40), Qt.AlignmentFlag.AlignHCenter, text)
    x += P[0] + gap
y = P[1] + 60; x = gap
for text, w in rows:
    w.render(p, QPoint(x, y), flags=QWidget.RenderFlag.DrawChildren)
    p.drawText(QRectF(x, y + H[1] + 4, H[0], 20), Qt.AlignmentFlag.AlignHCenter, text)
    x += H[0] + gap
p.end()
img.save(sys.argv[1])
print(img.width(), img.height())
