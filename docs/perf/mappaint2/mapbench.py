#!/usr/bin/env python3
"""MAPPAINT2 (AER-9374, pyEfis#1094) offscreen microbench: FRAME1's main-screen
moving map, alone, on FRAME1's feed, through the real frame clock.

The map is the MAP_CTL_TEST panel's (69 x 50 grid cells of the 1920x1200
screen, about 662x545 px, north up, 10 NM, the layers and packs of DSP3j's
config), the feed is tools/dual_display_bench.py's feed_values at 20 Hz
written straight into an in-memory FIX database, and every map paint is timed
by section the way DDB_MAP_LAYERS splits it. No gateway, so the bus-fed layers
(glide, flight plan, traffic, radar, METAR) have no data.

    QT_QPA_PLATFORM=offscreen python3 mapbench.py --data <packs> [--secs 30] [--json out]
    python3 mapbench.py --data <packs> --grab <dir> [--at 5,12.5,20] [--seq] [--hold]

--grab writes one PNG per time in --at (seconds into the feed), with the layer
workers waited out, for a before/after pixel compare. Each frame is a fresh
widget, or with --seq one widget repainted from time to time (the frame
clock's cached-layer path). --hold keeps the position at t = 0, so only the
track, attitude and air data move (a turn in place: north up, every --seq
frame after the first reuses the layer image). The perf chip is off in a grab:
it prints timings.
"""
import argparse
import collections
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True, help="dir with the packs (bench: /data/makerplane-data)")
ap.add_argument("--layout", default="bench", choices=["bench", "flat"],
                help="bench: makerplane-data's <pack>/current/<pack>.sqlite; flat: <pack>.sqlite")
ap.add_argument("--secs", type=float, default=30.0)
ap.add_argument("--warm", type=float, default=5.0)
ap.add_argument("--w", type=int, default=662)
ap.add_argument("--h", type=int, default=545)
ap.add_argument("--range", type=float, default=10.0)
ap.add_argument("--hz", type=float, default=20.0)
ap.add_argument("--font", default="B612")
ap.add_argument("--json", default="")
ap.add_argument("--grab", default="")
ap.add_argument("--at", default="12.5")
ap.add_argument("--seq", action="store_true")
ap.add_argument("--hold", action="store_true")
ap.add_argument("--patch", default="", help="a Python file exec'd before the map is built (diagnostics)")
a = ap.parse_args()

import bench_map_gestures as bmg  # noqa: E402
import dual_display_bench as ddb  # noqa: E402

v0 = ddb.feed_values(0.0)
fix = bmg._bootstrap_fix_db(v0["LAT"], v0["LONG"], v0["TRACK"], v0["ALT"], v0["GS"])
for k, lo, hi in (("TALT", -2000.0, 60000.0), ("IAS", 0.0, 2000.0)):
    fix.db.define_item(k, k, "float", lo, hi, "", 50000, "")
    it = fix.db.get_item(k)
    it.bad = it.fail = False


def feed(t):
    v = ddb.feed_values(t)
    if a.hold:
        v["LAT"], v["LONG"] = v0["LAT"], v0["LONG"]
    for k in ("LAT", "LONG", "ALT", "TALT", "PITCH", "ROLL", "HEAD", "TRACK", "IAS", "TAS", "GS",
              "VS", "ALAT"):
        fix.db.set_value(k, v[k])
    fix.db.set_value("TRACKM", v["TRACK"])


from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from pyefis.instruments import map as moving_map  # noqa: E402
from pyefis.instruments.map import nd as map_nd  # noqa: E402


def pack(name, sub=None):
    sub = sub or name
    if a.layout == "flat":
        return os.path.join(a.data, name + ".sqlite")
    return os.path.join(a.data, sub, "current", name + ".sqlite")


def build():
    w = moving_map.MovingMap(font_family=a.font)
    w.resize(a.w, a.h)
    for k, v in dict(
            tile_path=os.path.join(a.data, "terrain", "tiles"),
            highway_db_path=pack("highways"), nasr_db_path=pack("airports", "navdata"),
            navaid_db_path=pack("navaids"), water_db_path=pack("water"),
            airspace_db_path=pack("airspace"),
            range_ladder="2,200,500,1500", layer_fixes=True, layer_airways=True,
            map_perf_overlay=not a.grab and not os.environ.get("MB_NOCHIP"), orientation="north_up", layer_glide=True,
            layer_nexrad=True, nexrad_control=True, layer_flight_category=True).items():
        setattr(w, k, v)
    w.range_nm = a.range
    return w


sect = collections.Counter()
calls = collections.Counter()
stack = [0.0]
# MB_CPU=1: time sections in GUI-thread CPU, not wall (a shared, noisy box)
pc = time.thread_time if os.environ.get("MB_CPU") else time.perf_counter


def timed(name, fn):
    def wr(*args, **kw):
        stack.append(0.0)
        t0 = pc()
        try:
            return fn(*args, **kw)
        finally:
            dt = pc() - t0
            sect[name] += dt - stack.pop()
            calls[name] += 1
            stack[-1] += dt
    return wr


MM = moving_map.MovingMap
MM.paintEvent = timed("paint (rest)", MM.paintEvent)
_pl = MM._paint_layers


def _paint_layers(self, p):
    for layer in self._layers:
        if not getattr(layer, "_mb_wrapped", False):
            layer._mb_wrapped = True
            layer.paint = timed("layer " + layer.id, layer.paint)
            layer.paint_overlay = timed("overlay " + layer.id, layer.paint_overlay)
    r0 = self.perf.layer_reuses
    stack.append(0.0)
    t0 = pc()
    try:
        return _pl(self, p)
    finally:
        dt = pc() - t0
        name = "image reuse (blit)" if self.perf.layer_reuses != r0 else "image redraw (fill, blit)"
        sect[name] += dt - stack.pop()
        calls[name] += 1
        stack[-1] += dt


MM._paint_layers = _paint_layers
if a.patch:
    exec(compile(open(a.patch).read(), a.patch, "exec"), {"__name__": "mapbench_patch"})
map_nd.paint = timed("nd", map_nd.paint)
for meth, nm in (("_paint_zoom_rail", "rail"), ("_paint_layer_panel", "layer panel"),
                 ("_paint_pointer", "pointer"), ("_paint_perf_overlay", "perf chip")):
    setattr(MM, meth, timed(nm, getattr(MM, meth)))


def settle(w, secs=20.0):
    """Pump events until every visible layer's worker result matches the view."""
    t_end = time.time() + secs
    while time.time() < t_end:
        app.processEvents()
        w.grab()
        x = w._transform()
        if all(not w.layer_visible(layer) or layer.is_settled(x) for layer in w._layers):
            for _ in range(5):
                app.processEvents()
                time.sleep(0.05)
            return True
        time.sleep(0.05)
    return False


if a.grab:
    os.makedirs(a.grab, exist_ok=True)
    out = []
    w = None
    for t in [float(v) for v in a.at.split(",")]:
        feed(t)
        if w is None or not a.seq:
            w = build()
            w.show()
        ok = settle(w)
        img = w.grab().toImage()
        path = os.path.join(a.grab, "t%06.2f.png" % t)
        img.save(path)
        out.append({"t": t, "png": os.path.basename(path), "settled": ok,
                    "layer_redraws": w.perf.layer_renders, "layer_reuses": w.perf.layer_reuses})
    import subprocess
    rev = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True,
                         text=True).stdout.strip()
    json.dump({"seq": a.seq, "hold": a.hold, "size": [a.w, a.h], "range_nm": a.range,
               "font": a.font, "rev": rev, "map_module": moving_map.__file__,
               "frames": out}, open(os.path.join(a.grab, "grabs.json"), "w"), indent=1)
    print(json.dumps(out))
    sys.stdout.flush()
    os._exit(0)

w = build()
w.show()
t0 = time.time()
state = {"measuring": False, "t_meas": None, "paints0": 0}


def tick():
    t = time.time() - t0
    feed(t)
    if not state["measuring"] and t >= a.warm:
        sect.clear()
        calls.clear()
        state.update(measuring=True, t_meas=time.time(),
                     r0=w.perf.layer_renders, u0=w.perf.layer_reuses)
    if t >= a.warm + a.secs:
        app.quit()


ft = QTimer()
ft.timeout.connect(tick)
ft.start(int(round(1000.0 / a.hz)))
app.exec()
dur = time.time() - state["t_meas"]
paints = calls["paint (rest)"]
total = sum(sect.values()) * 1000.0
out = {"secs": round(dur, 1), "map_paints_per_s": round(paints / dur, 2),
       "map_ms_per_s": round(total / dur, 1),
       "map_ms_per_paint": round(total / paints, 2) if paints else None,
       "layer_redraws": w.perf.layer_renders - state["r0"],
       "layer_reuses": w.perf.layer_reuses - state["u0"],
       "sections": {k: {"ms_per_s": round(v * 1000.0 / dur, 2),
                        "ms_per_paint": round(v * 1000.0 / paints, 3) if paints else None,
                        "calls": calls[k]}
                    for k, v in sorted(sect.items(), key=lambda kv: -kv[1])}}
print("map %.2f paints/s, %.1f ms/s, %.2f ms a paint; layer image %d redraws, %d reuses" % (
    out["map_paints_per_s"], out["map_ms_per_s"], out["map_ms_per_paint"] or 0,
    out["layer_redraws"], out["layer_reuses"]))
for k, v in out["sections"].items():
    print("  %-28s %7.2f ms/s %7.3f ms/paint %5d calls" % (k, v["ms_per_s"], v["ms_per_paint"] or 0,
                                                           v["calls"]))
if a.json:
    json.dump(out, open(a.json, "w"), indent=1)
sys.stdout.flush()
os._exit(0)
