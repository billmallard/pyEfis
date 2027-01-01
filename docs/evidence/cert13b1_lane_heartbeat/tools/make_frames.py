"""Throwaway (CERT13b1, AER-8752): three candidate looks for the "PFD 1 LOST"
advisory, composited over a live Pi 5 scanout grab.  Look B is pyEfis's own
LinkMonitorOffCue widget (the FREEZE MONITOR OFF cue) with new text; A and C
are drawn here with pyEfis's CAS caution colour.  Nothing here is pyEfis code.
Usage: python make_frames.py <backdrop.png> <outdir>"""
import sys
from PyQt6.QtCore import Qt, QRectF, QPoint
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QRegion
from PyQt6.QtWidgets import QApplication, QLabel, QWidget
app = QApplication(sys.argv)
from pyefis import fix_watchdog
from pyefis.instruments import tile

AMBER = QColor(tile.DEFAULT_COLORS[tile.CAUTION])
TEXT = "PFD 1 LOST"

def window(backdrop):
    w = QWidget(); w.resize(backdrop.width(), backdrop.height())
    lab = QLabel(w); lab.setPixmap(backdrop); lab.setGeometry(0, 0, backdrop.width(), backdrop.height())
    return w

def save(w, path):
    img = QImage(w.size(), QImage.Format.Format_RGB32); img.fill(QColor(0, 0, 0))
    p = QPainter(img); w.render(p, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren); p.end()
    img.save(path)

class Box(QWidget):
    def __init__(self, parent, rect, draw):
        super().__init__(parent); self.setGeometry(*rect); self.draw = draw
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); self.draw(self, p)

def cas_line(self, p):
    # A: one caution line at the top of a CAS-style list, amber on black.
    r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
    p.fillRect(r, QColor(0, 0, 0, 220)); p.setPen(QPen(QColor("#aaaaaa"), 1)); p.drawRect(r)
    f = QFont("DejaVu Sans Condensed"); f.setPixelSize(int(self.height() * 0.62)); f.setBold(True)
    p.setFont(f); p.setPen(AMBER)
    p.drawText(r.adjusted(12, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, TEXT)

def inverse_flag(self, p):
    # C: amber-filled flag, black text, larger; flashes until acknowledged.
    r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
    p.setPen(QPen(QColor(0, 0, 0), 2)); p.setBrush(AMBER); p.drawRoundedRect(r, 4, 4)
    f = QFont("DejaVu Sans Condensed"); f.setPixelSize(int(self.height() * 0.62)); f.setBold(True)
    p.setFont(f); p.setPen(QColor(0, 0, 0)); p.drawText(r, Qt.AlignmentFlag.AlignCenter, TEXT)

bd = QPixmap(sys.argv[1]); out = sys.argv[2]
W, H = bd.width(), bd.height()
w = window(bd); save(w, out + "/look0_none.png")
# A: CAS line, top of the right-hand pane (where a CAS list sits on an MFD).
w = window(bd); bh = max(22, int(H * 0.04))
Box(w, (int(W * 0.66), int(H * 0.06), int(W * 0.17), bh), cas_line); save(w, out + "/lookA_cas_line.png")
# B: the FREEZE MONITOR OFF cue widget itself, text changed (steady).
w = window(bd); c = fix_watchdog.LinkMonitorOffCue(w, "lane", text=TEXT, row=0); c.show(); save(w, out + "/lookB_banner.png")
# C: inverse amber flag over the attitude, about 1.5x B's height.
w = window(bd); bh = int(max(22, int(H * 0.05)) * 1.5); bw = int(bh * 6.2)
Box(w, (int((W * 0.5 - bw) / 2) + int(W * 0.0), int(H * 0.16), bw, bh), inverse_flag); save(w, out + "/lookC_inverse_flag.png")
