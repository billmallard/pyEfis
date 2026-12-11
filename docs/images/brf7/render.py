"""Render the BRF7 (#788) evidence strip: horizontal and vertical bar
gauges (text hidden) on a -50..50 range whose only limit is a low alarm of 0, value -10.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/images/brf7/render.py OUT.png
"""
import os
import sys

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase, QImage, QPainter, QColor
from PyQt6.QtCore import Qt

app = QApplication([])
for d in filter(None, [os.environ.get("FONT_DIR")]):
    for f in os.listdir(d):
        QFontDatabase.addApplicationFont(os.path.join(d, f))

import pyavtools.fix as fix
from pyefis.instruments import gauges

fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
fix.db.define_item("OILP", "Oil pressure", "float", -50, 50, "psi", 50000,
                   "Min,Max,highWarn,highAlarm,lowWarn,lowAlarm")
item = fix.db.get_item("OILP")
item.set_aux_value("Min", -50)
item.set_aux_value("Max", 50)
item.set_aux_value("lowAlarm", 0)
item.bad = item.fail = item.old = False
fix.db.set_value("OILP", -10)

out = QImage(420, 240, QImage.Format.Format_RGB32)
out.fill(QColor("black"))
p = QPainter(out)
# The arc always paints its value text, which with no fonts here covers its
# band; the arc is pinned by test_arc_draws_a_band_at_a_zero_limit instead.
for x, (cls, size) in zip((0, 320), ((gauges.HorizontalBar, (300, 200)),
                                     (gauges.VerticalBar, (100, 240)))):
    w = cls()
    # Text off: this sandbox has no fonts, and the evidence is the band.
    # The value colour is pinned by tests/instruments/gauges/test_zero_limit.py.
    w.show_name = w.show_units = w.show_value = False
    w.setDbkey("OILP")
    w.setupGauge()
    w.resize(*size)
    w.show()
    app.processEvents()
    w.resizeEvent(None)
    p.drawImage(x, 20 if size[1] == 200 else 0, w.grab().toImage())
p.end()
out.save(sys.argv[1])
os._exit(0)  # the FIX client thread would otherwise keep the process alive
