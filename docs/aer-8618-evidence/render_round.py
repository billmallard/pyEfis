#!/usr/bin/env python3
"""Render the three round faces (RND1a) offscreen, the way pyefis.main loads
them, and write each with the 480 px circular mask the panel's bezel makes.

    QT_QPA_PLATFORM=offscreen python docs/aer-8618-evidence/render_round.py OUT

The bus is the test mock with every key auto-defined (tools/render_instrument
seeds), so these frames show layout and fit, not live data. The SVS is a GL
widget, which an offscreen grab cannot draw: the ATT frame shows sky/ground.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (ROOT, os.path.join(ROOT, "src"), os.path.join(ROOT, "tools")):
    sys.path.insert(0, p)

import tests.mock_db.client  # noqa: E402
import tests.mock_db.scheduler  # noqa: E402
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler

import yaml  # noqa: E402
from PyQt6.QtCore import Qt, QPointF  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from pyefis import cfg, gui, hmi  # noqa: E402
from pyefis.main import merge_dict  # noqa: E402
import render_instrument as ri  # noqa: E402

CONFIG = os.path.join(ROOT, "src", "pyefis", "config")
VALUES = {"PITCH": 4.0, "ROLL": -12.0, "HEAD": 87.0, "COURSE": 110.0,
          "CDI": 0.4, "GSI": -0.3, "TACH1": 2450.0, "MAP1": 23.4,
          "IAS": 110.0, "ALT": 4500.0, "TRACK": 90.0}


def load(name):
    with open(os.path.join(CONFIG, "preferences.yaml")) as f:
        prefs = yaml.safe_load(f)
    custom = os.path.join(CONFIG, "preferences.yaml.custom")
    if os.path.exists(custom):
        with open(custom) as f:
            merge_dict(prefs, yaml.safe_load(f) or {})
    return cfg.from_yaml(os.path.join(CONFIG, name), preferences=prefs), prefs


def mask(img):
    """Black out everything outside the inscribed circle, as the bezel does,
    and draw the circle's edge in grey so the boundary is visible."""
    out = QImage(img.size(), QImage.Format.Format_ARGB32)
    out.fill(QColor("#202020"))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = min(img.width(), img.height()) / 2.0
    path = QPainterPath()
    path.addEllipse(QPointF(img.width() / 2.0, img.height() / 2.0), r, r)
    p.setClipPath(path)
    p.drawImage(0, 0, img)
    p.setClipping(False)
    p.setPen(QColor("#808080"))
    p.drawEllipse(QPointF(img.width() / 2.0, img.height() / 2.0), r - 0.5, r - 0.5)
    p.end()
    return out


def render(name, out_dir):
    config, prefs = load(name)
    ri._setup_fix()
    from pyavtools import fix
    for k, v in VALUES.items():
        it = fix.db.get_item(k)
        fix.db.set_value(k, v)
        it.bad = it.fail = it.old = False
    hmi.initialize(config)
    gui.screens.clear()
    gui.initialize(config, CONFIG, prefs)
    win = gui.mainWindow
    for _ in range(20):
        QApplication.processEvents()
    img = win.grab().toImage()
    base = os.path.splitext(name)[0]
    img.save(os.path.join(out_dir, base + ".png"))
    mask(img).save(os.path.join(out_dir, base + "_masked.png"))
    names = [s.name for s in gui.screens]
    print(name, img.width(), "x", img.height(), "screens:", names,
          "showing:", gui.screens[win.running_screen].name)
    win.close()


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    app = QApplication(sys.argv)
    for n in sys.argv[2:] or ["round_att.yaml", "round_hsi.yaml", "round_eng.yaml"]:
        render(n, out)
