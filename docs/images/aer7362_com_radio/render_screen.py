import sys, time, yaml
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/src"]
from tools import render_instrument as ri
from PyQt6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
ri._load_fonts(); ri._setup_fix(); ri._demo_com_radio("com_radio", {}); ri._demo_com_radio("com_radio", {"radio_id": 2})
import pyefis.hmi as hmi
hmi.initialize({})
scr = yaml.safe_load(open(sys.argv[2]))["RADIO"]
scr.pop("include")
config = {"main": {"screenColor": "(0,0,0)", "screenWidth": 1920, "screenHeight": 1080, "nodeID": 1},
          "screens": {"TEST": scr}}
from tests.screenshots import gui
gui.initialize(config, sys.argv[1], {}, fullscreen=False)
s = gui.mainWindow.scr.object
s.resize(1920, 1080)
for _ in range(40):
    app.processEvents(); time.sleep(0.01)
for i, w in s.instruments.items():
    g = w.geometry()
    sw = w.swap_rect().translated(g.x(), g.y()).center()
    sb = w.standby_rect().translated(g.x(), g.y()).center()
    print("inst", i, "radio", w.radio_id, "geom", g.x(), g.y(), g.width(), g.height(),
          "swap", int(sw.x()), int(sw.y()), "standby", int(sb.x()), int(sb.y()))
s.grab().save(sys.argv[3])
