#!/usr/bin/env python3
"""MAPGL1 (AER-9468) gesture costs: a pinch zoom, a pan and a manual rotate
on mapgrab.py's map, by whichever tree is on PYTHONPATH, on the bench's own
display (the prototype's GL child needs a real GL context).

    python3 gesture.py --data /data/makerplane-data --out g.json [--gl] [--smooth] [--style vfr]

Each scenario is tools/bench_map_gestures.py's, through the map's own entry
points and gesture phase: pinch, 90 zoom_by events at 60 Hz from 10 to 40 NM
(the chart's own limit) and back; pan, 3 s of pan_by at 60 Hz, 3 px an event;
rotate, 3 s of rotate_by at 60 Hz through 180 degrees. Each runs on a fresh,
settled widget in its own top-level window, the aircraft still. Measured over
the gesture: the map's paint (paint_map: the whole map on dev, the CPU child on
the prototype), the GL child's paint, paints a second, the GUI thread's CPU a
second (which holds those paints, the window's compose and swap, and the
event loop), the whole process's CPU a second (Qt's raster engine does part
of a transformed image draw on its own thread pool; the layer workers run
too), and the GL child's texture uploads.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--gl", action="store_true")
ap.add_argument("--charts-pack", default="charts-us-west")
ap.add_argument("--live", action="store_true",
                help="let the radar and METAR layers ask the bench's gateway (they change from minute to minute)")
ap.add_argument("--turn", action="store_true", help="turn mode: gl_turn_deg 5, gl_pan_px 4")
ap.add_argument("--smooth", action="store_true")
ap.add_argument("--style", default="standard", choices=["standard", "vfr"])
ap.add_argument("--orient", default="tu", choices=["nu", "tu"])
ap.add_argument("--w", type=int, default=662)
ap.add_argument("--h", type=int, default=545)
ap.add_argument("--repeats", type=int, default=3)
a = ap.parse_args()

import bench_map_gestures as bmg  # noqa: E402
import dual_display_bench as ddb  # noqa: E402

v0 = ddb.feed_values(0.0)
fix = bmg._bootstrap_fix_db(v0["LAT"], v0["LONG"], v0["TRACK"], v0["ALT"], v0["GS"])
for k, lo, hi in (("TALT", -2000.0, 60000.0), ("IAS", 0.0, 2000.0)):
    fix.db.define_item(k, k, "float", lo, hi, "", 50000, "")
    it = fix.db.get_item(k)
    it.bad = it.fail = False
for k in ("LAT", "LONG", "ALT", "TALT", "PITCH", "ROLL", "HEAD", "TRACK", "IAS", "TAS", "GS", "VS", "ALAT"):
    fix.db.set_value(k, v0[k])
fix.db.set_value("TRACKM", v0["TRACK"])

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from pyefis.instruments import map as moving_map  # noqa: E402
if not a.live:
    # Radar and METAR come from the gateway's network feed, which changes
    # from minute to minute (a capture batch saw the radar frame move from
    # 1740Z to 1810Z): a closed port gives both trees the same "no answer"
    # pictures, which still draw through the radar layer's window image.
    from pyefis import weather_client  # noqa: E402
    weather_client.configure("127.0.0.1", 9)

# The us-west charts pack covers FRAME1's feed (Santa Barbara); the first pack
# by name (charts-alaska) does not, and draws no chart there.
charts = os.path.join(a.data, "charts", a.charts_pack, "current")
charts = charts if os.path.isdir(charts) else ""


def pack(name, sub=None):
    return os.path.join(a.data, sub or name, "current", name + ".sqlite")


def build():
    w = moving_map.MovingMap(font_family="B612")
    w.resize(a.w, a.h)
    opts = dict(
        tile_path=os.path.join(a.data, "terrain", "tiles"),
        highway_db_path=pack("highways"), nasr_db_path=pack("airports", "navdata"),
        navaid_db_path=pack("navaids"), water_db_path=pack("water"),
        airspace_db_path=pack("airspace"),
        range_ladder="2,200,500,1500", layer_fixes=True, layer_airways=True,
        map_perf_overlay=False, orientation={"nu": "north_up", "tu": "track_up"}[a.orient],
        layer_glide=True, layer_nexrad=True, nexrad_control=True, layer_flight_category=True,
        gl_layers=a.gl, gl_smooth=a.smooth,
        gl_turn_deg=5.0 if a.turn else 0.0, gl_pan_px=4.0 if a.turn else 0.5, touch_gestures=True)
    if a.style == "vfr":
        opts.update(charts_path=charts, layer_charts=True, map_style="vfr")
    for k, v in opts.items():
        setattr(w, k, v)
    w.range_nm = 10.0
    return w


# Time every map paint and every GL child paint.
acc = {"map_ms": 0.0, "map_cpu": 0.0, "map_n": 0}
MM = moving_map.MovingMap
_paint = MM.paint_map if hasattr(MM, "paint_map") else None
if _paint is not None:
    def paint_map(self, ev, target):
        t0, c0 = time.perf_counter(), time.thread_time()
        try:
            return _paint(self, ev, target)
        finally:
            acc["map_ms"] += (time.perf_counter() - t0) * 1000.0
            acc["map_cpu"] += (time.thread_time() - c0) * 1000.0
            acc["map_n"] += 1
    MM.paint_map = paint_map
else:
    _pe = MM.paintEvent

    def paintEvent(self, ev):
        t0, c0 = time.perf_counter(), time.thread_time()
        try:
            return _pe(self, ev)
        finally:
            acc["map_ms"] += (time.perf_counter() - t0) * 1000.0
            acc["map_cpu"] += (time.thread_time() - c0) * 1000.0
            acc["map_n"] += 1
    MM.paintEvent = paintEvent


def gl_stats(w):
    g = getattr(w, "_gl", None)
    return vars(g[0].stats).copy() if g else None


def settle(w, secs=25.0):
    t_end = time.time() + secs
    while time.time() < t_end:
        app.processEvents()
        x = w._transform()
        if all(not w.layer_visible(layer) or layer.is_settled(x) for layer in w._layers):
            pump(0.5)
            return True
        time.sleep(0.02)
    return False


def pump(secs):
    t_end = time.perf_counter() + secs
    while time.perf_counter() < t_end:
        app.processEvents()
        time.sleep(0.002)


def events(fns, hz=60.0):
    period = 1.0 / hz
    t_next = time.perf_counter()
    for fn in fns:
        fn()
        t_next += period
        while time.perf_counter() < t_next:
            app.processEvents()
            time.sleep(0.001)


GS = Qt.GestureState


def pinch(w):
    f = (10.0 / 40.0) ** (1.0 / 45)
    w._gesture_phase(GS.GestureStarted)
    events([lambda: w.zoom_by(f)] * 45 + [lambda: w.zoom_by(1.0 / f)] * 45)
    w._gesture_phase(GS.GestureFinished)


def pan(w):
    w._gesture_phase(GS.GestureStarted)
    events([lambda: w.pan_by(3.0, 1.0)] * 180)
    w._gesture_phase(GS.GestureFinished)


def rotate(w):
    w._gesture_phase(GS.GestureStarted)
    events([lambda: w.rotate_by(1.0)] * 180)
    w._gesture_phase(GS.GestureFinished)


out = {"rev": None, "gl": a.gl, "smooth": a.smooth, "turn": a.turn, "live": a.live, "style": a.style, "orient": a.orient,
       "platform": None, "map_module": moving_map.__file__, "runs": []}
import subprocess  # noqa: E402
out["rev"] = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
out["platform"] = app.platformName()
for rep in range(a.repeats):
    for name, fn in (("pinch", pinch), ("pan", pan), ("rotate", rotate)):
        w = build()
        w.show()
        ok = settle(w)
        w.update()
        pump(0.5)
        g0 = gl_stats(w)
        for k in acc:
            acc[k] = 0 if k == "map_n" else 0.0
        c0, p0, t0 = time.thread_time(), time.process_time(), time.perf_counter()
        fn(w)
        dt = time.perf_counter() - t0
        cpu = time.thread_time() - c0
        pcpu = time.process_time() - p0
        g1 = gl_stats(w)
        r = {"scenario": name, "repeat": rep, "settled": ok, "secs": round(dt, 3),
             "gui_cpu_ms_s": round(cpu * 1000.0 / dt, 1),
             "proc_cpu_ms_s": round(pcpu * 1000.0 / dt, 1),
             "map_paints_s": round(acc["map_n"] / dt, 2),
             "map_paint_ms_s": round(acc["map_ms"] / dt, 1),
             "map_paint_cpu_ms_s": round(acc["map_cpu"] / dt, 1),
             "map_ms_a_paint": round(acc["map_ms"] / acc["map_n"], 2) if acc["map_n"] else None,
             "range_end": w.range_nm}
        if g0 is not None:
            n = g1["paints"] - g0["paints"]
            r.update(gl_paints_s=round(n / dt, 2),
                     gl_paint_ms_s=round((g1["paint_ms"] - g0["paint_ms"]) / dt, 2),
                     gl_ms_a_paint=round((g1["paint_ms"] - g0["paint_ms"]) / n, 2) if n else None,
                     gl_uploads=g1["uploads"] - g0["uploads"],
                     gl_upload_mpx=round(g1["upload_mpx"] - g0["upload_mpx"], 2))
        out["runs"].append(r)
        print(json.dumps(r))
        sys.stdout.flush()
        w.close()
        w.deleteLater()
        pump(0.3)
json.dump(out, open(a.out, "w"), indent=1)
os._exit(0)
