"""Crop the trim region (x 0-360, y 680-1060) out of each bench frame and lay
them side by side with the bus values the grab logged at that moment."""
import sys, os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtCore import QRectF, Qt, QPoint
app = QApplication(sys.argv)
shots, out = sys.argv[1], sys.argv[2]
frames = [l.split()[1:] for l in open(os.path.join(shots, "log.txt"))]
pairs = [w.split("=", 1) for w in sys.argv[3].split(",")]
want = [a for a, _ in pairs]; label = dict(pairs)
vals = {f[0]: [x.split(";") for x in f[1:]] for f in frames}
CROP = (0, 680, 360, 380)
gap, caph = 8, 64
img = QImage(len(want) * (CROP[2] + gap), CROP[3] + caph, QImage.Format.Format_RGB32)
img.fill(QColor(0, 0, 0))
p = QPainter(img); f = QFont("DejaVu Sans"); f.setPixelSize(13); p.setFont(f)
for i, name in enumerate(want):
    src = QImage(os.path.join(shots, name + ".png")).copy(*CROP)
    x = i * (CROP[2] + gap)
    p.drawImage(QPoint(x, 0), src)
    txt = label[name] + "\n" + "  ".join(
        "%s %s%s" % (k[2:], round(float(v), 1), " old" if fl[1] == "1" else "") for k, v, fl in vals[name])
    p.setPen(QColor(230, 230, 230))
    p.drawText(QRectF(x, CROP[3] + 4, CROP[2], caph - 4), Qt.AlignmentFlag.AlignHCenter, txt)
p.end(); img.save(out); print(img.width(), img.height())
