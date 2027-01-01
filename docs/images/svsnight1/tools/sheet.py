import sys
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtWidgets import QApplication
app=QApplication(sys.argv)
src, out = sys.argv[1], sys.argv[2]
cols=["100","50","10"]; rows=["day","night"]
W,H=400,240; pad=24
sheet=QImage(W*3, (H+pad)*2, QImage.Format.Format_RGB32); sheet.fill(QColor(30,30,30))
p=QPainter(sheet); p.setPen(QColor(230,230,230)); p.setFont(QFont("DejaVu Sans",11))
for r,pal in enumerate(rows):
    for c,d in enumerate(cols):
        im=QImage(f"{src}/{pal}_dim{d}.png").scaled(W,H)
        y=r*(H+pad)
        p.drawText(c*W+6, y+17, f"{pal}  DIM {d}")
        p.drawImage(c*W, y+pad, im)
p.end(); sheet.save(out)
