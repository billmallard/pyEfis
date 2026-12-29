"""dev | fix | source crops of the same ground patch around ownship."""
import sys, re
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtCore import Qt, QRect
from PyQt6.QtWidgets import QApplication
app = QApplication([])
o, r, cx, cy, w, h, scale = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7]), int(sys.argv[7])
dev, new = QImage(f"dev-{o}-{r}.png"), QImage(f"new-{o}-{r}.png")
crops = [dev.copy(cx - w // 2, cy - h // 2, w, h), new.copy(cx - w // 2, cy - h // 2, w, h)]
labels = ["dev (nearest, 1024 px window)", "fix (screen-res window, smooth)"]
if o == "north_up":
    src = QImage(f"src-{o}-{r}.png")
    # source is centred on the view centre at the tile pitch; screen mpp / pitch scales it
    m = re.search(r"", "")
    f = float(sys.argv[8])               # screen px per source px
    sw, sh = int(w / f), int(h / f)
    scx, scy = src.width() // 2 + int((cx - dev.width() / 2) / f), src.height() // 2 + int((cy - dev.height() / 2) / f)
    crops.append(src.copy(scx - sw // 2, scy - sh // 2, sw, sh).scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))
    labels.append("source tile, nearest-scaled to the same patch")
out = QImage(len(crops) * w * scale + (len(crops) - 1) * 8, h * scale + 28, QImage.Format.Format_RGB32); out.fill(QColor(40, 40, 40))
p = QPainter(out); p.setPen(QColor(255, 255, 255)); p.setFont(QFont("DejaVu Sans", 13))
for i, (c, lab) in enumerate(zip(crops, labels)):
    x = i * (w * scale + 8)
    p.drawImage(QRect(x, 28, w * scale, h * scale), c)
    p.drawText(x + 4, 20, lab)
p.end(); out.save(f"../strips/{o}-{r}.png"); print(f"strips/{o}-{r}.png", out.width(), out.height())
