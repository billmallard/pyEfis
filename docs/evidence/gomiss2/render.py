"""GOMISS2: the real FlightPlan widget, suspended at the MAP, at the page's
width (649 px, docs/going_missed_spike.md section 5). One whole page and a
2x nearest-neighbour crop of the strip per case, plus each line's ink width
against the width it is given.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/gomiss2/render.py OUTDIR

Run from the repository root.

Needs DejaVu Sans Condensed installed (the page's font); it says so if not.
"""
import os
import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QFont, QFontInfo, QFontMetricsF, QImage, QPainter, QColor
from PyQt6.QtWidgets import QApplication

app = QApplication(sys.argv)

# The tests' in-memory FIX database (conftest.py), so no gateway is needed.
sys.path.insert(0, os.getcwd())
import tests.mock_db.client  # noqa: E402
import tests.mock_db.scheduler  # noqa: E402
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
from pyavtools import fix  # noqa: E402
from pyefis.flightplan import fixbridge  # noqa: E402
from pyefis.flightplan import model as fp_model  # noqa: E402
from pyefis.instruments import flight_plan  # noqa: E402

W, H = 649, 480
BOUNDS = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
          "bool": (None, None), "str": (None, None)}
ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float", "FPLSUSPMAP": "int",
}
BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}


def define(key, dtype, value):
    mn, mx = BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False


def wp(ident, lat, role="none", **leg):
    return fp_model.Waypoint(id=ident, type="fix", lat=lat, lon=-82.4, role=role, **leg)


def plan(rwy, final, fix_id, turn):
    approach = [wp("HIKUB", 36.30, role="iaf"), wp("FAF", 36.40, role="faf"),
                wp(f"RW{rwy}", 36.45, role="map")]
    missed = [wp("", 36.47, pt="CA", crs=final, alt="+2000"),
              wp(fix_id, 36.55, role="mahp", pt="DF", turn=turn)]
    return fp_model.FlightPlan(name=f"KTRI R{rwy}", segments=[
        fp_model.Segment(kind="approach", ident=f"R{rwy}", legs=approach),
        fp_model.Segment(kind="missed", ident=f"R{rwy}", legs=missed)])


CASES = [
    ("ktri09_right", "KTRI RNAV 09: right turn", plan("09", 96.0, "BOYVA", "R"), 96.0, 1),
    ("ktri05_straight", "KTRI RNAV 05: straight", plan("05", 50.0, "BUYBA", ""), 50.0, 1),
    ("left_turn", "A left turn (synthetic fix)", plan("09", 96.0, "ZEBBA", "L"), 96.0, 1),
    ("pilot_susp", "The pilot's own SUSP: badge SUSP, no strip", plan("09", 96.0, "BOYVA", "R"), 96.0, 0),
]

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for name, caption, pl, crs, susp_map in CASES:
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for key, dtype, blank in fixbridge.route_key_specs():
        define(key, dtype, blank)
    for key, dtype in ENGINE.items():
        define(key, dtype, BLANK[dtype])
    w = flight_plan.FlightPlan(None)
    w.resize(W, H)
    w._plan = pl
    w._commit()
    w._sync_plan_from_bridge()
    fix.db.set_value("FPLSTATE", 3)
    fix.db.set_value("FPLSUSPMAP", susp_map)
    fix.db.set_value("FPLACTLEG", 4)
    fix.db.set_value("FPLTF", 3)
    fix.db.set_value("FPLCRS", crs)
    fix.db.set_value("WPNAME", "BOYVA" if "09" in name else "BUYBA")
    w._sync_engine_from_bridge()

    family = QFontInfo(QFont(w.font_family)).family()
    if family != w.font_family:
        sys.exit(f"{w.font_family} not installed (got {family}): metrics would prove nothing")
    widths = []
    real = flight_plan.FlightPlan._fitted_font

    def spy(self, p, text, avail, px, real=real):
        f = real(self, p, text, avail, px)
        widths.append((text, f.pixelSize(), QFontMetricsF(f, p.device()).horizontalAdvance(text), avail))
        return f
    flight_plan.FlightPlan._fitted_font = spy
    page = w.grab().toImage()
    flight_plan.FlightPlan._fitted_font = real
    page.save(os.path.join(out, f"{name}_page.png"))
    btn = [t for t in w._tap_targets if t[4] == w._menu_suspend_resume]
    print(f"{name}: badge {w._badge_text()!r}")
    for text, px, used, avail in widths:
        print(f"  {text!r}: {px} px font, {used:.0f} of {avail:.0f} px", "fits" if used <= avail else "OVERFLOW")
    if btn:
        bx, by, bw, bh = btn[0][:4]
        banner_h = bh / 0.76
        top = int(by - 0.12 * banner_h)
        strip = page.copy(QRect(0, top, W, int(banner_h) + 1))
        strip.scaled(strip.width() * 2, strip.height() * 2,
                     transformMode=Qt.TransformationMode.FastTransformation
                     ).save(os.path.join(out, f"{name}_strip_2x.png"))
    w.deleteLater()
