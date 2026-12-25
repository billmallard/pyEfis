"""IFLAG10 evidence: a toggle button in its normal states and with its own
key old or failed. Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 docs/images/aer8927_iflag10/render.py

Writes button_states.png beside this file (each frame 1:1, 120x80 px, the
size of a stock side-bar button, on black).
"""
import os
import sys
from unittest import mock

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

# The tests' in-memory gateway stand-in, so no fix server is needed.
import tests.mock_db.client
import tests.mock_db.scheduler
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
import pyavtools.fix as fix

app = QApplication(sys.argv)
fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
fix.db.define_item("TSBTN11", "Touch Button 1", "bool", None, None, "", 0, "")

import pyefis.hmi as hmi
from pyefis.instruments import button

hmi.initialize({})
W, H = 120, 80
CONFIG = {
    "type": "toggle", "text": "AP\nHDG", "dbkey": "TSBTN{id}1",
    # The stock AP and EGT toggles go green when on.
    "conditions": [
        {"when": "DBKEY eq true", "actions": [{"set bg color": "green"}]},
        {"when": "DBKEY eq false", "actions": [{"set bg color": "lightgray"}]},
    ],
}
STATES = [
    ("off", dict(value=False)),
    ("on", dict(value=True)),
    ("on, then old", dict(value=True, old=True)),
    ("on, then fail", dict(value=True, fail=True)),
]


def frame(state):
    item = fix.db.get_item("TSBTN11")
    item.old = item.fail = item.bad = False
    item.value = False
    parent = QWidget()
    parent.screenName = "TEST"
    parent.parent = mock.Mock()
    parent.parent.nodeID = 1
    parent.resize(W, H)
    widget = button.Button(parent, config=dict(CONFIG))
    widget.resize(W, H)
    parent.show()
    item.value = state["value"]
    for flag in ("old", "fail"):
        if state.get(flag):
            setattr(item, flag, True)
    app.processEvents()
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(0)
    parent.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    parent.deleteLater()
    return img


pad, label_h = 12, 22
sheet = QImage(len(STATES) * (W + pad) + pad, H + label_h + 2 * pad,
               QImage.Format.Format_RGB32)
sheet.fill(QColor("black"))
p = QPainter(sheet)
p.setPen(QColor("white"))
p.setFont(QFont("DejaVu Sans", 9))
for n, (name, state) in enumerate(STATES):
    x = pad + n * (W + pad)
    p.drawImage(x, pad, frame(state))
    p.drawText(x, pad + H + 4, W, label_h, Qt.AlignmentFlag.AlignHCenter, name)
p.end()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "button_states.png")
sheet.save(out)
print(out)
