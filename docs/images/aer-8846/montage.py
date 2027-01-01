"""Side-by-side strips: before | after one line | detail on line 2."""
import sys
from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QColor, QFont
app = QGuiApplication(sys.argv)
for scene in ["miscompare", "limit", "mistrack", "all3"]:
    ims = [QImage(f"out/{t}-{scene}.png") for t in ("before", "after", "twoline")]
    W = sum(i.width() for i in ims) + 40
    H = ims[0].height() + 46
    out = QImage(W, H, QImage.Format.Format_RGB32)
    out.fill(QColor("#404040"))
    p = QPainter(out)
    f = QFont("DejaVu Sans")
    f.setPixelSize(22)
    p.setFont(f)
    p.setPen(QColor("white"))
    x = 10
    for lab, i in zip(("before (dev)", "after: one line (this PR)",
                       "alternative: detail on line 2"), ims):
        p.drawText(x, 28, lab)
        p.drawImage(x, 36, i)
        x += i.width() + 10
    p.end()
    out.save(f"out/compare-{scene}.png")
