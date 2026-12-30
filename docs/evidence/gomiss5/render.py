"""GOMISS5: the real FlightPlan widget at the MAP, where Fly the missed also
sets ALT SEL (docs/going_missed_spike.md section 5, option 2), at the page's
width (649 px). Per case: the whole page and a 2x nearest-neighbour crop of
the MAP strip before the press, and of the message strip after it, with each
line's ink width against the width it is given.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/gomiss5/render.py OUTDIR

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


def plan(rwy, final, fix_id, turn, alt):
    approach = [wp("HIKUB", 36.30, role="iaf"), wp("FAF", 36.40, role="faf"),
                wp(f"RW{rwy}", 36.45, role="map")]
    missed = [wp("", 36.47, pt="CA", crs=final, alt="+2000"),
              wp(fix_id, 36.55, role="mahp", pt="DF", turn=turn, alt=alt)]
    return fp_model.FlightPlan(name=f"KTRI R{rwy}", segments=[
        fp_model.Segment(kind="approach", ident=f"R{rwy}", legs=approach),
        fp_model.Segment(kind="missed", ident=f"R{rwy}", legs=missed)])


MDA = 2120

# name, caption, plan, final course, (ALTSEL, ALT, APVERT, VSSEL, VS)
CASES = [
    ("fill", "KTRI RNAV 09, ALT at the MDA: the press sets 4600",
     plan("09", 96.0, "BOYVA", "R", "+4600"), 96.0, (MDA, MDA, "ALT", 0, 0.0)),
    ("fill_vs_climb", "VS +700 selected, still sinking: the press sets 4600",
     plan("09", 96.0, "BOYVA", "R", "+4600"), 96.0, (MDA, MDA - 20, "VS", 700, -300.0)),
    ("straight", "KTRI RNAV 05 (coded 3000 here), ALT: straight ahead",
     plan("05", 50.0, "BUYBA", "", "+3000"), 50.0, (MDA, MDA, "ALT", 0, 0.0)),
    ("descending", "GM-11: VS -700 toward ALT SEL = MDA: ALT SEL left",
     plan("09", 96.0, "BOYVA", "R", "+4600"), 96.0, (MDA, MDA + 150, "VS", -700, -700.0)),
    ("above", "GM-4: the pilot set 5000 above the airplane: left",
     plan("09", 96.0, "BOYVA", "R", "+4600"), 96.0, (5000, MDA, "ALT", 0, 0.0)),
]


def crop_2x(page, top, h, path):
    strip = page.copy(QRect(0, int(top), W, int(h) + 1))
    strip.scaled(strip.width() * 2, strip.height() * 2,
                 transformMode=Qt.TransformationMode.FastTransformation).save(path)


out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for name, caption, pl, crs, (altsel, alt, vert, vssel, vs) in CASES:
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for key, dtype, blank in fixbridge.route_key_specs():
        define(key, dtype, blank)
    for key, dtype in ENGINE.items():
        define(key, dtype, BLANK[dtype])
    for key, dtype, value in (("ALTSEL", "int", altsel), ("ALT", "float", alt),
                              ("APVERT", "str", vert), ("VSSEL", "int", vssel),
                              ("VS", "float", vs)):
        define(key, dtype, value)
    w = flight_plan.FlightPlan(None)
    w.resize(W, H)
    w._plan = pl
    w._commit()
    w._sync_plan_from_bridge()
    fix.db.set_value("FPLSTATE", 3)
    fix.db.set_value("FPLSUSPMAP", 1)
    fix.db.set_value("FPLACTLEG", 4)
    fix.db.set_value("FPLTF", 3)
    fix.db.set_value("FPLCRS", crs)
    fix.db.set_value("WPNAME", "BOYVA" if "09" in pl.name else "BUYBA")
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
    page.save(os.path.join(out, f"{name}_strip_page.png"))
    print(f"{name}: {caption}")
    for text, px, used, avail in widths:
        print(f"  {text!r}: {px} px font, {used:.0f} of {avail:.0f} px", "fits" if used <= avail else "OVERFLOW")
    btn = [t for t in w._tap_targets if t[4] == w._menu_suspend_resume]
    bx, by, bw, bh = btn[0][:4]
    banner_h = bh / 0.76
    crop_2x(page, by - 0.12 * banner_h, banner_h, os.path.join(out, f"{name}_strip_2x.png"))

    # The press, and the engine taking the RESUME: the plan flies the missed.
    w._menu_suspend_resume()
    seq = int(fix.db.get_item("FPLCMD").value.split(" ", 1)[0])
    fix.db.set_value("FPLCMDACK", seq)
    app.processEvents()
    fix.db.set_value("FPLSTATE", 1)
    fix.db.set_value("FPLSUSPMAP", 0)
    w._sync_engine_from_bridge()
    page = w.grab().toImage()
    page.save(os.path.join(out, f"{name}_pressed_page.png"))
    print(f"  after the press: ALTSEL {fix.db.get_item('ALTSEL').value}, message {w._message!r}")
    r = w._message_rect
    crop_2x(page, r.top() - 2, r.height() + 4, os.path.join(out, f"{name}_message_2x.png"))
    w.deleteLater()
