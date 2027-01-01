"""Render the CAS window at the Beelink managed screen's CAS-tab pane size
(662 x 665, lines: 5, font_percent 1) with the bench's fonts.
usage: render.py <out.png> <slot>...   (slots as CASMSGn: LEVEL|ACK|ID|TEXT|DETAIL)"""
import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage
app = QApplication(sys.argv)
from pyefis.instruments import cas
from pyefis.instruments.cas import model as cm


class Model:
    list_ok = True

    def __init__(self, msgs):
        self.msgs = msgs

    def poll(self):
        pass

    def messages(self):
        return self.msgs

    def count(self):
        return len(self.msgs)

    def unacked(self):
        return False

    def top_level(self):
        return max(m.level for m in self.msgs) if self.msgs else 0


class Polled:
    def __init__(self, m):
        self.model = m

    def poll(self):
        return self.model


msgs = []
for slot in sys.argv[2:]:
    lvl, ack, ident, text, detail = slot.split("|")
    msgs.append(cm.Message(int(lvl), True, ident, text, detail))
w = cas.CASWindow(model=Polled(Model(msgs)), clock=lambda: 2000.1,
                  font_percent=1)
w.lines = 5
w.resize(662, 665)
# Onto black, as the pane is on the managed screen (grab() would show the
# default palette where the window draws nothing).
out = QImage(662, 665, QImage.Format.Format_RGB32)
out.fill(0)
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QRegion
from PyQt6.QtWidgets import QWidget
w.render(out, QPoint(0, 0), QRegion(),
         QWidget.RenderFlag.DrawChildren)
out.save(sys.argv[1])
print("saved", sys.argv[1], [m.line for m in msgs])
