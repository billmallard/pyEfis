#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Sample frames for the fuel range ring spike (FUELRING1, pyEfis#977,
AER-8789; docs/fuel_range_rings.md section 9).

MOCKUPS. The real ``MovingMap`` widget, real layer workers and real data
packs draw the map, with the in-memory mock FIX database from
render_instrument.py, as tools/render_track_evidence.py does. The rings and
the fuel-over-destination box are then painted over the grabbed frame by this
script, from the formulas in the design document. No product code draws them,
and every line style, colour and size here is a placeholder: the look is
Bill's.

Run it where the data and the fonts are (the Beelink)::

    QT_QPA_PLATFORM=offscreen ~/pyefis-venv/bin/python \\
        tools/render_fuelring_frames.py --data /data/makerplane-data --out out/

Scenes (one PNG each, ``fuelring_<scene>.png``):

  climb     one minute after takeoff: the ring at this instant's flow and
            groundspeed (today's FUELRNG) against the proposed rings from the
            planned cruise numbers, wind-shaped.
  wind      cruise with a 20 kt tailwind: a circle at the present groundspeed
            against the wind-shaped outline (section 5).
  alternate IFR with an alternate: the reserve ring, and fuel over destination
            and fuel at the alternate in the box (sections 4 and 6).
  states    the box in every state of section 6's table (no map).
"""

import argparse
import hashlib
import math
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src"),
           os.path.join(_REPO_ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_instrument as ri  # noqa: E402  (mock FIX swap happens here)
import render_nd_evidence as nde  # noqa: E402

from PyQt6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

R_NM = 3440.065
MAGVAR = -13.0          # Central Valley, about 13 E; FIX MAGVAR is west-positive
#: Ownship over the Central Valley, near El Nido (HYP), tracking 148 true.
OWN = (37.10, -120.30)
TRACK = 148.0
KBFL = ("KBFL", 35.4336, -119.0568)
KSBP = ("KSBP", 35.2368, -120.6424)

# The model airplane (docs/fuel_range_rings.md section 1.2): 40 gal aboard.
FOB = 40.0
CLIMB_FF, CLIMB_GS = 25.8, 81.0
PLAN_FF, PLAN_TAS = 16.0, 165.0
RSV_MIN = 45.0

WHITE = QColor(255, 255, 255)
GREY = QColor(200, 200, 200)
DIM = QColor(150, 150, 150)
BOX_BG = QColor(0, 0, 0, 200)


def dest_point(lat, lon, brg_deg, d_nm):
    la1, lo1, t = math.radians(lat), math.radians(lon), math.radians(brg_deg)
    dr = d_nm / R_NM
    la2 = math.asin(math.sin(la1) * math.cos(dr) + math.cos(la1) * math.sin(dr) * math.cos(t))
    lo2 = lo1 + math.atan2(math.sin(t) * math.sin(dr) * math.cos(la1),
                           math.cos(dr) - math.sin(la1) * math.sin(la2))
    return math.degrees(la2), math.degrees(lo2)


def nm_between(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * R_NM * math.asin(math.sqrt(h))


def to_dest():
    return nm_between(OWN, KBFL[1:])


def ring(tas, ff, fuel, wind_from_true, wind_kt):
    """(radius nm, centre lat, centre lon): the shifted circle of section 5.
    Endurance = fuel / ff; radius = TAS * E; centre = wind drift * E."""
    e = max(0.0, fuel) / ff
    c = dest_point(OWN[0], OWN[1], (wind_from_true + 180.0) % 360.0, wind_kt * e)
    return tas * e, c[0], c[1]


def circle_path(x, clat, clon, r_nm, n=180):
    path = QPainterPath()
    for i in range(n + 1):
        la, lo = dest_point(clat, clon, i * 360.0 / n, r_nm)
        p = x.to_screen(la, lo)
        if i == 0:
            path.moveTo(p)
        else:
            path.lineTo(p)
    return path


def label_on(p, x, clat, clon, r_nm, brg, text, color):
    la, lo = dest_point(clat, clon, brg, r_nm)
    pt = x.to_screen(la, lo)
    p.setPen(color)
    p.drawText(QPointF(pt.x() + 4, pt.y() - 4), text)


def draw_ring(p, x, r, color, dashed, text, brg=20.0):
    pen = QPen(color, 2.0)
    if dashed:
        pen.setStyle(Qt.PenStyle.DashLine)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(circle_path(x, r[1], r[2], r[0]))
    label_on(p, x, r[1], r[2], r[0], brg, text, color)


def box(p, x0, y0, lines, w=240):
    """The fuel-over-destination box: lines of (text, size, color)."""
    h = 10 + sum(sz + 8 for _, sz, _ in lines)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BOX_BG)
    p.drawRoundedRect(QRectF(x0, y0, w, h), 6, 6)
    y = y0 + 6
    for text, sz, col in lines:
        f = QFont(p.font())
        f.setPixelSize(sz)
        f.setBold(sz >= 20)
        p.setFont(f)
        p.setPen(col)
        y += sz + 4
        p.drawText(QPointF(x0 + 10, y), text)
        y += 4
    return h


def caption(p, w, text):
    f = QFont(p.font())
    f.setPixelSize(14)
    p.setFont(f)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 170))
    p.drawRect(QRectF(0, 0, w, 24))
    p.setPen(WHITE)
    p.drawText(QPointF(8, 17), text)


def mark(p, x, apt, text):
    pt = x.to_screen(apt[1], apt[2])
    p.setPen(QPen(WHITE, 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(pt, 7, 7)
    p.setPen(WHITE)
    p.drawText(QPointF(pt.x() + 10, pt.y() + 4), text)


def grab_map(args, app, range_nm, gs, wind_from_true, wind_kt):
    from pyavtools import fix
    from pyefis.instruments.map import MovingMap

    wind_from_mag = (wind_from_true + MAGVAR) % 360.0
    for key, val in (("LAT", OWN[0]), ("LONG", OWN[1]), ("TRACK", TRACK),
                     ("TRACKM", (TRACK + MAGVAR) % 360.0), ("MAGVAR", MAGVAR),
                     ("ALT", 8500.0), ("GS", gs), ("TAS", PLAN_TAS),
                     ("WINDDIR", wind_from_mag), ("WINDSPD", wind_kt)):
        nde._define(fix, key, "float", val, {})
    nde._define(fix, "FPLSTATE", "int", 0, {})
    w = MovingMap(font_family=args.font)
    for k, v in nde._paths(args.data).items():
        if os.path.exists(v):
            setattr(w, k, v)
    w.range_nm = range_nm
    w.orientation = "north_up"
    # The map's own range rings would read as fuel rings in a mockup.
    w.layer_range_rings = False
    w.resize(args.width, args.height)
    w.show()
    deadline = time.monotonic() + args.timeout
    settled = False
    while time.monotonic() < deadline:
        app.processEvents()
        w.repaint()
        if w._layers_built:
            x = w._transform()
            if all(not lay.enabled or lay.is_settled(x) for lay in w._layers):
                settled = True
                break
        time.sleep(0.05)
    for _ in range(2):
        w.repaint()
        app.processEvents()
    img = w.grab().toImage()
    x = w._transform()
    w.close()
    return img, x, settled


def save(img, args, scene):
    out = os.path.join(args.out, "fuelring_%s.png" % scene)
    img.save(out)
    try:
        from evidence_sidecar import write_sidecar
        write_sidecar(out)
    except Exception as exc:                    # noqa: BLE001
        print("  no sidecar: %s" % exc, file=sys.stderr)
    with open(out, "rb") as fh:
        print(hashlib.sha256(fh.read()).hexdigest(), out)


def scene_climb(args, app):
    wind_from, wind_kt = 328.0, 20.0           # a headwind on a 148 track
    halves = []
    for side in ("today", "proposed"):
        img, x, ok = grab_map(args, app, 450.0, CLIMB_GS, wind_from, wind_kt)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if side == "today":
            r_tot = (FOB * CLIMB_GS / CLIMB_FF, OWN[0], OWN[1])
            r_rsv = ((FOB - RSV_MIN / 60 * CLIMB_FF) * CLIMB_GS / CLIMB_FF, OWN[0], OWN[1])
            draw_ring(p, x, r_tot, GREY, False, "TOTAL %.0f NM" % r_tot[0])
            draw_ring(p, x, r_rsv, WHITE, True, "RSV 45  %.0f NM" % r_rsv[0], brg=60)
            box(p, 10, args.height - 104, [("FUEL OVER KBFL", 14, GREY), ("%.1f GAL" % (FOB - CLIMB_FF / CLIMB_GS * to_dest()), 28, WHITE),
                                           ("live flow, 1 min after takeoff", 12, DIM)])
            caption(p, args.width, "TODAY: this instant's flow and GS (26 gph, 81 kt)%s" % ("" if ok else " (NOT SETTLED)"))
        else:
            r_tot = ring(PLAN_TAS, PLAN_FF, FOB, wind_from, wind_kt)
            r_rsv = ring(PLAN_TAS, PLAN_FF, FOB - RSV_MIN / 60 * PLAN_FF, wind_from, wind_kt)
            draw_ring(p, x, r_tot, GREY, False, "TOTAL")
            draw_ring(p, x, r_rsv, WHITE, True, "RSV 45", brg=60)
            box(p, 10, args.height - 126, [("FUEL OVER KBFL", 14, GREY), ("%.1f GAL" % (FOB - PLAN_FF / (PLAN_TAS - wind_kt) * to_dest()), 28, WHITE), ("PLAN", 14, WHITE),
                                           ("planned 16 gph, 165 KTAS", 12, DIM)])
            caption(p, args.width, "PROPOSED: planned cruise numbers until the flight settles, wind-shaped%s" % ("" if ok else " (NOT SETTLED)"))
        mark(p, x, KBFL, "KBFL")
        p.end()
        halves.append(img)
    out = QImage(args.width * 2 + 6, args.height, QImage.Format.Format_RGB32)
    out.fill(QColor(40, 40, 40))
    p = QPainter(out)
    p.drawImage(0, 0, halves[0])
    p.drawImage(args.width + 6, 0, halves[1])
    p.end()
    save(out, args, "climb")


def scene_wind(args, app):
    wind_from, wind_kt = (TRACK + 180.0) % 360.0, 20.0   # from behind: a tailwind
    fuel = 28.0
    gs = PLAN_TAS + wind_kt
    img, x, ok = grab_map(args, app, 400.0, gs, wind_from, wind_kt)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    e = fuel / PLAN_FF
    gs_circle = (gs * e, OWN[0], OWN[1])
    shaped = ring(PLAN_TAS, PLAN_FF, fuel, wind_from, wind_kt)
    draw_ring(p, x, gs_circle, GREY, True, "AT PRESENT GS  %.0f NM" % gs_circle[0], brg=300)
    draw_ring(p, x, shaped, WHITE, False, "WIND-SHAPED", brg=60)
    back = (TRACK + 180.0) % 360.0
    la, lo = dest_point(OWN[0], OWN[1], back, gs_circle[0])
    lb, lob = dest_point(OWN[0], OWN[1], back, (PLAN_TAS - wind_kt) * e)
    p.setPen(QPen(WHITE, 1, Qt.PenStyle.DotLine))
    p.drawLine(x.to_screen(lb, lob), x.to_screen(la, lo))
    pt = x.to_screen(la, lo)
    p.drawText(QPointF(pt.x() + 6, pt.y() + 14), "%.0f NM LONG, BACK UPWIND" % (gs_circle[0] - (PLAN_TAS - wind_kt) * e))
    box(p, 10, args.height - 82, [("%.0f GAL, %.2f H AT %.0f GPH" % (fuel, e, PLAN_FF), 14, GREY),
                                  ("20 KT TAILWIND", 14, WHITE)])
    caption(p, args.width, "Cruise, 20 kt tailwind: present-GS circle (dashed) against the wind-shaped ring%s" % ("" if ok else " (NOT SETTLED)"))
    p.end()
    save(img, args, "wind")


def scene_alternate(args, app):
    wind_from, wind_kt = 280.0, 15.0
    fuel = 34.0
    basis = PLAN_FF / 158.0
    fod = fuel - basis * to_dest()
    altn = fod - basis * nm_between(KBFL[1:], KSBP[1:])
    img, x, ok = grab_map(args, app, 300.0, 158.0, wind_from, wind_kt)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r_rsv = ring(PLAN_TAS, PLAN_FF, fuel - RSV_MIN / 60 * PLAN_FF, wind_from, wind_kt)
    draw_ring(p, x, r_rsv, WHITE, True, "RSV 45 IFR", brg=60)
    mark(p, x, KBFL, "KBFL  DEST")
    mark(p, x, KSBP, "KSBP  ALTN  %.1f GAL" % altn)
    p.setPen(QPen(GREY, 1, Qt.PenStyle.DotLine))
    p.drawLine(x.to_screen(KBFL[1], KBFL[2]), x.to_screen(KSBP[1], KSBP[2]))
    box(p, 10, args.height - 130, [("FUEL OVER KBFL", 14, GREY), ("%.1f GAL" % fod, 28, WHITE),
                                   ("KSBP VIA KBFL (ALTN)", 14, GREY), ("%.1f GAL" % altn, 20, WHITE)])
    caption(p, args.width, "IFR with an alternate: the ring stays from the airplane; the alternate is a figure%s" % ("" if ok else " (NOT SETTLED)"))
    p.end()
    save(img, args, "alternate")


def scene_states(args, app):
    v = lambda t: (t, 28, WHITE)              # noqa: E731
    tag = lambda t: (t, 14, WHITE)            # noqa: E731
    head = ("FUEL OVER KBFL", 14, GREY)
    # The figures are illustrative; the bad and stale looks are the numeric
    # gauge's existing ones, stood in for here by a tag and a dimmer value.
    states = [
        ("SETTLED", [head, v("18.4 GAL")]),
        ("PLANNED", [head, v("18.4 GAL"), tag("PLAN")]),
        ("NO BASIS", [head, v("----"), tag("SETTLING")]),
        ("HELD (RATE)", [head, v("18.4 GAL"), tag("CRZ RATE")]),
        ("NO PLAN", [("FUEL OVER DEST", 14, GREY), v("----"), tag("NO PLAN")]),
        ("VECTORS", [head, v("----"), tag("VECTORS")]),
        ("NO LOAD", [head, v("----"), tag("NO FUEL LOAD")]),
        ("BAD (RESTORED, GAP)", [head, v("18.4 GAL"), tag("UNCONFIRMED")]),
        ("OLD", [("FUEL OVER KBFL", 14, DIM), ("18.4 GAL", 28, DIM)]),
        ("NEGATIVE", [head, v("-3.2 GAL")]),
        ("ALTERNATE", [head, v("21.2 GAL"), ("KSBP VIA KBFL", 14, GREY), ("9.6 GAL", 20, WHITE)]),
    ]
    cols, bw, bh = 4, 290, 170
    out = QImage(cols * bw, ((len(states) + cols - 1) // cols) * bh, QImage.Format.Format_RGB32)
    out.fill(QColor(28, 36, 30))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = QFont(args.font)
    p.setFont(f)
    for i, (name, lines) in enumerate(states):
        cx, cy = (i % cols) * bw, (i // cols) * bh
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(DIM)
        p.drawText(QPointF(cx + 12, cy + 20), name)
        box(p, cx + 12, cy + 30, lines, w=bw - 24)
    p.end()
    save(out, args, "states")


SCENES = {"climb": scene_climb, "wind": scene_wind, "alternate": scene_alternate, "states": scene_states}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--data", default="/data/makerplane-data")
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=600)
    ap.add_argument("--font", default="DejaVu Sans Condensed")
    ap.add_argument("--scenes", nargs="+", default=list(SCENES))
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--out", default=".")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    ri._setup_fix()
    for sc in args.scenes:
        SCENES[sc](args, app)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
