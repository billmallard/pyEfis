"""Render WXD4a's frames: ownship over the radar, and the radar under the symbols.

Run from the repo root:

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python docs/aer-7108-evidence/render_evidence.py \\
        <out_dir> <WxH> [--tiles <terrain tile dir>] [--nasr <airports.sqlite>] \\
        [--navaids <navaids.sqlite>]

Everything #683's frames used is reused from docs/aer-7045-evidence/
render_evidence.py: the real MovingMap widget painted offscreen, the radar
layer's own worker asking for its blocks, and the golden tg30 reply cut to the
box asked for the way the gateway cuts it.

Each ownship frame is drawn twice from the same widget state: "before" with
the radar halo switched off (the widget as #683 merged it), "after" as this
change draws it. Beside each 1x frame is a crop round ownship scaled 4x
nearest-neighbour, so the ring's edge is not smoothed away.
"""

import argparse
import importlib.util
import os
import sys

sys.path.insert(0, os.getcwd())
_spec = importlib.util.spec_from_file_location(
    "wxd4_evidence", os.path.join("docs", "aer-7045-evidence", "render_evidence.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)       # bootstraps the mock FIX db

from PyQt6.QtCore import QRect, Qt            # noqa: E402
from PyQt6.QtWidgets import QApplication      # noqa: E402

from pyefis.flightplan import fixbridge                   # noqa: E402
from pyefis.flightplan import model as fp_model           # noqa: E402

fix = base.fix

# Ownship centred where one colour fills at least a 2.5 NM radius round it in the golden
# reply, at 20 NM, track 090 (found by rasterising the reply round each
# candidate with nexrad.rasterize; see README.md).
YELLOW = (41.208, -81.596, 90.0)    # level 3, 30-39 dBZ, the regional image
RED = (38.30, -76.228, 90.0)        # levels 4-5, 40-49 dBZ, the CONUS image

# The layer-order frame: Cleveland to Mansfield through Dryer, in the regional
# image's returns. Ownship on the DJB -> MFD leg, tracking it.
ROUTE = [("KCLE", "airport", 41.41169, -81.84979),
         ("DJB", "vor", 41.35806497, -82.16196869),
         ("MFD", "vor", 40.86861211, -82.5909615),
         ("KMFD", "airport", 40.82145, -82.51663)]
ORDER_POS = (41.20, -82.30, 213.0)

_WIDE = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
         "bool": (None, None), "str": (None, None)}
_ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float",
}
_BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}


def _define(key, dtype, value):
    lo, hi = _WIDE[dtype]
    fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.bad = item.fail = False


def publish_route():
    """The route as the flight-plan engine would publish it, leg 2 active."""
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(key, dtype, blank)
    for key, dtype in _ENGINE.items():
        _define(key, dtype, _BLANK[dtype])
    wps = [fp_model.Waypoint(id=i, type=t, lat=la, lon=lo) for i, t, la, lo in ROUTE]
    fixbridge.FixBridge(fix).publish(fp_model.FlightPlan(name="KCLE-KMFD", waypoints=wps))
    fr, to = ROUTE[1], ROUTE[2]
    for key, v in (("FPLSTATE", 1), ("FPLACTLEG", 3), ("FPLFRLAT", fr[2]),
                   ("FPLFRLON", fr[3]), ("WPLAT", to[2]), ("WPLON", to[3]),
                   ("WPNAME", to[0])):
        fix.db.set_value(key, v)


def crop4(img, m, half=40):
    """A 2*half px square round ownship, scaled 4x nearest-neighbour."""
    own = m._layer_x.to_screen(*m._layer_own)
    r = QRect(int(own.x()) - half, int(own.y()) - half, 2 * half, 2 * half)
    return img.copy(r).scaled(8 * half, 8 * half,
                              Qt.AspectRatioMode.IgnoreAspectRatio,
                              Qt.TransformationMode.FastTransformation)


def ownship_frames(app, a, w, h, name, pos):
    m = base.build(w, h, a.tiles, 20.0, pos=pos)
    after = base.settle(app, m, base.fake(base.golden()), base.has_image)
    m._radar_drawn = lambda: False          # the widget as #683 merged it
    m.update()
    before = m.grab()
    for tag, img in (("before", before), ("after", after)):
        img.save(os.path.join(a.out, "%s_%s_%dx%d.png" % (name, tag, w, h)))
        crop4(img, m).save(os.path.join(a.out, "%s_%s_crop4x.png" % (name, tag)))
    print(name, [t for t, _ in base.radar_layer(m).legend_lines()])
    m.deleteLater()


def order_frames(app, a, w, h):
    publish_route()
    for radar in (True, False):
        m = base.build(w, h, a.tiles, 40.0, pos=ORDER_POS)
        m.nasr_db_path = a.nasr
        m.navaid_db_path = a.navaids
        img = base.settle(app, m, base.fake(base.golden()), base.has_image)
        if not radar:
            m.set_layer("nexrad", False)
            img = m.grab()
        name = "3_layer_order_radar_%s_%dx%d.png" % ("on" if radar else "off", w, h)
        img.save(os.path.join(a.out, name))
        print(name, [(layer.id, layer.z, layer.enabled) for layer in m._layers])
        m.deleteLater()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("size")
    ap.add_argument("--tiles", default="")
    ap.add_argument("--nasr", default="")
    ap.add_argument("--navaids", default="")
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    ownship_frames(app, a, w, h, "1_ownship_yellow", YELLOW)
    ownship_frames(app, a, w, h, "2_ownship_red", RED)
    order_frames(app, a, w, h)


if __name__ == "__main__":
    main()
