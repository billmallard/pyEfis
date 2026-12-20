"""AER-8477 (XPDR3): render the bench RADIO screen (radio_screen.yaml, one
xpdr) offscreen at 1920x1080 over the mock FIX db seeded with the registry
preview, and print the click targets bench_run1/xpdr3.py uses: the code box,
the keys at rest and the keypad keys, as screen pixels.

    IFLAG_FONT_DIR=<dir of DejaVu TTFs, if not installed> QT_QPA_PLATFORM=offscreen \\
      python docs/images/aer8477_xpdr/render_screen.py . \\
      docs/images/aer8477_xpdr/radio_screen.yaml docs/images/aer8477_xpdr/radio_screen.png
"""
import os
import sys
import time

import yaml

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/src"]
from tools import render_instrument as ri  # noqa: E402
from PyQt6.QtGui import QFontDatabase  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
ri._load_fonts()
# A host without DejaVu at the system paths (a sandbox): IFLAG_FONT_DIR, as
# tools/render_flag_states.py takes it.
font_dir = os.environ.get("IFLAG_FONT_DIR")
for f in sorted(os.listdir(font_dir)) if font_dir else ():
    if f.lower().endswith(".ttf"):
        QFontDatabase.addApplicationFont(os.path.join(font_dir, f))
ri._setup_fix()
ri._demo_xpdr("xpdr")
import pyefis.hmi as hmi  # noqa: E402
hmi.initialize({})
scr = yaml.safe_load(open(sys.argv[2]))["RADIO"]
scr.pop("include")
config = {"main": {"screenColor": "(0,0,0)", "screenWidth": 1920,
                   "screenHeight": 1080, "nodeID": 1},
          "screens": {"TEST": scr}}
from tests.screenshots import gui  # noqa: E402
gui.initialize(config, sys.argv[1], {}, fullscreen=False)
s = gui.mainWindow.scr.object
s.resize(1920, 1080)
for _ in range(40):
    app.processEvents()
    time.sleep(0.01)
w = s.instruments[0]
g = w.geometry()


def at(rect):
    c = rect.translated(g.x(), g.y()).center()
    return int(c.x()), int(c.y())


print("geom", g.x(), g.y(), g.width(), g.height())
print("CODE", *at(w.code_rect()))
for label, r in w.key_rects():
    print("KEY", label, *at(r))
w.keypad_open = True
for label, r in w.key_rects():
    print("PAD", label, *at(r))
w.keypad_open = False
s.grab().save(sys.argv[3])
