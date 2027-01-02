"""MISSGPS1 (pyEfis#1220): the FPL page's strip in each proposed state of
Fly the missed, before anything is built. The page is the real FlightPlan
widget at its real width (649 px) and font (DejaVu Sans Condensed), on the
KHKY ILS RWY 24 plan (cycle 2613 coding: climb on 241 to 1,700, right
heading 340, join 094 to BZM, hold at 4,000). The strip itself is the
PROPOSAL: this script paints it in place of the shipped strip, in the
shipped strip's geometry and fonts, so the words are measured where they
would really sit. Nothing here is production code.

Per state: ``<name>_page.png`` the whole page, ``<name>_strip_2x.png`` the
strip, 2x nearest-neighbour, and for a state with a message after the press
``<name>_message_2x.png``. Prints each line's ink width against the width it
is given.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/missgps1/render_strip.py OUTDIR

Run from the repository root. Needs DejaVu Sans Condensed (the page's font);
it says so if not.
"""
import os
import sys

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QFontInfo, QFontMetricsF, QPen
from PyQt6.QtWidgets import QApplication

app = QApplication(sys.argv)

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

AMBER = "#ffaa00"      # the shipped MAP strip (state.caution)
AMBER_BG = "#302000"
WHITE = "#ffffff"
MUTED = "#aaaaaa"      # ink.muted
RAISED = "#101418"     # surface.raised
CYAN = "#00ffff"       # the page's missed-approach segment colour

# Strip styles. "map" is the shipped one; "final" and "armed" are new.
STYLES = {
    "map": dict(border=AMBER, bg=AMBER_BG, head=AMBER, line2=WHITE,
                btn_fill=AMBER, btn_text="#000000", btn_border=None),
    "final": dict(border=MUTED, bg=RAISED, head=WHITE, line2=MUTED,
                  btn_fill=None, btn_text=WHITE, btn_border=WHITE),
    "armed": dict(border=CYAN, bg=RAISED, head=CYAN, line2=WHITE,
                  btn_fill=None, btn_text=CYAN, btn_border=CYAN),
}


def define(key, dtype, value):
    mn, mx = BOUNDS[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False


def wp(ident, lat, lon, role="none", **leg):
    return fp_model.Waypoint(id=ident, type="fix", lat=lat, lon=lon, role=role, **leg)


def khky_plan():
    approach = [wp("BZM", 35.80, -81.40, role="iaf"),
                wp("TAWBA", 35.782, -81.302, role="faf"),
                wp("RW24", 35.746, -81.383, role="map")]
    missed = [wp("", 35.74, -81.40, pt="CA", crs=241.0, alt="+1700"),
              wp("", 35.75, -81.41, pt="VI", crs=340.0, turn="R"),
              wp("BZM", 35.80, -81.40, role="mahp", pt="CF", crs=94.0, turn="R", alt="+4000"),
              wp("BZM", 35.80, -81.40, pt="HM", crs=183.0, turn="L", alt="+4000")]
    return fp_model.FlightPlan(name="KHKY I24", segments=[
        fp_model.Segment(kind="approach", ident="I24", legs=approach),
        fp_model.Segment(kind="missed", ident="I24", legs=missed)])


# name, caption, engine state ("map": suspended at the MAP, "final": on the
# final leg), strip (style, head, line2, button, button's second line) or
# None for no strip, and the message after the press (or None).
HEAD_MAP = "MAP: STRAIGHT AHEAD 241°"
LINE_MAP = "Fly the missed: right turn, ALT SEL 4000"
CASES = [
    ("map_loc_ap",
     "At the MAP, needles on LOC1, autopilot on in HDG (or wings level)",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS, NAV mode"),
     "Needles now on GPS; NAV mode on"),
    ("map_loc_fd",
     "At the MAP, needles on LOC1, flight director only: the bars follow NAV",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS, NAV mode"),
     "Needles now on GPS; NAV mode on"),
    ("map_loc_armed",
     "As above, NAV armed rather than engaged (off the path): the message says armed",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS, NAV mode"),
     "Needles now on GPS; NAV mode armed"),
    ("map_loc_off",
     "At the MAP, needles on LOC1, autopilot and flight director off: they stay off",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS"),
     "Needles now on GPS"),
    ("map_loc_no_ap_data",
     "At the MAP, needles on LOC1, autopilot state stale: NAV mode not sent",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS; NAV: no AP data"),
     "Needles now on GPS; NAV mode not sent: no AP data"),
    ("map_gps_hdg",
     "At the MAP, needles already on GPS, autopilot on in HDG",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and NAV mode"),
     "NAV mode on"),
    ("map_gps_nav",
     "At the MAP, needles on GPS and NAV coupled (an RNAV approach): as today",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", None),
     None),
    ("map_no_gps",
     "At the MAP, needles on LOC1, no GPS position: the missed is flown, the needles stay",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "needles stay on LOC1: no GPS"),
     "Needles left on LOC1: no GPS position"),
    ("map_timeout",
     "At the MAP, the needle change never reads back within 2 s",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", "and needles to GPS, NAV mode"),
     "Needles did not change: NAV mode not sent"),
    ("final_loc_ap",
     "On final from the FAF, needles on LOC1, autopilot on: the early press (GM-18: needles wait for the climb)",
     "final", ("final", "FINAL: 241° TO RW24", "Missed: right turn to BZM",
               "Fly the missed", "arms it; GPS, NAV mode once climbing"),
     None),
    ("armed",
     "Armed before the MAP (needs a pilot-set minimums value): 241° to RW24, nothing turns before it",
     "final", ("armed", "MISSED ARMED: 241° TO RW24",
               "Starts at RW24 if climbing above minimums",
               "Cancel missed", None),
     "Missed cancelled: nothing armed"),
    ("armed_not_started",
     "Armed, at RW24 not climbing or below minimums: not started, the strip as today",
     "map", ("map", HEAD_MAP, LINE_MAP, "Fly the missed", None),
     None),
]
# What the page says when the armed missed reaches RW24 (no press there):
AT_MAP_MESSAGES = [
    ("armed_started", "Armed, at RW24 climbing above minimums: the missed starts",
     "Missed started at RW24: climbing"),
    ("armed_not_started", "Armed, at RW24 not climbing above minimums: suspended, as today",
     "Missed not started: not climbing"),
]

STATE = {}
widths = []


def proposed_banner(self, p, w, bottom, banner_h, tappable):
    """The proposed strip, in the shipped strip's geometry and fonts."""
    style, head, line2, button, sub = STATE["strip"]
    s = STYLES[style]
    top = bottom - banner_h
    STATE["rect"] = (top, banner_h)
    p.setBrush(QBrush(QColor(s["bg"])))
    p.setPen(QPen(QColor(s["border"]), 2))
    p.drawRect(QRectF(1, top, w - 2, banner_h - 1))
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    text_w = w * 0.5 - 8
    p.setPen(QPen(QColor(s["head"])))
    p.setFont(self._fitted_font(p, head, text_w, banner_h * 0.28))
    p.drawText(QRectF(8, top + 4, text_w, banner_h * 0.5), left, head)
    p.setFont(self._fitted_font(p, line2, text_w, banner_h * 0.22))
    p.setPen(QPen(QColor(s["line2"])))
    p.drawText(QRectF(8, top + banner_h * 0.5, text_w, banner_h * 0.45), left, line2)
    btn = QRectF(w * 0.5, top + banner_h * 0.12, w * 0.5 - 6, banner_h * 0.76)
    if s["btn_fill"]:
        p.setBrush(QBrush(QColor(s["btn_fill"])))
        p.setPen(QPen(QColor(s["btn_fill"])))
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(s["btn_border"]), 2))
    p.drawRect(btn)
    p.setPen(QPen(QColor(s["btn_text"])))
    center = Qt.AlignmentFlag.AlignCenter
    if sub is None:
        f = QFont(self.font_family)
        f.setPixelSize(self._px(int(banner_h * 0.34), 9))
        p.setFont(f)
        p.drawText(btn, center, button)
        return
    # Two lines: the action, and what else the press does.
    upper = QRectF(btn.x(), btn.y() + 2, btn.width(), btn.height() * 0.56)
    lower = QRectF(btn.x() + 4, btn.y() + btn.height() * 0.56, btn.width() - 8,
                   btn.height() * 0.40)
    f = QFont(self.font_family)
    f.setPixelSize(self._px(int(banner_h * 0.30), 9))
    p.setFont(f)
    p.drawText(upper, center, button)
    p.setFont(self._fitted_font(p, sub, lower.width(), banner_h * 0.22))
    p.drawText(lower, center, sub)


def setup(engine_state, no_gps=False):
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for key, dtype, blank in fixbridge.route_key_specs():
        define(key, dtype, blank)
    for key, dtype in ENGINE.items():
        define(key, dtype, BLANK[dtype])
    for key, dtype, value in (("ALTSEL", "int", 1400), ("ALT", "float", 1400.0),
                              ("APVERT", "str", "ALT"), ("VSSEL", "int", 0),
                              ("VS", "float", 0.0)):
        define(key, dtype, value)
    w = flight_plan.FlightPlan(None)
    w.resize(W, H)
    w._plan = khky_plan()
    w._commit()
    w._sync_plan_from_bridge()
    if engine_state == "map":
        fix.db.set_value("FPLSTATE", 3)
        fix.db.set_value("FPLSUSPMAP", 1)
        fix.db.set_value("FPLACTLEG", 4)
        fix.db.set_value("FPLTF", 3)
        fix.db.set_value("WPNAME", "BZM")
    else:
        fix.db.set_value("FPLSTATE", 1)
        fix.db.set_value("FPLACTLEG", 3)
        fix.db.set_value("FPLTF", 3)
        fix.db.set_value("WPNAME", "RW24")
        fix.db.set_value("WPDIS", 2.0)
    fix.db.set_value("FPLCRS", 241.0)
    # FPLINTEG false is the header's red LOI: only the no-GPS case has it.
    fix.db.set_value("FPLINTEG", not no_gps)
    w._sync_engine_from_bridge()
    return w


def crop_2x(page, top, h, path):
    strip = page.copy(QRect(0, int(top), W, int(h) + 1))
    strip.scaled(strip.width() * 2, strip.height() * 2,
                 transformMode=Qt.TransformationMode.FastTransformation).save(path)


def grab(w):
    real = flight_plan.FlightPlan._fitted_font

    def spy(self, p, text, avail, px, real=real):
        f = real(self, p, text, avail, px)
        widths.append((text, f.pixelSize(), QFontMetricsF(f, p.device()).horizontalAdvance(text), avail))
        return f
    flight_plan.FlightPlan._fitted_font = spy
    page = w.grab().toImage()
    flight_plan.FlightPlan._fitted_font = real
    return page


def report():
    for text, px, used, avail in widths:
        print(f"  {text!r}: {px} px font, {used:.0f} of {avail:.0f} px",
              "fits" if used <= avail else "OVERFLOW")
    widths.clear()


out = sys.argv[1]
os.makedirs(out, exist_ok=True)
flight_plan.FlightPlan._paint_map_susp_banner = proposed_banner
# On final (the early press) the strip takes the slot the course-reversal
# question uses, so the header keeps its LEG badge; at the MAP it is the
# shipped MAP strip's slot.
real_reversal = flight_plan.FlightPlan._reversal_strip
flight_plan.FlightPlan._reversal_strip = (
    lambda self: (0, "ask") if STATE.get("on_final") else real_reversal(self))
flight_plan.FlightPlan._paint_reversal_banner = (
    lambda self, p, w, bottom, banner_h, _wp, _answer, tappable:
    proposed_banner(self, p, w, bottom, banner_h, tappable))
for name, caption, engine_state, strip, message in CASES:
    STATE["strip"] = strip
    STATE["on_final"] = engine_state == "final"
    w = setup(engine_state, name == "map_no_gps")
    family = QFontInfo(QFont(w.font_family)).family()
    if family != w.font_family:
        sys.exit(f"{w.font_family} not installed (got {family}): metrics would prove nothing")
    page = grab(w)
    page.save(os.path.join(out, f"{name}_page.png"))
    print(f"{name}: {caption}")
    report()
    top, banner_h = STATE["rect"]
    crop_2x(page, top, banner_h, os.path.join(out, f"{name}_strip_2x.png"))
    if message:
        STATE["on_final"] = False
        fix.db.set_value("FPLSTATE", 1)
        fix.db.set_value("FPLSUSPMAP", 0)
        w._sync_engine_from_bridge()
        w._message = message
        page = grab(w)
        page.save(os.path.join(out, f"{name}_pressed_page.png"))
        print(f"  after the press: {message!r}")
        widths.clear()
        r = w._message_rect
        crop_2x(page, r.top() - 2, r.height() + 4, os.path.join(out, f"{name}_message_2x.png"))
    w.deleteLater()

STATE["on_final"] = False
for name, caption, message in AT_MAP_MESSAGES:
    w = setup("final")
    if name == "armed_not_started":
        STATE["strip"] = ("map", HEAD_MAP, LINE_MAP, "Fly the missed", None)
        fix.db.set_value("FPLSTATE", 3)
        fix.db.set_value("FPLSUSPMAP", 1)
        w._sync_engine_from_bridge()
    w._message = message
    page = grab(w)
    widths.clear()
    page.save(os.path.join(out, f"{name}_at_map_page.png"))
    print(f"{name} (at RW24, no press): {caption}: {message!r}")
    r = w._message_rect
    crop_2x(page, r.top() - 2, r.height() + 4, os.path.join(out, f"{name}_at_map_message_2x.png"))
    w.deleteLater()

# The three strips in the order the pilot meets them (on final, armed, at
# the MAP), stacked for one look: ladder_2x.png.
from PyQt6.QtGui import QImage, QPainter  # noqa: E402
parts = [QImage(os.path.join(out, f"{n}_strip_2x.png"))
         for n in ("final_loc_ap", "armed", "map_loc_ap")]
ladder = QImage(max(i.width() for i in parts), sum(i.height() + 8 for i in parts) - 8,
                QImage.Format.Format_RGB32)
ladder.fill(QColor("#000000"))
lp = QPainter(ladder)
y = 0
for i in parts:
    lp.drawImage(0, y, i)
    y += i.height() + 8
lp.end()
ladder.save(os.path.join(out, "ladder_2x.png"))
