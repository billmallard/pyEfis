"""Art beneath the live parts (EVIDENCE ONLY, AER-8331)."""
import json, sys, os
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
from PyQt6.QtGui import QGuiApplication, QImage, QPainter, QColor
import render_art
from pyefis.editor import instrument_description as idesc
from pyefis.instruments.described import evaluate as ev
from pyefis.instruments.described.paint import paint
app = QGuiApplication(sys.argv[:1])
art = json.load(open(os.path.join(here, "out/Altimeter.art.json")))
# The red markers (2, 55) and the amber ALT badge (4) are refused by B6; the
# needle and hub (17, 18, 31) and the printed drum digits (42-44) are live parts.
drop = {2, 4, 17, 18, 31, 42, 43, 44, 55}
layer = [a for i, a in enumerate(art["art"]) if i not in drop]
doc, refusals = idesc.parse(open(os.path.join(here, "alt_live.yaml"), "rb").read())
refusals += idesc.validate(doc, shipped_types=frozenset())
assert not refusals, refusals
aux = {"Min": 0, "Max": 1000, "lowWarn": None, "lowAlarm": None, "highWarn": None, "highAlarm": None}
W = 400
for name, value, flags in [("live700", 700, ""), ("live250", 250, ""), ("fail", 700, "fail")]:
    st = {"value": {"value": value, "old": False, "bad": False, "fail": flags == "fail",
                    "annunciate": False, "aux": aux}}
    dl = ev.evaluate(doc, {}, st, (W, W))
    img = QImage(W, W, QImage.Format.Format_ARGB32)
    img.fill(QColor(os.environ.get("BG", "#707070")))
    p = QPainter(img)
    render_art.paint_onto(p, layer, art["canvas"], W, W)
    p.resetTransform()
    paint(p, dl)
    p.end()
    img.save(os.path.join(here, f"img/alt_composed_{name}.png"))
    print(name, len(dl["ops"]), "live ops over", len(layer), "art elements")
