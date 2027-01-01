#!/usr/bin/env python3
"""AER-8474: render Data Status offscreen with the bench's status.json plus
two VFR chart region packs, with and without the panel-change banner, on the
dark fill the screen sits on. Touches no live file.
Run from ~/pyEfis: PYTHONPATH=src .venv/bin/python ds_render.py OUTDIR"""
import json, os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtGui import QImage, QPainter, QColor, QRegion
from PyQt6.QtCore import QPoint
app = QApplication([])
from pyefis.instruments import data_status as ds
d0 = json.load(open(os.path.expanduser("~/.makerplane/pyefis/status.json")))
charts = [{"id": "charts-" + r, "name": "Charts", "kind": "charts", "regions": [r],
           "cycle": "261029", "expires": "2026-12-24", "status": "current",
           "severity": "none", "detail": "261029 to 2026-12-24"}
          for r in ("us-central", "us-west")]
for banner in (False, True):
    d = dict(d0) if banner else {k: v for k, v in d0.items() if k != "panel_change"}
    d["packs"] = d0["packs"] + charts
    fd, p = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(d))
    for w_, h_ in ((800, 480), (1920, 1080)):
        w = ds.DataStatus(status_path=p)
        w.resize(w_, h_); w.show(); app.processEvents()
        img = QImage(w_, h_, QImage.Format.Format_RGB32)
        img.fill(QColor(11, 16, 21))
        pa = QPainter(img)
        w.render(pa, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        pa.end()
        img.save(os.path.join(sys.argv[1], "ds_%s_%dx%d.png" % (
            "banner" if banner else "nobanner", w_, h_)))
        print(banner, w_, h_, "list", w._pack_span, "buttons", w.btn_continue.y())
